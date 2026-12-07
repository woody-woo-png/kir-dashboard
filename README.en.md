[한국어](README.md) | **English**

# Kir Dashboard — Markdown To-Do Dashboard + Desktop Cat Notifier

A personal work dashboard for Claude Code users.
It reads the to-dos in your markdown files (`Tasks.md` and friends), shows them on **a single-screen dashboard**,
and **Kir**, a cat sitting in the corner of your desktop, pops up speech bubbles for urgent items, today's deadlines and team schedules.

- Runs only on your own PC (`127.0.0.1` only, no external server)
- Python standard library only (nothing to install)
- Out of the box it runs on the **fictional sample data** in `sample/`

> **Language note**
> The UI and the markdown keywords it parses are **Korean**: it was built around a Korean-language workflow.
> You can still use it as-is by writing the few keywords listed in [Markdown format](#markdown-format) (e.g. `마감 12/9` = "due 12/9"); everything else in your notes can be in any language.
> English UI / English keywords are not supported yet — issues and PRs are welcome.

> **Who is it for?**
> It assumes Claude Code fills your to-do list as markdown (mail triage, meeting notes, etc.).
> Hand-written `Tasks.md` works too, but it shines alongside Claude Code.
> The Kir notifier widget uses the **artifact feature of the Claude desktop app** (install as app, notifications, tray).

**Live demo (fictional data, Korean UI):** https://woody-woo-png.github.io/kir-dashboard/

## What's on the screen

| Card | Contents |
|---|---|
| 🔴 Urgent | Open items marked 🔴 |
| 📅 Due this week / ⏰ Overdue | Finds dates like `마감 12/9` or `12/10(수)` and sorts by them |
| 📬 Replies & actions (email) | 🔴 I must reply / 🟡 needs a decision / ⚪ just watching |
| 👥 Team schedule | Who is out of office or in training today, who is available |
| 🏷 Procurement plans · 📰 Action log | Tables and checklists from monitoring markdown files |

Clicking an item's checkbox turns `- [ ]` into `- [x] … ✅ date` in the original `Tasks.md`.
The ✉ Mail / 📄 Doc buttons jump straight to a Gmail search or the Obsidian note.

## Quick start

```
git clone https://github.com/woody-woo-png/kir-dashboard.git
cd kir-dashboard
python sample/make_sample.py      # regenerate sample data relative to today (optional)
python server.py                  # opens http://127.0.0.1:5000 in your browser
```

On Windows you can also double-click `대시보드_실행.bat` ("run dashboard"). Requires Python 3.10+.

## Using your own data

1. Copy `config.example.json` to `config.json` (`config.json` is git-ignored).
2. Edit the values for your setup.

| Key | Meaning |
|---|---|
| `data_root` | Folder holding your markdown files (absolute, or relative to this folder) |
| `files.tasks` etc. | File names inside `data_root` |
| `files.bids` | Tender-monitoring files (`channel` is the label shown on screen) |
| `vault_name` | Obsidian vault name (for the 📄 Doc button) |
| `gmail_account` | Gmail account the ✉ Mail button opens |
| `dashboard_port` | Dashboard port (default 5000) |
| `automation.tasks` | Windows scheduled tasks Kir watches → [display name, log file pattern] |

## Markdown format

Follow the examples in `sample/`. The parser looks for these exact Korean keywords:

| Write this | Meaning |
|---|---|
| `## 📬 답장·액션 필요 (이메일)` | Section heading for the email card ("Replies & actions needed (email)") |
| `### 🔴 …` / `### 🟡 …` / `### ⚪ …` | Email groups: reply / decide / watch (only the emoji matters) |
| `## 🗄 이메일 보관 (대시보드 제외)` | Archive section, hidden from the dashboard ("email archive (excluded)") |
| `마감 12/9` or `마감 2026-12-09` | Due date ("마감" = "due") |
| `**Kickoff 12/10(수)**` | Scheduled date with weekday, **inside the bold title** — `월화수목금토일` = Mon–Sun |
| `**bold text**` | Item title |
| `🔴` anywhere in the item | Urgent |
| `→ 12/6 09:12 sender@example.com` | ✉ button searches Gmail for that mail |
| `[[Note name]]` | 📄 button opens the note in Obsidian |

```markdown
## 📬 답장·액션 필요 (이메일)
### 🔴 Must reply
- [ ] **🔴 [Reply] Confirm quote terms** → 12/6 09:12 buyer@example.com, reply today
## Waiting
- [ ] **[Submit] Monthly report** 마감 12/10
```

## Kir notifier (the desktop cat)

`kir/index.html` is an artifact you **install as an app** from the Claude desktop app.

0. (Optional) Replace `kir/kir.png` with your own character. A transparent, portrait PNG (about 254×392) fits best.
1. Set `DIR` near the top of `kir/index.html` to the full path of this folder (double the backslashes: `C:\\Users\\me\\kir-dashboard`).
2. In the Claude desktop app, upload the contents of `kir/` as an artifact and click "Install as app".
3. Grant the permissions (file read, desktop display, notifications, tray); it runs `python kir_data.py` every 10 minutes to decide what to tell you.

| Action | Result |
|---|---|
| Click | Today's summary bubble (click an underlined line to open the mail/doc) |
| Double-click | Open the dashboard |
| Drag | Move Kir |
| Tray menu | Show summary · Quiet for 1 hour · Check now |

Alert rules: one summary at start → immediately when a new 🔴 appears → today's deadlines at 09:00 and 14:00 → 30 minutes before a team event → when an automation job fails.

For failure alerts, have your automation scripts append one line per event to `logs/kir_events.jsonl`:

```json
{"id": "a1", "time": "2026-12-07T09:31:00", "level": "fail", "source": "Kir_DailySummary", "title": "Daily summary failed", "body": "Check the log", "log": "C:\\path\\to\\daily_summary_1.log"}
```

## Auto-start at logon (Windows)

Right-click `자동시작_등록.ps1` ("register auto-start") → "Run with PowerShell". No admin rights needed.

- 30 s after logon: starts the dashboard server with no window
- 45 s after logon: opens dashboard + Gmail + Google Calendar in one window (`아침_열기.ps1`, "morning open")
- Creates 2 desktop shortcuts

## Safety

- **127.0.0.1 only** — other PCs on the same network cannot connect
- **One-time token + Origin check** — blocks other websites from sending check requests through your browser (CSRF)
- **Writes only checkmarks** — changes only checkboxes and done-dates in 2 allowed files (Tasks.md, action log)
- **Fingerprint check** — refuses to write if that line changed elsewhere (e.g. in Obsidian) after the page loaded
- **Backup + atomic replace** — keeps the original in `.backup/`, writes to a temp file, then swaps it in
- **Restricted links in Kir** — opens only Gmail and Obsidian URLs and `.log` files

## Building the demo site

```
python demo/build_demo.py     # static HTML into site/ (fictional data, works without a server)
```

Upload `site/` as-is to Cloudflare Pages, GitHub Pages, etc.

## Tests

```
python test_parsers.py
python test_writer.py
python test_kir_data.py
node --test kir/alerts.test.js
```

## Layout

```
server.py         dashboard web server (UI)
parsers.py        markdown reader
writer.py         checkbox writer (the only module that modifies files)
config.py         settings loader
kir_data.py       summary JSON for Kir
kir/              Kir notifier widget (index.html · alerts.js · kir.png)
sample/           fictional data + generator
```

## License

MIT — free to use, modify and distribute. See [LICENSE](LICENSE).
