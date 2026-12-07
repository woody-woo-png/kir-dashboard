"""키르 알림 위젯용 요약 JSON.

기존 대시보드 파서(parsers.collect)를 그대로 쓰고, 키르가 알림 판정에 필요한 것만 뽑아
stdout에 한 줄 JSON(ASCII)으로 낸다. 읽기 전용 — 어떤 파일도 고치지 않는다.

실행: python kir_data.py   (키르 앱이 10분마다 호출)
"""

from __future__ import annotations

import datetime as _dt
import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

_START_RE = re.compile(r"\((\d{1,2}):(\d{2})\s*[~\-–]")


def _brief(i: dict) -> dict:
    # url: 키르 말풍선에서 누르면 열 곳 — 메일 우선, 없으면 관련 문서
    return {"fp": i.get("fp", ""), "title": i.get("title", ""), "url": i.get("mail") or i.get("doc")}


def _start_of(title: str) -> str | None:
    m = _START_RE.search(title or "")
    return f"{int(m.group(1)):02d}:{m.group(2)}" if m else None


def build_summary(data: dict, now: _dt.datetime) -> dict:
    """parsers.collect() 결과 → 키르용 요약."""
    today = now.date()
    tasks = data.get("tasks", {})
    team = data.get("team", {})
    upcoming = tasks.get("upcoming", [])
    return {
        "ok": True,
        "date": today.isoformat(),
        "generated": now.strftime("%H:%M"),
        "urgent": [_brief(i) for i in tasks.get("urgent", [])],
        "due_today": [_brief(i) for i in upcoming if i.get("deadline") == today],
        "overdue": [
            {**_brief(i), "deadline": i["deadline"].isoformat()}
            for i in tasks.get("overdue", [])
            if i.get("deadline")
        ],
        "upcoming_count": len(upcoming),
        "team_today": [
            {
                "title": e.get("title", ""),
                "start": _start_of(e.get("title", "")),
                "kind": e.get("kind", ""),
                "members": e.get("members", []),
            }
            for e in team.get("today", [])
        ],
        "schedule_stale_days": team.get("stale_days"),
    }


# ---- 자동화 작업 알림 ----
import config  # noqa: E402

LOGS_DIR = config.LOGS_DIR
# 자동화 스크립트가 성공/실패를 한 줄씩 남기는 파일 (JSON Lines: time·level·source·title·body·log)
EVENTS_FILE = config.EVENTS_FILE
# Windows 예약 작업 이름 → (표시 이름, LOGS_DIR 안의 로그 파일 패턴) — config.json 의 automation.tasks
TRACKED = config.TRACKED
_RUNNING = 0x41301  # 지금 실행 중 — 실패 아님


def newest_log(name: str) -> str:
    pattern = TRACKED.get(name, ("", ""))[1]
    if not pattern:
        return ""
    files = sorted(LOGS_DIR.glob(pattern), key=lambda p: p.stat().st_mtime)
    return str(files[-1]) if files else ""


def read_events(path: Path = EVENTS_FILE) -> list[dict]:
    if not path.exists():
        return []
    out = []
    for line in path.read_text(encoding="utf-8-sig", errors="replace").splitlines()[-300:]:
        try:
            out.append(json.loads(line))
        except ValueError:
            continue
    return out


def read_tasks() -> list[dict]:
    """예약 작업의 마지막 실행 시각·결과 코드."""
    if not TRACKED:
        return []
    names = ",".join("'" + n.replace("'", "''") + "'" for n in TRACKED)
    ps = (
        f"$want=@({names}); $r=@(Get-ScheduledTask -TaskName $want -ErrorAction SilentlyContinue | ForEach-Object {{ "
        "$i = $_ | Get-ScheduledTaskInfo; [pscustomobject]@{name=$_.TaskName; last=$i.LastRunTime.ToString('s'); "
        "result=[int64]$i.LastTaskResult} }); ConvertTo-Json @($r) -Compress"
    )
    p = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps],
        capture_output=True, timeout=40, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    data = json.loads(p.stdout.decode("utf-8", errors="replace") or "[]")
    return data if isinstance(data, list) else [data]


def build_automation(tasks: list[dict], events: list[dict], today: _dt.date, log_of=newest_log) -> dict:
    """오늘 자동화 결과: 몇 개 돌았고, 무엇이 실패했고, 무엇을 끝냈는지."""
    day = today.isoformat()
    todays = [e for e in events if str(e.get("time", "")).startswith(day)]
    failed, fail_src = [], set()
    for e in todays:
        if e.get("level") in ("fail", "warn"):
            fail_src.add(e.get("source", ""))
            failed.append({
                "key": f"ev:{e.get('id', '')}", "title": e.get("title", ""), "body": e.get("body", ""),
                "log": e.get("log", ""), "notify": False,  # Windows 알림은 이벤트를 남긴 스크립트가 이미 띄움
            })
    ran = ok = 0
    for t in tasks:
        name = t.get("name", "")
        if name not in TRACKED or not str(t.get("last", "")).startswith(day):
            continue
        ran += 1
        bad = t.get("result") not in (0, _RUNNING)
        if bad and name not in fail_src:
            failed.append({
                "key": f"task:{name}:{t['last']}", "title": f"{TRACKED[name][0]} 실패",
                "body": f"결과 코드 {t.get('result')}", "log": log_of(name), "notify": True,
            })
        if not bad and name not in fail_src:
            ok += 1
    done = [e.get("title", "") for e in todays if e.get("level") == "ok"]
    return {"ran": ran, "ok": ok, "failed": failed, "done": done}


def main() -> None:
    try:
        import parsers

        now = _dt.datetime.now()
        out = build_summary(parsers.collect(now.date()), now)
        try:
            out["automation"] = build_automation(read_tasks(), read_events(), now.date())
        except Exception as e:  # 자동화 점검이 실패해도 할 일 요약은 살린다
            out["automation"] = {"ran": 0, "ok": 0, "done": [], "failed": [
                {"key": f"auto-error:{now.date()}", "title": "자동화 상태를 못 읽었어요",
                 "body": f"{type(e).__name__}", "log": "", "notify": False}]}
    except Exception as e:  # 키르가 "못 읽었어요"로 표시
        out = {"ok": False, "error": f"{type(e).__name__}: {e}"}
    print(json.dumps(out, ensure_ascii=True))


if __name__ == "__main__":
    main()
