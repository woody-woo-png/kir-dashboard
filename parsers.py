"""팀장 대시보드 — 마크다운 파일 파서 (읽기 전용).

할 일(Tasks.md) / 액션로그 / 입찰공고 모니터링 / 팀원 일정 md 를 읽어
대시보드가 표시할 구조로 변환한다. 원본 파일은 절대 수정하지 않는다.
파일 위치는 config.json (없으면 config.example.json) 에서 정한다.
"""

from __future__ import annotations

import datetime as _dt
import hashlib
import re
import time
import urllib.parse
from pathlib import Path

import config

WIKI_ROOT = config.DATA_ROOT

TASKS_FILE = config.TASKS_FILE
ACTION_LOG_FILE = config.ACTION_LOG_FILE
BID_FILES = config.BID_FILES

EMAIL_SECTION = "📬 답장·액션 필요 (이메일)"
# 대시보드에서 빼 둔 이메일 항목 보관 섹션 — 미완료여도 어떤 카드에도 표시하지 않는다
ARCHIVE_SECTIONS = ("🗄 이메일 보관 (대시보드 제외)",)
# 이메일 섹션 안의 ### 소제목 → 그룹 키
EMAIL_GROUPS = (("🔴", "reply"), ("🟡", "decide"), ("⚪", "watch"))

_ITEM_RE = re.compile(r"^- \[( |x|X)\]\s*(.*)$")
_BOLD_RE = re.compile(r"\*\*(.+?)\*\*")
_DONE_DATE_RE = re.compile(r"✅\s*(\d{4})-(\d{2})-(\d{2})")
_DEADLINE_RE = re.compile(r"마감\s*(\d{1,2})/(\d{1,2})")
_DEADLINE_ISO_RE = re.compile(r"마감\s*(\d{4})-(\d{2})-(\d{2})")
_DATE_WEEKDAY_RE = re.compile(r"(\d{1,2})/(\d{1,2})\s*\([월화수목금토일]\)")
_LINK_RE = re.compile(r"\[링크\]\((.+?)\)")

# 클릭 → 관련 메일·문서 열기
VAULT = config.VAULT
GMAIL_ACCOUNT = config.GMAIL_ACCOUNT
_WIKILINK_RE = re.compile(r"\[\[([^\]|#]+)(?:[#|][^\]]*)?\]\]")
_GMAIL_URL_RE = re.compile(r"https://mail\.google\.com/[^\s)>\]]+")
_MAIL_MD_RE = re.compile(r"\[메일\]\(https://mail\.google\.com/[^)]*\)")
# '→ 11/11 06:41 someone@example.com' — 받은 날짜(시각은 없어도 됨) + 보낸 사람 주소
_MAIL_FROM_RE = re.compile(
    r"→\s*(\d{1,2})/(\d{1,2})\s+(?:\d{1,2}:\d{2}\s+)?([\w.+-]+@[\w-]+(?:\.[\w-]+)+)"
)
_DOC_INDEX: dict = {"at": 0.0, "map": {}}
_SKIP_DIRS = {".git", ".obsidian", ".trash", "node_modules"}


def _read(path: Path) -> str:
    if not path.exists():
        return ""
    return path.read_text(encoding="utf-8")


def _md_to_text(s: str) -> str:
    """대시보드 표시용으로 마크다운 장식을 걷어낸다."""
    s = _MAIL_MD_RE.sub("", s)
    s = _BOLD_RE.sub(r"\1", s)
    s = re.sub(r"\[\[(?:[^\]|]+\|)?(.+?)\]\]", r"\1", s)
    s = re.sub(r"`(.+?)`", r"\1", s)
    return s.strip()



def line_fingerprint(line: str) -> str:
    """체크 상태를 바꿀 때 '내가 본 그 줄이 맞는지' 확인하는 지문.

    Obsidian 편집이나 클라우드 동기화로 파일이 바뀌었으면 지문이 달라져 쓰기가 거부된다.
    체크박스 표시(`- [ ]` / `- [x]`)와 완료 날짜는 우리가 바꾸는 부분이므로 지문에서 뺀다.
    """
    body = line.strip()
    m = _ITEM_RE.match(body)
    if m:
        body = m.group(2)
    body = _DONE_DATE_RE.sub("", body)
    return hashlib.sha256(" ".join(body.split()).encode("utf-8")).hexdigest()[:16]


def _resolve_year(month: int, day: int, today: _dt.date) -> _dt.date | None:
    """월/일만 있는 날짜에 연도를 붙인다. 과거로 너무 멀면 내년으로 본다."""
    for year in (today.year, today.year + 1, today.year - 1):
        try:
            candidate = _dt.date(year, month, day)
        except ValueError:
            return None
        if -180 <= (candidate - today).days <= 185:
            return candidate
    return None


def _extract_deadline(text: str, today: _dt.date) -> _dt.date | None:
    """'마감 9/9' 우선, 없으면 제목 안의 '9/10(목)' 형태의 일정 날짜."""
    m = _DEADLINE_ISO_RE.search(text)
    if m:
        return _dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))

    m = _DEADLINE_RE.search(text)
    if m:
        return _resolve_year(int(m.group(1)), int(m.group(2)), today)

    title_match = _BOLD_RE.search(text)
    scope = title_match.group(1) if title_match else text
    m = _DATE_WEEKDAY_RE.search(scope)
    if m:
        return _resolve_year(int(m.group(1)), int(m.group(2)), today)
    return None


def _title_of(text: str) -> str:
    """굵은 글씨를 제목으로 쓰되, 그것이 분류 태그뿐이면 뒤 문장까지 붙인다."""
    m = _BOLD_RE.search(text)
    if not m:
        return _md_to_text(text.split("→")[0])

    title = _md_to_text(m.group(1))
    if title.endswith("]") or len(title) < 15:
        rest = _md_to_text(text[m.end():].split("→")[0])
        if rest:
            title = f"{title} {rest}"
    return title.strip()


def _doc_map() -> dict:
    """문서 이름 → vault 안 경로(.md 뺀 것). 5분 캐시."""
    if _DOC_INDEX["map"] and time.time() - _DOC_INDEX["at"] < 300:
        return _DOC_INDEX["map"]
    found: dict[str, str] = {}
    for p in WIKI_ROOT.rglob("*.md"):
        rel = p.relative_to(WIKI_ROOT)
        if rel.parts[0] in _SKIP_DIRS:
            continue
        path = rel.with_suffix("").as_posix()
        if p.stem not in found or len(path) < len(found[p.stem]):
            found[p.stem] = path
    _DOC_INDEX.update(at=time.time(), map=found)
    return found


def doc_url(name: str) -> str | None:
    """[[문서]] 이름 → Obsidian 열기 주소. 없는 문서면 None."""
    path = _doc_map().get(name.strip().split("/")[-1])
    if not path:
        return None
    return f"obsidian://open?vault={VAULT}&file={urllib.parse.quote(path, safe='')}"


def _first_doc(text: str) -> str | None:
    for name in _WIKILINK_RE.findall(text):
        url = doc_url(name)
        if url:
            return url
    return None


def mail_url(text: str, today: _dt.date) -> str | None:
    """항목의 정확한 Gmail 링크, 없으면 '보낸 사람 + 받은 날 앞뒤 하루' 검색 주소."""
    m = _GMAIL_URL_RE.search(text)
    if m:
        return m.group(0)
    m = _MAIL_FROM_RE.search(text)
    if not m:
        return None
    got = _resolve_year(int(m.group(1)), int(m.group(2)), today)
    if not got:
        return None
    if got > today + _dt.timedelta(days=1):  # 받은 날은 미래일 수 없다
        got = got.replace(year=got.year - 1)
    q = (
        f"from:{m.group(3)} after:{got - _dt.timedelta(days=1):%Y/%m/%d}"
        f" before:{got + _dt.timedelta(days=1):%Y/%m/%d}"
    )
    acct = urllib.parse.quote(GMAIL_ACCOUNT, safe="")
    return f"https://mail.google.com/mail/u/?authuser={acct}#search/{urllib.parse.quote(q, safe='')}"


def parse_tasks(today: _dt.date | None = None, path: Path | None = None) -> dict:
    """Tasks.md 를 섹션·완료여부·마감일 기준으로 구조화한다."""
    today = today or _dt.date.today()
    raw = _read(path or TASKS_FILE)

    items: list[dict] = []
    section = ""
    group = ""
    head_doc = None  # ### 소제목에 걸린 문서 — 아래 항목들이 물려받는다
    for lineno, line in enumerate(raw.splitlines(), start=1):
        if line.startswith("## "):
            section = line[3:].strip()
            group = ""
            head_doc = None
            continue
        if line.startswith("### "):
            sub = line[4:].strip()
            group = next((key for mark, key in EMAIL_GROUPS if sub.startswith(mark)), "")
            head_doc = _first_doc(sub)
            continue
        if section in ("사용 방법", "할일 뷰 보기"):
            continue
        m = _ITEM_RE.match(line)
        if not m:
            continue
        body = m.group(2).strip()
        if not body:
            continue
        done = m.group(1).lower() == "x"
        done_at = None
        dm = _DONE_DATE_RE.search(body)
        if dm:
            done_at = _dt.date(int(dm.group(1)), int(dm.group(2)), int(dm.group(3)))
        items.append(
            {
                "section": section,
                "group": group,
                "archived": section in ARCHIVE_SECTIONS,
                "file": "tasks",
                "line": lineno,
                "fp": line_fingerprint(line),
                "done": done,
                "done_at": done_at,
                "urgent": "🔴" in body and not done,
                "title": _title_of(body),
                "detail": _md_to_text(body),
                "deadline": None if done else _extract_deadline(body, today),
                "mail": mail_url(body, today),
                "doc": _first_doc(body) or head_doc,
            }
        )

    open_items = [i for i in items if not i["done"] and not i["archived"]]
    week_ago = today - _dt.timedelta(days=7)
    horizon = today + _dt.timedelta(days=7)

    dated = [i for i in open_items if i["deadline"]]
    upcoming = sorted(
        (i for i in dated if today <= i["deadline"] <= horizon),
        key=lambda i: i["deadline"],
    )
    # 기한이 지난 항목은 최근 30일 이내만 — 그보다 오래된 건 사실상 방치분
    overdue = sorted(
        (i for i in dated if today - _dt.timedelta(days=30) <= i["deadline"] < today),
        key=lambda i: i["deadline"],
        reverse=True,
    )

    return {
        "urgent": [i for i in open_items if i["urgent"]],
        "upcoming": upcoming,
        "overdue": overdue,
        "email": [i for i in open_items if i["section"] == EMAIL_SECTION],
        "email_groups": {
            key: [i for i in open_items if i["section"] == EMAIL_SECTION and i["group"] == key]
            for _, key in EMAIL_GROUPS
        },
        "all": open_items,
        "open_count": len(open_items),
        "done_count": len([i for i in items if i["done"]]),
        "done_this_week": len(
            [i for i in items if i["done"] and i["done_at"] and i["done_at"] >= week_ago]
        ),
    }


def parse_action_log(path: Path | None = None) -> list[dict]:
    """액션로그의 미완료 항목을 분류·근거와 함께 뽑는다 (최신 섹션 우선)."""
    raw = _read(path or ACTION_LOG_FILE)

    results: list[dict] = []
    section_date = ""
    current: dict | None = None
    in_body = False

    for line in raw.splitlines():
        if line.startswith("## "):
            header = line[3:].strip()
            dm = re.search(r"(\d{4}-\d{2}-\d{2})", header)
            section_date = dm.group(1) if dm else ""
            # '주간 정리'는 일자별 항목을 다시 묶은 것이라 중복 — 제외
            in_body = bool(dm) and "주간 정리" not in header
            current = None
            continue
        if not in_body:
            continue

        m = _ITEM_RE.match(line)
        if m:
            body = m.group(2).strip()
            if m.group(1).lower() == "x" or not body:
                current = None
                continue
            title = _title_of(body)
            category = ""
            cm = re.match(r"\[(.+?)\]\s*(.*)", title)
            if cm:
                category, title = cm.group(1), cm.group(2)
            current = {
                "date": section_date,
                "category": category,
                "title": title,
                "reason": "",
                "links": [],
            }
            results.append(current)
            continue

        if current is None:
            continue
        stripped = line.strip()
        if stripped.startswith("→"):
            current["reason"] = _md_to_text(stripped.lstrip("→ "))
        elif stripped.startswith("근거:"):
            url = stripped[len("근거:"):].strip().split(" ")[0]
            if url.startswith("http"):
                current["links"].append(url)

    return results


def _parse_md_table(lines: list[str]) -> list[dict]:
    """`| a | b |` 형태의 마크다운 표를 dict 목록으로 변환."""
    rows: list[dict] = []
    header: list[str] = []
    for line in lines:
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if not header:
            header = cells
            continue
        if all(set(c) <= {"-", ":"} for c in cells if c):
            continue
        if len(cells) != len(header):
            continue
        rows.append(dict(zip(header, cells)))
    return rows


def parse_bids(today: _dt.date | None = None, files=None) -> dict:
    """입찰공고 모니터링 md 파일들에서 마감 임박 공고와 발주계획을 뽑는다."""
    today = today or _dt.date.today()
    files = files or BID_FILES

    notices: list[dict] = []
    plans: list[dict] = []

    for channel, path in files:
        raw = _read(path)
        if not raw:
            continue
        # '## 발주계획' 앞뒤로 나눠 각각의 표를 읽는다
        split_at = raw.find("## 발주계획")
        head, tail = (raw[:split_at], raw[split_at:]) if split_at > 0 else (raw, "")

        for row in _parse_md_table(head.splitlines()):
            deadline_raw = row.get("마감일", "")
            deadline = None
            dm = re.match(r"(\d{4})-(\d{2})-(\d{2})", deadline_raw)
            if dm:
                deadline = _dt.date(int(dm.group(1)), int(dm.group(2)), int(dm.group(3)))
            if deadline and deadline < today:
                continue
            lm = _LINK_RE.search(row.get("링크", ""))
            notices.append(
                {
                    "channel": channel,
                    "kind": row.get("구분", ""),
                    "title": row.get("공고명", ""),
                    "org": row.get("수요기관") or row.get("공고기관", ""),
                    "deadline": deadline,
                    "deadline_raw": deadline_raw,
                    "price": row.get("추정가격", ""),
                    "url": lm.group(1) if lm else "",
                }
            )

        for row in _parse_md_table(tail.splitlines()):
            lm = _LINK_RE.search(row.get("링크", ""))
            plans.append(
                {
                    "channel": channel,
                    "kind": row.get("구분", ""),
                    "title": row.get("사업명", ""),
                    "org": row.get("발주기관", ""),
                    "month": row.get("발주예정월", ""),
                    "price": row.get("발주금액", ""),
                    "url": lm.group(1) if lm else "",
                }
            )

    notices.sort(key=lambda r: (r["deadline"] is None, r["deadline"] or today))
    plans.sort(key=lambda r: r["month"])
    return {"notices": notices, "plans": plans}


def collect(today: _dt.date | None = None) -> dict:
    """대시보드 한 화면에 필요한 데이터 전체."""
    today = today or _dt.date.today()
    return {
        "today": today,
        "tasks": parse_tasks(today),
        "actions": parse_action_log(),
        "bids": parse_bids(today),
        "team": parse_team_schedule(today),
    }


# --- 팀원 일정 (Google Calendar 스냅샷) -------------------------------------

TEAM_SCHEDULE_FILE = config.TEAM_SCHEDULE_FILE

_UPDATED_RE = re.compile(r"^갱신\s*[:：]\s*(\S+)", re.M)
_ISO_DATE_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})")

# 팀·전사 전원 초대 이벤트는 "자리에 없음" 신호가 아니므로 가용 인력에서 빼지 않는다.
BLOCKING_KINDS = ("공유", "개인")


def _section_lines(text: str, heading: str) -> list[str]:
    """`## heading` 아래 ~ 다음 `## ` 전까지의 줄."""
    out: list[str] = []
    inside = False
    for line in text.splitlines():
        if line.startswith("## "):
            inside = line[3:].strip() == heading
            continue
        if inside:
            out.append(line)
    return out


def parse_team_schedule(today: _dt.date | None = None, path: Path | None = None) -> dict:
    """팀원 일정 md → 오늘 외근자 / 이번 주 일정 / 가용 인력."""
    today = today or _dt.date.today()
    path = path or TEAM_SCHEDULE_FILE
    result: dict = {
        "updated": "",
        "stale_days": None,
        "missing": True,
        "roster": [],
        "today": [],
        "week": [],
        "available": [],
    }
    text = _read(path)
    if not text:
        return result
    result["missing"] = False

    um = _UPDATED_RE.search(text)
    if um:
        result["updated"] = um.group(1)
        dm = _ISO_DATE_RE.match(um.group(1))
        if dm:
            snap = _dt.date(int(dm.group(1)), int(dm.group(2)), int(dm.group(3)))
            result["stale_days"] = (today - snap).days

    roster: list[str] = []
    for line in _section_lines(text, "팀원"):
        line = _md_to_text(line)
        if line:
            roster += [n.strip() for n in line.split(",") if n.strip()]
    result["roster"] = roster

    busy_today: set[str] = set()
    for row in _parse_md_table(_section_lines(text, "일정")):
        dm = _ISO_DATE_RE.match(row.get("날짜", ""))
        if not dm:
            continue
        try:
            date = _dt.date(int(dm.group(1)), int(dm.group(2)), int(dm.group(3)))
        except ValueError:
            continue
        raw = row.get("팀원", "").strip()
        members = roster[:] if raw in ("전원", "전체") else [
            m.strip() for m in raw.split(",") if m.strip()
        ]
        item = {
            "date": date,
            "members": members,
            "all_hands": raw in ("전원", "전체"),
            "title": _md_to_text(row.get("일정", "")),
            "place": _md_to_text(row.get("장소", "")),
            "kind": row.get("구분", "").strip(),
        }
        if item["date"] == today:
            result["today"].append(item)
            if item["kind"] in BLOCKING_KINDS:
                busy_today.update(members)
        if 0 <= (item["date"] - today).days <= 7:
            result["week"].append(item)

    result["week"].sort(key=lambda r: r["date"])
    result["available"] = [m for m in roster if m not in busy_today]
    return result
