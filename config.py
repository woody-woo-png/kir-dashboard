"""설정 읽기 — config.json 이 있으면 그것을, 없으면 config.example.json 을 쓴다.

경로는 절대경로로 적어도 되고, 상대경로면 이 폴더(프로젝트 폴더) 기준이다.
처음 받은 상태 그대로 실행하면 sample/ 의 가상 데이터로 동작한다.
"""

from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def _load() -> dict:
    for name in ("config.json", "config.example.json"):
        p = HERE / name
        if p.exists():
            return json.loads(p.read_text(encoding="utf-8-sig"))
    raise FileNotFoundError("config.json 또는 config.example.json 이 없습니다")


def _path(value: str, base: Path) -> Path:
    p = Path(value).expanduser()
    return p if p.is_absolute() else (base / p).resolve()


CFG = _load()

DATA_ROOT = _path(CFG.get("data_root", "sample"), HERE)
VAULT = CFG.get("vault_name", "my_vault")
GMAIL_ACCOUNT = CFG.get("gmail_account", "you@example.com")
PORT = int(CFG.get("dashboard_port", 5000))

_files = CFG.get("files", {})
TASKS_FILE = _path(_files.get("tasks", "Tasks.md"), DATA_ROOT)
ACTION_LOG_FILE = _path(_files.get("action_log", "action_log.md"), DATA_ROOT)
TEAM_SCHEDULE_FILE = _path(_files.get("team_schedule", "team_schedule.md"), DATA_ROOT)
BID_FILES = [(b["channel"], _path(b["path"], DATA_ROOT)) for b in _files.get("bids", [])]

_auto = CFG.get("automation", {})
LOGS_DIR = _path(_auto.get("logs_dir", "logs"), HERE)
EVENTS_FILE = _path(_auto.get("events_file", "logs/kir_events.jsonl"), HERE)
TRACKED = {name: tuple(v) for name, v in _auto.get("tasks", {}).items()}
