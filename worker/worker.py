#!/usr/bin/env python3
"""短剧生产 GPU worker（跑在算力节点 / RunPod Pod）。
循环：register → heartbeat → lease 领任务 → 调本地 ComfyUI 出片 → 回传 mp4 到业务层；出错上报 fail。
仅用标准库（urllib），无第三方依赖，可直接 scp 到任何 Pod 运行。

env：
  BUSINESS_API   业务层地址（如 https://ai.xss16.com 或反向隧道 http://localhost:8190）
  WORKER_TOKEN   与业务层共享的 Bearer 密钥
  WORKER_ID      节点 id（默认 hostname）   WORKER_NAME / GPU_MODEL  展示用
  COMFY_URL      默认 http://127.0.0.1:8188
  POLL_INTERVAL  空闲轮询秒数（默认 5）
  COMFY_OUTPUT / COMFY_INPUT  默认 /workspace/ComfyUI/{output,input}
  ENABLE_LIPSYNC 设为 "1" 开启对口型后处理（默认 "0"）
"""
import glob
import json
import os
import socket
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.request

try:
    from comfy_graph import build_workflow          # 在 Pod 上同目录运行
except ImportError:  # pragma: no cover
    from worker.comfy_graph import build_workflow    # 在仓库根跑测试

try:
    import lipsync                                  # 在 Pod 上同目录运行
except ImportError:  # pragma: no cover
    from worker import lipsync                      # 在仓库根跑测试

try:
    import lora_train                               # 角色 LoRA 训练（Pod 上同目录）
except ImportError:  # pragma: no cover
    from worker import lora_train

BUSINESS = os.environ.get("BUSINESS_API", "http://localhost:8190").rstrip("/")
TOKEN = os.environ.get("WORKER_TOKEN", "dev-worker-token")
WID = os.environ.get("WORKER_ID") or socket.gethostname()
WNAME = os.environ.get("WORKER_NAME", WID)
GPU = os.environ.get("GPU_MODEL", "")
COMFY = os.environ.get("COMFY_URL", "http://127.0.0.1:8188").rstrip("/")
POLL = float(os.environ.get("POLL_INTERVAL", "5"))
HEARTBEAT = float(os.environ.get("WORKER_HEARTBEAT_SEC", "30"))
COMFY_OUT = os.environ.get("COMFY_OUTPUT", "/workspace/ComfyUI/output")
COMFY_INPUT = os.environ.get("COMFY_INPUT", "/workspace/ComfyUI/input")
COMFY_LORA_DIR = os.environ.get("COMFY_LORA_DIR", "/workspace/ComfyUI/models/loras")
ENABLE_LIPSYNC = os.environ.get("ENABLE_LIPSYNC", "0")
DEFAULT_NARRATOR_VOICE = "zh-CN-YunjianNeural"


def _req(method, url, *, json_body=None, headers=None, data=None, timeout=120):
    h = dict(headers or {})
    if json_body is not None:
        data = json.dumps(json_body).encode()
        h["Content-Type"] = "application/json"
    r = urllib.request.Request(url, data=data, headers=h, method=method)
    return urllib.request.urlopen(r, timeout=timeout)


def bus(method, path, **kw):
    h = kw.pop("headers", {})
    h["Authorization"] = "Bearer " + TOKEN
    return _req(method, BUSINESS + path, headers=h, **kw)


# 后台心跳共享状态：主线程在 process() 出片时会阻塞数分钟，靠这个线程持续上报，
# 业务层的掉线看门狗才不会把“正在渲染”误判成“掉线”而回收任务。
_HB = {"status": "online", "current_job_id": None}


def _heartbeat_loop():
    while True:
        try:
            bus("POST", "/api/worker/heartbeat",
                json_body={"worker_id": WID, "status": _HB["status"],
                           "current_job_id": _HB["current_job_id"], **gpu_stats()})
        except Exception:
            pass
        time.sleep(HEARTBEAT)


def gpu_stats():
    """nvidia-smi 显卡指标(利用率%/显存MB/温度℃)；无 GPU 或失败返回空 dict。供 GPU 监控用。"""
    try:
        r = subprocess.run(
            ["nvidia-smi", "--query-gpu=utilization.gpu,memory.used,memory.total,temperature.gpu",
             "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=5)
        if r.returncode != 0 or not r.stdout.strip():
            return {}
        u, vu, vt, t = [x.strip() for x in r.stdout.strip().splitlines()[0].split(",")]
        return {"gpu_util": float(u), "vram_used": float(vu), "vram_total": float(vt), "gpu_temp": float(t)}
    except Exception:
        return {}


def comfy_submit(graph):
    resp = _req("POST", COMFY + "/prompt", json_body={"prompt": graph, "client_id": WID})
    return json.load(resp)["prompt_id"]


def comfy_wait(pid, timeout=1800):
    t0 = time.time()
    while time.time() - t0 < timeout:
        h = json.load(_req("GET", COMFY + "/history/" + pid))
        if pid in h:
            st = h[pid].get("status", {})
            if st.get("completed"):
                return h[pid]
            if st.get("status_str") == "error":
                raise RuntimeError("comfy error: " + json.dumps(st)[:500])
        time.sleep(2)
    raise TimeoutError("comfy timeout")


def comfy_up():
    try:
        _req("GET", COMFY + "/system_stats", timeout=5)
        return True
    except Exception:
        return False


def run_comfy(graph):
    """提交并等待；ComfyUI 掉线(连接错误)时等它自愈再重试，避免把任务误判失败(OOM 崩溃连判一片)。"""
    last = None
    for _ in range(4):
        try:
            return comfy_wait(comfy_submit(graph))
        except RuntimeError:               # ComfyUI 真实生成错误 → 上报失败
            raise
        except Exception as e:             # 连接错误/超时 → ComfyUI 可能崩了，等自愈重启再重试
            last = e
            print("comfy unreachable (%s); 等待恢复..." % e, flush=True)
            for _ in range(90):            # 最多等 ~15 分钟
                time.sleep(10)
                if comfy_up():
                    break
    raise RuntimeError("comfy unreachable: %s" % last)


def find_output(history):
    """从 ComfyUI history 解析 SaveVideo 产出的视频文件绝对路径；兜底取 output/video 最新 mp4。"""
    for node in history.get("outputs", {}).values():
        for key in ("images", "videos", "gifs"):
            for item in node.get(key, []):
                fn = item.get("filename", "")
                if fn.endswith((".mp4", ".webm")):
                    return os.path.join(COMFY_OUT, item.get("subfolder", ""), fn)
    files = sorted(glob.glob(os.path.join(COMFY_OUT, "video", "*.mp4")), key=os.path.getmtime)
    return files[-1] if files else None


def _multipart(fields, file_field, file_path):
    boundary = "----dj%d" % int(time.time() * 1000)
    out = []
    for name, val in fields.items():
        out.append(("--%s\r\nContent-Disposition: form-data; name=\"%s\"\r\n\r\n%s\r\n" % (boundary, name, val)).encode())
    with open(file_path, "rb") as f:
        content = f.read()
    out.append(("--%s\r\nContent-Disposition: form-data; name=\"%s\"; filename=\"%s\"\r\nContent-Type: video/mp4\r\n\r\n"
                % (boundary, file_field, os.path.basename(file_path))).encode())
    out.append(content)
    out.append(("\r\n--%s--\r\n" % boundary).encode())
    return b"".join(out), boundary, len(content)


def process(job):
    jid = job["id"]
    bus("POST", "/api/worker/jobs/%d/progress" % jid, json_body={"status": "running", "worker_id": WID})
    start_img = None
    if job["mode"] == "i2v":
        if not job.get("input_asset_id"):
            raise RuntimeError("i2v job has no input_asset_id")
        name = "job_%d_input.png" % jid
        data = bus("GET", "/api/worker/assets/%s" % job["input_asset_id"]).read()
        os.makedirs(COMFY_INPUT, exist_ok=True)
        with open(os.path.join(COMFY_INPUT, name), "wb") as f:
            f.write(data)
        start_img = name
    # 角色锁脸 LoRA：业务层告知 char_lora_id → 下载到 ComfyUI/models/loras → 传给 comfy_graph
    char_lora_name = None
    if job.get("char_lora_id"):
        try:
            lname = "char_%s.safetensors" % job["char_lora_id"]
            ldata = bus("GET", "/api/worker/loras/%s/file" % job["char_lora_id"]).read()
            os.makedirs(COMFY_LORA_DIR, exist_ok=True)
            with open(os.path.join(COMFY_LORA_DIR, lname), "wb") as f:
                f.write(ldata)
            char_lora_name = lname
        except Exception as e:
            print("char lora download failed: %s" % e, flush=True)
    graph = build_workflow(job, start_image_name=start_img, char_lora_name=char_lora_name, prefix="video/job_%d" % jid)
    t0 = time.time()
    hist = run_comfy(graph)
    out = find_output(hist)
    if not out or not os.path.exists(out):
        raise RuntimeError("no output produced")

    # ── LatentSync 对口型后处理 ──────────────────────────────────────────────
    deliver = out   # 最终回传用的文件
    if (ENABLE_LIPSYNC == "1"
            and job.get("needs_lipsync")
            and job.get("dialogue")):
        voice = job.get("voice") or DEFAULT_NARRATOR_VOICE
        tmp_mp3 = None
        tmp_out = None
        try:
            tmp_mp3 = tempfile.mktemp(suffix=".mp3", dir=os.path.dirname(out))
            tmp_out = tempfile.mktemp(suffix=".mp4", dir=os.path.dirname(out))
            ok = lipsync.tts(voice, job["dialogue"], tmp_mp3)
            if ok:
                deliver = lipsync.lipsync(out, tmp_mp3, tmp_out)
                print("[lipsync] job %d → %s" % (jid, deliver), flush=True)
            else:
                print("[lipsync] tts failed for job %d, skipping lipsync" % jid, flush=True)
        except Exception as e:
            print("[lipsync] unexpected error job %d: %s" % (jid, e), flush=True)
        finally:
            for f in (tmp_mp3,):
                if f and os.path.exists(f):
                    try:
                        os.unlink(f)
                    except Exception:
                        pass
    # ── 回传 ────────────────────────────────────────────────────────────────
    body, boundary, size = _multipart({"duration_s": round(time.time() - t0, 1), "size_bytes": 0}, "file", deliver)
    bus("POST", "/api/worker/jobs/%d/result" % jid, data=body,
        headers={"Content-Type": "multipart/form-data; boundary=" + boundary}, timeout=600)


def try_train():
    """队列空时领一个角色 LoRA 训练任务来跑（不抢生成算力）；跑了返回 True，没有返回 False。"""
    try:
        r = bus("POST", "/api/worker/lora-train/lease", json_body={"worker_id": WID})
    except Exception:
        return False
    if r.status == 204:
        return False
    job = json.load(r)
    lid = job["lora_id"]
    print("training LoRA #%d (%s) ..." % (lid, job.get("name")), flush=True)
    _HB["status"] = "busy"; _HB["current_job_id"] = None
    try:
        out = lora_train.train(job, download=lambda aid: bus("GET", "/api/worker/assets/%s" % aid).read())
        body, boundary, _ = _multipart({}, "file", out)
        bus("POST", "/api/worker/loras/%d/train-result" % lid, data=body,
            headers={"Content-Type": "multipart/form-data; boundary=" + boundary}, timeout=600)
        print("LoRA #%d trained -> uploaded" % lid, flush=True)
    except Exception as e:
        print("LoRA #%d train failed: %s" % (lid, e), flush=True)
        try:
            bus("POST", "/api/worker/loras/%d/train-fail" % lid, json_body={"error": str(e)[:500]})
        except Exception:
            pass
    return True


def main():
    try:
        bus("POST", "/api/worker/register", json_body={"worker_id": WID, "name": WNAME, "gpu_model": GPU})
    except Exception as e:
        print("register failed:", e, flush=True)
    print("worker %s polling %s (comfy %s) ..." % (WID, BUSINESS, COMFY), flush=True)
    threading.Thread(target=_heartbeat_loop, daemon=True).start()   # 后台心跳：渲染期间也保持在线
    while True:
        try:
            _HB["status"] = "online"; _HB["current_job_id"] = None
            bus("POST", "/api/worker/heartbeat", json_body={"worker_id": WID, "status": "online", **gpu_stats()})
            if not comfy_up():                      # ComfyUI 没起来时不领任务，避免一片误判失败
                print("comfy down, 暂停领取...", flush=True)
                time.sleep(POLL * 2)
                continue
            resp = bus("POST", "/api/worker/lease", json_body={"worker_id": WID})
            if resp.status == 204:
                if not try_train():     # 生成队列空了 → 趁机训练角色 LoRA，不抢生成算力
                    time.sleep(POLL)
                continue
            job = json.load(resp)
            print("got job %d (%s)" % (job["id"], job["mode"]), flush=True)
            _HB["status"] = "busy"; _HB["current_job_id"] = job["id"]
            bus("POST", "/api/worker/heartbeat", json_body={"worker_id": WID, "status": "busy", "current_job_id": job["id"], **gpu_stats()})
            try:
                process(job)
                print("job %d done" % job["id"], flush=True)
            except Exception as e:
                print("job %d failed: %s" % (job["id"], e), flush=True)
                try:
                    bus("POST", "/api/worker/jobs/%d/fail" % job["id"], json_body={"error": str(e)[:500]})
                except Exception:
                    pass
        except KeyboardInterrupt:
            print("worker stopping", flush=True)
            break
        except Exception as e:
            print("loop error:", e, flush=True)
            time.sleep(POLL)


if __name__ == "__main__":
    main()
