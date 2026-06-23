"""Wan 2.2 14B fp8 的 ComfyUI 构图（t2v/i2v，双专家 high/low + lightx2v 4 步加速）。
纯函数，无副作用、无网络——worker 与离线脚本共用，便于单测。"""
import os

_FPS = float(os.environ.get("WAN_FPS", "24"))   # 出片帧率（16 偏慢→默认 24，动作更自然）
_LORA = float(os.environ.get("WAN_LORA_STRENGTH", "0.75"))  # lightx2v 加速LoRA强度（1.0运动太小/飘→降到0.75放开运动，配合更多步数）

DEFAULT_NEG = (
    "色调艳丽，过曝，静态，细节模糊不清，字幕，风格，作品，画作，画面，静止，整体发灰，最差质量，低质量，"
    "JPEG压缩残留，丑陋的，残缺的，多余的手指，画得不好的手部，画得不好的脸部，畸形的，毁容的，形态畸形的肢体，手指融合，杂乱的背景，倒着走"
)


def _models(mode):
    hi = ("wan2.2_t2v_high_noise_14B_fp8_scaled.safetensors" if mode == "t2v"
          else "wan2.2_i2v_high_noise_14B_fp8_scaled.safetensors")
    lo = hi.replace("high", "low")
    lhi = ("wan2.2_t2v_lightx2v_4steps_lora_v1.1_high_noise.safetensors" if mode == "t2v"
           else "wan2.2_i2v_lightx2v_4steps_lora_v1_high_noise.safetensors")
    llo = lhi.replace("high", "low")
    return hi, lo, lhi, llo


def build_workflow(job, *, start_image_name=None, char_lora_name=None, prefix="video/job"):
    """job: dict（来自业务层 jobs 行）需含 mode/prompt/width/height/length/steps，可选 negative_prompt/seed。
    i2v 必须给 start_image_name（worker 已把输入图放到 ComfyUI/input/）。
    char_lora_name：角色锁脸 LoRA 文件名（worker 已下载到 models/loras/），有则串接进模型链。
    返回 ComfyUI /prompt 的 graph。"""
    mode = job["mode"]
    if mode not in ("t2v", "i2v"):
        raise ValueError("mode must be t2v|i2v")
    W, H = int(job["width"]), int(job["height"])
    L, STEPS = int(job["length"]), int(job["steps"])
    SEED = int(job.get("seed") or 0)
    pos = job["prompt"]
    neg = job.get("negative_prompt") or DEFAULT_NEG
    half = max(1, STEPS // 2)
    hi, lo, lhi, llo = _models(mode)

    g = {
        "1": {"class_type": "UNETLoader", "inputs": {"unet_name": hi, "weight_dtype": "default"}},
        "2": {"class_type": "UNETLoader", "inputs": {"unet_name": lo, "weight_dtype": "default"}},
        "3": {"class_type": "LoraLoaderModelOnly", "inputs": {"model": ["1", 0], "lora_name": lhi, "strength_model": _LORA}},
        "4": {"class_type": "LoraLoaderModelOnly", "inputs": {"model": ["2", 0], "lora_name": llo, "strength_model": _LORA}},
        "5": {"class_type": "ModelSamplingSD3", "inputs": {"model": ["3", 0], "shift": 5.0}},
        "6": {"class_type": "ModelSamplingSD3", "inputs": {"model": ["4", 0], "shift": 5.0}},
        "7": {"class_type": "CLIPLoader", "inputs": {"clip_name": "umt5_xxl_fp8_e4m3fn_scaled.safetensors", "type": "wan"}},
        "8": {"class_type": "CLIPTextEncode", "inputs": {"text": pos, "clip": ["7", 0]}},
        "9": {"class_type": "CLIPTextEncode", "inputs": {"text": neg, "clip": ["7", 0]}},
        "10": {"class_type": "VAELoader", "inputs": {"vae_name": "wan_2.1_vae.safetensors"}},
        "12": {"class_type": "KSamplerAdvanced", "inputs": {"model": ["5", 0], "add_noise": "enable", "noise_seed": SEED,
                "steps": STEPS, "cfg": 1.0, "sampler_name": "euler", "scheduler": "simple",
                "positive": ["8", 0], "negative": ["9", 0], "latent_image": ["11", 0],
                "start_at_step": 0, "end_at_step": half, "return_with_leftover_noise": "enable"}},
        "13": {"class_type": "KSamplerAdvanced", "inputs": {"model": ["6", 0], "add_noise": "disable", "noise_seed": SEED,
                "steps": STEPS, "cfg": 1.0, "sampler_name": "euler", "scheduler": "simple",
                "positive": ["8", 0], "negative": ["9", 0], "latent_image": ["12", 0],
                "start_at_step": half, "end_at_step": STEPS, "return_with_leftover_noise": "disable"}},
        "14": {"class_type": "VAEDecode", "inputs": {"samples": ["13", 0], "vae": ["10", 0]}},
        "15": {"class_type": "CreateVideo", "inputs": {"images": ["14", 0], "fps": _FPS}},
        "16": {"class_type": "SaveVideo", "inputs": {"video": ["15", 0], "filename_prefix": prefix, "format": "auto", "codec": "auto"}},
    }
    # 角色 LoRA：串接在 lightx2v 加速 LoRA 之后、ModelSamplingSD3 之前，给生成锁脸
    if char_lora_name:
        cstr = float(os.environ.get("CHAR_LORA_STRENGTH", "0.9"))
        g["3b"] = {"class_type": "LoraLoaderModelOnly", "inputs": {"model": ["3", 0], "lora_name": char_lora_name, "strength_model": cstr}}
        g["4b"] = {"class_type": "LoraLoaderModelOnly", "inputs": {"model": ["4", 0], "lora_name": char_lora_name, "strength_model": cstr}}
        g["5"]["inputs"]["model"] = ["3b", 0]
        g["6"]["inputs"]["model"] = ["4b", 0]
    if mode == "t2v":
        g["11"] = {"class_type": "EmptyHunyuanLatentVideo", "inputs": {"width": W, "height": H, "length": L, "batch_size": 1}}
    else:
        if not start_image_name:
            raise ValueError("i2v requires start_image_name")
        g["20"] = {"class_type": "LoadImage", "inputs": {"image": start_image_name}}
        g["11"] = {"class_type": "WanImageToVideo", "inputs": {"positive": ["8", 0], "negative": ["9", 0],
                   "vae": ["10", 0], "width": W, "height": H, "length": L, "batch_size": 1, "start_image": ["20", 0]}}
        for k in ("12", "13"):
            g[k]["inputs"]["positive"] = ["11", 0]
            g[k]["inputs"]["negative"] = ["11", 1]
        g["12"]["inputs"]["latent_image"] = ["11", 2]
    return g
