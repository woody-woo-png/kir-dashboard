"""팀장 대시보드 — 할 일 완료 체크 쓰기 (유일하게 파일을 수정하는 모듈).

바꾸는 것은 **체크박스 표시와 완료 날짜뿐**이다. 할 일 문장은 절대 건드리지 않는다.

안전장치 4겹:
  1. 화이트리스트 — 정해진 파일 2개 외에는 어떤 경로도 쓰지 않는다
  2. 지문 대조   — 화면에 보이던 줄과 실제 파일의 줄이 같은지 확인, 다르면 거부
  3. 백업       — 수정 직전 원본을 .backup/ 에 남긴다 (파일당 최근 10개)
  4. 원자적 교체 — 임시 파일에 다 쓴 뒤 교체하므로, 도중에 멈춰도 원본이 깨지지 않는다
"""

from __future__ import annotations

import datetime as _dt
import os
import shutil
import tempfile
from pathlib import Path

import parsers

# 이 두 개만 수정할 수 있다. 그 외 경로는 요청이 와도 거부한다.
WRITABLE = {
    "tasks": parsers.TASKS_FILE,
    "actions": parsers.ACTION_LOG_FILE,
}

BACKUP_DIR = Path(__file__).resolve().parent / ".backup"
KEEP_BACKUPS = 10


class WriteRejected(Exception):
    """쓰기를 안전하게 거부했을 때. 원본은 그대로다."""


def _backup(path: Path) -> Path:
    BACKUP_DIR.mkdir(exist_ok=True)
    stamp = _dt.datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:-3]
    dest = BACKUP_DIR / f"{path.stem}_{stamp}{path.suffix}"
    shutil.copy2(path, dest)

    old = sorted(BACKUP_DIR.glob(f"{path.stem}_*{path.suffix}"))
    for stale in old[:-KEEP_BACKUPS]:
        stale.unlink(missing_ok=True)
    return dest


def _write_atomic(path: Path, text: str) -> None:
    """임시 파일에 쓰고 교체 — 쓰다 멈춰도 원본이 반쪽짜리로 남지 않는다."""
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=path.stem, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            f.write(text)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def set_done(
    file_key: str,
    line_no: int,
    fingerprint: str,
    done: bool,
    today: _dt.date | None = None,
) -> dict:
    """한 줄의 완료 여부를 바꾼다. 성공하면 바뀐 줄 정보를 돌려준다."""
    today = today or _dt.date.today()

    path = WRITABLE.get(file_key)
    if path is None:
        raise WriteRejected(f"수정할 수 없는 대상입니다: {file_key}")
    if not path.exists():
        raise WriteRejected(f"파일이 없습니다: {path.name}")

    text = path.read_text(encoding="utf-8")
    # 줄바꿈을 보존해 되쓴다 (splitlines 로 나누면 마지막 개행이 사라진다)
    lines = text.split("\n")

    if not (1 <= line_no <= len(lines)):
        raise WriteRejected("항목 위치가 파일 범위를 벗어났습니다. 새로고침 후 다시 시도하세요.")

    idx = line_no - 1
    original = lines[idx]

    m = parsers._ITEM_RE.match(original.strip())
    if not m:
        raise WriteRejected("할 일 항목이 아닙니다. 새로고침 후 다시 시도하세요.")

    # 화면에 보이던 줄과 실제 파일의 줄이 같은지 — Obsidian 등에서 바뀌었으면 여기서 걸린다
    if parsers.line_fingerprint(original) != fingerprint:
        raise WriteRejected(
            "파일이 다른 곳에서 바뀌었습니다. 새로고침 후 다시 시도하세요."
        )

    body = m.group(2)
    already = m.group(1).lower() == "x"
    if already == done:
        return {"changed": False, "line": original}

    # 완료 날짜는 항상 새로 붙인다 — 취소했다 다시 체크하면 오늘 날짜로 갱신된다
    body = parsers._DONE_DATE_RE.sub("", body).rstrip()
    if done:
        body = f"{body} ✅ {today:%Y-%m-%d}"

    indent = original[: len(original) - len(original.lstrip())]
    updated = f"{indent}- [{'x' if done else ' '}] {body}"

    backup = _backup(path)
    lines[idx] = updated
    _write_atomic(path, "\n".join(lines))

    return {
        "changed": True,
        "line": updated,
        "done": done,
        "backup": backup.name,
        "fp": parsers.line_fingerprint(updated),
    }
