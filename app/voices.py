"""配音音色目录。

音色库（IndexTTS2 零样本克隆，174 个真实说话人，AISHELL-3）为主，按性别分组；
旧 edge-tts 嗓音作为兜底/旁白。GET /api/voices 用本目录；series.py 按性别分配克隆音色。
voicebank.json 由 Pod 的 /workspace/voicebank/manifest.json 同步而来（id=文件名干，如 female_SSB0016）。
"""
import json
import os

_DATA = os.path.join(os.path.dirname(__file__), "data", "voicebank.json")

# 旧 edge-tts（兜底/旁白）
EDGE_VOICES = [
    {"id": "zh-CN-YunjianNeural", "name": "云健(旁白)", "gender": "male", "source": "edge"},
    {"id": "zh-CN-XiaoxiaoNeural", "name": "晓晓(边缘)", "gender": "female", "source": "edge"},
]


def _load_voicebank():
    try:
        with open(_DATA, encoding="utf-8") as f:
            rows = json.load(f)
        for r in rows:
            r.setdefault("source", "clone")
        return rows
    except Exception:
        return []


VOICEBANK = _load_voicebank()
VOICE_CATALOG = VOICEBANK + EDGE_VOICES
VOICE_CATALOG_BY_ID = {v["id"]: v for v in VOICE_CATALOG}


def pools_by_gender():
    """按性别返回克隆音色 id 列表，按基频升序（便于在池中取音高分散值，角色更易区分）。"""
    def by_f0(g):
        rows = sorted([v for v in VOICEBANK if v.get("gender") == g],
                      key=lambda v: v.get("f0") or 999)
        return [v["id"] for v in rows]
    fem, male = by_f0("female"), by_f0("male")
    return {
        "female": fem or ["zh-CN-XiaoxiaoNeural"],
        "male": male or ["zh-CN-YunxiNeural"],
        "narrator": ["zh-CN-YunjianNeural"],
    }
