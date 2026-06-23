import asyncio
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles
from itsdangerous import URLSafeSerializer

from app.config import get_settings
from app.db import init_db, connect
from app.auth import ensure_admin
from app.storage import LocalStorage
from app import queue as _queue

_DEV_SECRETS = {
    "dev-secret", "dev-worker-token", "admin123",
    "change-me-session-key", "change-me-worker-shared-secret", "change-me-admin-pass",
}


def create_app() -> FastAPI:
    s = get_settings()
    if s.env == "production" and (
        s.secret_key in _DEV_SECRETS or s.worker_token in _DEV_SECRETS or s.admin_password in _DEV_SECRETS
    ):
        raise RuntimeError(
            "拒绝以默认/示例密钥在 production 启动：请设置 "
            "DUANJU_SECRET_KEY / DUANJU_WORKER_TOKEN / DUANJU_ADMIN_PASSWORD"
        )
    os.makedirs(s.data_dir, exist_ok=True)
    if not s.db_path.startswith("postgres"):
        os.makedirs(os.path.dirname(s.db_path) or ".", exist_ok=True)
    init_db(s.db_path)
    con = connect(s.db_path)
    ensure_admin(con, s.admin_user, s.admin_password)
    from app.seed import seed_presets, seed_manifest
    seed_presets(con)
    seed_manifest(con)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        import threading
        from app.db import connect as _connect
        from app import series as _series
        from app import append as _append

        async def _reaper_loop():
            while True:
                await asyncio.sleep(60)
                try:
                    _queue.reap_expired(con, max_retry=s.max_retry)
                    _queue.reap_dead_workers(con, stale_sec=s.worker_stale_sec, max_retry=s.max_retry)
                except Exception:
                    pass

        stop = threading.Event()

        def _stitch_loop():
            sc = _connect(s.db_path)            # 独立连接，ffmpeg 阻塞此线程而非事件循环
            while not stop.is_set():
                try:
                    _series.portrait_pass(sc, app.state.storage)   # 五期-5a：先解锁对话镜再拼接
                    _series.continuation_pass(sc, app.state.storage)  # 续接：上一镜出片→抽末帧→解锁下一镜 i2v
                    _series.stitch_ready_episodes(sc, app.state.storage)
                    _series.add_audio_pass(sc, app.state.storage)
                    _series.cover_pass(sc, app.state.storage)      # 抽静态封面给首页剧集封面墙
                    _append.append_pass(sc, app.state.storage)     # 专业模式：续接段生成完→拼回原片
                except Exception:
                    pass
                stop.wait(30)

        task = asyncio.create_task(_reaper_loop())
        th = threading.Thread(target=_stitch_loop, daemon=True)
        th.start()
        try:
            yield
        finally:
            task.cancel()
            stop.set()

    app = FastAPI(title="短剧生产业务层", lifespan=lifespan)
    app.state.settings = s
    app.state.con = con
    app.state.serializer = URLSafeSerializer(s.secret_key, salt="session")
    app.state.storage = LocalStorage(os.path.join(s.data_dir, "outputs"))
    app.state.r2 = None
    if s.r2_bucket and s.r2_access_key:
        from app.storage import R2Storage
        app.state.r2 = R2Storage(bucket=s.r2_bucket, endpoint=s.r2_endpoint,
                                  access_key=s.r2_access_key, secret_key=s.r2_secret_key,
                                  public_base=s.r2_public_base)
    app.state.templates = Jinja2Templates(directory="app/templates")
    app.mount("/static", StaticFiles(directory="app/static"), name="static")

    from app.routers import auth_routes, job_routes, worker_routes, preset_routes, asset_routes, series_routes, agent_routes, monitor_routes, lora_routes
    app.include_router(auth_routes.router)
    app.include_router(job_routes.router)
    app.include_router(worker_routes.router)
    app.include_router(preset_routes.router)
    app.include_router(asset_routes.router)
    app.include_router(series_routes.router)
    app.include_router(agent_routes.router)
    app.include_router(monitor_routes.router)
    app.include_router(lora_routes.router)

    # ---- SPA 托管（必须在所有 API 路由注册之后）----
    import os as _os
    from fastapi.responses import FileResponse, JSONResponse
    _DIST = _os.path.join(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))), "web", "dist")
    if _os.path.isdir(_os.path.join(_DIST, "assets")):
        app.mount("/assets", StaticFiles(directory=_os.path.join(_DIST, "assets")), name="assets")

    @app.get("/{full_path:path}")
    def _spa(full_path: str):
        if full_path.startswith(("api/", "media/", "static/", "assets/")):
            return JSONResponse({"error": "not found"}, status_code=404)
        index = _os.path.join(_DIST, "index.html")
        if _os.path.isfile(index):
            return FileResponse(index)
        return JSONResponse({"error": "frontend not built"}, status_code=404)

    return app
