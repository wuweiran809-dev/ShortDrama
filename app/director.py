"""导演脑客户端：调宿主 shim（codex/gpt-5.5）。纯 stdlib。"""
import json
import urllib.request

from app.config import get_settings


def _call(path, body, timeout=400):
    s = get_settings()
    if not s.director_url:
        raise RuntimeError("director not configured (DUANJU_DIRECTOR_URL)")
    req = urllib.request.Request(
        s.director_url.rstrip("/") + path, data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json", "Authorization": "Bearer " + s.director_token})
    return json.load(urllib.request.urlopen(req, timeout=timeout))


def gen_series(idea, genre, n_episodes, minutes_per_ep=2):
    return _call("/series", {"idea": idea, "genre": genre, "n_episodes": n_episodes,
                             "minutes_per_ep": minutes_per_ep}, timeout=600)


def gen_shotplan(synopsis, character_bible, n_shots, mode="t2v", seconds=5):
    return _call("/shotplan", {"synopsis": synopsis, "character_bible": character_bible,
                               "n_shots": n_shots, "mode": mode, "seconds": seconds}, timeout=400)


def gen_narration(synopsis, shots, seconds):
    return (_call("/narration", {"synopsis": synopsis, "shots": shots, "seconds": seconds}, timeout=240)
            .get("narration", ""))


def gen_dialogue(synopsis, character_bible, seconds):
    return (_call("/dialogue", {"synopsis": synopsis, "character_bible": character_bible, "seconds": seconds},
                  timeout=300).get("lines", []))


def suggest_continuation(image_bytes, prompt, lang="zh"):
    """让导演看着末帧(image_bytes，可空)建议一句续接提示词。"""
    import base64
    body = {"image_b64": base64.b64encode(image_bytes).decode() if image_bytes else "",
            "prompt": prompt or "", "lang": lang}
    return _call("/suggest", body, timeout=200).get("prompt", "")


def agent(messages, context=None):
    """对话式创作：传对话历史(+已有作品上下文)，返回 {reply, actions[]}。"""
    return _call("/agent", {"messages": messages, "context": context or []}, timeout=260)
