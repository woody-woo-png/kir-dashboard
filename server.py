"""팀장 대시보드 — 로컬 웹 서버 (읽기 전용).

실행: python server.py
브라우저가 자동으로 http://127.0.0.1:5000 을 연다.
마크다운 파일을 읽어 보여주고, 할 일 체크(완료 표시)만 writer.py 를 통해 쓴다.
"""

from __future__ import annotations

import datetime as _dt
import html
import json
import re
import secrets
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import config  # noqa: E402
import parsers  # noqa: E402
import writer  # noqa: E402

# 다른 웹페이지가 몰래 이 서버에 요청을 보내는 것을 막는 1회용 토큰 (서버 시작 시 생성)
TOKEN = secrets.token_urlsafe(24)

HOST = "127.0.0.1"
PORT = config.PORT
WEEKDAYS = "월화수목금토일"

CSS = """
.chk {
  appearance: none; -webkit-appearance: none;
  width: 17px; height: 17px; flex: 0 0 17px; margin: 1px 8px 0 0;
  border: 1.5px solid #9aa2ad; border-radius: 5px; background: #fff;
  cursor: pointer; position: relative; transition: all .12s;
}
.chk:hover { border-color: var(--accent); }
.chk:checked { background: var(--green); border-color: var(--green); }
.chk:checked::after {
  content: ""; position: absolute; left: 5px; top: 1px;
  width: 4px; height: 9px; border: solid #fff; border-width: 0 2px 2px 0;
  transform: rotate(45deg);
}
.chk:disabled { opacity: .45; cursor: wait; }
li.saving { opacity: .5; }
li.done > .title, li.done .title { text-decoration: line-through; color: var(--muted); }
li.row { display: flex; align-items: flex-start; }
li.row > .body { flex: 1; min-width: 0; }
.toast {
  position: fixed; left: 50%; bottom: 26px; transform: translateX(-50%);
  background: #1c2024; color: #fff; padding: 10px 18px; border-radius: 8px;
  font-size: 13px; opacity: 0; pointer-events: none; transition: opacity .2s;
  z-index: 50; max-width: 90vw;
}
.toast.show { opacity: .95; }
.toast.err { background: var(--red); }
:root {
  --bg: #f4f5f7; --card: #fff; --line: #e3e6ea; --text: #1c2024;
  --muted: #6b7280; --accent: #1f5eff; --red: #d92c2c; --amber: #b26a00;
  --green: #157347;
}
* { box-sizing: border-box; }
body {
  margin: 0; background: var(--bg); color: var(--text);
  font-family: "Pretendard", "Malgun Gothic", "맑은 고딕", system-ui, sans-serif;
  font-size: 14px; line-height: 1.55;
}
header {
  display: flex; align-items: baseline; gap: 16px; flex-wrap: wrap;
  padding: 18px 24px; background: var(--card); border-bottom: 1px solid var(--line);
  position: sticky; top: 0; z-index: 10;
}
header h1 { margin: 0; font-size: 19px; letter-spacing: -0.3px; }
header .date { color: var(--muted); }
header .spacer { flex: 1; }
button.refresh {
  border: 1px solid var(--line); background: var(--card); color: var(--text);
  border-radius: 7px; padding: 7px 15px; cursor: pointer; font: inherit;
}
button.refresh:hover { border-color: var(--accent); color: var(--accent); }
main {
  display: grid; gap: 16px; padding: 16px 24px 40px; max-width: 1500px; margin: 0 auto;
  grid-template-columns: repeat(2, minmax(0, 1fr));
}
.card {
  background: var(--card); border: 1px solid var(--line); border-radius: 12px;
  padding: 16px 18px; min-width: 0;
}
.card.full { grid-column: 1 / -1; }
.card h2 {
  margin: 0 0 12px; font-size: 15px; display: flex; align-items: center; gap: 8px;
}
.card h2 .count {
  font-size: 12px; color: var(--muted); font-weight: 500;
  border: 1px solid var(--line); border-radius: 20px; padding: 1px 9px;
}
h3.sub, span.sub { font-size: 13.5px; font-weight: 700; margin: 14px 0 6px; }
h3.sub:first-child { margin-top: 0; }
h3.sub .count, details.watch .count {
  font-size: 12px; color: var(--muted); font-weight: 500;
  border: 1px solid var(--line); border-radius: 20px; padding: 1px 9px;
}
details.watch { margin-top: 14px; }
ul.list { list-style: none; margin: 0; padding: 0; }
ul.list > li { padding: 9px 0; border-top: 1px solid var(--line); }
ul.list > li:first-child { border-top: none; }
.title { font-weight: 600; }
.meta { color: var(--muted); font-size: 12.5px; margin-top: 2px; }
.detail { color: #3c4249; font-size: 13px; margin-top: 5px; white-space: pre-wrap; }
details > summary { cursor: pointer; list-style: none; }
details > summary::-webkit-details-marker { display: none; }
details > summary::before { content: "▸ "; color: var(--muted); }
details[open] > summary::before { content: "▾ "; }
.tag {
  display: inline-block; font-size: 11.5px; padding: 1px 8px; border-radius: 20px;
  border: 1px solid var(--line); color: var(--muted); margin-right: 6px;
  vertical-align: 1px;
}
.tag.red { color: var(--red); border-color: #f0c2c2; background: #fdf3f3; }
.tag.amber { color: var(--amber); border-color: #f0dcb8; background: #fdf8ef; }
.tag.green { color: var(--green); border-color: #bfe0cb; background: #f2f9f4; }
.stats { display: flex; gap: 10px; flex-wrap: wrap; }
.stat {
  flex: 1; min-width: 90px; border: 1px solid var(--line); border-radius: 10px;
  padding: 11px 13px; background: #fafbfc;
}
.stat b { display: block; font-size: 24px; line-height: 1.2; letter-spacing: -0.5px; }
.stat span { color: var(--muted); font-size: 12.5px; }
a { color: var(--accent); text-decoration: none; }
a:hover { text-decoration: underline; }
.empty { color: var(--muted); padding: 10px 0; }
.links a { font-size: 12.5px; margin-right: 10px; }
.open { white-space: nowrap; margin-left: 6px; }
.open a { font-size: 12px; padding: 1px 6px; border: 1px solid var(--line, #e3e6ea);
  border-radius: 10px; margin-left: 3px; background: #fff; }
.open a:hover { text-decoration: none; background: #eef3fb; }
footer { color: var(--muted); font-size: 12.5px; padding: 0 24px 30px; max-width: 1500px; margin: 0 auto; }
@media (max-width: 900px) { main { grid-template-columns: 1fr; } }
"""


def esc(s: str) -> str:
    return html.escape(str(s or ""))


def fmt_date(d: _dt.date, today: _dt.date) -> tuple[str, str]:
    """(표시 문자열, 배지 색상 클래스) — 지남/오늘/D-n."""
    delta = (d - today).days
    label = f"{d.month}/{d.day}({WEEKDAYS[d.weekday()]})"
    if delta < 0:
        return f"{label} · {abs(delta)}일 지남", "red"
    if delta == 0:
        return f"{label} · 오늘", "red"
    if delta <= 2:
        return f"{label} · D-{delta}", "amber"
    return f"{label} · D-{delta}", ""


def fmt_price(raw: str) -> str:
    digits = "".join(c for c in str(raw) if c.isdigit())
    if not digits:
        return ""
    value = int(digits)
    if value >= 100_000_000:
        return f"{value / 100_000_000:.1f}억"
    if value >= 10_000:
        return f"{value / 10_000:,.0f}만"
    return f"{value:,}"


def checkbox(item: dict) -> str:
    """할 일 앞의 완료 체크박스. data-* 로 어느 줄인지 서버에 알려준다."""
    return (
        f'<input type="checkbox" class="chk"'
        f' data-file="{esc(item["file"])}" data-line="{item["line"]}"'
        f' data-fp="{esc(item["fp"])}"{" checked" if item.get("done") else ""}>'
    )


def open_links(item: dict) -> str:
    """항목 오른쪽 ✉ 메일 / 📄 문서 버튼 (parsers 가 찾은 주소가 있을 때만)."""
    out = []
    if item.get("mail"):
        out.append(f'<a href="{esc(item["mail"])}" target="_blank" title="Gmail에서 열기">✉ 메일</a>')
    if item.get("doc"):
        out.append(f'<a href="{esc(item["doc"])}" title="Obsidian에서 열기">📄 문서</a>')
    return f'<span class="open">{"".join(out)}</span>' if out else ""


def render_urgent(items: list[dict], today: _dt.date) -> str:
    if not items:
        return '<p class="empty">긴급건이 없습니다.</p>'
    rows = []
    for i in items:
        badge = ""
        if i["deadline"]:
            label, color = fmt_date(i["deadline"], today)
            badge = f'<span class="tag {color}">{esc(label)}</span>'
        rows.append(
            f'<li class="row">{checkbox(i)}<div class="body">'
            f'<div class="title">{badge}{esc(i["title"])}{open_links(i)}</div>'
            f'<div class="meta">{esc(i["section"])}</div></div></li>'
        )
    return f'<ul class="list">{"".join(rows)}</ul>'


def render_deadlines(items: list[dict], today: _dt.date, empty_msg: str, limit: int = 0) -> str:
    if not items:
        return f'<p class="empty">{esc(empty_msg)}</p>'
    shown = items[:limit] if limit else items
    rows = []
    for i in shown:
        label, color = fmt_date(i["deadline"], today)
        rows.append(
            f'<li class="row">{checkbox(i)}<div class="body">'
            f'<span class="tag {color}">{esc(label)}</span>'
            f'<span class="title">{esc(i["title"])}</span>{open_links(i)}</div></li>'
        )
    more = ""
    if limit and len(items) > limit:
        more = f'<li class="meta">외 {len(items) - limit}건</li>'
    return f'<ul class="list">{"".join(rows)}{more}</ul>'


def _email_rows(items: list[dict]) -> str:
    rows = []
    for i in items:
        mark = '<span class="tag red">긴급</span>' if i["urgent"] else ""
        rows.append(
            f'<li class="row">{checkbox(i)}<div class="body"><details><summary>'
            f'{mark}<span class="title">{esc(i["title"])}</span>{open_links(i)}'
            f'</summary><div class="detail">{esc(i["detail"])}</div></details>'
            "</div></li>"
        )
    return "".join(rows)


def render_email(groups: dict, limit: int) -> str:
    """🔴 내가 답할 것 / 🟡 결정·지시 필요 는 펼쳐서, ⚪ 지켜볼 것 은 접어서 표시."""
    reply, decide, watch = groups["reply"], groups["decide"], groups["watch"]
    if not (reply or decide or watch):
        return '<p class="empty">답장 대기 항목이 없습니다.</p>'

    def block(title: str, items: list[dict], empty: str) -> str:
        head = f'<h3 class="sub">{title} <span class="count">{len(items)}건</span></h3>'
        if not items:
            return head + f'<p class="empty">{empty}</p>'
        more = ""
        if len(items) > limit:
            more = f'<li class="meta">외 {len(items) - limit}건 — Tasks.md 참고</li>'
        return head + f'<ul class="list">{_email_rows(items[:limit])}{more}</ul>'

    watch_html = ""
    if watch:
        watch_html = (
            f'<details class="watch"><summary><span class="sub">⚪ 지켜볼 것</span> '
            f'<span class="count">{len(watch)}건</span></summary>'
            f'<ul class="list">{_email_rows(watch)}</ul></details>'
        )
    return (
        block("🔴 내가 답할 것", reply, "직접 답할 메일이 없습니다.")
        + block("🟡 결정·지시 필요", decide, "결정·지시할 메일이 없습니다.")
        + watch_html
    )


def render_bids(bids: dict, today: _dt.date, limit: int) -> str:
    plans = bids["plans"][:limit]
    if not plans:
        body = '<p class="empty">예정된 발주계획이 없습니다.</p>'
    else:
        rows = []
        for n in plans:
            m = re.match(r"(\d{4})-(\d{2})", n["month"] or "")
            label = f"{m.group(1)[2:]}.{m.group(2)} 발주" if m else "발주월 미정"
            price = fmt_price(n["price"])
            title = esc(n["title"])
            if n["url"]:
                title = f'<a href="{esc(n["url"])}" target="_blank">{title}</a>'
            meta = " · ".join(x for x in (n["channel"], n["kind"], n["org"], price) if x)
            rows.append(
                f'<li><div class="title"><span class="tag">{esc(label)}</span>{title}</div>'
                f'<div class="meta">{esc(meta)}</div></li>'
            )
        more = ""
        if len(bids["plans"]) > limit:
            more = f'<li class="meta">외 {len(bids["plans"]) - limit}건</li>'
        body = f'<ul class="list">{"".join(rows)}{more}</ul>'
    notices = len(bids["notices"])
    body += f'<div class="meta" style="margin-top:10px">진행 중 입찰공고 {notices}건</div>'
    return body


def render_actions(items: list[dict], limit: int) -> str:
    if not items:
        return '<p class="empty">미완료 액션이 없습니다.</p>'
    rows = []
    for a in items[:limit]:
        tag = f'<span class="tag">{esc(a["category"])}</span>' if a["category"] else ""
        links = "".join(
            f'<a href="{esc(u)}" target="_blank">근거{n}</a>'
            for n, u in enumerate(a["links"][:3], 1)
        )
        rows.append(
            "<li><details><summary>"
            f'{tag}<span class="title">{esc(a["title"])}</span></summary>'
            f'<div class="detail">{esc(a["reason"])}</div>'
            f'<div class="links" style="margin-top:5px">{links}'
            f'<span class="meta">{esc(a["date"])}</span></div></details></li>'
        )
    more = ""
    if len(items) > limit:
        more = f'<li class="meta">외 {len(items) - limit}건 — {esc(parsers.ACTION_LOG_FILE.name)} 참고</li>'
    return f'<ul class="list">{"".join(rows)}{more}</ul>'


def render_team(team: dict, today: _dt.date) -> str:
    if team["missing"]:
        return (f'<p class="empty">{esc(parsers.TEAM_SCHEDULE_FILE.name)} 가 없습니다. '
                'config.json 의 team_schedule 경로를 확인하세요.</p>')

    warn = ""
    stale = team["stale_days"]
    if stale is not None and stale >= 1:
        warn = (f'<div class="meta" style="color:var(--amber)">'
                f'⚠ {stale}일 전 정보입니다 (갱신 {esc(team["updated"])})</div>')

    def block(items: list[dict], empty_msg: str, show_date: bool) -> str:
        if not items:
            return f'<p class="empty">{empty_msg}</p>'
        rows = []
        for e in items:
            who = "전원" if e["all_hands"] else ", ".join(e["members"])
            date_txt = ""
            if show_date:
                label, cls = fmt_date(e["date"], today)
                date_txt = f'<span class="badge {cls}">{esc(label)}</span>'
            place = f' · {esc(e["place"])}' if e["place"] else ""
            rows.append(
                f'<li>{date_txt}<span class="tag">{esc(who)}</span>'
                f'<span class="title">{esc(e["title"])}</span>'
                f'<span class="meta">{esc(e["kind"])}{place}</span></li>'
            )
        return f'<ul class="list">{"".join(rows)}</ul>'

    avail = team["available"]
    busy = [m for m in team["roster"] if m not in avail]
    avail_txt = ", ".join(avail) if avail else "없음"
    busy_txt = ", ".join(busy) if busy else "없음"

    return f"""{warn}
    <h2 style="margin-top:4px">오늘 <span class="count">{len(team["today"])}건</span></h2>
    {block(team["today"], "오늘 등록된 일정이 없습니다.", show_date=False)}
    <div class="stats" style="margin-top:12px">
      <div class="stat"><b>{len(avail)}</b><span>배정 가능</span></div>
      <div class="stat"><b>{len(busy)}</b><span>일정 있음</span></div>
      <div class="stat"><b>{len(team["roster"])}</b><span>팀원</span></div>
    </div>
    <div class="meta" style="margin-top:8px">배정 가능: {esc(avail_txt)}</div>
    <div class="meta">일정 있음: {esc(busy_txt)}</div>
    <h2 style="margin-top:16px">이번 주 <span class="count">{len(team["week"])}건</span></h2>
    {block(team["week"], "이번 주 등록된 일정이 없습니다.", show_date=True)}"""


def source_names() -> str:
    """footer 에 보여줄 원본 파일 이름들 (경로는 빼고 이름만)."""
    paths = [parsers.TASKS_FILE, parsers.ACTION_LOG_FILE,
             *(p for _, p in parsers.BID_FILES), parsers.TEAM_SCHEDULE_FILE]
    return " · ".join(p.name for p in paths)


def render_page(data: dict) -> str:
    today = data["today"]
    t, bids, actions = data["tasks"], data["bids"], data["actions"]
    team = data["team"]
    date_label = f"{today:%Y-%m-%d} ({WEEKDAYS[today.weekday()]})"

    return f"""<!doctype html>
<html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>팀장 대시보드</title><style>{CSS}</style></head>
<body>
<header>
  <h1>팀장 대시보드</h1>
  <span class="date">{date_label}</span>
  <span class="spacer"></span>
  <button class="refresh" onclick="location.reload()">새로고침</button>
</header>
<main>
  <section class="card">
    <h2>🔴 긴급건 <span class="count">{len(t["urgent"])}건</span></h2>
    {render_urgent(t["urgent"], today)}
  </section>

  <section class="card">
    <h2>📅 이번 주 마감 <span class="count">{len(t["upcoming"])}건</span></h2>
    {render_deadlines(t["upcoming"], today, "이번 주 마감 항목이 없습니다.")}
    <h2 style="margin-top:16px">⏰ 기한 지남 <span class="count">{len(t["overdue"])}건</span></h2>
    {render_deadlines(t["overdue"], today, "기한이 지난 항목이 없습니다.", limit=5)}
    <h2 style="margin-top:16px">📊 할 일 현황</h2>
    <div class="stats">
      <div class="stat"><b>{t["open_count"]}</b><span>미완료</span></div>
      <div class="stat"><b>{t["done_this_week"]}</b><span>최근 7일 완료</span></div>
      <div class="stat"><b>{len(t["email_groups"]["reply"])}</b><span>답장 대기</span></div>
    </div>
  </section>

  <section class="card full">
    <h2>📬 답장·액션 필요 (이메일) <span class="count">{len(t["email"])}건</span></h2>
    {render_email(t["email_groups"], limit=10)}
  </section>

  <section class="card">
    <h2>👥 팀원 일정 <span class="count">배정 가능 {len(team["available"])}명</span></h2>
    {render_team(team, today)}
  </section>

  <section class="card">
    <h2>🏷 발주계획 <span class="count">{len(bids["plans"])}건</span></h2>
    {render_bids(bids, today, limit=8)}
  </section>

  <section class="card">
    <h2>📰 브리핑 액션로그 <span class="count">{len(actions)}건</span></h2>
    {render_actions(actions, limit=8)}
  </section>
</main>
<div class="toast" id="toast"></div>
<script>
const TOKEN = "{TOKEN}";
const toast = (msg, isErr) => {{
  const t = document.getElementById("toast");
  t.textContent = msg;
  t.className = "toast show" + (isErr ? " err" : "");
  clearTimeout(t._timer);
  t._timer = setTimeout(() => (t.className = "toast"), isErr ? 6000 : 2200);
}};

document.addEventListener("change", async (ev) => {{
  const box = ev.target;
  if (!box.classList || !box.classList.contains("chk")) return;

  const li = box.closest("li");
  const want = box.checked;
  box.disabled = true;
  li.classList.add("saving");

  try {{
    const res = await fetch("/toggle", {{
      method: "POST",
      headers: {{ "Content-Type": "application/json", "X-Token": TOKEN }},
      body: JSON.stringify({{
        file: box.dataset.file,
        line: Number(box.dataset.line),
        fp: box.dataset.fp,
        done: want,
      }}),
    }});
    const data = await res.json();
    if (!res.ok || !data.ok) throw new Error(data.error || "저장 실패");

    // 새 지문을 받아 두어야 곧바로 다시 눌러도 동작한다
    if (data.fp) box.dataset.fp = data.fp;
    li.classList.toggle("done", want);
    toast(want ? "완료 처리했습니다" : "완료를 취소했습니다");
  }} catch (err) {{
    box.checked = !want;          // 화면을 파일 상태에 되맞춘다
    toast(err.message, true);
  }} finally {{
    box.disabled = false;
    li.classList.remove("saving");
  }}
}});
</script>
<footer>
  체크로 완료 처리 가능 · 원본: {esc(source_names())}
</footer>
</body></html>"""


class Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:  # noqa: N802
        if self.path in ("/favicon.ico",):
            self.send_response(204)
            self.end_headers()
            return
        try:
            body = render_page(parsers.collect()).encode("utf-8")
            status = 200
        except Exception as exc:  # 파일 형식이 바뀌어도 화면은 떠야 한다
            body = (
                "<meta charset='utf-8'><h1>대시보드 오류</h1>"
                f"<pre>{html.escape(repr(exc))}</pre>"
            ).encode("utf-8")
            status = 500
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self) -> None:  # noqa: N802
        if self.path != "/toggle":
            self._json(404, {"ok": False, "error": "없는 주소입니다"})
            return

        # 이 서버는 127.0.0.1 전용이지만, 다른 사이트가 브라우저를 통해 요청을
        # 보내는 것(CSRF)은 막아야 한다 — 토큰과 Origin 을 함께 확인한다.
        if self.headers.get("X-Token") != TOKEN:
            self._json(403, {"ok": False, "error": "토큰이 맞지 않습니다. 새로고침 후 다시 시도하세요."})
            return
        origin = self.headers.get("Origin")
        if origin and origin not in (f"http://{HOST}:{PORT}", f"http://localhost:{PORT}"):
            self._json(403, {"ok": False, "error": "허용되지 않은 요청 출처입니다."})
            return

        try:
            length = int(self.headers.get("Content-Length") or 0)
            if length > 4096:
                raise ValueError("요청이 너무 큽니다")
            payload = json.loads(self.rfile.read(length) or b"{}")
            result = writer.set_done(
                str(payload["file"]),
                int(payload["line"]),
                str(payload["fp"]),
                bool(payload["done"]),
            )
        except writer.WriteRejected as exc:
            self._json(409, {"ok": False, "error": str(exc)})
            return
        except Exception as exc:
            self._json(400, {"ok": False, "error": f"처리할 수 없습니다: {exc}"})
            return

        self._json(200, {"ok": True, **{k: v for k, v in result.items() if k != "line"}})

    def _json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args) -> None:  # 콘솔 로그 억제
        pass


def main() -> None:
    url = f"http://{HOST}:{PORT}"
    try:
        server = ThreadingHTTPServer((HOST, PORT), Handler)
    except OSError:
        # 이미 켜져 있음(로그온 자동 시작 + 수동 실행이 겹친 경우) — 브라우저만 연다
        print(f"대시보드가 이미 실행 중입니다 → {url}")
        if "--no-browser" not in sys.argv:
            webbrowser.open(url)
        return
    print(f"팀장 대시보드 실행 중 → {url}")
    print("종료하려면 이 창에서 Ctrl+C 를 누르세요.")
    if "--no-browser" not in sys.argv:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n종료했습니다.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
