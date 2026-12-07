// 키르 알림 판정 — 순수 함수. 브라우저(전역)와 node(테스트) 양쪽에서 쓴다.
(function (root) {
  function freshState() {
    return { day: "", sent: {}, seenUrgent: [], started: false, quietUntil: 0 };
  }

  function ymd(d) {
    const p = (n) => String(n).padStart(2, "0");
    return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
  }

  function cut(t, n = 28) {
    return t.length > n ? t.slice(0, n) + "…" : t;
  }

  // 누르면 열 주소 — Gmail·Obsidian 만, 따옴표·공백 없는 것만 (cmd 로 넘기므로)
  // + 자동화 로그 파일(C:\...\*.log, 메모장으로 열기)
  function safeUrl(u) {
    return typeof u === "string" && (
      /^(https:\/\/mail\.google\.com\/|obsidian:\/\/open\?)[^\s"'<>^&|]*(&[^\s"'<>^&|]+)*$/.test(u) ||
      /^[A-Za-z]:\\[^"'<>^&|%*?\r\n]+\.log$/.test(u)
    );
  }
  const isLog = (u) => typeof u === "string" && /\.log$/.test(u);

  const L = (text, url = null) => ({ text, url: url || null });

  // 1건이면 한 줄, 여러 건이면 머리줄 + 항목별 줄(최대 3)
  function group(head, items) {
    if (!items.length) return [];
    if (items.length === 1) return [L(`${head} 1건 — ${cut(items[0].title)}`, items[0].url)];
    const out = [L(`${head} ${items.length}건`), ...items.slice(0, 3).map((i) => L("· " + cut(i.title, 32), i.url))];
    if (items.length > 3) out.push(L(`· 외 ${items.length - 3}건`));
    return out;
  }

  function summaryLines(s) {
    if (!s || !s.ok) return [L("데이터를 못 읽었어요 😿")];
    const lines = [...group("🔴 긴급건", s.urgent), ...group("⏰ 오늘 마감", s.due_today), ...group("⚠️ 기한 지난 일", s.overdue)];
    for (const e of s.team_today) {
      lines.push(L(`👥 ${e.start ? e.start + " " : ""}${cut(e.title.replace(/\s*\(\d{1,2}:\d{2}.*?\)\s*/, " ").replace(/\s*·\s*종일/, " (종일)").trim())}`));
    }
    if (!lines.length) lines.push(L("오늘은 챙길 일이 없어요 😺"));
    if (s.upcoming_count) lines.push(L(`이번 주 마감 ${s.upcoming_count}건`));
    // 자동화: 실패가 있으면 실패만(누르면 로그), 없으면 "N/M 정상" + 완료된 산출물
    const a = s.automation;
    if (a) {
      if (a.failed && a.failed.length) lines.push(...group("🤖 자동화 실패", a.failed.map((f) => ({ title: f.title, url: f.log }))));
      else if (a.ran) lines.push(L(`🤖 자동화 오늘 ${a.ok}/${a.ran} 정상`));
      for (const d of (a.done || []).slice(0, 2)) lines.push(L(`✅ ${cut(d, 30)}`));
    }
    return lines;
  }

  function summaryText(s) {
    return summaryLines(s).map((l) => l.text).join("\n");
  }

  function minutesOf(hhmm) {
    const [h, m] = hhmm.split(":").map(Number);
    return h * 60 + m;
  }

  function decideAlerts(summary, prev, now) {
    const state = {
      ...freshState(), ...prev,
      sent: { ...((prev && prev.sent) || {}) },
      seenUrgent: [...((prev && prev.seenUrgent) || [])],
    };
    const day = summary && summary.ok ? summary.date : ymd(now);
    if (state.day !== day) {
      state.day = day;
      state.sent = {};
    }
    const alerts = [];
    if (now.getTime() < state.quietUntil) return { alerts, state };

    // lines: [{text, url}] — 말풍선에서 줄을 누르면 url 을 연다. text 는 Windows 알림용.
    // notify=false: Windows 알림은 이미 다른 곳(자동화 스크립트)에서 띄움 → 말풍선만
    const make = (key, lines, notify = true) => {
      if (typeof lines === "string") lines = lines.split("\n").map((t) => L(t));
      return { key, lines, text: lines.map((l) => l.text).join("\n"), notify };
    };
    const fire = (key, lines, notify = true) => {
      if (state.sent[key]) return;
      state.sent[key] = true;
      alerts.push(make(key, lines, notify));
    };
    const autoFails = (summary && summary.automation && summary.automation.failed) || [];

    if (!summary || !summary.ok) {
      fire("error", "데이터를 못 읽었어요. 대시보드 폴더를 확인해 주세요.");
      return { alerts, state };
    }

    const nowMin = now.getHours() * 60 + now.getMinutes();

    // 앱 시작: 요약 1회. 지금 보이는 것들은 요약에 담겼으니 소진 처리.
    if (!state.started) {
      state.started = true;
      state.seenUrgent = summary.urgent.map((u) => u.fp);
      state.sent.overdue = true;
      if (nowMin >= 9 * 60) state.sent["due:09"] = true;
      if (nowMin >= 14 * 60) state.sent["due:14"] = true;
      for (const f of autoFails) state.sent[f.key] = true;
      alerts.push(make("start", summaryLines(summary)));
      return { alerts, state };
    }

    for (const u of summary.urgent) {
      if (state.seenUrgent.includes(u.fp)) continue;
      state.seenUrgent.push(u.fp);
      fire(`urgent:${u.fp}`, [L("🔴 긴급건이 생겼어요!"), L(cut(u.title, 60), u.url)]);
    }

    if (summary.due_today.length) {
      const slot = nowMin >= 14 * 60 ? "14" : nowMin >= 9 * 60 ? "09" : null;
      if (slot === "14") state.sent["due:09"] = true;
      if (slot) {
        fire(`due:${slot}`, [
          L(`⏰ 오늘 마감 ${summary.due_today.length}건`),
          ...summary.due_today.map((d) => L("· " + cut(d.title, 40), d.url)),
        ]);
      }
    }

    if (summary.overdue.length && nowMin >= 9 * 60) {
      fire("overdue", [L(`⚠️ 기한 지난 일 ${summary.overdue.length}건 — ${cut(summary.overdue[0].title, 40)}`, summary.overdue[0].url)]);
    }

    for (const e of summary.team_today) {
      if (!e.start) continue;
      const left = minutesOf(e.start) - nowMin;
      if (left > 0 && left <= 30) fire(`team:${e.title}`, `👥 ${left}분 뒤: ${cut(e.title, 50)}`);
    }

    for (const f of autoFails) {
      fire(f.key, [L(`🤖 ${f.title}`), L(f.log ? `${f.body || "로그 확인"} — 누르면 로그` : f.body || "", f.log)], f.notify !== false);
    }

    if (summary.schedule_stale_days > 2) {
      fire("stale", `🗓 팀원 일정 파일이 ${summary.schedule_stale_days}일째 갱신되지 않았어요.`);
    }

    return { alerts, state };
  }

  const api = { decideAlerts, freshState, summaryText, summaryLines, safeUrl, isLog };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.KirAlerts = api;
})(this);
