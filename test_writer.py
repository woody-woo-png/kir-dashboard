"""쓰기 모듈 검증 — 임시 파일에서만 돌린다. 실제 Tasks.md 는 건드리지 않는다.

실행: python test_writer.py
"""

import datetime as _dt
import sys
import tempfile
from pathlib import Path

# Windows 한글 콘솔(cp949)에서도 이모지·한글 출력이 깨지지 않게
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, str(Path(__file__).resolve().parent))

import parsers  # noqa: E402
import writer  # noqa: E402

TODAY = _dt.date(2026, 9, 9)
_failures: list[str] = []

SAMPLE = """# 업무 할일

## 오늘 할 일
- [ ] **[회신] 회식 일정 조율** → 9/8 kim@example.com, 9/14~9/18 중 가능한 날짜 회신
- [x] 이미 끝난 일 ✅ 2026-09-01
- [ ] 🔴 급한 일

## 대기 중
- [ ] 나중에 할 일
"""


def check(label: str, ok: bool, extra: str = "") -> None:
    if ok:
        print(f"  PASS  {label}")
    else:
        print(f"  FAIL  {label} {extra}")
        _failures.append(label)


def _fresh() -> Path:
    tmpdir = Path(tempfile.mkdtemp())
    # 실제 .backup/ 폴더가 테스트 백업으로 더럽혀지지 않도록 임시 폴더로 돌린다
    writer.BACKUP_DIR = tmpdir / ".backup"
    path = tmpdir / "Tasks.md"
    path.write_text(SAMPLE, encoding="utf-8")
    writer.WRITABLE["_test"] = path
    return path


def _line(path: Path, n: int) -> str:
    return path.read_text(encoding="utf-8").split("\n")[n - 1]


def test_complete() -> None:
    print("[완료 체크]")
    path = _fresh()
    target = 4  # 회식 일정 조율
    fp = parsers.line_fingerprint(_line(path, target))

    r = writer.set_done("_test", target, fp, True, TODAY)
    line = _line(path, target)
    check("체크됨", line.startswith("- [x]"), f"→ {line[:20]}")
    check("완료 날짜 붙음", "✅ 2026-09-09" in line, f"→ {line[-20:]}")
    check("할 일 문장 그대로", "9/14~9/18 중 가능한 날짜 회신" in line)
    check("메일 주소 보존", "kim@example.com" in line)
    check("백업 생성됨", (writer.BACKUP_DIR / r["backup"]).exists())

    # 다른 줄은 손대지 않았는지
    after = path.read_text(encoding="utf-8").split("\n")
    check("다른 줄 변경 없음", after[4] == "- [x] 이미 끝난 일 ✅ 2026-09-01"
          and after[5] == "- [ ] 🔴 급한 일"
          and after[8] == "- [ ] 나중에 할 일", f"→ {after[4]!r} / {after[8]!r}")
    check("줄 수 유지", len(after) == len(SAMPLE.split("\n")), f"→ {len(after)}")


def test_uncomplete() -> None:
    print("[체크 해제]")
    path = _fresh()
    target = 5  # 이미 끝난 일
    fp = parsers.line_fingerprint(_line(path, target))

    writer.set_done("_test", target, fp, False, TODAY)
    line = _line(path, target)
    check("체크 해제됨", line.startswith("- [ ]"), f"→ {line[:20]}")
    check("완료 날짜 제거됨", "✅" not in line, f"→ {line}")
    check("문장 보존", line.strip() == "- [ ] 이미 끝난 일", f"→ {line!r}")


def test_round_trip() -> None:
    print("[체크 → 해제 왕복]")
    path = _fresh()
    target = 4
    before = _line(path, target)

    fp = parsers.line_fingerprint(before)
    r = writer.set_done("_test", target, fp, True, TODAY)
    writer.set_done("_test", target, r["fp"], False, TODAY)

    check("원래 줄로 복귀", _line(path, target) == before, f"→ {_line(path, target)!r}")


def test_rejections() -> None:
    print("[안전 거부]")
    path = _fresh()
    target = 4
    fp = parsers.line_fingerprint(_line(path, target))

    def rejects(label: str, fn) -> None:
        snapshot = path.read_text(encoding="utf-8")
        try:
            fn()
            check(label, False, "→ 거부하지 않고 통과함")
        except writer.WriteRejected:
            check(label, path.read_text(encoding="utf-8") == snapshot, "→ 파일이 바뀜")

    rejects("허용 목록 밖 파일 거부",
            lambda: writer.set_done("secrets", target, fp, True, TODAY))
    rejects("범위 밖 줄번호 거부",
            lambda: writer.set_done("_test", 9999, fp, True, TODAY))
    rejects("할 일이 아닌 줄 거부",
            lambda: writer.set_done("_test", 1, fp, True, TODAY))
    rejects("지문 불일치 거부(외부에서 수정됨)",
            lambda: writer.set_done("_test", target, "0000000000000000", True, TODAY))

    # 외부에서 줄이 실제로 바뀐 상황 재현
    text = path.read_text(encoding="utf-8").split("\n")
    text[3] = "- [ ] 완전히 다른 내용으로 바뀐 줄"
    path.write_text("\n".join(text), encoding="utf-8")
    rejects("Obsidian 동시 편집 감지",
            lambda: writer.set_done("_test", target, fp, True, TODAY))


def test_idempotent() -> None:
    print("[중복 요청]")
    path = _fresh()
    target = 5  # 이미 완료 상태
    fp = parsers.line_fingerprint(_line(path, target))
    before = path.read_text(encoding="utf-8")

    r = writer.set_done("_test", target, fp, True, TODAY)
    check("이미 완료면 아무것도 안 함", r["changed"] is False)
    check("파일 그대로", path.read_text(encoding="utf-8") == before)


def test_real_files_readonly() -> None:
    print("[실제 파일 보호]")
    check("허용 목록은 2개뿐",
          set(k for k in writer.WRITABLE if not k.startswith("_")) == {"tasks", "actions"},
          f"→ {list(writer.WRITABLE)}")
    check("Tasks.md 경로 일치", writer.WRITABLE["tasks"] == parsers.TASKS_FILE)
    check("액션로그 경로 일치", writer.WRITABLE["actions"] == parsers.ACTION_LOG_FILE)


if __name__ == "__main__":
    test_complete()
    test_uncomplete()
    test_round_trip()
    test_rejections()
    test_idempotent()
    test_real_files_readonly()
    print()
    if _failures:
        print(f"실패 {len(_failures)}건: {_failures}")
        sys.exit(1)
    print("전체 통과")
