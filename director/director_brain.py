#!/usr/bin/env python3
"""导演脑 · host shim —— 把 codex exec(gpt-5.5, 走 ChatGPT 订阅) 包成本地 HTTP。
codex 二进制 + 授权在宿主 /opt/duanju-prod/director-agent（隔离）；只听 127.0.0.1；Bearer 保护；纯标准库。

POST /series   {idea, genre?, n_episodes, minutes_per_ep?, lang?}
   -> {title, logline, character_bible:[{name,desc}], episodes:[{episode_no,title,synopsis,cliffhanger}]}
POST /shotplan {synopsis|idea, character_bible?, n_shots?, mode?, seconds?, style?, lang?}
   -> {shots:[{summary(中), prompt(en), mode, seconds}]}
GET  /health
env: DIRECTOR_TOKEN DIRECTOR_MODEL(默认 gpt-5.5) DIRECTOR_PORT(默认 18900) CODEX_BIN CODEX_HOME CODEX_CWD
"""
import base64
import json
import os
import subprocess
import tempfile
from http.server import BaseHTTPRequestHandler, HTTPServer
from socketserver import ThreadingMixIn

CODEX_BIN = os.environ.get("CODEX_BIN", "/opt/duanju-prod/director-agent/node_modules/.bin/codex")
CODEX_HOME = os.environ.get("CODEX_HOME", "/opt/duanju-prod/director-agent/home")
CODEX_CWD = os.environ.get("CODEX_CWD", "/opt/duanju-prod/director-agent")
TOKEN = os.environ.get("DIRECTOR_TOKEN", "")
MODEL = os.environ.get("DIRECTOR_MODEL", "gpt-5.5")
PORT = int(os.environ.get("DIRECTOR_PORT", "18900"))
BIND = os.environ.get("DIRECTOR_BIND", "127.0.0.1")

SERIES_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["title", "logline", "character_bible", "episodes"],
    "properties": {
        "title": {"type": "string"},
        "logline": {"type": "string"},
        "character_bible": {"type": "array", "items": {
            "type": "object", "additionalProperties": False, "required": ["name", "desc", "gender"],
            "properties": {"name": {"type": "string"},
                           "desc": {"type": "string", "description": "English visual description (age, look, wardrobe) for consistency"},
                           "gender": {"type": "string", "enum": ["male", "female"]}}}},
        "episodes": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "required": ["episode_no", "title", "synopsis", "cliffhanger"],
            "properties": {"episode_no": {"type": "integer"}, "title": {"type": "string"},
                           "synopsis": {"type": "string"}, "cliffhanger": {"type": "string"}}}},
    },
}
SHOT_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["shots"],
    "properties": {"shots": {"type": "array", "items": {
        "type": "object", "additionalProperties": False,
        "required": ["summary", "prompt", "mode", "seconds", "dialogue", "speaker", "shot_type", "continue_prev"],
        "properties": {
            "summary": {"type": "string"},
            "prompt": {"type": "string"},
            "mode": {"type": "string", "enum": ["t2v", "i2v"]},
            "seconds": {"type": "integer"},
            "dialogue": {"type": "string", "description": "中文台词，对话镜必填，动作/转场镜留空字符串"},
            "speaker": {"type": "string", "description": "说话角色名，无台词时留空字符串"},
            "shot_type": {"type": "string", "enum": ["talking", "action"],
                          "description": "talking=有台词的角色正脸特写镜；action=动作/转场镜"},
            "continue_prev": {"type": "boolean",
                              "description": "true=紧接上一镜的连续动作/同一场景同一主体的直接延续(将用上一镜末帧做 i2v 无缝续接); 切镜/换场景/换机位/换人物/时间跳跃=false; 第1镜必须 false; 对话特写镜一般 false"},
        }}}},
}
NARRATION_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["narration"],
    "properties": {"narration": {"type": "string", "description": "中文旁白解说全文"}},
}
DIALOGUE_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["lines"],
    "properties": {"lines": {"type": "array", "items": {
        "type": "object", "additionalProperties": False, "required": ["speaker", "gender", "text"],
        "properties": {"speaker": {"type": "string", "description": "角色名 或 '旁白'"},
                       "gender": {"type": "string", "enum": ["male", "female", "narrator"]},
                       "text": {"type": "string", "description": "中文台词/旁白，一句"}}}}},
}
SUGGEST_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["prompt"],
    "properties": {"prompt": {"type": "string", "description": "一句可直接用于 Wan2.2 图生视频(i2v)的续接画面提示词"}},
}
AGENT_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["reply", "actions"],
    "properties": {
        "reply": {"type": "string", "description": "用中文回复用户的话，简短自然、像创作搭子"},
        "actions": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "required": ["type", "idea", "genre", "n_episodes", "shots_per_ep", "prompt", "seconds", "job_id", "dialogue", "voice"],
            "properties": {
                "type": {"type": "string", "enum": ["answer", "create_series", "create_shot", "regenerate_shot", "continue_clip"]},
                "idea": {"type": ["string", "null"], "description": "create_series: 剧情想法；否则 null"},
                "genre": {"type": ["string", "null"], "description": "create_series: 类型/题材；否则 null"},
                "n_episodes": {"type": ["integer", "null"], "description": "create_series: 集数，默认4；否则 null"},
                "shots_per_ep": {"type": ["integer", "null"], "description": "create_series: 每集镜头，默认36；否则 null"},
                "prompt": {"type": ["string", "null"], "description": "create_shot/regenerate_shot/continue_clip: 英文画面提示词；regenerate 留空=沿用原词；否则 null"},
                "seconds": {"type": ["integer", "null"], "description": "create_shot: 时长秒，默认5；否则 null"},
                "job_id": {"type": ["integer", "null"], "description": "regenerate_shot/continue_clip: 目标作品的 job_id；否则 null"},
                "dialogue": {"type": ["string", "null"], "description": "continue_clip: 续接段中文台词(可选)；否则 null"},
                "voice": {"type": ["string", "null"], "description": "continue_clip: 配音音色名如 zh-CN-YunjianNeural；否则 null"},
            }}},
    },
}


def _extract(text, key):
    dec = json.JSONDecoder()
    best, i = None, 0
    while True:
        j = text.find("{", i)
        if j < 0:
            break
        try:
            obj, end = dec.raw_decode(text[j:])
            if isinstance(obj, dict) and key in obj:
                best = obj
            i = j + end
        except Exception:
            i = j + 1
    return best


def codex_json(prompt, schema, key, timeout=400, image_path=None):
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
        json.dump(schema, f)
        sp = f.name
    env = dict(os.environ)
    env["CODEX_HOME"] = CODEX_HOME
    args = [CODEX_BIN, "exec", "--dangerously-bypass-approvals-and-sandbox", "--skip-git-repo-check",
            "--output-schema", sp, "-m", MODEL]
    stdin_text = None
    if image_path:
        # `-i, --image <FILE>...` 是变长参数，会把后面的位置参数(prompt)也当成图片吞掉；
        # 故带图时 prompt 改走 stdin，命令行只留 `-i <image>`。
        args += ["-i", image_path]
        stdin_text = prompt
    else:
        args.append(prompt)
    try:
        out = subprocess.run(args, env=env, cwd=CODEX_CWD, capture_output=True, text=True,
                             timeout=timeout, input=stdin_text)
    finally:
        os.unlink(sp)
    data = _extract(out.stdout, key)
    if not data:
        raise RuntimeError("no JSON: " + (out.stdout[-400:] or out.stderr[-400:]))
    return data


def gen_series(b):
    idea = (b.get("idea") or "").strip()
    if not idea:
        raise ValueError("idea required")
    n = int(b.get("n_episodes") or 30)
    genre = b.get("genre") or "都市情感"
    mins = b.get("minutes_per_ep") or 2
    p = (f"You are a hit short-drama (竖屏微短剧) showrunner. Create a complete bingeable series in genre「{genre}」"
         f"based on this idea, with EXACTLY {n} episodes, each ~{mins} minutes, fast-paced with strong hooks and "
         f"episode-ending cliffhangers (反转/钩子). Provide a `title`, a `logline`, a `character_bible` (each main "
         f"character: `name`, a detailed ENGLISH visual `desc` — age, face, hair, wardrobe — kept identical throughout "
         f"for visual consistency, and `gender` (male or female)), and `episodes` (episode_no, title, Chinese `synopsis` "
         f"of what happens, `cliffhanger`). Make it addictive and coherent across episodes. Return ONLY JSON per schema.\n\nIDEA: {idea}")
    return codex_json(p, SERIES_SCHEMA, "title")


def gen_shotplan(b):
    base = (b.get("synopsis") or b.get("idea") or "").strip()
    if not base:
        raise ValueError("synopsis/idea required")
    n = int(b.get("n_shots") or 4)
    mode = b.get("mode") or "t2v"
    seconds = int(b.get("seconds") or 5)
    bible = b.get("character_bible") or []
    bible_txt = ""
    if bible:
        bible_txt = "\nCHARACTERS (keep their look IDENTICAL in every shot prompt that includes them):\n" + \
            "\n".join(f"- {c.get('name')}: {c.get('desc')}" for c in bible)
    style = b.get("style")
    style_line = f" Visual style: {style}." if style else ""
    p = (f"You are a short-drama director. Break this episode into EXACTLY {n} consecutive cinematic vertical shots "
         f"(9:16) that tell it coherently with strong visual storytelling.{style_line}{bible_txt}\n"
         f"For EACH shot:\n"
         f"- `summary`: one-line Chinese description\n"
         f"- `prompt`: detailed ENGLISH visual prompt (subject incl. character look from the bible, CLEAR dynamic action, "
         f"setting, camera move, lighting; photorealistic, high detail, sharp 4k cinematic)\n"
         f"- `mode`={mode}; `seconds`={seconds}\n"
         f"- `shot_type`: use 'talking' for dialogue shots (character speaking, close-up face); use 'action' for action/transition shots\n"
         f"- `dialogue`: for talking shots, write the character's Chinese spoken line (1-2 sentences max, natural and tense); "
         f"for action shots set to empty string ''\n"
         f"- `speaker`: for talking shots, the character's name who speaks; for action shots set to ''\n"
         f"- For talking shots: write `prompt` as a CLOSE-UP of the speaking character's FACE (正脸特写), "
         f"mouth open mid-speech, expressive — optimized for lip-sync.\n"
         f"- For action/transition shots: dynamic movement, wider framing.\n"
         f"- `continue_prev`: true ONLY if this shot is the DIRECT continuation of the previous shot — same scene, same subject, an unbroken progressive action — so it can be generated by image-to-video from the PREVIOUS shot's LAST FRAME for seamless flow. Set false on any cut / scene change / camera change / new subject / time jump. Shot 1 MUST be false. Dialogue close-up (talking) shots are usually false. To make a continuous action smooth, split it into several consecutive action shots and set continue_prev=true from the 2nd onward.\n"
         f"IMPORTANT: motion must be REAL-TIME, natural-speed and energetic with explicit body action and camera movement. "
         f"NO slow motion / slow-mo / 慢镜头 / static / frozen frames; avoid 'slowly'; prefer 'walks, turns, grabs, runs, slams, real-time motion'.\n"
         f"Return ONLY JSON per schema.\n\nEPISODE: {base}")
    return codex_json(p, SHOT_SCHEMA, "shots")


def gen_narration(b):
    syn = (b.get("synopsis") or "").strip()
    shots = b.get("shots") or []
    seconds = int(b.get("seconds") or 60)
    chars = seconds * 4
    shots_txt = "\n".join("- %s" % s for s in shots if s)
    p = (f"你是爆款竖屏微短剧的解说旁白。为这一集写一段中文旁白解说，朗读约 {seconds} 秒（约 {chars} 个汉字），"
         f"跟着分镜推进，带悬念和爽点，口语自然、有代入感。只输出旁白正文，不要英文、不要镜头标注、不要分行编号。\n"
         f"本集剧情：{syn}\n分镜：\n{shots_txt}")
    return codex_json(p, NARRATION_SCHEMA, "narration", timeout=200)


def gen_dialogue(b):
    syn = (b.get("synopsis") or "").strip()
    bible = b.get("character_bible") or []
    seconds = int(b.get("seconds") or 120)
    chars = seconds * 4
    names = "、".join(c.get("name", "") for c in bible if c.get("name"))
    p = (f"你是爆款竖屏微短剧的编剧。把这一集写成以【角色对白】为主的配音脚本，朗读总时长约 {seconds} 秒"
         f"（全部台词合计约 {chars} 个汉字）。用人物你来我往的对话推动剧情，台词口语化、短促有张力、带冲突和爽点，"
         f"每句尽量 ≤22 字。可少量穿插『旁白』做转场承接，但主体必须是角色在说话。"
         f"已知主要角色：{names or '（从剧情中自行确定，给出角色名）'}。\n"
         f"输出 `lines` 数组，按播放顺序排列；每条含 `speaker`(角色名，旁白用'旁白')、`gender`(male/female/narrator，"
         f"narrator 仅用于旁白)、`text`(中文台词，一句)。同一角色 gender 必须一致。只输出 JSON。\n本集剧情：{syn}")
    return codex_json(p, DIALOGUE_SCHEMA, "lines", timeout=240)


def gen_suggest(b):
    """看着【末帧】图片，给一句 Wan i2v 续接提示词。image_b64 缺失则退化为纯文本续写。"""
    img_b64 = b.get("image_b64") or ""
    prev = (b.get("prompt") or "").strip()
    img_path = None
    if img_b64:
        with tempfile.NamedTemporaryFile("wb", suffix=".png", delete=False) as f:
            f.write(base64.b64decode(img_b64))
            img_path = f.name
    saw = bool(img_path)
    head = ("这是一个视频片段的【最后一帧】画面。" if saw
            else "下面给一段视频续写下一段画面。")
    p = (f"{head}请给出一句可直接用于 Wan2.2 图生视频(i2v)的【续接】画面提示词："
         f"单一镜头运动、动作连贯自然、真实节奏(不要慢动作/静止/倒放)，主体与场景延续当前画面、富有张力。"
         f"上一段画面提示词参考：{prev or '（无）'}。只输出 JSON。")
    try:
        res = codex_json(p, SUGGEST_SCHEMA, "prompt", timeout=200, image_path=img_path)
    finally:
        if img_path:
            try:
                os.unlink(img_path)
            except Exception:
                pass
    res["saw_frame"] = saw
    return res


def gen_agent(b):
    """对话式创作的"大脑":读对话(+已有作品) → 产出 {reply, actions[]}（规划即执行）。"""
    msgs = b.get("messages") or []
    ctx = b.get("context") or []
    convo = "\n".join(
        "%s: %s" % ("用户" if m.get("role") == "user" else "助手", (m.get("content") or "").strip())
        for m in msgs if m.get("content"))
    ctx_txt = ""
    if ctx:
        ctx_txt = ("\n\n用户当前的单镜作品(可对它们续接/重渲，用 job_id 指定)：\n"
                   + "\n".join("- #%s [%s] %s" % (c.get("job_id"), c.get("status"), (c.get("prompt") or "")[:60]) for c in ctx))
    p = ("你是「短剧工坊」的对话式创作助手(AI 导演)。根据下面的对话(和已有作品)，判断要执行什么操作，"
         "返回 reply(对用户说的话) + actions(操作列表)。\n"
         "可用 actions：\n"
         "- answer：仅回答/澄清，不生成。\n"
         "- create_series：生成一整部剧集。参数 idea、genre、n_episodes(默认4)、shots_per_ep(默认36)。\n"
         "- create_shot：生成单个镜头。参数 prompt(英文画面提示词，动作/场景/运镜/光影)、seconds(默认5)。\n"
         "- regenerate_shot：重新生成某个已有作品。参数 job_id(目标)、prompt(可改写画面，留空=沿用原提示词)。\n"
         "- continue_clip：从某个成片续接一段(原片增长)。参数 job_id(目标)、prompt(续接画面)、dialogue(可选中文台词)、voice(可选音色)。\n"
         "规则：用户指代'刚才那个/上一条/雨夜那个'时，对照下面的作品列表选对应 job_id。信息够就直接动手，不够才 answer 追问一句。"
         "每个 action 里不相关的字段一律填 null。reply 简短自然。只输出 JSON。"
         + ctx_txt + "\n\n对话：\n" + convo)
    return codex_json(p, AGENT_SCHEMA, "reply", timeout=240)


class TS(ThreadingMixIn, HTTPServer):
    daemon_threads = True


class H(BaseHTTPRequestHandler):
    def _send(self, code, obj):
        b = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def log_message(self, *a):
        pass

    def do_GET(self):
        if self.path == "/health":
            return self._send(200, {"ok": True, "model": MODEL})
        self._send(404, {"error": "not found"})

    def do_POST(self):
        if TOKEN and self.headers.get("Authorization", "") != "Bearer " + TOKEN:
            return self._send(401, {"error": "unauthorized"})
        n = int(self.headers.get("Content-Length", "0"))
        try:
            body = json.loads(self.rfile.read(n) or b"{}")
            if self.path == "/series":
                return self._send(200, gen_series(body))
            if self.path == "/shotplan":
                return self._send(200, gen_shotplan(body))
            if self.path == "/narration":
                return self._send(200, gen_narration(body))
            if self.path == "/dialogue":
                return self._send(200, gen_dialogue(body))
            if self.path == "/suggest":
                return self._send(200, gen_suggest(body))
            if self.path == "/agent":
                return self._send(200, gen_agent(body))
            self._send(404, {"error": "not found"})
        except Exception as e:
            self._send(500, {"error": str(e)[:600]})


if __name__ == "__main__":
    TS((BIND, PORT), H).serve_forever()
