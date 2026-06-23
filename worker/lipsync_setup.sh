#!/usr/bin/env bash
# lipsync_setup.sh — 幂等初始化 LatentSync 运行环境（Pod 端）
# 结尾打印 LIPSYNC_READY 或 LIPSYNC_SETUP_FAIL
set -euo pipefail

LS_DIR="/workspace/LatentSync"
VENV="/root/lsenv"
CKPT_SRC="/workspace/LatentSync/checkpoints_slow"
CKPT_DST="/root/ls_ckpt"
CHECKPOINTS_LINK="${LS_DIR}/checkpoints"

export UV_CACHE_DIR="/workspace/.uvcache"
export TMPDIR="/workspace/tmp"
mkdir -p "${UV_CACHE_DIR}" "${TMPDIR}"

fail() {
    echo "LIPSYNC_SETUP_FAIL: $*" >&2
    echo "LIPSYNC_SETUP_FAIL"
    exit 1
}

# ── 1. venv ──────────────────────────────────────────────────────────────────
if [ ! -f "${VENV}/bin/python" ]; then
    echo "[lipsync_setup] 创建 py3.10 venv ..."
    uv venv --python 3.10 "${VENV}" || fail "uv venv failed"

    echo "[lipsync_setup] 安装 torch2.8+cu128 ..."
    uv pip install --python "${VENV}/bin/python" \
        --link-mode=copy \
        --index-url "https://download.pytorch.org/whl/cu128" \
        torch torchvision || fail "torch install failed"

    REQ="${LS_DIR}/requirements.txt"
    if [ -f "${REQ}" ]; then
        echo "[lipsync_setup] 安装 LatentSync requirements (过滤 torch 行) ..."
        # 过滤掉 torch/torchvision/extra-index-url 行
        FILTERED=$(grep -Ev '^\s*(torch(vision)?|--extra-index-url)' "${REQ}" || true)
        if [ -n "${FILTERED}" ]; then
            echo "${FILTERED}" | uv pip install --python "${VENV}/bin/python" \
                --link-mode=copy -r /dev/stdin || fail "requirements install failed"
        fi
    fi

    echo "[lipsync_setup] 安装 packaging + edge-tts ..."
    uv pip install --python "${VENV}/bin/python" \
        --link-mode=copy packaging edge-tts || fail "packaging/edge-tts install failed"
else
    echo "[lipsync_setup] venv 已存在，跳过安装"
fi

# ── 2. 权重 ──────────────────────────────────────────────────────────────────
if [ ! -f "${CKPT_DST}/latentsync_unet.pt" ]; then
    echo "[lipsync_setup] 拷贝权重 ${CKPT_SRC} → ${CKPT_DST} ..."
    mkdir -p "${CKPT_DST}"
    cp -r "${CKPT_SRC}/." "${CKPT_DST}/" || fail "weight copy failed"
else
    echo "[lipsync_setup] 权重已存在，跳过拷贝"
fi

# ── 3. checkpoints 软链 ───────────────────────────────────────────────────────
if [ -L "${CHECKPOINTS_LINK}" ]; then
    CURRENT_TARGET=$(readlink "${CHECKPOINTS_LINK}" || true)
    if [ "${CURRENT_TARGET}" != "${CKPT_DST}" ]; then
        echo "[lipsync_setup] 更新软链 ${CHECKPOINTS_LINK} → ${CKPT_DST}"
        ln -sfn "${CKPT_DST}" "${CHECKPOINTS_LINK}"
    fi
elif [ -d "${CHECKPOINTS_LINK}" ]; then
    echo "[lipsync_setup] ${CHECKPOINTS_LINK} 是目录，跳过软链（已含权重）"
else
    echo "[lipsync_setup] 创建软链 ${CHECKPOINTS_LINK} → ${CKPT_DST}"
    ln -s "${CKPT_DST}" "${CHECKPOINTS_LINK}"
fi

echo "[lipsync_setup] 完成"
echo "LIPSYNC_READY"
