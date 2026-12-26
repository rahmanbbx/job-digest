"""Daily job digest to Telegram, built from config.json.

python jobbot/run.py            collect, send, save state
python jobbot/run.py --dry      collect and print, send nothing, save nothing
python jobbot/run.py --test     send everything only to the admin chat, save nothing
python jobbot/run.py --resend   rebuild today's digest (today's marks ignored), send only to the admin, save nothing
python jobbot/run.py --report   also send the weekly sources report (auto on Mondays, first run)
python jobbot/run.py --check    check config, keys and the bot token; send nothing
python jobbot/run.py --chats    list chats that wrote to the bot (to find a chat_id)

Secrets come from environment variables (GitHub Actions secrets) or from a local .env file:
TG_BOT_TOKEN (required), JOOBLE_KEY, ADZUNA_APP_ID + ADZUNA_APP_KEY, ANTHROPIC_API_KEY (all optional).

Learning: every run is logged per source in state/stats.json (how many vacancies it gave,
how many were new and good enough to send, errors). Sources are queried in order of
usefulness; a source that gave nothing useful for 14 runs with the same set of profiles is checked
only every 3rd day (adding a person wakes every source up again); unknown job-site domains seen in
Telegram channels are collected as candidates.

Memory: state/seen.json keeps what each profile already got (by_profile), so a vacancy sent to one
person can still reach another. Messages Telegram did not accept wait in state/pending.json and are
tried again on the next runs for 7 days.
"""
import datetime as dt
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import ai_search as AI  # noqa: E402
import scoring as P  # noqa: E402
import sources as S  # noqa: E402
from i18n import tr  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
STATE = ROOT / "state"
FIRST_RUN_DAYS = 3
MAX_DETAILS = 150  # vacancy pages opened per run; vacancies over the limit wait for the next run
PENDING_DAYS = 7
DETAIL = {"jobsearch": S.jobsearch_detail, "hellojob": S.jsonld_detail, "position": S.position_detail,
          "smartjob": S.jsonld_detail}
# direct sites win over re-posters when the same vacancy is found twice
REPOSTERS = {"telegram", "jooble", "adzuna"}


# ---------- config and secrets ----------
def load_env():
    f = ROOT / ".env"
    if f.exists():
        for line in f.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                if v.strip() and not os.environ.get(k.strip()):
                    os.environ[k.strip()] = v.strip().strip('"')


def load_config():
    f = ROOT / "config.json"
    if not f.exists():
        sys.exit("config.json not found. Run /job-digest in Claude Code, "
                 "or copy config.example.json to config.json and edit it.")
    cfg = json.loads(f.read_text(encoding="utf-8"))
    if not cfg.get("profiles"):
        sys.exit("config.json has no profiles")
    for p in cfg["profiles"]:
        p.setdefault("min_score", 3)
        p.setdefault("chats", [])
    return cfg


def today(cfg):
    try:
        from zoneinfo import ZoneInfo
        return dt.datetime.now(ZoneInfo(cfg.get("timezone") or "UTC"))
    except Exception:
        return dt.datetime.now()


def env(name):
    return os.environ.get(name, "").strip()


def build_sources(cfg):
    """name -> (scope, fn). scope "profile": called per profile; "global": once per run."""
    src = cfg.get("sources") or {}
    out = {}
    if src.get("az_sites"):
        # boss.az (403 to GitHub servers) and futindor (frozen) were removed on 21.12.2026
        out.update({
            "jobsearch": ("global", S.jobsearch),        # home page, 50 newest
            "hellojob": ("profile", lambda p: S.hellojob(p["queries"])),
            "position": ("profile", lambda p: S.position(p["queries"])),
            "glorri": ("global", S.glorri),
            "banker": ("global", S.banker),
            "smartjob": ("global", S.smartjob),          # sitemap, last 7 days
            "fed": ("global", S.fed),                    # fed.az: banks, insurers, funds
            "workaz": ("global", S.workaz),              # work.az first page
        })
    if src.get("teamtailor"):
        out["teamtailor"] = ("global", lambda: S.teamtailor(src["teamtailor"]))
    jb = src.get("jooble") or {}
    if jb.get("enabled", True) and env("JOOBLE_KEY"):
        out["jooble"] = ("profile", lambda p: S.jooble(
            p.get("api_queries") or p["queries"][:4], p.get("search_location", ""), env("JOOBLE_KEY"),
            jb.get("host") or "jooble.org"))
    az = src.get("adzuna") or {}
    if az.get("country") and env("ADZUNA_APP_ID") and env("ADZUNA_APP_KEY"):
        out["adzuna"] = ("profile", lambda p: S.adzuna(
            p.get("api_queries") or p["queries"][:4], p.get("search_location", ""), az["country"],
            env("ADZUNA_APP_ID"), env("ADZUNA_APP_KEY")))
    if src.get("remotive"):
        out["remotive"] = ("global", S.remotive)
    if cfg.get("telegram_channels"):
        out["telegram"] = ("global", lambda: S.telegram(cfg["telegram_channels"]))
    return out


def sources_off(cfg):
    """Sources the user could turn on, for the --check report."""
    src, off = cfg.get("sources") or {}, []
    if not env("JOOBLE_KEY"):
        off.append("jooble (no JOOBLE_KEY)")
    if not (env("ADZUNA_APP_ID") and env("ADZUNA_APP_KEY")) or not (src.get("adzuna") or {}).get("country"):
        off.append("adzuna (no ADZUNA_APP_ID/ADZUNA_APP_KEY or sources.adzuna.country)")
    if not AI.enabled():
        off.append("ai (no ANTHROPIC_API_KEY)")
    return off


# ---------- state ----------
def load(name, default):
    f = STATE / name
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else default


def save(name, data):
    STATE.mkdir(exist_ok=True)
    (STATE / name).write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


AZ = str.maketrans("əöüğışçƏÖÜĞIİŞÇ", "eougisceougiisc")
STOP = (r"\b(mmc|llc|qsc|asc|ojsc|ltd|inc|gmbh|ооо|оао|зао|group|company|sirketi|sirket|of|companies|"
        r"azerbaijan|azərbaycan)\b")


def norm(s):
    s = (s or "").lower().translate(AZ)
    s = re.sub(STOP, " ", s)
    return re.sub(r"[^a-z0-9а-яё]", "", s)


def vkey(v):
    return norm(v["company"]) + "|" + norm(v["title"])


def fresh(v, max_age, day):
    if not v.get("posted"):
        return True
    try:
        d = dt.date.fromisoformat(v["posted"][:10])
    except ValueError:
        return True
    return (day - d).days <= max_age


def deadline_ok(v, day):
    try:
        return dt.date.fromisoformat(v["deadline"][:10]) >= day
    except (ValueError, TypeError):
        return True


# ---------- learning ----------
def priority(stats, name):
    hist = stats.get(name, {}).get("hist", [])[-30:]
    return sum(h.get("sent", 0) for h in hist) + 0.1 * sum(h.get("new", 0) for h in hist)


def profile_set(cfg):
    return ",".join(sorted(p["key"] for p in cfg["profiles"]))


def resting(stats, name, day, pk):
    # only runs with today's set of profiles count: a source useless for old profiles may suit a new one
    hist = [h for h in stats.get(name, {}).get("hist", []) if not h.get("err") and h.get("pk") == pk][-14:]
    return len(hist) >= 14 and not any(h.get("sent") for h in hist) and day.toordinal() % 3 != 0


def err_days(stats, name, day):
    """Calendar days since the first error of the current streak, today included (runs are twice a day)."""
    first = day
    for h in reversed(stats.get(name, {}).get("hist", [])):
        if h.get("rest"):
            continue
        if not h.get("err"):
            break
        first = dt.date.fromisoformat(h["d"])
    return (day - first).days + 1


# ---------- memory of sent vacancies ----------
# seen = {"by_profile": {profile key: {uid | company|title key | url: date}},
#         "uids", "keys", "urls": shared lists of versions before 1.1.0, still respected for old profiles}
def seen_parts(seen):
    return [seen[n] for n in ("uids", "keys", "urls") if n in seen] + list(seen.get("by_profile", {}).values())


def is_seen(seen, pkey, v):
    ids = (v["uid"], vkey(v), v["url"])
    if any(i in seen["by_profile"].get(pkey, {}) for i in ids):
        return True
    legacy = pkey in seen.get("legacy", [])
    return legacy and (ids[0] in seen.get("uids", {}) or ids[1] in seen.get("keys", {}) or ids[2] in seen.get("urls", {}))


def seen_urls(seen, pkey):
    own = {k for k in seen["by_profile"].get(pkey, {}) if k.startswith("http")}
    return own | (set(seen.get("urls", {})) if pkey in seen.get("legacy", []) else set())


def mark_seen(seen, pkey, v, day):
    own = seen["by_profile"].setdefault(pkey, {})
    for i in (v["uid"], vkey(v), v["url"]):
        own[i] = str(day)


# ---------- telegram ----------
def token():
    t = env("TG_BOT_TOKEN")
    if not t:
        sys.exit("TG_BOT_TOKEN is not set (GitHub secret or .env file)")
    return t


def tg(method, params=None):
    data = urllib.parse.urlencode(params).encode() if params else None
    return json.load(urllib.request.urlopen(f"https://api.telegram.org/bot{token()}/{method}", data, timeout=30))


def send(chat, text):
    for _ in range(4):
        try:
            return tg("sendMessage", {"chat_id": chat, "text": text, "parse_mode": "HTML",
                                      "disable_web_page_preview": "true"}).get("ok")
        except urllib.error.HTTPError as e:
            print("telegram error", chat, e.read()[:300])
            return False
        except OSError:
            time.sleep(3)
    return False


# ---------- formatting ----------
def esc(s):
    return html.escape(s or "", quote=False)


def site_label(v):
    src = v["uid"].split(":", 1)[0]
    via = v.get("via")
    host = urllib.parse.urlparse(v["url"]).netloc.removeprefix("www.")
    if via and src in ("jooble",) and via not in host:
        return f"{via} (jooble)"
    return host


def ddmm(s):
    try:
        return dt.date.fromisoformat(s[:10]).strftime("%d.%m")
    except (ValueError, TypeError):
        return ""


def item_text(v, n, cfg, t):
    head = f'<b>{n}.</b> <a href="{esc(v["url"])}">{esc(v["title"])}</a>'
    if v["company"]:
        head += " · " + esc(v["company"])
    meta = []
    if v["salary"]:
        sal = str(v["salary"])
        cur = cfg.get("currency") or ""
        meta.append("💰 " + esc(sal) + ("" if not cur or re.search(r"[^\d\s.,–-]", sal) else " " + cur))
    if v["deadline"]:
        meta.append("⏳ " + ddmm(v["deadline"]))
    if v.get("location") and v.get("remote"):
        meta.append("🌍 " + esc(v["location"][:40]))
    meta.append(esc(site_label(v)))
    out = head + "\n" + " · ".join(meta)
    why = v["why"] + ([t["ai_label"]] if v["src"] == "ai" else [])
    if why:
        out += "\n<i>" + esc(", ".join(why)) + "</i>"
    # plain URL line: the hidden <a> link is lost when the message is copied to WhatsApp
    out += "\n🔗 " + esc(v["url"])
    return out


def digest(p, items, more, cfg, t, day):
    soon, night, rest = [], [], []
    for v in items:
        try:
            left = (dt.date.fromisoformat(v["deadline"][:10]) - day).days
        except (ValueError, TypeError):
            left = 99
        if left <= 5:
            soon.append(v)
        elif p.get("night_block") and P.has(P.NIGHT, v["title"] + " " + v["text"]):
            night.append(v)
        else:
            rest.append(v)
    parts = [f'{p["header"]}\n' + t["count"].format(date=f"{day:%d.%m.%Y}", n=len(items))]
    n = 0
    for title, group in ((t["soon"], soon), (t["best"], rest), (t["night"], night)):
        if group:
            lines = []
            for v in group:
                n += 1
                lines.append(item_text(v, n, cfg, t))
            parts.append(title + "\n\n" + "\n\n".join(lines))
    if more:
        parts.append(t["more"].format(n=more))
    return parts


def chunks(parts, limit=3800):
    msgs, cur = [], ""
    for part in parts:
        for piece in part.split("\n\n"):
            add = ("\n\n" if cur else "") + piece
            if len(cur) + len(add) > limit:
                msgs.append(cur)
                cur = piece
            else:
                cur += add
    if cur:
        msgs.append(cur)
    return msgs


# ---------- helper modes ----------
def check(cfg):
    print("config.json: OK,", len(cfg["profiles"]), "profile(s)")
    for p in cfg["profiles"]:
        bad = [k for k in ("key", "header", "queries") if not p.get(k)]
        print(f"  {p.get('key')}: chats={p['chats'] or '-'}" + (f"  MISSING: {bad}" if bad else ""))
        for k in ("title_include", "title_exclude", "core", "company_in", "company_title_in", "other_places"):
            try:
                rx = P._rx(p, k)
                rx and P._compile(rx)
            except re.error as e:
                print(f"  {p.get('key')}: bad regex in {k}: {e}")
        for k in ("strong", "weak", "minus", "hard_minus", "company_strong"):
            for rx in (p.get(k) or {}):
                try:
                    P._compile(rx)
                except re.error as e:
                    print(f"  {p.get('key')}: bad regex in {k}: {rx!r}: {e}")
    print("admin chat:", cfg.get("admin_chat") or "MISSING")
    print("sources on:", ", ".join(build_sources(cfg)) or "none",
          "+ ai" if AI.enabled() else "")
    for s in sources_off(cfg):
        print("  off:", s)
    try:
        me = tg("getMe")
        print("telegram bot: OK, @" + me["result"]["username"])
    except SystemExit as e:
        print("telegram bot:", e)
    except Exception as e:
        print("telegram bot: ERROR", e)


def chats():
    upd = tg("getUpdates").get("result", [])
    found = {}
    for u in upd:
        m = u.get("message") or u.get("channel_post") or u.get("my_chat_member") or {}
        c = m.get("chat") or {}
        if c:
            found[c["id"]] = c.get("title") or " ".join(x for x in (c.get("first_name"), c.get("last_name")) if x)
    if not found:
        print("No chats yet. Send /start to the bot (or add it to a group and write there), then run again.")
    for cid, name in found.items():
        print(cid, name)


# ---------- main ----------
def main():
    for stream in (sys.stdout, sys.stderr):  # Windows consoles default to a code page without ə, ş, я
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    load_env()
    cfg = load_config()
    if "--check" in sys.argv:
        return check(cfg)
    if "--chats" in sys.argv:
        return chats()

    t = tr(cfg.get("language", "en"))
    now = today(cfg)
    day = now.date()
    admin = str(cfg.get("admin_chat") or "")
    if "--dry" in sys.argv and not admin:  # still show the digests before a chat is chosen
        admin = "admin_chat (not set yet)"
    dry, test = "--dry" in sys.argv, "--test" in sys.argv or "--me" in sys.argv
    resend = "--resend" in sys.argv  # rebuild today's digest, send only to the admin, save nothing
    test = test or resend
    max_items = cfg.get("max_items", 15)

    seen = load("seen.json", None)
    if resend and seen is not None:  # forget only today's marks, so today's vacancies count as new again
        for part in seen_parts(seen):
            for x in [x for x, d in part.items() if d == str(day)]:
                del part[x]
        if not any(seen_parts(seen)):  # today was the first real run: repeat its first-run rules
            seen = None
    first_run = seen is None
    seen = seen or {}
    if "uids" in seen and "legacy" not in seen:  # memory from before 1.1.0 was shared by all profiles
        seen["legacy"] = [p["key"] for p in cfg["profiles"]]
    seen.setdefault("by_profile", {})
    pk = profile_set(cfg)
    stats = load("stats.json", {})
    cands = load("candidate_sources.json", {})
    max_age = FIRST_RUN_DAYS if first_run else cfg.get("max_age_days", 7)

    SOURCES = build_sources(cfg)
    ai_on = AI.enabled() and (cfg.get("sources") or {}).get("ai", {}).get("enabled", True)
    ai_due = ai_on and (stats.get("ai", {}).get("last_day") != str(day) or "--ai" in sys.argv or resend)
    names = list(SOURCES) + (["ai"] if ai_due else [])
    run = {name: {"items": 0, "matched": 0, "new": 0, "sent": 0, "err": 0} for name in names}
    errors = {}
    order = sorted(SOURCES, key=lambda n: (n in REPOSTERS, -priority(stats, n)))
    cache = {}
    picked = {p["key"]: {} for p in cfg["profiles"]}   # profile -> key -> vacancy

    for name in order:
        if resting(stats, name, day, pk) and not first_run:
            print(f"{name}: resting (nothing useful for 14 runs)")
            run[name]["rest"] = 1
            continue
        scope, fn = SOURCES[name]
        for p in cfg["profiles"]:
            try:
                if scope == "global":
                    if name not in cache:
                        items = fn()
                        if name == "telegram":
                            items, doms = items
                            for d, n in doms.items():
                                cands[d] = cands.get(d, 0) + n
                        cache[name] = items
                    items = cache[name]
                else:
                    items = fn(p)
            except Exception as e:  # one broken site must not stop the run
                run[name]["err"] = 1
                errors[name] = f"{type(e).__name__}: {str(e)[:120]}"
                print(f"{name}: ERROR {errors[name]}")
                break
            run[name]["items"] += len(items)
            for v in items:
                v.setdefault("text", "")
                if not P.title_match(p, v) or not P.location_ok(p, v) or not fresh(v, max_age, day):
                    continue
                run[name]["matched"] += 1
                k = vkey(v)
                if is_seen(seen, p["key"], v) or k in picked[p["key"]]:
                    continue
                # Telegram posts often have no company: the same title already found on a site = same vacancy
                if name in REPOSTERS and not v["company"] and any(
                        x.split("|", 1)[1] == norm(v["title"]) for x in picked[p["key"]]):
                    continue
                v = dict(v, src=name)  # a copy: the same global item may fit two profiles
                picked[p["key"]][k] = v
                run[name]["new"] += 1

    # AI web search: once a day, after the sites, so it can skip what they already found
    if ai_due:
        for p in cfg["profiles"]:
            if not p.get("ai_brief"):
                continue
            skip = seen_urls(seen, p["key"]) | {v["url"] for v in picked[p["key"]].values()}
            try:
                items = AI.search(p, cfg, skip)
            except Exception as e:
                run["ai"]["err"] = 1
                errors["ai"] = f"{type(e).__name__}: {str(e)[:120]}"
                print(f"ai: ERROR {errors['ai']}")
                break
            run["ai"]["items"] += len(items)
            for v in items:
                k = vkey(v)
                if is_seen(seen, p["key"], v) or k in picked[p["key"]] or not fresh(v, max_age, day):
                    continue
                v["src"] = "ai"
                picked[p["key"]][k] = v
                run["ai"]["matched"] += 1
                run["ai"]["new"] += 1

    # details + scoring
    budget = MAX_DETAILS
    out = {}
    unread = {p["key"]: set() for p in cfg["profiles"]}   # keys left without details: not scored, not marked seen
    for p in cfg["profiles"]:
        good = []
        for k, v in picked[p["key"]].items():
            fn = DETAIL.get(v["uid"].split(":", 1)[0]) or DETAIL.get(v["src"])
            if fn and not v["text"] and "t.me" not in v["url"]:
                if budget <= 0:  # the title alone gives a wrong low score, so wait for the next run
                    unread[p["key"]].add(k)
                    continue
                budget -= 1
                try:
                    fn(v)
                except Exception as e:
                    print("detail error", v["url"], e)
                time.sleep(0.3)
            # sitemap sources match on the title from the link: check the real title again
            if (not P.location_ok(p, v) or not deadline_ok(v, day) or not fresh(v, max_age, day)
                    or (v["src"] != "ai" and not P.title_match(p, v))):
                continue
            v["score"], v["why"] = P.score(p, v)
            if v["src"] == "ai":  # chosen by the model already; keep it unless a hard penalty hit
                v["score"] = max(v["score"], p["min_score"]) if v["score"] >= 2 else v["score"]
                v["why"] = [v.get("ai_why", "")[:80]] if v.get("ai_why") else v["why"]
            if v["score"] >= p["min_score"]:
                good.append(v)
        good.sort(key=lambda v: (-v["score"], v["deadline"] or "9999"))
        out[p["key"]] = good

    # build texts
    texts = {}
    for p in cfg["profiles"]:
        items = out[p["key"]][:max_items]
        more = len(out[p["key"]]) - len(items)
        texts[p["key"]] = digest(p, items, more, cfg, t, day) if items else []
        for v in items:
            run[v["src"]]["sent"] += 1
        # low-score ones are marked seen too; overflow and unread ones wait for the next run
        overflow = {id(v) for v in out[p["key"]][max_items:]}
        for k, v in picked[p["key"]].items():
            if id(v) not in overflow and k not in unread[p["key"]]:
                mark_seen(seen, p["key"], v, day)

    if any(unread.values()):
        print("details limit, wait for the next run:", {k: len(x) for k, x in unread.items()})

    footer = [t["src_head"]]
    for name in sorted(run, key=lambda n: -run[n]["sent"]):
        r = run[name]
        if r.get("rest"):
            footer.append(t["src_rest"].format(name=name))
        elif r["err"]:
            footer.append(t["src_err"].format(name=name))
        else:
            footer.append(f"{name}: {r['new']} / {r['sent']}")
    for name in errors:
        if err_days(stats, name, day) >= 2:
            footer.append(t["src_err_days"].format(name=name, n=err_days(stats, name, day)))

    # who gets what: each profile's chats get its digest; the admin gets all digests + sources report
    outbox = {}   # chat -> list of messages, in order
    for p in cfg["profiles"]:
        msgs = chunks(texts[p["key"]]) if texts[p["key"]] else []
        targets = [str(c) for c in p["chats"]]
        if cfg.get("admin_gets_all", True) and admin and admin not in targets:
            targets.append(admin)
        for chat in targets:
            if msgs:
                outbox.setdefault(chat, []).extend(msgs)
            elif chat == admin:
                outbox.setdefault(chat, []).append(f'{p["header"]}\n' + t["none"].format(date=f"{day:%d.%m.%Y}"))
    if admin:
        outbox.setdefault(admin, []).append("\n".join(footer))
        weekly = "--report" in sys.argv or (day.weekday() == 0 and stats.get("_week") != str(day))
        if weekly:
            outbox[admin].append(weekly_report(stats, run, cands, t, day))
            stats["_week"] = str(day)

    if dry:
        for chat, msgs in outbox.items():
            for m in msgs:
                print(f"----- to {chat} -----\n{m}")
        return
    if test:  # only the admin; nothing is remembered, so the real run still sends these
        for m in outbox.get(admin, []):
            send(admin, m)
        print("test run: sent only to admin, state not saved")
        return
    failed = [{"d": str(day), "to": chat, "text": m} for chat, msgs in outbox.items() for m in msgs
              if not send(chat, m)]
    # undelivered messages of earlier runs are tried again, for a week; failed ones wait for the next run
    pending = []
    for x in load("pending.json", []):
        if (day - dt.date.fromisoformat(x["d"])).days <= PENDING_DAYS and not send(x["to"], x["text"]):
            pending.append(x)
    pending += failed
    if failed and admin and any(x["to"] != admin for x in failed):
        send(admin, t["undelivered"].format(n=len(failed), chats=", ".join(sorted({x["to"] for x in failed}))))
    save("pending.json", pending)

    for name, r in run.items():
        st = stats.setdefault(name, {"hist": []})
        st["hist"] = (st["hist"] + [{"d": str(day), "pk": pk, **r}])[-70:]
        if name in errors:
            st["last_error"] = errors[name]
    if ai_due and "ai" not in errors:
        stats["ai"]["last_day"] = str(day)
    # forget seen items older than 120 days
    cut = str(day - dt.timedelta(days=120))
    for part in seen_parts(seen):
        for k in [k for k, d in part.items() if d < cut]:
            del part[k]
    save("seen.json", seen)
    save("stats.json", stats)
    save("candidate_sources.json", cands)
    print("sent:", {k: len(v[:max_items]) for k, v in out.items()})


def weekly_report(stats, run, cands, t, day):
    lines = [t["week_head"]]
    rows = []
    for name in run:
        hist = [h for h in stats.get(name, {}).get("hist", [])
                if (day - dt.date.fromisoformat(h["d"])).days < 30] + [run[name]]
        rows.append((sum(h.get("sent", 0) for h in hist), sum(h.get("new", 0) for h in hist),
                     sum(h.get("err", 0) for h in hist), name))
    for sent, new, err, name in sorted(rows, reverse=True):
        lines.append(t["week_row"].format(name=name, sent=sent, new=new) + (t["week_err"].format(n=err) if err else ""))
    top = sorted(cands.items(), key=lambda x: -x[1])[:8]
    if top:
        lines.append(t["week_cands"])
        lines += [f"{d} ({n})" for d, n in top]
    return "\n".join(lines)


if __name__ == "__main__":
    main()
