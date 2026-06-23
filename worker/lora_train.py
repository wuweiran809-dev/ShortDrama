#!/usr/bin/env python3
"""角色 LoRA 训练（Pod 端，纯 stdlib）。

把业务层给的角色参考图喂给一个**可插拔的训练器**，产出 .safetensors。
训练器命令通过环境变量配置，便于对接 Pod 上实际装的 Wan LoRA 训练框架（如 musubi-tuner / diffusion-pipe）。

env：
  LORA_TRAIN_CMD   训练命令模板，支持占位 {data_dir} {output} {name}。
                   例：
                     LORA_TRAIN_CMD='python /workspace/musubi-tuner/train.py \
                       --dataset {data_dir} --output {output} --name {name} --steps 1500'
                   不配置则抛错提示（必须先在 Pod 装训练器并设置它）。
  LORA_OUTPUT_DIR  产物目录（默认 /workspace/lora_out）
  LORA_TRAIN_TIMEOUT  训练超时秒（默认 3600）
"""
import os
import shlex
import subprocess
import tempfile

OUT_DIR = os.environ.get("LORA_OUTPUT_DIR", "/workspace/lora_out")
TRAIN_CMD = os.environ.get("LORA_TRAIN_CMD", "")
TIMEOUT = int(os.environ.get("LORA_TRAIN_TIMEOUT", "3600"))


def train(job, *, download):
    """job: {lora_id, name, image_asset_ids}; download(asset_id)->bytes。返回训练好的 .safetensors 路径。"""
    lid = job["lora_id"]
    ids = job.get("image_asset_ids") or []
    if not ids:
        raise RuntimeError("该角色没有参考图，先给角色上传/生成定妆照再训练")
    if not TRAIN_CMD:
        raise RuntimeError("LORA_TRAIN_CMD 未配置：请在 Pod 上装好 Wan LoRA 训练器并设置该环境变量")

    data_dir = tempfile.mkdtemp(prefix="loradata_%d_" % lid)
    for i, aid in enumerate(ids):
        b = download(aid)
        with open(os.path.join(data_dir, "img_%03d.png" % i), "wb") as f:
            f.write(b)

    os.makedirs(OUT_DIR, exist_ok=True)
    out = os.path.join(OUT_DIR, "char_%d.safetensors" % lid)
    name = job.get("name") or ("char_%d" % lid)
    cmd = TRAIN_CMD.format(data_dir=data_dir, output=out, name=name)
    r = subprocess.run(shlex.split(cmd), capture_output=True, text=True, timeout=TIMEOUT)
    if r.returncode != 0 or not os.path.exists(out):
        raise RuntimeError("trainer rc=%d: %s" % (r.returncode, (r.stderr or "")[:400]))
    return out
