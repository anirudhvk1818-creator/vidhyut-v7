"""Live cricket + football scores (ESPN public feeds) shared by the dashboard and the assistant tools.

Fixes over the old version:
* asks ESPN for a date RANGE (yesterday..tomorrow) so today's matches in IST are never missed,
* shows times in IST, separates LIVE / TODAY / NEXT,
* adds La Liga, covers Premier League, UEFA (CL/EL/ECL) and Saudi Pro League,
* cricket reads several feeds (all leagues, not only one tournament),
* if every feed fails, falls back to Gemini + Google Search so the panel is never empty.
* v3.7: INTERNATIONAL matches - cricket (national teams / ICC / tours) and football (World Cup, qualifiers,
  Nations League, Euro, Copa America, friendlies ...). Events carry e["intl"] = True/False.
"""
import html
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import requests

try:
    from zoneinfo import ZoneInfo
    IST = ZoneInfo("Asia/Kolkata")
except Exception:
    IST = timezone(timedelta(hours=5, minutes=30), name="IST")

UA = {"User-Agent": "Mozilla/5.0 VIDHYUT/3.4"}
SITE = "https://site.api.espn.com/apis/site/v2/sports"
FOOTBALL_LEAGUES = [
    ("eng.1", "PREMIER LEAGUE"),
    ("esp.1", "LA LIGA"),
    ("uefa.champions", "UEFA CHAMPIONS LEAGUE"),
    ("uefa.europa", "UEFA EUROPA LEAGUE"),
    ("uefa.europa.conf", "UEFA CONFERENCE LEAGUE"),
    ("ksa.1", "SAUDI PRO LEAGUE"),
]
# International football (national teams). A slug ESPN does not know simply returns nothing and is skipped.
INTL_FOOTBALL_LEAGUES = [
    ("fifa.world", "FIFA WORLD CUP"),
    ("fifa.friendly", "INTERNATIONAL FRIENDLY"),
    ("uefa.nations", "UEFA NATIONS LEAGUE"),
    ("uefa.euro", "UEFA EURO"),
    ("uefa.euroq", "EURO QUALIFIERS"),
    ("conmebol.america", "COPA AMERICA"),
    ("caf.nations", "AFRICA CUP OF NATIONS"),
    ("afc.asian.cup", "AFC ASIAN CUP"),
    ("concacaf.gold", "CONCACAF GOLD CUP"),
    ("concacaf.nations.league", "CONCACAF NATIONS LEAGUE"),
    ("fifa.worldq.uefa", "WC QUALIFIERS · EUROPE"),
    ("fifa.worldq.conmebol", "WC QUALIFIERS · S. AMERICA"),
    ("fifa.worldq.afc", "WC QUALIFIERS · ASIA"),
    ("fifa.worldq.caf", "WC QUALIFIERS · AFRICA"),
    ("fifa.worldq.concacaf", "WC QUALIFIERS · CONCACAF"),
]
# National cricket teams (used to recognise international matches in the all-cricket feeds).
CRICKET_NATIONS = {
    "india", "australia", "england", "pakistan", "south africa", "new zealand", "sri lanka", "bangladesh",
    "west indies", "afghanistan", "zimbabwe", "ireland", "netherlands", "scotland", "nepal", "oman", "uae",
    "united arab emirates", "usa", "united states", "united states of america", "canada", "namibia", "papua new guinea",
    "png", "kenya", "uganda", "hong kong", "singapore", "malaysia", "italy", "germany", "denmark", "jersey",
    "bermuda", "tanzania", "nigeria", "qatar", "kuwait", "saudi arabia", "bahrain", "thailand", "japan",
    "ind", "aus", "eng", "pak", "rsa", "sa", "nz", "sl", "ban", "wi", "afg", "zim", "ire", "ned", "sco", "nep",
}
CRICKET_INTL_WORDS = ("INTERNATIONAL", "T20I", "ODI", " TEST", "TEST ", "ICC", "WORLD CUP", "ASIA CUP", "TRI-SERIES",
                      "TRI-NATION", "TOUR OF", "CHAMPIONS TROPHY", "WORLD TEST")
CRICKET_FEEDS = [
    "https://site.web.api.espn.com/apis/personalized/v2/scoreboard/header?sport=cricket&lang=en&region=in&tz=Asia%2FKolkata",
    f"{SITE}/cricket/scoreboard",
    f"{SITE}/cricket/8048/scoreboard",
]

_cache = {}
_lock = threading.Lock()
TTL = 25


def _get(url, params=None):
    key = url + repr(sorted((params or {}).items()))
    with _lock:
        hit = _cache.get(key)
        if hit and time.time() - hit[0] < TTL:
            return hit[1]
    r = requests.get(url, params=params, timeout=12, headers=UA)
    r.raise_for_status()
    data = r.json()
    with _lock:
        _cache[key] = (time.time(), data)
    return data


def _parse_time(s):
    if not s:
        return None
    s = s.replace("Z", "+00:00")
    if re.search(r"T\d\d:\d\d\+", s):          # '2026-11-27T19:45+00:00' (no seconds)
        s = re.sub(r"(T\d\d:\d\d)\+", r"\1:00+", s)
    try:
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(IST)
    except Exception:
        return None


def _event(ev, league):
    """Normalise ESPN's two feed shapes into one dict."""
    state, detail, clock, comps = "pre", "", "", []
    if ev.get("competitions"):
        comp = ev["competitions"][0]
        st = (comp.get("status") or ev.get("status") or {})
        typ = st.get("type", {}) or {}
        state = typ.get("state", "pre")
        detail = typ.get("shortDetail") or typ.get("detail") or ""
        clock = st.get("displayClock", "")
        for c in comp.get("competitors", []):
            t = c.get("team", {}) or {}
            comps.append({"name": t.get("displayName") or t.get("name") or "Team",
                          "abbr": t.get("abbreviation") or "", "score": str(c.get("score", "") or ""),
                          "home": c.get("homeAway") == "home"})
    else:                                           # header feed
        full = ev.get("fullStatus", {}) or {}
        typ = full.get("type", {}) or {}
        state = typ.get("state") or (ev.get("status") if isinstance(ev.get("status"), str) else "pre")
        detail = typ.get("shortDetail") or typ.get("detail") or ev.get("summary") or ""
        clock = full.get("displayClock", "")
        for c in ev.get("competitors", []):
            comps.append({"name": c.get("displayName") or c.get("name") or "Team",
                          "abbr": c.get("abbreviation") or "", "score": str(c.get("score", "") or ""),
                          "home": c.get("homeAway") == "home"})
    if len(comps) < 2:
        return None
    return {"id": str(ev.get("id", "")), "league": league, "state": state, "detail": detail, "clock": clock,
            "teams": comps[:2], "start": _parse_time(ev.get("date")), "title": ev.get("name") or "", "intl": False}


def _norm_team(name):
    n = (name or "").lower()
    n = re.sub(r"\b(women'?s?|men'?s?|under[- ]?\d+|u-?\d+|xi|emerging|lions|shaheens|a)\b", " ", n)
    return re.sub(r"[^a-z ]", "", n).strip()


def _is_intl_cricket(e):
    """National teams on both sides, or an ICC / tour / international competition name."""
    names = [_norm_team(t["name"]) for t in e["teams"]]
    if all(n in CRICKET_NATIONS for n in names):
        return True
    lg = " " + (e.get("league") or "").upper() + " "
    return any(w in lg for w in CRICKET_INTL_WORDS)


def _dedupe(events):
    seen, out = set(), []
    for e in events:
        k = e["id"] or (e["league"], e["teams"][0]["name"], e["teams"][1]["name"])
        if k not in seen:
            seen.add(k)
            out.append(e)
    return out


def _sort(events):
    order = {"in": 0, "pre": 1, "post": 2}
    far = datetime(2100, 1, 1, tzinfo=IST)
    return sorted(events, key=lambda e: (order.get(e["state"], 3), not e.get("intl"), e["start"] or far))


def _fetch_leagues(leagues, rng, intl):
    """Fetch many ESPN soccer scoreboards in parallel -> (events, errors)."""
    def one(item):
        code, label = item
        data = _get(f"{SITE}/soccer/{code}/scoreboard", {"dates": rng, "limit": 100})
        out = []
        for ev in data.get("events", []):
            e = _event(ev, label)
            if e:
                e["intl"] = intl
                out.append(e)
        return out
    events, errors = [], 0
    with ThreadPoolExecutor(max_workers=8) as ex:
        futures = [ex.submit(one, item) for item in leagues]
        for f in futures:
            try:
                events.extend(f.result())
            except Exception:
                errors += 1
    return events, errors


def _range(back=1, ahead=2):
    now = datetime.now(timezone.utc)
    return f"{(now - timedelta(days=back)):%Y%m%d}-{(now + timedelta(days=ahead)):%Y%m%d}"


def get_football():
    """Club football -> {'events': [...], 'errors': n}. Covers yesterday..tomorrow so IST 'today' is always complete."""
    events, errors = _fetch_leagues(FOOTBALL_LEAGUES, _range(1, 2), False)
    return {"events": _dedupe(events), "errors": errors, "total": len(FOOTBALL_LEAGUES)}


def get_football_intl():
    """International football (World Cup, qualifiers, Nations League, Euro, Copa, friendlies ...)."""
    events, errors = _fetch_leagues(INTL_FOOTBALL_LEAGUES, _range(1, 6), True)
    return {"events": _dedupe(events), "errors": errors, "total": len(INTL_FOOTBALL_LEAGUES)}


def merge(*results):
    """Combine several results (e.g. club + international football) into one."""
    return {"events": _dedupe([e for r in results for e in r["events"]]),
            "errors": sum(r["errors"] for r in results), "total": sum(r["total"] for r in results)}


def only_intl(result):
    return {**result, "events": [e for e in result["events"] if e.get("intl")]}


def get_cricket():
    events, errors = [], 0
    for url in CRICKET_FEEDS:
        try:
            data = _get(url)
            if "sports" in data:                    # header feed
                for sp in data.get("sports", []):
                    for lg in sp.get("leagues", []):
                        for ev in lg.get("events", []):
                            e = _event(ev, (lg.get("name") or "CRICKET").upper())
                            if e:
                                events.append(e)
            else:
                for lg in data.get("leagues", [{}])[:1]:
                    pass
                label = ((data.get("leagues") or [{}])[0].get("name") or "CRICKET").upper()
                for ev in data.get("events", []):
                    e = _event(ev, label)
                    if e:
                        events.append(e)
        except Exception:
            errors += 1
    events = _dedupe(events)
    for e in events:
        e["intl"] = _is_intl_cricket(e)
    return {"events": events, "errors": errors, "total": len(CRICKET_FEEDS)}


def split_today(events):
    """-> (live, today, upcoming) using India time."""
    today = datetime.now(IST).date()
    live = [e for e in events if e["state"] == "in"]
    todays = [e for e in events if e["state"] != "in" and e["start"] and e["start"].date() == today]
    later = [e for e in events if e["state"] == "pre" and e["start"] and e["start"].date() > today]
    return _sort(live), _sort(todays), _sort(later)


def fallback_search(sport):
    """Last resort: Gemini + Google Search grounding."""
    try:
        from core.gemini_engine import engine
        q = {"cricket": "Live cricket scores right now and today's cricket matches with scores",
             "football": "Today's football scores live: Premier League, La Liga, UEFA Champions League, "
                         "Europa League, Saudi Pro League"}[sport]
        return engine.grounded_search(q + f" (date {datetime.now(IST):%d %B %Y}, India time)")
    except Exception as exc:
        return f"Could not fetch scores: {exc}"


# ------------------------------------------------------------------ rendering
def _status_badge(e):
    if e["state"] == "in":
        return f"<span style='color:#ff4d5e;font-weight:bold'>● LIVE {html.escape(e['clock'] or e['detail'])}</span>"
    if e["state"] == "post":
        return f"<span style='color:#19e68c'>FT · {html.escape(e['detail'] or 'Final')}</span>"
    t = e["start"].strftime("%I:%M %p IST") if e["start"] else html.escape(e["detail"] or "Scheduled")
    return f"<span style='color:#ffbd52'>⏰ {t}</span>"


def _lg(e):
    return ("🌍 " if e.get("intl") else "") + html.escape(e["league"])


def _card(e, show_date=False):
    a, b = e["teams"]
    score = f"{html.escape(a['score'] or '–')} &nbsp;:&nbsp; {html.escape(b['score'] or '–')}" \
        if e["state"] != "pre" else "vs"
    date = f" · {e['start']:%d %b}" if show_date and e["start"] else ""
    globe = "🌍 " if e.get("intl") else ""
    return (f"<div class='match'>{globe}<b>{html.escape(a['name'])}</b> &nbsp;<span class='score'>{score}</span>&nbsp; "
            f"<b>{html.escape(b['name'])}</b><br><span class='muted'>{_status_badge(e)}{date}</span></div>")


def render_html(title, result, sport):
    """Full HTML body for the big Live Hub tabs."""
    events = result["events"]
    out = [f"<h2>{title}</h2>"]
    if not events and result["errors"] >= result["total"]:
        txt = html.escape(fallback_search(sport)).replace("\n", "<br>")
        return "".join(out) + f"<p class='muted'>Live feed offline — answer via Google Search:</p><p>{txt}</p>"
    live, today, later = split_today(events)
    out.append(f"<p class='muted'>India time · updated {datetime.now(IST):%I:%M:%S %p} · "
               f"{len(live)} live · {len(today)} today</p>")
    if live:
        out.append("<h3>🔴 LIVE NOW</h3>")
        for e in live:
            out.append(f"<div class='muted'>{_lg(e)}</div>" + _card(e))
    leagues = []
    for e in today:
        if e["league"] not in leagues:
            leagues.append(e["league"])
    if today:
        out.append("<h3>📅 TODAY</h3>")
        for lg in leagues:
            out.append(f"<div class='muted'>{html.escape(lg)}</div>")
            out.extend(_card(e) for e in today if e["league"] == lg)
    if not live and not today:
        out.append("<p class='muted'>Aaj koi match listed nahi hai.</p>")
    if later:
        out.append("<h3>⏭ NEXT UP</h3>")
        out.extend(_card(e, show_date=True) for e in later[:6])
    return "".join(out)


def compact_lines(result, limit=8):
    """Short HTML snippets for the small console panels (live first, then today, then next)."""
    live, today, later = split_today(result["events"])
    items = live + today + later[:3]
    lines = []
    for e in items[:limit]:
        a, b = e["teams"]
        an, bn = (a["abbr"] or a["name"][:10]), (b["abbr"] or b["name"][:10])
        sc = f"{a['score'] or '–'}–{b['score'] or '–'}" if e["state"] != "pre" else "vs"
        globe = "🌍 " if e.get("intl") else ""
        lines.append(f"{globe}{html.escape(an)} <b style='color:#fff'>{html.escape(sc)}</b> {html.escape(bn)}<br>"
                     f"<span style='font-size:9px'>{_status_badge(e)}</span>")
    return lines


def render_intl_html(cricket, football):
    """Body of the dedicated INTERNATIONAL tab: international cricket + international football."""
    out = ["<h2>🌍 INTERNATIONAL // CRICKET + FOOTBALL</h2>"]
    for title, res, sport in (("🏏 INTERNATIONAL CRICKET", only_intl(cricket), "cricket"),
                              ("⚽ INTERNATIONAL FOOTBALL", football, "football")):
        out.append(f"<h2 style='margin-top:26px'>{title}</h2>")
        if not res["events"] and res["errors"] >= res["total"]:
            out.append("<p class='muted'>Live feed offline. Check your internet connection.</p>")
            continue
        live, today, later = split_today(res["events"])
        out.append(f"<p class='muted'>India time · {len(live)} live · {len(today)} today · {len(later)} upcoming</p>")
        if live:
            out.append("<h3>🔴 LIVE NOW</h3>")
            for e in live:
                out.append(f"<div class='muted'>{html.escape(e['league'])}</div>" + _card(e))
        if today:
            out.append("<h3>📅 TODAY</h3>")
            for e in today:
                out.append(f"<div class='muted'>{html.escape(e['league'])}</div>" + _card(e))
        if later:
            out.append("<h3>⏭ NEXT UP</h3>")
            out.extend(_card(e, show_date=True) for e in later[:8])
        if not (live or today or later):
            out.append("<p class='muted'>Abhi koi international match listed nahi hai.</p>")
    return "".join(out)


def _fmt(e):
    a, b = e["teams"]
    tag = "[INTERNATIONAL] " if e.get("intl") else ""
    if e["state"] == "pre":
        when = e["start"].strftime("%d %b %I:%M %p IST") if e["start"] else "TBA"
        return f"{tag}{e['league']}: {a['name']} vs {b['name']} at {when}"
    status = "LIVE " + (e["clock"] or e["detail"]) if e["state"] == "in" else "FT"
    return f"{tag}{e['league']}: {a['name']} {a['score']} - {b['score']} {b['name']} ({status})"


def text_summary(sport):
    """Plain text for the AI tool (spoken replies). sport = cricket | football | international | all."""
    sport = (sport or "football").lower()
    if sport in ("international", "intl", "world"):
        res = merge(only_intl(get_cricket()), get_football_intl())
        fb = "international cricket and football"
    elif sport == "cricket":
        res, fb = get_cricket(), "cricket"
    elif sport == "all":
        res, fb = merge(get_cricket(), get_football(), get_football_intl()), "cricket and football"
    else:
        res, fb = merge(get_football(), get_football_intl()), "football"
    if not res["events"]:
        return fallback_search("cricket" if "cricket" in fb and "football" not in fb else "football")
    live, today, later = split_today(res["events"])
    rows = []
    if live:
        rows.append("LIVE NOW:\n" + "\n".join(_fmt(e) for e in live))
    if today:
        rows.append("TODAY (IST):\n" + "\n".join(_fmt(e) for e in today))
    if later and not live and not today:
        rows.append("NEXT:\n" + "\n".join(_fmt(e) for e in later[:8]))
    return "\n\n".join(rows) or f"No {fb} matches listed for today."
