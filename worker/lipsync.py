#!/usr/bin/env python3
"""LatentSync 对口型 + edge-tts 台词配音（Pod 端，纯 stdlib）。

函数：
  lipsync(video_path, audio_path, out_path) -> str
      成功 → 返回 out_path；Face-not-detected 或任何失败 → 回退拷贝原视频，绝不抛异常。
  tts(voice, text, out_mp3) -> bool
      用 edge-tts 把文字转成 mp3；成功返回 True，失败返回 False。
"""
import os
import shutil
import subprocess

LS_DIR = "/workspace/LatentSync"
LS_PYTHON = "/root/lsenv/bin/python"

# LatentSync 推理命令模板（cwd=LS_DIR）
_LS_CMD = [
    LS_PYTHON, "-m", "scripts.inference",
    "--unet_config_path", "configs/unet/stage2_512.yaml",
    "--inference_ckpt_path", "checkpoints/latentsync_unet.pt",
    "--inference_steps", "20",
    "--guidance_scale", "1.5",
    "--enable_deepcache",
    "--video_path", "{video}",
    "--audio_path", "{audio}",
    "--video_out_path", "{out}",
]


def lipsync(video_path: str, audio_path: str, out_path: str) -> str:
    """跑 LatentSync 对口型；任何失败都回退（拷贝原视频），绝不抛异常。"""
    cmd = [
        c.format(video=video_path, audio=audio_path, out=out_path)
        for c in _LS_CMD
    ]
    try:
        result = subprocess.run(
            cmd,
            cwd=LS_DIR,
            capture_output=True,
            text=True,
            timeout=600,
        )
        stderr_lower = result.stderr.lower() if result.stderr else ""
        if result.returncode == 0 and os.path.exists(out_path):
            return out_path
        # Face not detected → 回退
        if "face not detected" in stderr_lower:
            print(
                "[lipsync] Face not detected, falling back to original video",
                flush=True,
            )
        else:
            print(
                "[lipsync] LatentSync failed (rc=%d): %s"
                % (result.returncode, result.stderr[:300] if result.stderr else ""),
                flush=True,
            )
    except Exception as e:
        print("[lipsync] exception running LatentSync: %s" % e, flush=True)

    # 回退：把原视频拷到 out_path
    try:
        shutil.copy2(video_path, out_path)
    except Exception as e2:
        print("[lipsync] fallback copy failed: %s" % e2, flush=True)
        return video_path
    return out_path


def tts(voice: str, text: str, out_mp3: str) -> bool:
    """用 edge-tts 把 text 转成 mp3；成功返回 True，失败返回 False。"""
    cmd = [
        LS_PYTHON, "-m", "edge_tts",
        "--voice", voice,
        "--text", text,
        "--write-media", out_mp3,
    ]
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=120,
        )
        if result.returncode == 0 and os.path.exists(out_mp3):
            return True
        print(
            "[lipsync] tts failed (rc=%d): %s"
            % (result.returncode, result.stderr[:200] if result.stderr else ""),
            flush=True,
        )
    except Exception as e:
        print("[lipsync] tts exception: %s" % e, flush=True)
    return False
