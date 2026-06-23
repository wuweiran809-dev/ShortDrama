"""DB 层：双方言。SQLite（开发/测试，快）与 PostgreSQL（生产，数据权威）。
连接串以 postgres:// 开头走 PG，否则按本地文件走 SQLite。
代码统一用 `?` 占位（PG 适配器翻成 %s）、`row["col"]`/`dict(row)` 取值、`insert_returning_id` 取自增 id。
"""
import sqlite3


class _SqliteConn(sqlite3.Connection):
    dialect = "sqlite"


class _PgConn:
    dialect = "postgres"

    def __init__(self, dsn):
        import psycopg2
        import psycopg2.extras
        self._extras = psycopg2.extras
        self._c = psycopg2.connect(dsn)
        self._c.autocommit = True

    def execute(self, sql, params=()):
        cur = self._c.cursor(cursor_factory=self._extras.RealDictCursor)
        cur.execute(sql.replace("?", "%s"), params)
        return cur

    def executescript(self, sql):
        cur = self._c.cursor()
        cur.execute(sql)
        cur.close()

    def close(self):
        self._c.close()


def connect(url: str):
    if url.startswith("postgres"):
        return _PgConn(url)
    con = sqlite3.connect(url, factory=_SqliteConn, isolation_level=None, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA foreign_keys=ON")
    return con


def insert_returning_id(con, sql, params=()):
    """跨方言取自增主键 id。PG 用 RETURNING，SQLite 用 lastrowid。"""
    if con.dialect == "postgres":
        return con.execute(sql + " RETURNING id", params).fetchone()["id"]
    return con.execute(sql, params).lastrowid


def _schema(d: str) -> str:
    PK = "INTEGER PRIMARY KEY AUTOINCREMENT" if d == "sqlite" else "SERIAL PRIMARY KEY"
    TS = "TEXT DEFAULT CURRENT_TIMESTAMP" if d == "sqlite" else "TIMESTAMPTZ DEFAULT now()"
    TSNULL = "TEXT" if d == "sqlite" else "TIMESTAMPTZ"
    NUM = "REAL" if d == "sqlite" else "DOUBLE PRECISION"
    return f"""
CREATE TABLE IF NOT EXISTS users (
  id {PK},
  username TEXT UNIQUE NOT NULL,
  password_hash TEXT NOT NULL,
  role TEXT NOT NULL CHECK(role IN ('admin','user')),
  is_active INTEGER NOT NULL DEFAULT 1,
  created_at {TS}
);
CREATE TABLE IF NOT EXISTS jobs (
  id {PK},
  owner_id INTEGER NOT NULL REFERENCES users(id),
  status TEXT NOT NULL DEFAULT 'pending',
  mode TEXT NOT NULL CHECK(mode IN ('t2v','i2v')),
  preset_name TEXT,
  prompt TEXT NOT NULL,
  negative_prompt TEXT,
  width INTEGER NOT NULL, height INTEGER NOT NULL,
  length INTEGER NOT NULL, steps INTEGER NOT NULL,
  seed INTEGER NOT NULL DEFAULT 0,
  input_asset_id INTEGER,
  result_path TEXT, result_storage TEXT,
  duration_s {NUM}, size_bytes INTEGER, error_msg TEXT,
  worker_id TEXT, lease_expires_at {NUM}, retry_count INTEGER NOT NULL DEFAULT 0,
  project_id INTEGER, episode_id INTEGER, shot_no INTEGER, shot_summary TEXT,
  dialogue TEXT, speaker TEXT, character_id INTEGER, needs_lipsync INTEGER NOT NULL DEFAULT 0,
  lipsynced INTEGER NOT NULL DEFAULT 0,
  is_portrait INTEGER NOT NULL DEFAULT 0,
  continue_prev INTEGER NOT NULL DEFAULT 0,
  append_to INTEGER,
  undo_path TEXT,
  audio_path TEXT,
  voice TEXT,
  created_at {TS}, updated_at {TS}
);
CREATE TABLE IF NOT EXISTS projects (
  id {PK},
  owner_id INTEGER NOT NULL REFERENCES users(id),
  name TEXT NOT NULL, idea TEXT, genre TEXT, logline TEXT,
  status TEXT NOT NULL DEFAULT 'planning',
  width INTEGER NOT NULL DEFAULT 480, height INTEGER NOT NULL DEFAULT 832,
  shot_seconds INTEGER NOT NULL DEFAULT 5, steps INTEGER NOT NULL DEFAULT 4,
  created_at {TS}
);
CREATE TABLE IF NOT EXISTS episodes (
  id {PK},
  project_id INTEGER NOT NULL REFERENCES projects(id),
  episode_no INTEGER NOT NULL, title TEXT, synopsis TEXT, cliffhanger TEXT,
  status TEXT NOT NULL DEFAULT 'planning',
  video_path TEXT, cover_path TEXT, n_shots INTEGER NOT NULL DEFAULT 0, has_audio INTEGER NOT NULL DEFAULT 0,
  created_at {TS}
);
CREATE TABLE IF NOT EXISTS workers (
  worker_id TEXT PRIMARY KEY,
  name TEXT, gpu_model TEXT,
  status TEXT NOT NULL DEFAULT 'offline',
  last_heartbeat_at {TSNULL}, current_job_id INTEGER,
  gpu_util {NUM}, vram_used {NUM}, vram_total {NUM}, gpu_temp {NUM},
  created_at {TS}
);
CREATE TABLE IF NOT EXISTS presets (
  id {PK},
  name TEXT UNIQUE NOT NULL,
  mode TEXT NOT NULL CHECK(mode IN ('t2v','i2v')),
  width INTEGER NOT NULL, height INTEGER NOT NULL,
  length INTEGER NOT NULL, steps INTEGER NOT NULL,
  default_prompt TEXT, default_negative TEXT, description TEXT,
  created_by INTEGER, created_at {TS}
);
CREATE TABLE IF NOT EXISTS assets (
  id {PK},
  owner_id INTEGER NOT NULL REFERENCES users(id),
  type TEXT NOT NULL DEFAULT 'reference' CHECK(type IN ('keyframe','reference','knowledge')),
  filename TEXT NOT NULL, storage_path TEXT NOT NULL,
  mime TEXT, size_bytes INTEGER, created_at {TS}
);
CREATE TABLE IF NOT EXISTS model_manifest (
  id {PK},
  comfy_filename TEXT NOT NULL, category TEXT NOT NULL,
  hf_repo TEXT NOT NULL, hf_path TEXT NOT NULL,
  used_by TEXT, enabled INTEGER NOT NULL DEFAULT 1,
  created_at {TS}
);
CREATE TABLE IF NOT EXISTS characters (
  id {PK},
  project_id INTEGER NOT NULL REFERENCES projects(id),
  name TEXT NOT NULL,
  gender TEXT NOT NULL CHECK(gender IN ('male','female','narrator')),
  voice TEXT NOT NULL,
  visual_desc TEXT,
  ref_asset_id INTEGER,
  created_at {TS}
);
CREATE TABLE IF NOT EXISTS agent_messages (
  id {PK},
  owner_id INTEGER NOT NULL REFERENCES users(id),
  role TEXT NOT NULL,
  content TEXT,
  results TEXT,
  created_at {TS}
);
CREATE TABLE IF NOT EXISTS loras (
  id {PK},
  owner_id INTEGER NOT NULL REFERENCES users(id),
  project_id INTEGER,
  name TEXT NOT NULL,
  kind TEXT NOT NULL DEFAULT 'import',
  status TEXT NOT NULL DEFAULT 'ready',
  storage_path TEXT,
  size_bytes INTEGER,
  character_id INTEGER,
  created_at {TS}
);
CREATE INDEX IF NOT EXISTS idx_jobs_status ON jobs(status, created_at);
CREATE INDEX IF NOT EXISTS idx_loras_proj ON loras(project_id, id);
CREATE INDEX IF NOT EXISTS idx_agentmsg_owner ON agent_messages(owner_id, id);
"""


def migrate(con) -> None:
    """对已存在的表补缺列（幂等：已存在则忽略）。"""
    # M7 jobs 列
    for col, typ in (("project_id", "INTEGER"), ("episode_id", "INTEGER"),
                     ("shot_no", "INTEGER"), ("shot_summary", "TEXT")):
        try:
            con.execute(f"ALTER TABLE jobs ADD COLUMN {col} {typ}")
        except Exception:
            pass
    # episodes has_audio
    try:
        con.execute("ALTER TABLE episodes ADD COLUMN has_audio INTEGER DEFAULT 0")
    except Exception:
        pass
    # 二期 jobs 新列
    for col, typ in (("dialogue", "TEXT"), ("speaker", "TEXT"),
                     ("character_id", "INTEGER"), ("needs_lipsync", "INTEGER DEFAULT 0")):
        try:
            con.execute(f"ALTER TABLE jobs ADD COLUMN {col} {typ}")
        except Exception:
            pass
    # 四期 lipsync pass
    try:
        con.execute("ALTER TABLE jobs ADD COLUMN lipsynced INTEGER NOT NULL DEFAULT 0")
    except Exception:
        pass
    # 五期-5a portrait/faceref
    try:
        con.execute("ALTER TABLE jobs ADD COLUMN is_portrait INTEGER NOT NULL DEFAULT 0")
    except Exception:
        pass
    # IndexTTS2 配音：Pod 生成的逐镜克隆音频回传后存路径，业务端按镜混音
    try:
        con.execute("ALTER TABLE jobs ADD COLUMN audio_path TEXT")
    except Exception:
        pass
    # 续接：标记本镜是否为「上一镜末帧续接」(i2v chaining)
    try:
        con.execute("ALTER TABLE jobs ADD COLUMN continue_prev INTEGER NOT NULL DEFAULT 0")
    except Exception:
        pass
    # 剧集封面：成片抽帧的静态封面相对路径
    try:
        con.execute("ALTER TABLE episodes ADD COLUMN cover_path TEXT")
    except Exception:
        pass
    # 专业模式「原片增长」续接：续接段指向源任务 + 源任务的撤销快照
    for col, typ in (("append_to", "INTEGER"), ("undo_path", "TEXT")):
        try:
            con.execute(f"ALTER TABLE jobs ADD COLUMN {col} {typ}")
        except Exception:
            pass
    # 专业模式续接配音：续接段的 edge-tts 音色(业务侧配音用)
    try:
        con.execute("ALTER TABLE jobs ADD COLUMN voice TEXT")
    except Exception:
        pass
    # GPU 监控：worker 心跳上报的显卡指标
    NUM = "REAL" if getattr(con, "dialect", "sqlite") == "sqlite" else "DOUBLE PRECISION"
    for col in ("gpu_util", "vram_used", "vram_total", "gpu_temp"):
        try:
            con.execute(f"ALTER TABLE workers ADD COLUMN {col} {NUM}")
        except Exception:
            pass


def init_db(url: str) -> None:
    con = connect(url)
    con.executescript(_schema(con.dialect))
    migrate(con)
    con.close()
