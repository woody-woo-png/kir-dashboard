"""정적 데모 사이트 만들기 — 가상 데이터로 대시보드 화면을 HTML 파일로 굳힌다.

실행: python demo/build_demo.py      → site/ 폴더에 결과 (Cloudflare Pages 등에 그대로 올리면 됨)

- 날짜는 실행한 날 기준 가상 데이터 (sample/make_sample.py)
- 서버가 없으므로 체크박스는 화면에서만 바뀌고 저장되지 않는다
- 키르 위젯은 브라우저 미리보기 모드(예시 말풍선)로 함께 올린다
"""

from __future__ import annotations

import datetime as _dt
import re
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "sample"))

import make_sample  # noqa: E402
import parsers  # noqa: E402
import server  # noqa: E402

OUT = ROOT / "site"
REPO = "https://github.com/woody-woo-png/kir-dashboard"

DEMO_CSS = """
.demo-bar { background: #fff8ee; border-bottom: 1px solid #f0dcb8; color: #5b4a2e;
  padding: 10px 24px; font-size: 13px; display: flex; gap: 14px; flex-wrap: wrap; align-items: center; }
.demo-bar b { color: #b26a00; }
.demo-bar a { font-weight: 600; }
"""

DEMO_SCRIPT = """<script>
// 데모: 서버 없이 화면에서만 체크 상태를 바꾼다 (실제 앱은 Tasks.md 에 저장)
const toast = (msg) => {
  const t = document.getElementById("toast");
  t.textContent = msg; t.className = "toast show";
  clearTimeout(t._timer); t._timer = setTimeout(() => (t.className = "toast"), 2600);
};
document.addEventListener("change", (ev) => {
  const box = ev.target;
  if (!box.classList || !box.classList.contains("chk")) return;
  box.closest("li").classList.toggle("done", box.checked);
  toast(box.checked ? "완료 처리 (데모 — 실제 앱은 Tasks.md 에 ✅ 날짜를 붙여 저장)" : "완료 취소 (데모)");
});
// 데모의 ✉ 메일 버튼은 가상 주소라 열지 않는다
document.addEventListener("click", (ev) => {
  const a = ev.target.closest && ev.target.closest(".open a");
  if (!a) return;
  ev.preventDefault();
  toast(a.textContent.includes("메일") ? "실제 앱에서는 Gmail 에서 이 메일을 찾아 엽니다" : "실제 앱에서는 Obsidian 에서 이 문서를 엽니다");
});
</script>"""


def build(today: _dt.date | None = None) -> Path:
    today = today or _dt.date.today()

    data_dir = Path(tempfile.mkdtemp())
    for name, text in make_sample.build(today).items():
        (data_dir / name).write_text(text, encoding="utf-8")

    data = {
        "today": today,
        "tasks": parsers.parse_tasks(today, data_dir / "Tasks.md"),
        "actions": parsers.parse_action_log(data_dir / "action_log.md"),
        "bids": parsers.parse_bids(today, files=[("분야A", data_dir / "bids_a.md"),
                                                 ("분야B", data_dir / "bids_b.md")]),
        "team": parsers.parse_team_schedule(today, data_dir / "team_schedule.md"),
    }
    page = server.render_page(data)

    # 서버용 스크립트(토큰·/toggle 요청) → 데모용 스크립트
    page, n = re.subn(r"<script>\s*const TOKEN = .*?</script>", lambda _: DEMO_SCRIPT, page, flags=re.S)
    if n != 1:
        raise RuntimeError("서버용 스크립트를 찾지 못했습니다 — server.py 구조가 바뀌었는지 확인")
    page = page.replace("</style>", DEMO_CSS + "</style>", 1)
    page = page.replace("<title>팀장 대시보드</title>", "<title>팀장 대시보드 — 데모</title>", 1)
    bar = (
        '<div class="demo-bar"><span><b>데모 화면</b> · 모든 이름·메일·일정은 가상입니다. '
        "체크박스는 이 화면에서만 바뀌고 저장되지 않습니다.</span>"
        f'<a href="kir/">🐱 키르 알림 미리보기</a><a href="{REPO}" target="_blank">GitHub 소스</a></div>'
    )
    page = page.replace("<body>", "<body>\n" + bar, 1)

    if OUT.exists():
        shutil.rmtree(OUT)
    (OUT / "kir").mkdir(parents=True)
    (OUT / "index.html").write_text(page, encoding="utf-8")
    for f in ("index.html", "alerts.js", "kir.png"):
        shutil.copy2(ROOT / "kir" / f, OUT / "kir" / f)
    shutil.rmtree(data_dir, ignore_errors=True)
    return OUT


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    out = build()
    print(f"완료: {out}")
