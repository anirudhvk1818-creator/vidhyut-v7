# VIDHYUT V6 — fixes + Self-Repair (Dev Agent) guide

## 1. Jo error aa raha tha
`⚠ name 'v6_create_workflow' is not defined` — har message par aata tha.

**Wajah:** `core/v6/tools.py` ki `all_tools()` list mein `v6_create_workflow` aur `v6_run_workflow` likhe the,
par ye functions kabhi bane hi nahi the. Gemini chat banate waqt `all_tools()` chalta hai, isliye pehle hi
message par crash.

**Fix:** dono tools ab bane hue hain (`core/v6/tools.py`). Saath mein saare V6 tools mein description (docstring) joda gaya.

## 2. Baaki bugs jo mile aur fix hue
| # | Bug | Fix |
|---|-----|-----|
| 1 | Self-repair scanner "undefined name" (NameError wale bugs) pakadta hi nahi tha | `core/dev_agent/scanner.py` mein `E-UNDEFINED-NAME` check |
| 2 | Chat ke andar code-bug (NameError/TypeError...) log mein traceback ke bina jata tha, isliye `dev_last_error` use nahi dekh sakta tha | `core/gemini_engine.py` ab full traceback `vidhyut.log` mein likhta hai |
| 3 | V6 CONTROL tab kholne par navigation mein "MORE" highlight hota tha | `_current_nav_id` fix |
| 4 | V6 dashboard har 5 sec GUI thread par network check + CPU sampling karta tha (app atak sakti thi, offline mein 2–3 sec) | Background thread, aur sirf tab visible ho tab refresh |
| 5 | Module registry aur AI system-prompt mein literal `\n` text dikhta tha | `registry.py`, `gemini_engine.py` |
| 6 | System prompt mein self-update rollback "30 seconds" likha tha, asli code 90 seconds | prompt theek kiya |
| 7 | Minimized hone par floating "V" dock band hone par bhi process zinda rakh sakta tha | `closeEvent` mein close |
| 8 | Floating assistant "Analyzing…" par atak sakta tha jab pichla reply chal raha ho | guard joda |
| 9 | Top navigation chhoti screen (1366px laptop) par kat jata tha | nav compact, min width 1280 |
| 10 | Koi test `all_tools()` ko check nahi karta tha | `tests/test_tool_registry.py` (145 tools, unique, documented, Gemini-schema valid) |

## 3. Naya: TERMINAL tab (CMD jaisa)
Top bar mein **TERMINAL**. Chat mein bhi bol sakte ho: "terminal kholo" / "cmd kholo".
- Normal CMD commands: `dir`, `python x.py`, `pip install ...`, `git status`, `ping ...`
- `cd`, `cd ..`, `cd /d D:\folder`, `D:` — folder session mein yaad rehta hai
- **Environment:** `set` / `env` (variables list; KEY/TOKEN/SECRET/PASSWORD wale values `********` se chhupe),
  `set NAME=value` (is session ke liye), `set NAME=` (hatao)
- Program chal raha ho to jo type karoge wo uske input mein jayega (`input()` wale scripts)
- **STOP** button / `Ctrl+C` = program band; `Ctrl+L` / **CLEAR** = screen saaf; `↑ ↓` = history; `help`
- Safety: sirf **tum** type karke chalate ho. Ye Gemini/chat tools mein **nahi** hai, AI isse shell command nahi chala sakta.

## 4. SELF-REPAIR kaise use karein (DEV AGENT tab)
Self-repair = **Dev Agent**. Ye sirf *workspace folder* ke andar kaam karta hai.

**Step 1 — Workspace set karo:** DEV AGENT → `CHANGE …` → apna **VIDHYUT_V6** folder chuno (jisme `main.py`, `core/`, `ui/` hain).
**Step 2 — SCAN:** syntax errors + (ab) undefined names + common bugs dikhata hai, error ke aas-paas ka code bhi.
**Step 3 — Fix:**
- `AUTO-FIX` sirf *safe, mechanical* cleanups karta hai (bare `except:`, `== None`) aur bacha hua error list deta hai. Ye logic bugs khud nahi sudharta.
- Asli fix ke liye CONSOLE chat mein bolo: *"dev_scan_project chalao aur jo errors milen unhe fix karo"* ya *"dev_last_error dekh kar bug fix karo"*.
  AI `dev_replace_in_file(..., fix_error=true)` se fix karta hai. Har change: **backup → syntax check → tests → git commit**, fail hua to **auto rollback**.
**Step 4 — Rollback:** neeche BACKUPS list se backup chuno → `ROLLBACK SELECTED`.
**Step 5 — Restart:** `python main.py` dobara chalao (ya packaged EXE ho to `BUILD SELF-UPDATE`).

**Dhyan rakho**
- ⚠ **Catch-22:** agar chat khud toot gayi ho (jaise abhi), AI fix nahi kar sakta. Tab Dev tab ke `SCAN` / `RUN TESTS` buttons (ye chat ke bina chalte hain) se error dekho. Is version mein scanner ye wala bug pakad leta hai.
- Core files (`main.py`, `core/gemini_engine.py`, `tools/registry.py`, `core/dev_agent/*`, `core/config.py` ...) ko edit karne se pehle **hamesha approval dialog** aata hai.
- Teen checkbox: errors bina pooche fix / change ke baad tests / local git history.
- Secrets (`.env`, API keys, tokens) kabhi padhe ya badle nahi jate.
- `BUILD SELF-UPDATE` sirf Windows par, packaged EXE se, aur install folder ka naam `Vidhyut` ho tab chalta hai.

## 5. Kya test hua / kya nahi
Hua (Linux, offscreen): 54 unit tests pass; poori app start; har tab khula; chat session 145 tools ke saath bana;
workflow create+run; terminal (commands, cd, env, set, secret masking, STOP, stdin input).
**Windows par aap check karo:** `cmd.exe` output/encoding, microphone/voice, Gmail OAuth, PyInstaller self-update swap, volume control.
