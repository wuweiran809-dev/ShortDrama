import os
from dataclasses import dataclass


@dataclass
class Settings:
    db_path: str = ""
    data_dir: str = ""
    secret_key: str = ""
    worker_token: str = ""
    admin_user: str = ""
    admin_password: str = ""
    lease_ttl_sec: int = 1800
    max_retry: int = 2
    # 心跳超过此秒数判定 worker 掉线，回收其在跑任务。0=关闭。
    # 默认 1800s == 租约 TTL：对“出片期间不发心跳”的旧 worker 是安全休眠值
    #   —— 永远不会早于 reap_expired 触发，绝不会误杀正在渲染的任务。
    # 部署带后台心跳的新 worker(渲染期间持续心跳)后，把 DUANJU_WORKER_STALE_SEC 降到 180，
    #   即可获得 3 分钟掉线恢复且不误杀。
    worker_stale_sec: int = 1800
    env: str = "dev"
    secure_cookies: bool = False
    storage: str = "local"
    r2_endpoint: str = ""
    r2_bucket: str = ""
    r2_access_key: str = ""
    r2_secret_key: str = ""
    r2_public_base: str = ""
    director_url: str = ""
    director_token: str = ""
    continuity_reanchor_every: int = 0   # 续接长链每 N 镜回锚链头帧抗漂移；0=关闭

    def __init__(self):
        self.db_path = os.getenv("DUANJU_DB", "./data/duanju.db")
        self.data_dir = os.getenv("DUANJU_DATA_DIR", "./data")
        self.secret_key = os.getenv("DUANJU_SECRET_KEY", "dev-secret")
        self.worker_token = os.getenv("DUANJU_WORKER_TOKEN", "dev-worker-token")
        self.admin_user = os.getenv("DUANJU_ADMIN_USER", "admin")
        self.admin_password = os.getenv("DUANJU_ADMIN_PASSWORD", "admin123")
        self.lease_ttl_sec = int(os.getenv("DUANJU_LEASE_TTL_SEC", "1800"))
        self.max_retry = int(os.getenv("DUANJU_MAX_RETRY", "2"))
        self.worker_stale_sec = int(os.getenv("DUANJU_WORKER_STALE_SEC", "1800"))
        self.env = os.getenv("DUANJU_ENV", "dev")
        self.secure_cookies = os.getenv("DUANJU_SECURE_COOKIES", "0") == "1"
        self.storage = os.getenv("DUANJU_STORAGE", "local")          # local | r2 | both
        self.r2_endpoint = os.getenv("DUANJU_R2_ENDPOINT", "")
        self.r2_bucket = os.getenv("DUANJU_R2_BUCKET", "")
        self.r2_access_key = os.getenv("DUANJU_R2_ACCESS_KEY", "")
        self.r2_secret_key = os.getenv("DUANJU_R2_SECRET_KEY", "")
        self.r2_public_base = os.getenv("DUANJU_R2_PUBLIC_BASE", "")
        self.director_url = os.getenv("DUANJU_DIRECTOR_URL", "")       # http://host.docker.internal:18900
        self.director_token = os.getenv("DUANJU_DIRECTOR_TOKEN", "")
        self.continuity_reanchor_every = int(os.getenv("DUANJU_CONTINUITY_REANCHOR_EVERY", "0"))


def get_settings() -> "Settings":
    return Settings()
