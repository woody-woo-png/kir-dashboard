// 실행: node --test kir/alerts.test.js
const test = require("node:test");
const assert = require("node:assert");
const { decideAlerts, freshState, summaryText } = require("./alerts.js");

const base = (over = {}) => ({
  ok: true, date: "2026-12-07", generated: "08:50",
  urgent: [], due_today: [], overdue: [], upcoming_count: 0,
  team_today: [], schedule_stale_days: 0, ...over,
});
const at = (h, m = 0, d = 7) => new Date(2026, 11, d, h, m);
const keys = (r) => r.alerts.map((a) => a.key);

test("첫 실행 → start 요약 1회, 기존 🔴는 신규 알림 아님", () => {
  const s = base({ urgent: [{ fp: "u1", title: "보고" }] });
  const r = decideAlerts(s, freshState(), at(8, 50));
  assert.deepStrictEqual(keys(r), ["start"]);
  const r2 = decideAlerts(s, r.state, at(9, 0));
  assert.ok(!keys(r2).includes("start"));
  assert.ok(!keys(r2).some((k) => k.startsWith("urgent:")));
});

test("새 🔴 등장 → urgent:fp, 두 번째 호출엔 없음", () => {
  let st = decideAlerts(base(), freshState(), at(8)).state;
  const s = base({ urgent: [{ fp: "u2", title: "긴급 지시" }] });
  const r = decideAlerts(s, st, at(8, 10));
  assert.deepStrictEqual(keys(r), ["urgent:u2"]);
  assert.deepStrictEqual(keys(decideAlerts(s, r.state, at(8, 20))), []);
});

test("오늘 마감 → 09시·14시 각 1번, 늦게 켜도 한 번만", () => {
  const s = base({ due_today: [{ fp: "d1", title: "ERP" }] });
  let st = decideAlerts(s, freshState(), at(8)).state;
  assert.deepStrictEqual(keys(decideAlerts(s, st, at(8, 30))), []);
  let r = decideAlerts(s, st, at(9, 5));
  assert.deepStrictEqual(keys(r), ["due:09"]);
  r = decideAlerts(s, r.state, at(14, 1));
  assert.deepStrictEqual(keys(r), ["due:14"]);
  const late = decideAlerts(s, decideAlerts(s, freshState(), at(15)).state, at(15, 10));
  assert.deepStrictEqual(keys(late), []); // 15시 시작: start 요약에 포함, 09·14 소진
});

test("기한 지남 → start 요약에 포함되면 따로 안 띄움", () => {
  const s = base({ overdue: [{ fp: "o1", title: "견적", deadline: "2026-12-05" }] });
  const r = decideAlerts(s, freshState(), at(9));
  assert.deepStrictEqual(keys(r), ["start"]);
  assert.match(r.alerts[0].text, /기한 지난 일 1건/);
  assert.deepStrictEqual(keys(decideAlerts(s, r.state, at(9, 10))), []);
});

test("팀 일정 30분 전 ~ 시작 사이 1번, 종일은 제외", () => {
  const s = base({ team_today: [
    { title: "Weekly (10:00~11:00)", start: "10:00", kind: "공통", members: [] },
    { title: "워크숍 · 종일", start: null, kind: "공유", members: [] },
  ] });
  const st = decideAlerts(s, freshState(), at(8)).state;
  assert.deepStrictEqual(keys(decideAlerts(s, st, at(9, 20))), []);
  const r = decideAlerts(s, st, at(9, 35));
  assert.deepStrictEqual(keys(r), ["team:Weekly (10:00~11:00)"]);
  assert.deepStrictEqual(keys(decideAlerts(s, r.state, at(9, 45))), []);
  assert.deepStrictEqual(keys(decideAlerts(s, st, at(10, 5))), []);
});

test("일정 파일 2일 초과 → stale 하루 1번", () => {
  const s = base({ schedule_stale_days: 3 });
  const st = decideAlerts(s, freshState(), at(8)).state;
  const r = decideAlerts(s, st, at(8, 10));
  assert.deepStrictEqual(keys(r), ["stale"]);
  assert.deepStrictEqual(keys(decideAlerts(s, r.state, at(8, 20))), []);
  assert.deepStrictEqual(keys(decideAlerts(base({ schedule_stale_days: 2 }), st, at(8, 10))), []);
});

test("데이터 오류 → error 하루 1번", () => {
  const bad = { ok: false, error: "boom" };
  const r = decideAlerts(bad, freshState(), at(8));
  assert.deepStrictEqual(keys(r), ["error"]);
  assert.deepStrictEqual(keys(decideAlerts(bad, r.state, at(8, 10))), []);
});

test("조용히 모드 → 알림 없음, 끝나면 다시", () => {
  const s = base({ schedule_stale_days: 5 });
  let st = decideAlerts(s, freshState(), at(8)).state;
  st = { ...st, sent: {}, quietUntil: at(9).getTime() };
  assert.deepStrictEqual(keys(decideAlerts(s, st, at(8, 30))), []);
  assert.deepStrictEqual(keys(decideAlerts(s, st, at(9, 1))), ["stale"]);
});

test("날짜 바뀌면 다시 알림, seenUrgent 유지", () => {
  const s = base({ schedule_stale_days: 3, urgent: [{ fp: "u1", title: "x" }] });
  let r = decideAlerts(s, freshState(), at(8));
  r = decideAlerts(s, r.state, at(8, 10)); // stale
  const next = decideAlerts({ ...s, date: "2026-12-08" }, r.state, at(8, 0, 8));
  assert.deepStrictEqual(keys(next), ["stale"]);
});

test("summaryText 요약 문구", () => {
  const t = summaryText(base({
    urgent: [{ fp: "u", title: "a" }], due_today: [{ fp: "d", title: "ERP" }],
    team_today: [{ title: "Weekly (10:00~11:00)", start: "10:00", kind: "공통", members: [] }],
  }));
  assert.match(t, /긴급건 1건/);
  assert.match(t, /오늘 마감 1건/);
  assert.match(t, /10:00 Weekly/);
});

test("summaryLines: 줄마다 열 주소, 여러 건이면 항목별 줄", () => {
  const { summaryLines } = require("./alerts.js");
  const lines = summaryLines(base({
    urgent: [{ fp: "u", title: "회신", url: "https://mail.google.com/a" }],
    due_today: [{ fp: "d1", title: "ERP", url: "obsidian://open?d1" }, { fp: "d2", title: "견적", url: null }],
  }));
  assert.deepStrictEqual(lines[0], { text: "🔴 긴급건 1건 — 회신", url: "https://mail.google.com/a" });
  assert.deepStrictEqual(lines[1], { text: "⏰ 오늘 마감 2건", url: null });
  assert.deepStrictEqual(lines[2], { text: "· ERP", url: "obsidian://open?d1" });
  assert.deepStrictEqual(lines[3], { text: "· 견적", url: null });
});

test("알림에도 lines + 주소 (새 🔴)", () => {
  const st = decideAlerts(base(), freshState(), at(8)).state;
  const r = decideAlerts(base({ urgent: [{ fp: "u9", title: "지시", url: "obsidian://open?u9" }] }), st, at(8, 10));
  assert.strictEqual(r.alerts[0].lines[1].url, "obsidian://open?u9");
  assert.strictEqual(r.alerts[0].text, r.alerts[0].lines.map((l) => l.text).join("\n"));
});

test("safeUrl: Gmail·Obsidian 주소만 허용", () => {
  const { safeUrl } = require("./alerts.js");
  assert.ok(safeUrl("https://mail.google.com/mail/u/?authuser=a%40b#search/x"));
  assert.ok(safeUrl("obsidian://open?vault=my_vault&file=a%2Fb"));
  assert.ok(!safeUrl('https://mail.google.com/x" & calc'));
  assert.ok(!safeUrl("https://evil.com/"));
  assert.ok(!safeUrl(null));
});

const AUTO_FAIL = { ran: 3, ok: 2, done: [], failed: [
  { key: "task:X:2026-12-07T09:10:01", title: "일일 할일 요약 실패", body: "결과 코드 1", log: String.raw`C:\h\daily_task_summary_1.log`, notify: true },
] };

test("자동화 실패 → 알림 1번, 로그 열기 줄, notify 전달", () => {
  const st = decideAlerts(base(), freshState(), at(8)).state;
  const r = decideAlerts(base({ automation: AUTO_FAIL }), st, at(9, 20));
  assert.deepStrictEqual(keys(r), ["task:X:2026-12-07T09:10:01"]);
  assert.strictEqual(r.alerts[0].notify, true);
  assert.strictEqual(r.alerts[0].lines[1].url, String.raw`C:\h\daily_task_summary_1.log`);
  assert.deepStrictEqual(keys(decideAlerts(base({ automation: AUTO_FAIL }), r.state, at(9, 30))), []);
});

test("시작 요약에 자동화 실패가 있으면 따로 안 띄움", () => {
  const r = decideAlerts(base({ automation: AUTO_FAIL }), freshState(), at(10));
  assert.deepStrictEqual(keys(r), ["start"]);
  assert.match(r.alerts[0].text, /일일 할일 요약 실패/);
  assert.deepStrictEqual(keys(decideAlerts(base({ automation: AUTO_FAIL }), r.state, at(10, 10))), []);
});

test("요약: 정상이면 N/M 정상 + 완료 항목", () => {
  const t = summaryText(base({ automation: { ran: 5, ok: 5, failed: [], done: ["주간 보고 자동 생성 완료"] } }));
  assert.match(t, /🤖 자동화 오늘 5\/5 정상/);
  assert.match(t, /✅ 주간 보고 자동 생성 완료/);
  assert.doesNotMatch(summaryText(base()), /자동화/);
});

test("safeUrl: 로그 파일 경로 허용, 위험 문자 거부", () => {
  const { safeUrl } = require("./alerts.js");
  assert.ok(safeUrl(String.raw`C:\Users\me\kir-dashboard\logs\auto_ingest.log`));
  assert.ok(!safeUrl(String.raw`C:\x\a.log" & calc`));
  assert.ok(!safeUrl(String.raw`C:\x\a.exe`));
});
