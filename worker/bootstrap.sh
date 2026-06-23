#!/usr/bin/env bash
# 在全新 RunPod Pod 上一键重建「算力节点」：装 ComfyUI → 下模型 → 起 ComfyUI → 起 worker。
# 体现「GPU 可随时弃用/重建」：把本仓库的 deploy_runpod.sh / download_models.py / run_comfy.sh / worker/ 拷到
# /workspace，配好 BUSINESS_API + WORKER_TOKEN，跑本脚本即可让一台新机自动加入队列。
#
#   export BUSINESS_API=https://ai.xss16.com   WORKER_TOKEN=xxxx
#   bash bootstrap.sh
set -e
cd /workspace
: "${BUSINESS_API:?需要 BUSINESS_API（业务层地址）}"
: "${WORKER_TOKEN:?需要 WORKER_TOKEN（与业务层共享密钥）}"

# 1. 装 ComfyUI + 扩展（幂等）
[ -d /workspace/ComfyUI ] || bash /workspace/deploy_runpod.sh

# 2. 下模型（M2：静态 download_models.py；M3 起改为按业务层 manifest）
python3 /workspace/download_models.py

# 3. 起 ComfyUI（tmux 会话 comfy）并等就绪
bash /workspace/run_comfy.sh
for i in $(seq 1 90); do curl -sf http://127.0.0.1:8188/system_stats >/dev/null 2>&1 && break; sleep 2; done

# 4. 起 worker（tmux 会话 worker）
tmux kill-session -t worker 2>/dev/null || true
tmux new-session -d -s worker "cd /workspace/worker && \
  BUSINESS_API='$BUSINESS_API' WORKER_TOKEN='$WORKER_TOKEN' \
  WORKER_NAME='$(hostname)' GPU_MODEL='RTX5090' \
  python3 worker.py > /workspace/worker.log 2>&1"
echo "✅ 节点就绪：ComfyUI(tmux comfy) + worker(tmux worker)。日志 /workspace/worker.log"
echo "   查看：tmux attach -t worker   ｜  tail -f /workspace/worker.log"
