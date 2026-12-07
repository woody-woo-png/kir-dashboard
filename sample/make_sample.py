"""가상 데이터 만들기 — 오늘 날짜 기준으로 sample/*.md 를 다시 쓴다.

실행: python sample/make_sample.py
날짜가 오늘 기준이라 언제 실행해도 '이번 주 마감·오늘 일정'이 채워진 화면을 볼 수 있다.
모든 이름·메일·회사는 지어낸 것이다.
"""

from __future__ import annotations

import datetime as _dt
from pathlib import Path

HERE = Path(__file__).resolve().parent


def md(d: _dt.date) -> str:
    return f"{d.month}/{d.day}"


def wd(d: _dt.date) -> str:
    return f"{d.month}/{d.day}({'월화수목금토일'[d.weekday()]})"


def build(today: _dt.date) -> dict[str, str]:
    t = lambda n: today + _dt.timedelta(days=n)  # noqa: E731
    month = lambda n: (today.replace(day=1) + _dt.timedelta(days=32 * n)).strftime("%Y-%m")  # noqa: E731

    tasks = f"""---
type: tasks
---

# 할 일

## 사용 방법
- [ ] 이 섹션은 안내문이라 대시보드에 나오지 않습니다

## 오늘 할 일
- [ ] **🔴 [마감 {md(today)}] 분기 실적 요약 자료 제출** → 참고: [[분기실적_정리]]
- [ ] **[준비] {wd(t(2))} 고객 미팅 자료 준비**
- [ ] **[검토] 신규 장비 도입 검토서 의견** 마감 {md(t(4))}
- [x] **[정리] 지난주 회의록 공유** ✅ {t(-1).isoformat()}

## 📬 답장·액션 필요 (이메일)
### 🔴 내가 답할 것
- [ ] **🔴 [회신] 견적 조건 확인 요청** → {md(t(-1))} 09:12 buyer@example.com, 오늘 중 회신 요청
- [ ] **[회신] 교육 일정 참석 여부** → {md(t(-2))} hr@example.com, 마감 {md(t(1))}
### 🟡 결정·지시 필요
- [ ] **[지시] 장애 대응 담당자 배정** → {md(t(-1))} support@example.com
### ⚪ 지켜볼 것
- [ ] **[진행 확인] 파트너사 납품 일정** → {md(t(-3))} partner@example.com
- [ ] **[진행 확인] 라이선스 갱신 진행 상황** → {md(t(-4))} vendor@example.com

## 대기 중
- [ ] **[제출] 마감 {md(t(-2))} 월간 활동 보고**
- [ ] **[계획] 다음 분기 교육 계획 수립**

## 🗄 이메일 보관 (대시보드 제외)
- [ ] **[회신] 오래된 문의 건** → {md(t(-20))} old@example.com
"""

    action_log = f"""---
type: log
---

# 액션로그

## {today.isoformat()}
- [ ] **[시장동향] 클라우드 요금 정책 변경 영향 확인**
      → 다음 분기 비용 계획에 반영할지 판단 필요.
      근거: https://example.com/news/1 ({today.isoformat()} 브리핑)
- [x] **[정리] 이미 처리한 항목**
      → 완료.

## {t(-1).isoformat()}
- [ ] **[역량준비] 신규 보안 인증 요건 정리 후 팀 공유**
      → 인증 일정 확인 필요.
      근거: https://example.com/news/2 ({t(-1).isoformat()} 브리핑)
      근거: https://example.com/news/3 ({t(-1).isoformat()} 브리핑)
"""

    def bids(name: str, a: str, b: str) -> str:
        return f"""---
type: monitoring
---

# 입찰공고 모니터링 — {name}

| 공고번호 | 구분 | 공고명 | 공고기관 | 수요기관 | 게시일 | 마감일 | 추정가격 | 링크 |
|---|---|---|---|---|---|---|---|---|
| S-001 | 용역 | {a} | 가상기관 | 가상수요처 | {t(-5).isoformat()} | {t(3).isoformat()} 10:00 | 150000000 | [링크](https://example.com/bid/1) |
| S-002 | 물품 | 지난 공고 예시 | 가상기관 | 가상수요처 | {t(-30).isoformat()} | {t(-2).isoformat()} 10:00 | 30000000 | [링크](https://example.com/bid/2) |

## 발주계획 (예정, 아직 미공고)

| 발주계획번호 | 구분 | 사업명 | 발주기관 | 발주예정월 | 게시일시 | 발주금액 | 링크 |
|---|---|---|---|---|---|---|---|
| P-001 | 용역 | {b} | 가상기관 | {month(1)} | {t(-3).isoformat()} 10:00:00 | 420000000 | [링크](https://example.com/plan/1) |
"""

    team = f"""---
type: schedule
---

# 팀원 일정 현황

갱신: {today.isoformat()} 08:00

## 팀원

김하늘, 이바다, 박구름, 최별, 정나무

## 일정

| 날짜 | 팀원 | 일정 | 장소 | 구분 |
|---|---|---|---|---|
| {today.isoformat()} | 전원 | 팀 주간 회의 (10:00~11:00) | 회의실 | 공통 |
| {today.isoformat()} | 이바다 | 고객사 정기 점검 (13:00~18:00) | 고객사 | 공유 |
| {t(1).isoformat()} | 박구름 | **제품 교육** · 종일 | 교육장 | 공유 |
| {t(3).isoformat()} | 최별 | 연차 |  | 개인 |
"""

    return {
        "Tasks.md": tasks,
        "action_log.md": action_log,
        "bids_a.md": bids("분야A", "업무 시스템 고도화 사업", "데이터 플랫폼 구축"),
        "bids_b.md": bids("분야B", "네트워크 장비 교체", "보안 관제 체계 개선"),
        "team_schedule.md": team,
    }


def main(today: _dt.date | None = None) -> None:
    for name, text in build(today or _dt.date.today()).items():
        (HERE / name).write_text(text, encoding="utf-8")
        print(f"작성: sample/{name}")


if __name__ == "__main__":
    main()
