"""镜头续接（last-frame chaining）的纯逻辑助手 —— 无 DB / 无网络副作用，便于单测。

思路（参考 Mirage）：把「上一镜的末帧」作为「下一镜」i2v 的首帧，让同一段连续动作
跨镜头无缝衔接，而不是各镜各自从零生成、硬切拼接导致出片不流畅。

- shot_continue_flags(): 由导演分镜决定每镜是否续接（第1镜恒 False；talking 特写镜走定妆锚定，不参与末帧链）。
- last_frame_cmds():    抽末帧的 ffmpeg 命令（纯数据）。
- build_stitch_filtergraph(): 拼接时把「续接镜」的重复首帧去掉，避免接缝卡 1 帧。

实际的 subprocess / DB 操作在 app.series（continuation_pass / stitch_ready_episodes）里调用这些助手。
"""

FFMPEG = "ffmpeg"


def as_bool(v):
    """稳健解析导演返回的布尔，修正 `bool("false") == True` 陷阱。"""
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return v != 0
    if isinstance(v, str):
        return v.strip().lower() in ("1", "true", "yes", "y", "t", "是", "对", "续接")
    return False


def shot_continue_flags(shots):
    """导演分镜列表 → 每镜是否「续接上一镜」(continue_prev) 的 bool 列表（与 shots 等长）。

    规则：
      - 第 1 镜恒为 False（必须是 t2v 链头）。
      - 仅 action 镜参与末帧续接；talking 对话特写镜走定妆照锚定（face-lock），不接末帧。
    """
    flags = []
    for i, sh in enumerate(shots):
        if i == 0:
            flags.append(False)
            continue
        shot_type = (sh.get("shot_type") or "action")
        flags.append(as_bool(sh.get("continue_prev")) and shot_type != "talking")
    return flags


def last_frame_cmds(video_path, out_png):
    """抽视频「末帧」为 png 的 ffmpeg 命令列表 [主, 兜底]（纯数据，便于单测）。

    主命令：seek 到结尾前 0.2s 抓 1 帧（快）。
    兜底：  全解码 + `-update 1` 不断覆盖同一文件，最终即末帧（慢但稳）。
    """
    primary = [FFMPEG, "-y", "-hide_banner", "-loglevel", "error",
               "-sseof", "-0.2", "-i", video_path, "-frames:v", "1", "-q:v", "2", out_png]
    fallback = [FFMPEG, "-y", "-hide_banner", "-loglevel", "error",
                "-i", video_path, "-update", "1", "-q:v", "2", out_png]
    return [primary, fallback]


def should_reanchor(pos_in_run, every):
    """长续接链抗人脸漂移：本镜距链头第 pos_in_run 步时，是否改用「链头帧」重新锚定。

    pos_in_run >= 1；every<=0 表示关闭。每 every 步 re-anchor 一次。
    """
    if not every or every <= 0:
        return False
    return pos_in_run > 0 and pos_in_run % every == 0


def build_stitch_filtergraph(dedup_flags, fps=24):
    """生成把多镜拼成一条、并在「续接接缝」去掉重复首帧的 ffmpeg `-filter_complex`。

    dedup_flags[i] = True 表示第 i 段是上一镜末帧续接出来的（其首帧≈上一镜末帧），
    拼接时去掉它的首帧，避免接缝处停顿 1 帧（freeze）。dedup_flags[0] 应为 False（链头）。
    返回 (filter_complex_str, out_label)。空输入返回 ("", "[outv]")。
    """
    n = len(dedup_flags)
    if n == 0:
        return "", "[outv]"
    parts = []
    for i, dedup in enumerate(dedup_flags):
        pre = "trim=start_frame=1,setpts=PTS-STARTPTS," if dedup else ""
        parts.append("[%d:v]%sfps=%d,format=yuv420p,setsar=1[v%d]" % (i, pre, fps, i))
    concat_in = "".join("[v%d]" % i for i in range(n))
    parts.append("%sconcat=n=%d:v=1:a=0[outv]" % (concat_in, n))
    return ";".join(parts), "[outv]"
