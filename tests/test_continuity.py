"""app.continuity 纯逻辑单测（无需 GPU/DB/ffmpeg 实际执行）。

跑法：在仓库根目录 `pytest tests/test_continuity.py`（或 `python -m pytest`）。
"""
from app import continuity as C


def test_as_bool_handles_false_string_trap():
    # bool("false") == True 的经典陷阱，这里必须为 False
    assert C.as_bool("false") is False
    assert C.as_bool("False") is False
    assert C.as_bool("0") is False
    assert C.as_bool("") is False
    assert C.as_bool(None) is False
    assert C.as_bool(0) is False
    # 真值
    assert C.as_bool("true") is True
    assert C.as_bool("1") is True
    assert C.as_bool("是") is True
    assert C.as_bool(True) is True
    assert C.as_bool(2) is True


def test_shot_continue_flags_first_always_false():
    shots = [
        {"shot_type": "action", "continue_prev": True},   # 第1镜 → 强制 False
        {"shot_type": "action", "continue_prev": True},    # → True
        {"shot_type": "action", "continue_prev": False},   # → False（切镜）
        {"shot_type": "action", "continue_prev": True},    # → True
        {"shot_type": "talking", "continue_prev": True},   # talking 不接 → False
    ]
    assert C.shot_continue_flags(shots) == [False, True, False, True, False]


def test_shot_continue_flags_defaults():
    # 缺字段时默认 action、不续接
    shots = [{}, {}, {"continue_prev": "true"}]
    assert C.shot_continue_flags(shots) == [False, False, True]


def test_shot_continue_flags_empty():
    assert C.shot_continue_flags([]) == []


def test_last_frame_cmds_primary_uses_sseof():
    primary, fallback = C.last_frame_cmds("/x/a.mp4", "/x/f.png")
    assert "-sseof" in primary
    # seek 在 -i 之前（输入级 seek 才能定位到末尾）
    assert primary.index("-sseof") < primary.index("-i")
    assert primary[-1] == "/x/f.png"
    assert "/x/a.mp4" in primary
    # 兜底命令全解码覆盖写
    assert "-update" in fallback
    assert fallback[-1] == "/x/f.png"
    assert "-sseof" not in fallback


def test_should_reanchor():
    assert C.should_reanchor(4, 4) is True
    assert C.should_reanchor(8, 4) is True
    assert C.should_reanchor(3, 4) is False
    assert C.should_reanchor(0, 4) is False
    # 关闭
    assert C.should_reanchor(4, 0) is False
    assert C.should_reanchor(4, -1) is False


def test_build_stitch_filtergraph_dedups_only_continuations():
    fg, label = C.build_stitch_filtergraph([False, True, False], fps=24)
    assert label == "[outv]"
    segs = fg.split(";")
    # 链头(0)不去帧
    assert segs[0] == "[0:v]fps=24,format=yuv420p,setsar=1[v0]"
    # 续接镜(1)去掉首帧
    assert segs[1] == "[1:v]trim=start_frame=1,setpts=PTS-STARTPTS,fps=24,format=yuv420p,setsar=1[v1]"
    # 切镜(2)不去帧
    assert segs[2] == "[2:v]fps=24,format=yuv420p,setsar=1[v2]"
    # 末段是 concat
    assert segs[-1] == "[v0][v1][v2]concat=n=3:v=1:a=0[outv]"


def test_build_stitch_filtergraph_fps_param():
    fg, _ = C.build_stitch_filtergraph([False], fps=30)
    assert "fps=30" in fg
    assert "concat=n=1:v=1:a=0[outv]" in fg


def test_build_stitch_filtergraph_empty():
    fg, label = C.build_stitch_filtergraph([])
    assert fg == ""
    assert label == "[outv]"
