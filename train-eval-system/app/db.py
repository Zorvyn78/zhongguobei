"""SQLite 数据访问层（无 ORM，零额外依赖，便于在 LoongArch/麒麟上同样运行）"""
import json
import os
import sqlite3
import threading
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data")
UPLOAD_DIR = os.path.join(DATA_DIR, "uploads")
CONFIG_PATH = os.path.join(DATA_DIR, "config.json")
DB_PATH = os.path.join(DATA_DIR, "train_eval.db")

os.makedirs(UPLOAD_DIR, exist_ok=True)
_lock = threading.Lock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS rubrics(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  created_at TEXT
);
CREATE TABLE IF NOT EXISTS indicators(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  rubric_id INTEGER NOT NULL,
  name TEXT NOT NULL,
  weight REAL DEFAULT 0,
  descr TEXT DEFAULT '',
  sort INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS tasks(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  course TEXT DEFAULT '',
  description TEXT DEFAULT '',
  requirements TEXT DEFAULT '',
  rubric_id INTEGER,
  created_at TEXT
);
CREATE TABLE IF NOT EXISTS submissions(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  task_id INTEGER NOT NULL,
  student_name TEXT DEFAULT '',
  student_no TEXT DEFAULT '',
  status TEXT DEFAULT 'uploaded',
  content_text TEXT DEFAULT '',
  step_check TEXT DEFAULT '',
  ai_comment TEXT DEFAULT '',
  ai_total REAL,
  ai_adjusted REAL,
  teacher_score REAL,
  teacher_comment TEXT DEFAULT '',
  final_score REAL,
  engine TEXT DEFAULT '',
  model TEXT DEFAULT '',
  created_at TEXT,
  evaluated_at TEXT
);
CREATE TABLE IF NOT EXISTS submission_files(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  submission_id INTEGER NOT NULL,
  filename TEXT,
  ext TEXT,
  size INTEGER DEFAULT 0,
  chars INTEGER DEFAULT 0,
  stored TEXT,
  preview TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS scores(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  submission_id INTEGER NOT NULL,
  indicator_id INTEGER,
  indicator_name TEXT,
  weight REAL,
  ai_score REAL,
  teacher_score REAL,
  reason TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS checks(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  submission_id INTEGER NOT NULL,
  kind TEXT,
  title TEXT,
  level TEXT,
  detail TEXT
);
"""

DEFAULT_RUBRIC = [
    ("代码质量", 30, "代码结构、命名规范、注释覆盖率、异常处理与可读性"),
    ("文档规范性", 25, "文档结构完整、术语准确、图表齐全、排版规范"),
    ("功能实现度", 30, "实训要求的功能点覆盖情况与完成质量"),
    ("步骤完整性", 15, "实训过程步骤记录是否完整、可复现"),
]


def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def conn():
    c = sqlite3.connect(DB_PATH, check_same_thread=False)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    return c


def _migrate(c):
    """增量迁移：老版本数据库补新字段（幂等，可重复执行）"""
    cols = {r[1] for r in c.execute("PRAGMA table_info(submissions)")}
    # v1.1：教师单指标纠偏后重新加权得到的 AI 分，与原始 ai_total 并列留档
    if "ai_adjusted" not in cols:
        c.execute("ALTER TABLE submissions ADD COLUMN ai_adjusted REAL")


def init_db():
    with _lock, conn() as c:
        c.executescript(SCHEMA)
        _migrate(c)
        n = c.execute("SELECT COUNT(*) n FROM rubrics").fetchone()["n"]
        if n == 0:
            cur = c.execute("INSERT INTO rubrics(name,created_at) VALUES(?,?)", ("默认评价指标", now()))
            rid = cur.lastrowid
            for i, (name, w, d) in enumerate(DEFAULT_RUBRIC):
                c.execute(
                    "INSERT INTO indicators(rubric_id,name,weight,descr,sort) VALUES(?,?,?,?,?)",
                    (rid, name, w, d, i),
                )
        n = c.execute("SELECT COUNT(*) n FROM tasks").fetchone()["n"]
        if n == 0:
            c.execute(
                "INSERT INTO tasks(name,course,description,requirements,rubric_id,created_at) "
                "VALUES(?,?,?,?,?,?)",
                (
                    "Web 应用开发综合实训",
                    "软件技术",
                    "以 B/S 架构完成一个带前后端交互的信息管理系统，包含需求分析、设计、编码、测试四个阶段。",
                    "完成需求分析文档\n完成系统设计文档（含架构图、数据库设计）\n实现不少于 3 个功能模块\n提供接口文档或使用说明\n提供测试用例与测试结论\n提交完整源代码并附关键代码注释",
                    1,
                    now(),
                ),
            )
    return True


def rows(sql, args=()):
    with conn() as c:
        return [dict(r) for r in c.execute(sql, args).fetchall()]


def one(sql, args=()):
    r = rows(sql, args)
    return r[0] if r else None


def run(sql, args=()):
    with _lock, conn() as c:
        cur = c.execute(sql, args)
        c.commit()
        return cur.lastrowid


# ---------------- 配置 ----------------
DEFAULT_CONFIG = {
    "enabled": False,
    "base_url": "https://api.deepseek.com/v1",
    "api_key": "",
    "model": "deepseek-chat",
    "temperature": 0.2,
    "timeout": 60,
    "teacher_weight": 0.3,
    "vision_enabled": False,
    "vision_model": "",
}

# 环境变量覆盖表：适合服务器/容器部署，避免把密钥写进 data/config.json
# 优先级：环境变量 > data/config.json > 内置默认值
ENV_OVERRIDES = {
    "TRAINEVAL_BASE_URL": ("base_url", str),
    "TRAINEVAL_API_KEY": ("api_key", str),
    "TRAINEVAL_MODEL": ("model", str),
    "TRAINEVAL_VISION_MODEL": ("vision_model", str),
    "TRAINEVAL_TEMPERATURE": ("temperature", float),
    "TRAINEVAL_TIMEOUT": ("timeout", int),
    "TRAINEVAL_TEACHER_WEIGHT": ("teacher_weight", float),
    "TRAINEVAL_ENABLED": ("enabled", bool),
    "TRAINEVAL_VISION_ENABLED": ("vision_enabled", bool),
}

_TRUE = {"1", "true", "yes", "on", "y", "是"}


def _apply_env(cfg):
    for env_name, (key, caster) in ENV_OVERRIDES.items():
        raw = os.environ.get(env_name)
        if raw is None or not str(raw).strip():
            continue
        try:
            if caster is bool:
                cfg[key] = str(raw).strip().lower() in _TRUE
            else:
                cfg[key] = caster(raw)
        except (TypeError, ValueError):
            pass
    return cfg


def load_config():
    cfg = dict(DEFAULT_CONFIG)
    if os.path.exists(CONFIG_PATH):
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                cfg.update(json.load(f))
        except Exception:
            pass
    return _apply_env(cfg)


def save_config(cfg):
    cur = load_config()
    for k in DEFAULT_CONFIG:
        if k in cfg:
            cur[k] = cfg[k]
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(cur, f, ensure_ascii=False, indent=2)
    return cur
