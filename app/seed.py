"""幂等种子数据：默认预设 + 模型 manifest（业务服务器作为「装哪些模型」的权威）。"""

PRESETS = [
    # name, mode, width, height, length, steps, default_prompt, default_negative
    ("竖屏短剧 720x1280", "t2v", 720, 1280, 49, 4, "", ""),
    ("横屏 1280x720", "t2v", 1280, 720, 49, 4, "", ""),
    ("竖屏 i2v 720x1280", "i2v", 720, 1280, 49, 4, "", ""),
]

_R22 = "Comfy-Org/Wan_2.2_ComfyUI_Repackaged"
_R21 = "Comfy-Org/Wan_2.1_ComfyUI_repackaged"
MANIFEST = [
    # comfy_filename, category, hf_repo, hf_path, used_by
    ("umt5_xxl_fp8_e4m3fn_scaled.safetensors", "text_encoders", _R21, "split_files/text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors", "both"),
    ("wan_2.1_vae.safetensors", "vae", _R22, "split_files/vae/wan_2.1_vae.safetensors", "both"),
    ("wan2.2_vae.safetensors", "vae", _R22, "split_files/vae/wan2.2_vae.safetensors", "both"),
    ("wan2.2_t2v_high_noise_14B_fp8_scaled.safetensors", "diffusion_models", _R22, "split_files/diffusion_models/wan2.2_t2v_high_noise_14B_fp8_scaled.safetensors", "t2v"),
    ("wan2.2_t2v_low_noise_14B_fp8_scaled.safetensors", "diffusion_models", _R22, "split_files/diffusion_models/wan2.2_t2v_low_noise_14B_fp8_scaled.safetensors", "t2v"),
    ("wan2.2_i2v_high_noise_14B_fp8_scaled.safetensors", "diffusion_models", _R22, "split_files/diffusion_models/wan2.2_i2v_high_noise_14B_fp8_scaled.safetensors", "i2v"),
    ("wan2.2_i2v_low_noise_14B_fp8_scaled.safetensors", "diffusion_models", _R22, "split_files/diffusion_models/wan2.2_i2v_low_noise_14B_fp8_scaled.safetensors", "i2v"),
    ("wan2.2_t2v_lightx2v_4steps_lora_v1.1_high_noise.safetensors", "loras", _R22, "split_files/loras/wan2.2_t2v_lightx2v_4steps_lora_v1.1_high_noise.safetensors", "t2v"),
    ("wan2.2_t2v_lightx2v_4steps_lora_v1.1_low_noise.safetensors", "loras", _R22, "split_files/loras/wan2.2_t2v_lightx2v_4steps_lora_v1.1_low_noise.safetensors", "t2v"),
    ("wan2.2_i2v_lightx2v_4steps_lora_v1_high_noise.safetensors", "loras", _R22, "split_files/loras/wan2.2_i2v_lightx2v_4steps_lora_v1_high_noise.safetensors", "i2v"),
    ("wan2.2_i2v_lightx2v_4steps_lora_v1_low_noise.safetensors", "loras", _R22, "split_files/loras/wan2.2_i2v_lightx2v_4steps_lora_v1_low_noise.safetensors", "i2v"),
]


def seed_presets(con):
    cols = "name,mode,width,height,length,steps,default_prompt,default_negative"
    if con.dialect == "postgres":
        sql = f"INSERT INTO presets({cols}) VALUES(?,?,?,?,?,?,?,?) ON CONFLICT (name) DO NOTHING"
    else:
        sql = f"INSERT OR IGNORE INTO presets({cols}) VALUES(?,?,?,?,?,?,?,?)"
    for p in PRESETS:
        con.execute(sql, p)


def seed_manifest(con):
    if con.execute("SELECT COUNT(*) c FROM model_manifest").fetchone()["c"] == 0:
        for m in MANIFEST:
            con.execute(
                "INSERT INTO model_manifest(comfy_filename,category,hf_repo,hf_path,used_by) VALUES(?,?,?,?,?)",
                m)
