"""파서 검증 — 합성 샘플 + sample/ 가상 데이터 스모크 테스트.

실행: python test_parsers.py
"""

import datetime as _dt
import sys
import tempfile
import urllib.parse
from pathlib import Path

# Windows 한글 콘솔(cp949)에서도 이모지·한글 출력이 깨지지 않게
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "sample"))

import make_sample  # noqa: E402
import parsers  # noqa: E402

TODAY = _dt.date(2026, 9, 8)
_failures: list[str] = []


def check(label: str, ok: bool, extra: str = "") -> None:
    if ok:
        print(f"  PASS  {label}")
    else:
        print(f"  FAIL  {label} {extra}")
        _failures.append(label)


def _tmp(name: str, text: str) -> Path:
    path = Path(tempfile.gettempdir()) / name
    path.write_text(text, encoding="utf-8")
    return path


SAMPLE_TASKS = """---
type: resource
---

# 업무 할일

## 오늘 할 일
- [x] 이미 끝난 일 ✅ 2026-09-05
- [ ] 그냥 남은 일

## 📬 답장·액션 필요 (이메일)
- [ ] **🔴 [마감 9/9(수) 오전] 시스템 테스트 계획서 작성** → 9/7 kim@ex.com, 회신 필요
- [ ] **[F/U·보고] 신규 거래 건 확인** → 9/6 lee@example.com, 보고 필요
- [x] **[검토] 끝난 메일 건** → 8/27 park@example.com ✅ 2026-08-28

## 대기 중
- [ ] **[회의] 9/10(목) 영업회의 자료 준비**
- [ ] **🔴 [상사 지시 2026-08-07]** 회사 ERP 서버 장애 — 원인 분석 → 참고: [[지시사항]]
- [ ] **[제출] 마감 8/31 8월 월간 마감보고**
- [ ] **[옛날건] 마감 3/2 오래 전에 지난 항목**
- [ ]

## 사용 방법
- [ ] 이 항목은 안내문이므로 집계 제외
"""

SAMPLE_LOG = """---
type: summary
---

# 액션로그

## 추출 기준
- [ ] 이건 설명용이라 집계 제외

## 2026-09-08
- [ ] **[벤더대응] 파트너 프로그램 개편 대비 요건 확인**
      → 인증 유지 조건에 영향이 있어 사전 점검 필요.
      근거: https://example.com/a (2026-09-07 브리핑)
      근거: https://example.com/b (2026-09-08 브리핑)

- [x] **[역량준비] 이미 처리한 항목**
      → 완료됨.

## 2026-09-07
- [ ] **[발주대응] 공공 데이터센터 발주 흐름 영업팀 공유**
      → 파이프라인 점검 필요.
      근거: https://example.com/c (2026-09-07 브리핑)
"""

SAMPLE_BID = """---
type: summary
---

# 입찰공고 모니터링

| 공고번호 | 구분 | 공고명 | 공고기관 | 수요기관 | 게시일 | 마감일 | 추정가격 | 링크 |
|---|---|---|---|---|---|---|---|---|
| A1 | 용역 | 마감 지난 건 | 기관A | 수요A | 2026-08-20 | 2026-09-01 10:00 | 100 | [링크](https://example.com/bid/a1) |
| A2 | 공사 | 곧 마감 건 | 기관B | 수요B | 2026-09-02 | 2026-09-10 11:00 | 200 | [링크](https://example.com/bid/a2) |
| A3 | 용역 | 마감일 없는 건 | 기관C | 수요C | 2026-08-28 |  | 300 | [링크](https://example.com/bid/a3) |

## 발주계획 (예정, 아직 미공고)

| 발주계획번호 | 구분 | 사업명 | 발주기관 | 발주예정월 | 게시일시 | 발주금액 | 링크 |
|---|---|---|---|---|---|---|---|
| P1 | 용역 | 예정 사업 | 기관D | 2026-10 | 2026-09-07 15:43:58 | 500 | [링크](https://example.com/bid/p1) |
"""


def test_tasks() -> None:
    print("[Tasks.md 파서]")
    r = parsers.parse_tasks(TODAY, _tmp("dash_tasks.md", SAMPLE_TASKS))

    check("미완료 7건 집계", r["open_count"] == 7, f"→ {r['open_count']}")
    check("완료 2건 집계", r["done_count"] == 2, f"→ {r['done_count']}")
    check("최근 7일 완료 1건", r["done_this_week"] == 1, f"→ {r['done_this_week']}")
    check("빈 체크박스 제외", all(i["title"] for i in r["email"]))

    check("급한 일(🔴) 2건", len(r["urgent"]) == 2, f"→ {len(r['urgent'])}")
    tag_only = [i for i in r["urgent"] if i["title"].startswith("🔴 [상사 지시")]
    check(
        "제목이 분류 태그뿐이면 뒤 문장까지 붙임",
        bool(tag_only) and "ERP 서버 장애" in tag_only[0]["title"],
        f"→ {[i['title'] for i in r['urgent']]}",
    )
    check(
        "급한 일 제목에서 마크다운 제거",
        r["urgent"][0]["title"].endswith("시스템 테스트 계획서 작성"),
        f"→ {r['urgent'][0]['title']!r}",
    )

    deadlines = [i["deadline"] for i in r["upcoming"]]
    check(
        "마감일 오름차순 (9/9 → 9/10)",
        deadlines == [_dt.date(2026, 9, 9), _dt.date(2026, 9, 10)],
        f"→ {deadlines}",
    )
    check(
        "수신일(9/7·9/6)을 마감일로 오인하지 않음",
        all(d >= TODAY for d in deadlines),
        f"→ {deadlines}",
    )
    check("이메일 섹션 미완료 2건", len(r["email"]) == 2, f"→ {len(r['email'])}")

    overdue = [i["deadline"] for i in r["overdue"]]
    check("기한 지남 1건(8/31)", overdue == [_dt.date(2026, 8, 31)], f"→ {overdue}")
    check(
        "30일 넘게 지난 항목은 제외",
        all(i["title"] != "[옛날건] 마감 3/2 오래 전에 지난 항목" for i in r["overdue"]),
    )
    check(
        "이번 주 마감에는 지난 항목 없음",
        all(d >= TODAY for d in [i["deadline"] for i in r["upcoming"]]),
    )


SAMPLE_GROUPED = """## 📬 답장·액션 필요 (이메일)
### 🔴 내가 답할 것
- [ ] **[회신] 직접 답할 건** → 9/7 a@ex.com
### 🟡 결정·지시 필요
- [ ] **[지시] 팀원 판단 요청 건** → 9/7 b@ex.com
### ⚪ 지켜볼 것
- [ ] **[진행 확인] 팀원 진행 건** → 9/7 c@ex.com
- [ ] **[진행 확인] 팀원 진행 건 2** → 9/7 d@ex.com

## 🗄 이메일 보관 (대시보드 제외)
### 9/1 수신분
- [ ] **🔴 [마감 9/9(수)] 보관된 옛 건** → 9/1 e@ex.com
- [x] **[회신] 보관된 완료 건** → 9/1 f@ex.com ✅ 2026-09-07
"""


def test_email_groups() -> None:
    print("[이메일 3단 그룹·보관]")
    r = parsers.parse_tasks(TODAY, _tmp("dash_grouped.md", SAMPLE_GROUPED))
    g = r["email_groups"]
    check("🔴 1건", len(g["reply"]) == 1, f"→ {len(g['reply'])}")
    check("🟡 1건", len(g["decide"]) == 1, f"→ {len(g['decide'])}")
    check("⚪ 2건", len(g["watch"]) == 2, f"→ {len(g['watch'])}")
    check("보관 미완료는 급한 일·마감·미완료 집계 제외",
          not r["urgent"] and not r["upcoming"] and r["open_count"] == 4,
          f"→ urgent {len(r['urgent'])} / upcoming {len(r['upcoming'])} / open {r['open_count']}")
    check("보관 완료 건은 완료 집계에 포함", r["done_count"] == 1 and r["done_this_week"] == 1,
          f"→ {r['done_count']} / {r['done_this_week']}")


def test_action_log() -> None:
    print("[액션로그 파서]")
    r = parsers.parse_action_log(_tmp("dash_log.md", SAMPLE_LOG))

    check("미완료 2건만 수집", len(r) == 2, f"→ {len(r)}")
    check("설명 섹션 항목 제외", all(x["date"] for x in r))
    check("분류 추출", r[0]["category"] == "벤더대응", f"→ {r[0]['category']!r}")
    check("근거 URL 2건", len(r[0]["links"]) == 2, f"→ {r[0]['links']}")
    check("사유 추출", r[0]["reason"].startswith("인증 유지"), f"→ {r[0]['reason']!r}")
    check("최신 날짜 섹션이 먼저", r[0]["date"] == "2026-09-08", f"→ {r[0]['date']}")


def test_bids() -> None:
    print("[입찰공고 파서]")
    path = _tmp("dash_bid.md", SAMPLE_BID)
    r = parsers.parse_bids(TODAY, files=[("분야A", path)])

    titles = [n["title"] for n in r["notices"]]
    check("마감 지난 공고 제외", "마감 지난 건" not in titles, f"→ {titles}")
    check("마감 임박 건이 맨 앞", titles[0] == "곧 마감 건", f"→ {titles}")
    check("마감일 없는 건은 뒤로", titles[-1] == "마감일 없는 건", f"→ {titles}")
    check("링크 URL 추출", r["notices"][0]["url"] == "https://example.com/bid/a2")
    check("발주계획 1건", len(r["plans"]) == 1, f"→ {len(r['plans'])}")
    check("발주계획 사업명", r["plans"][0]["title"] == "예정 사업")


def _sample_dir(today: _dt.date) -> Path:
    """make_sample 로 today 기준 가상 데이터를 임시 폴더에 만든다."""
    d = Path(tempfile.mkdtemp())
    for name, text in make_sample.build(today).items():
        (d / name).write_text(text, encoding="utf-8")
    return d


def test_sample_files() -> None:
    print("[sample 가상 데이터 스모크]")
    d = _sample_dir(TODAY)
    t = parsers.parse_tasks(TODAY, d / "Tasks.md")
    a = parsers.parse_action_log(d / "action_log.md")
    b = parsers.parse_bids(TODAY, files=[("분야A", d / "bids_a.md"), ("분야B", d / "bids_b.md")])

    check("미완료 항목 존재", t["open_count"] > 0, f"→ {t['open_count']}")
    check("이메일 3단 그룹 분류됨 (그룹 없는 이메일 항목 없음)",
          sum(len(v) for v in t["email_groups"].values()) == len(t["email"]),
          f"→ {[i['title'] for i in t['email'] if not i['group']]}")
    check("이메일 액션 존재", len(t["email"]) > 0, f"→ {len(t['email'])}")
    check("긴급·이번 주 마감·기한 지남 모두 채워짐",
          t["urgent"] and t["upcoming"] and t["overdue"],
          f"→ {len(t['urgent'])}/{len(t['upcoming'])}/{len(t['overdue'])}")
    check("액션로그 항목 존재", len(a) > 0, f"→ {len(a)}")
    check("액션 제목이 '→' 앞에서 잘리지 않음", all(len(x["title"]) > 12 for x in a),
          f"→ {[x['title'] for x in a if len(x['title']) <= 12]}")
    check("입찰공고 또는 발주계획 존재", len(b["notices"]) + len(b["plans"]) > 0)
    check(
        "모든 마감일이 오늘 이후",
        all(n["deadline"] is None or n["deadline"] >= TODAY for n in b["notices"]),
    )

    print(f"        미완료 {t['open_count']} / 급한일 {len(t['urgent'])} / "
          f"주간마감 {len(t['upcoming'])} / 기한지남 {len(t['overdue'])} / 액션 {len(a)} / "
          f"공고 {len(b['notices'])} / 발주계획 {len(b['plans'])}")


TEAM_SAMPLE = """---
type: summary
---

# 팀원 일정 현황

갱신: 2026-09-08 08:00

## 팀원

김하늘, 이바다, 박구름

## 일정

| 날짜 | 팀원 | 일정 | 장소 | 구분 |
|---|---|---|---|---|
| 2026-09-08 | 이바다 | 고객사 정기점검 (09:30~18:00) | 고객사 | 공유 |
| 2026-09-08 | 전원 | 팀 Weekly Meeting | 회의실 | 공통 |
| 2026-09-11 | 박구름 | **제품 Workshop** · 종일 |  | 공유 |
| 2026-09-30 | 김하늘 | 먼 미래 일정 |  | 공유 |
"""


def test_team_schedule() -> None:
    print("[팀원 일정]")
    path = _tmp("team_sample.md", TEAM_SAMPLE)
    r = parsers.parse_team_schedule(TODAY, path)

    check("갱신일 인식", r["updated"].startswith("2026-09-08"), f"→ {r['updated']}")
    check("최신 스냅샷(stale 0일)", r["stale_days"] == 0, f"→ {r['stale_days']}")
    check("팀원 3명", r["roster"] == ["김하늘", "이바다", "박구름"], f"→ {r['roster']}")
    check("오늘 일정 2건", len(r["today"]) == 2, f"→ {len(r['today'])}")
    check("이번 주 3건(9/30 제외)", len(r["week"]) == 3, f"→ {len(r['week'])}")

    # 공통(전원 초대)은 가용 인력에서 빼지 않는다 — 이바다만 배정 불가
    check("가용 인력에서 공유일정자 제외", "이바다" not in r["available"], f"→ {r['available']}")
    check("공통 이벤트는 가용 인력 유지", {"김하늘", "박구름"} <= set(r["available"]),
          f"→ {r['available']}")

    weekly = [e for e in r["week"] if e["all_hands"]]
    check("'전원'이 팀원 전체로 확장", weekly and len(weekly[0]["members"]) == 3,
          f"→ {weekly[0]['members'] if weekly else None}")

    ws = [e for e in r["week"] if e["date"] == _dt.date(2026, 9, 11)]
    check("굵은 글씨 제거", ws and ws[0]["title"].startswith("제품 Workshop"),
          f"→ {ws[0]['title'] if ws else None}")

    missing = parsers.parse_team_schedule(TODAY, Path(tempfile.gettempdir()) / "없는파일.md")
    check("파일 없어도 안전하게 빈 결과", missing["missing"] and missing["available"] == [])


def test_team_schedule_sample() -> None:
    print("[sample 팀원 일정]")
    r = parsers.parse_team_schedule(TODAY, _sample_dir(TODAY) / "team_schedule.md")
    check("일정 파일 읽힘", not r["missing"])
    check("팀원 명단 파싱됨", len(r["roster"]) >= 3, f"→ {len(r['roster'])}명")
    check("오늘 일정 있음", len(r["today"]) > 0, f"→ {len(r['today'])}")
    print(f"        갱신 {r['updated']} / 오늘 {len(r['today'])}건 / "
          f"이번주 {len(r['week'])}건 / 가용 {len(r['available'])}명")


LINK_TASKS = """## 진행 중
### 시스템 고도화 → [[시스템고도화_프로젝트]]
- [ ] 소제목 문서를 물려받는 항목
- [ ] 자기 문서가 있는 항목 → [[백업솔루션|백업]]
- [ ] 없는 문서 → [[없는페이지_xyz]]

## 📬 답장·액션 필요 (이메일)
### 🔴 내가 답할 것
- [ ] **[회신] 시간 있는 메일** → 11/11 06:41 choi@example.com(최 팀장), 요청
- [ ] **[회신] 시간 없는 메일** → 9/7 kim@ex.com, 회신 필요
- [ ] **[회신] 정확한 링크 메일** → 11/12 15:00 a@b.com [메일](https://mail.google.com/mail/u/0/#all/19abc)
"""


def test_links() -> None:
    print("[메일·문서 링크]")
    # 사용자의 config.json 값과 무관하게 돌도록 테스트용 값으로 고정
    saved = (parsers.VAULT, parsers.GMAIL_ACCOUNT)
    parsers.VAULT, parsers.GMAIL_ACCOUNT = "test_vault", "me@example.com"
    parsers._DOC_INDEX.update(
        at=float("inf"),
        map={"시스템고도화_프로젝트": "Projects/시스템/시스템고도화_프로젝트", "백업솔루션": "Resources/백업솔루션"},
    )
    today = _dt.date(2026, 12, 7)
    r = parsers.parse_tasks(today, _tmp("links_tasks.md", LINK_TASKS))
    by = {i["title"]: i for i in r["email"]}
    allitems = {i["line"]: i for i in r["all"]}
    inherit, own, missing = allitems[3], allitems[4], allitems[5]
    want = "obsidian://open?vault=test_vault&file=" + urllib.parse.quote("Projects/시스템/시스템고도화_프로젝트", safe="")
    check("소제목 문서 상속", inherit["doc"] == want, inherit["doc"])
    check("항목 자기 문서 우선(별칭 무시)",
          own["doc"].endswith(urllib.parse.quote("Resources/백업솔루션", safe="")), own["doc"])
    check("없는 문서 → 소제목 문서로", missing["doc"] == inherit["doc"], missing["doc"])
    check("일반 항목은 메일 없음", inherit["mail"] is None)
    m1 = by["[회신] 시간 있는 메일"]["mail"]
    check("메일 검색 링크(보낸이·날짜 앞뒤 하루)",
          m1 == "https://mail.google.com/mail/u/?authuser=me%40example.com#search/"
                "from%3Achoi%40example.com%20after%3A2026%2F11%2F10%20before%3A2026%2F11%2F12", m1)
    m2 = by["[회신] 시간 없는 메일"]["mail"]
    check("시간 없는 메일도 검색", m2 is not None and "kim%40ex.com" in m2 and "after%3A2026%2F09%2F06" in m2, m2)
    m3 = by["[회신] 정확한 링크 메일"]["mail"]
    check("정확한 링크 우선", m3 == "https://mail.google.com/mail/u/0/#all/19abc", m3)
    check("이메일 항목 소제목 문서 없음", by["[회신] 시간 있는 메일"]["doc"] is None)
    parsers._DOC_INDEX.update(at=0.0, map={})
    parsers.VAULT, parsers.GMAIL_ACCOUNT = saved


if __name__ == "__main__":
    test_links()
    test_tasks()
    test_email_groups()
    test_action_log()
    test_bids()
    test_sample_files()
    test_team_schedule()
    test_team_schedule_sample()
    print()
    if _failures:
        print(f"실패 {len(_failures)}건: {_failures}")
        sys.exit(1)
    print("전체 통과")
