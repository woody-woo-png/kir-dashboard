"""kir_data 검증 — 합성 샘플 + 실제 실행 스모크.

실행: python test_kir_data.py
"""

import datetime as _dt
import json
import subprocess
import sys
from pathlib import Path

# Windows 한글 콘솔(cp949)에서도 이모지·한글 출력이 깨지지 않게
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import kir_data  # noqa: E402

TODAY = _dt.date(2026, 12, 7)
NOW = _dt.datetime(2026, 12, 7, 8, 55)
_failures: list[str] = []


def check(label: str, ok: bool, extra: str = "") -> None:
    print(("  OK   " if ok else "  FAIL ") + label + (f" — {extra}" if extra and not ok else ""))
    if not ok:
        _failures.append(label)


def item(fp, title, deadline=None, urgent=False):
    return {"fp": fp, "title": title, "deadline": deadline, "urgent": urgent}


SAMPLE = {
    "today": TODAY,
    "tasks": {
        "urgent": [{**item("u1", "🔴 임원 보고 자료", urgent=True), "mail": "https://mail.google.com/m1", "doc": "obsidian://open?x"}],
        "upcoming": [
            {**item("d1", "ERP 의견서", TODAY), "mail": None, "doc": "obsidian://open?d1"},
            item("d2", "제안서 검토", TODAY + _dt.timedelta(days=3)),
        ],
        "overdue": [item("o1", "견적 회신", TODAY - _dt.timedelta(days=2))],
    },
    "team": {
        "stale_days": 3,
        "today": [
            {"date": TODAY, "members": ["a", "b"], "title": "팀 Weekly Meeting (10:00~11:00)", "kind": "공통"},
            {"date": TODAY, "members": ["c"], "title": "제품 워크숍 · 종일", "kind": "공유"},
        ],
    },
}

print("build_summary")
s = kir_data.build_summary(SAMPLE, NOW)
check("ok True", s["ok"] is True)
check("date", s["date"] == "2026-12-07", s["date"])
check("generated", s["generated"] == "08:55", s["generated"])
check("urgent 1건 + fp", [u["fp"] for u in s["urgent"]] == ["u1"])
check("due_today 오늘 마감만", [d["fp"] for d in s["due_today"]] == ["d1"], str(s["due_today"]))
check("upcoming_count", s["upcoming_count"] == 2)
check("overdue + deadline 문자열", s["overdue"] == [{"fp": "o1", "title": "견적 회신", "url": None, "deadline": "2026-12-05"}], str(s["overdue"]))
check("url = 메일 우선", s["urgent"][0]["url"] == "https://mail.google.com/m1", str(s["urgent"]))
check("url = 메일 없으면 문서", s["due_today"][0]["url"] == "obsidian://open?d1", str(s["due_today"]))
check("팀 일정 시작 시간", s["team_today"][0]["start"] == "10:00", str(s["team_today"]))
check("종일 일정 start None", s["team_today"][1]["start"] is None)
check("stale_days 전달", s["schedule_stale_days"] == 3)

print("build_automation")
# 사용자의 config.json 과 무관하게 테스트용 추적 목록으로 고정
kir_data.TRACKED = {
    "Demo_AutoIngest": ("자동 등록", "auto_ingest.log"),
    "Demo_CalendarSync": ("팀원 일정 갱신", "calendar_sync.log"),
    "Demo_DailyTaskSummary": ("일일 할일 요약", "daily_task_summary_*.log"),
    "Demo_DailyBriefing": ("일일 브리핑", "daily_briefing_*.log"),
}
TASKS = [
    {"name": "Demo_AutoIngest", "last": "2026-12-07T09:00:01", "result": 0},
    {"name": "Demo_DailyTaskSummary", "last": "2026-12-07T09:10:01", "result": 1},
    {"name": "Demo_CalendarSync", "last": "2026-12-04T08:58:54", "result": 2},  # 오늘 안 돎 → 제외
    {"name": "Demo_DailyBriefing", "last": "2026-12-07T09:30:00", "result": 0},
    {"name": "Demo_Dashboard", "last": "2026-12-07T08:54:00", "result": 1},  # 추적 대상 아님
]
EVENTS = [
    {"id": "e1", "time": "2026-12-07T09:31:00", "level": "fail", "source": "Demo_DailyBriefing",
     "title": "일일 브리핑 발송 실패", "body": "로그 확인", "log": "C:\\x\\briefing_failures.log"},
    {"id": "e0", "time": "2026-12-06T09:31:00", "level": "fail", "source": "x", "title": "어제", "body": "", "log": ""},
    {"id": "e2", "time": "2026-12-07T13:05:00", "level": "ok", "source": "Demo_WeeklyReport",
     "title": "주간 보고 자동 생성 완료", "body": "", "log": ""},
]
a = kir_data.build_automation(TASKS, EVENTS, TODAY, log_of=lambda n: f"C:\\logs\\{n}.log")
check("오늘 돈 작업 수(추적 대상만)", a["ran"] == 3, str(a))
fk = [f["key"] for f in a["failed"]]
check("실패: 이벤트 + 결과코드", fk == ["ev:e1", "task:Demo_DailyTaskSummary:2026-12-07T09:10:01"], str(fk))
check("이벤트 실패는 Windows 알림 중복 안 함", a["failed"][0]["notify"] is False and a["failed"][1]["notify"] is True)
check("결과코드 실패에 로그 경로", a["failed"][1]["log"] == "C:\\logs\\Demo_DailyTaskSummary.log", str(a["failed"][1]))
check("정상 = 오늘 돈 것 중 실패 아닌 것", a["ok"] == 1, str(a))
check("완료 이벤트 목록", a["done"] == ["주간 보고 자동 생성 완료"], str(a["done"]))
check("어제 이벤트 무시", "ev:e0" not in fk)

print("main 출력")
out = subprocess.run([sys.executable, str(HERE / "kir_data.py")], capture_output=True, cwd=HERE)
text = out.stdout.decode("ascii", errors="replace").strip()
check("exit 0", out.returncode == 0, out.stderr.decode(errors="replace")[-300:])
check("ASCII only", all(b < 128 for b in out.stdout), "non-ascii byte")
try:
    real = json.loads(text)
    check("JSON ok:true", real.get("ok") is True, text[:300])
except ValueError:
    check("JSON 파싱", False, text[:300])

print()
if _failures:
    print(f"FAILED {len(_failures)}건: {_failures}")
    sys.exit(1)
print("ALL PASS")
