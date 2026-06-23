#!/usr/bin/env python3
"""对口型批量 pass —— 跑在 Pod 独立 tmux。
轮询业务层 lipsync-queue；有对话镜待对口型时：停 ComfyUI(腾显存)→逐镜 TTS+LatentSync→回传→重启 ComfyUI。
ComfyUI 与 LatentSync 在 32G 卡上显存挤不下，故一批只停/起 ComfyUI 一次（而非每镜），减少冷加载。
仅标准库 + 复用 lipsync.py。
env: BUSINESS_API WORKER_TOKEN POLL_INTERVAL(默认30) ENABLE_LIPSYNC(需=1才工作) COMFY_URL COMFY_DIR COMFY_OUTPUT
"""
import glob
import json
import os
import subprocess
import time
import urllib.request

try:
    import lipsync                                   # Pod 同目录
except ImportError:  # pragma: no cover
    from worker import lipsync                       # 仓库根跑测试

BUSINESS = os.environ.get("BUSINESS_API", "http://localhost:8190").rstrip("/")
TOKEN = os.environ.get("WORKER_TOKEN", "dev-worker-token")
POLL = float(os.environ.get("POLL_INTERVAL", "30"))
COMFY = os.environ.get("COMFY_URL", "http://127.0.0.1:8188").rstrip("/")
COMFY_DIR = os.environ.get("COMFY_DIR", "/workspace/ComfyUI")
COMFY_OUT = os.environ.get("COMFY_OUTPUT", "/workspace/ComfyUI/output")
TMP = os.environ.get("LIPSYNC_TMP", "/workspace/lipsync_tmp")
DEFAULT_VOICE = "zh-CN-YunjianNeural"


def bus(method, path, data=None, headers=None, timeout=120):
    h = dict(headers or {})
    h["Authorization"] = "Bearer " + TOKEN
    req = urllib.request.Request(BUSINESS + path, data=data, headers=h, method=method)
    return urllib.request.urlopen(req, timeout=timeout)


def comfy_up():
    try:
        urllib.request.urlopen(COMFY + "/system_stats", timeout=5)
        return True
    except Exception:
        return False


def stop_comfy():
    """杀掉 comfy tmux（含自愈循环），等显存释放。"""
    subprocess.run(["tmux", "kill-session", "-t", "comfy"], capture_output=True)
    for _ in range(40):
        if not comfy_up():
            break
        time.sleep(2)
    time.sleep(6)


def start_comfy():
    """重建 comfy 自愈 tmux。"""
    cmd = ("cd %s && while true; do python main.py --listen 127.0.0.1 --port 8188 "
           ">> /workspace/comfy.log 2>&1; sleep 5; done" % COMFY_DIR)
    subprocess.run(["tmux", "new-session", "-d", "-s", "comfy", cmd], capture_output=True)
    for _ in range(70):
        time.sleep(3)
        if comfy_up():
            break


def local_video(jid):
    """本 Pod 上该镜的成片（worker 用 prefix video/job_<jid> 出片）。"""
    hits = sorted(glob.glob(os.path.join(COMFY_OUT, "video", "job_%d_*.mp4" % jid)))
    return hits[-1] if hits else None


def _upload(jid, path):
    boundary = "----djls%d" % int(time.time() * 1000)
    with open(path, "rb") as f:
        content = f.read()
    body = (("--%s\r\nContent-Disposition: form-data; name=\"file\"; filename=\"s%d.mp4\"\r\n"
             "Content-Type: video/mp4\r\n\r\n" % (boundary, jid)).encode()
            + content + ("\r\n--%s--\r\n" % boundary).encode())
    bus("POST", "/api/worker/jobs/%d/lipsync-result" % jid, data=body,
        headers={"Content-Type": "multipart/form-data; boundary=" + boundary}, timeout=600)


def process_batch(items):
    os.makedirs(TMP, exist_ok=True)
    print("[pass] 停 ComfyUI 腾显存，批量处理 %d 个对话镜" % len(items), flush=True)
    stop_comfy()
    try:
        for it in items:
            jid = it["job_id"]
            src = local_video(jid)
            if not src:
                print("[pass] job %d 本地无成片，跳过" % jid, flush=True)
                continue
            audio = os.path.join(TMP, "a%d.mp3" % jid)
            out = os.path.join(TMP, "s%d.mp4" % jid)
            voice = it.get("voice") or DEFAULT_VOICE
            try:
                if not lipsync.tts(voice, it.get("dialogue") or "", audio):
                    print("[pass] job %d TTS 失败，跳过" % jid, flush=True)
                    continue
                synced = lipsync.lipsync(src, audio, out)      # 人脸失败时回退原片
                _upload(jid, synced)
                print("[pass] job %d 对口型完成并回传" % jid, flush=True)
            except Exception as e:
                print("[pass] job %d 出错: %s" % (jid, e), flush=True)
            finally:
                for f in (audio, out):
                    if os.path.exists(f):
                        try:
                            os.remove(f)
                        except Exception:
                            pass
    finally:
        print("[pass] 重启 ComfyUI", flush=True)
        start_comfy()


def main():
    print("[pass] lipsync pass 启动，轮询 %s（ENABLE_LIPSYNC=%s）"
          % (BUSINESS, os.environ.get("ENABLE_LIPSYNC", "0")), flush=True)
    while True:
        try:
            if os.environ.get("ENABLE_LIPSYNC") == "1":
                resp = json.load(bus("GET", "/api/worker/lipsync-queue?limit=50"))
                items = resp.get("items", [])
                if items and resp.get("generation_active"):
                    print("[pass] %d 个待对口型，但生成进行中，等空闲再批量" % len(items), flush=True)
                elif items:
                    process_batch(items)
        except Exception as e:
            print("[pass] loop error: %s" % e, flush=True)
        time.sleep(POLL)


if __name__ == "__main__":
    main()
