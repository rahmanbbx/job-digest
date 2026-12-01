"""Which vacancy fits which person: title filter, location filter and a 1-5 score.

A profile comes from config.json (built by the /job-digest skill from the CV). It holds only
role keywords, never names, phones or emails. All patterns are Python regexes, matched on
lower-cased text.

Score: 2 + min(3, (2*strong + weak + 2*core_title) // 2), minus 1 per "minus" hit,
minus 3 per "hard_minus" hit, minus 2 when the ad's age range excludes the person.
Clamped to 1..5. Only score >= profile["min_score"] (default 3) is sent.
"""
import re

NIGHT = r"gecə|gece|night|ночн|nacht|nuit|noche"
AGE_RANGE = r"(\d{2})\s*[-–—]\s*(\d{2})\s*(yaş|yas|age|лет|years)"


def _rx(p, key):
    v = p.get(key)
    if isinstance(v, list):  # a list of patterns is joined into one
        v = "|".join(f"(?:{x})" for x in v if x)
    return v or None


def title_match(p, title):
    t = (title or "").lower()
    inc, exc = _rx(p, "title_include"), _rx(p, "title_exclude")
    return (not inc or bool(re.search(inc, t))) and not (exc and re.search(exc, t))


def location_ok(p, v):
    """Empty location passes (many sites omit it). Remote jobs pass when the profile allows them."""
    loc = (v.get("location") or "").lower()
    words = [w.lower() for w in p.get("locations") or []]
    local = not loc or not words or any(w in loc for w in words)
    if v.get("remote") and p.get("remote_ok"):
        regions = [r.lower() for r in p.get("remote_regions") or []]
        return local or not regions or any(r in loc for r in regions)
    if v.get("remote") and v.get("uid", "").startswith("remotive:"):
        return False  # remote-only board, and the person wants local work
    return local


def score(p, v):
    """Return (score 1-5, reasons list). v has title, text, optional age_from/age_to."""
    title = (v.get("title") or "").lower()
    text = (title + "\n" + (v.get("text") or "")).lower()
    strong = [lab for rx, lab in (p.get("strong") or {}).items() if re.search(rx, text)]
    weak = [lab for rx, lab in (p.get("weak") or {}).items() if re.search(rx, text)]
    core_rx = _rx(p, "core")
    core = 1 if core_rx and re.search(core_rx, title) else 0
    s = 2 + min(3, (2 * len(strong) + len(weak) + 2 * core) // 2)
    why = (strong + weak)[:4]
    minus = [lab for rx, lab in (p.get("minus") or {}).items() if re.search(rx, text)]
    s -= len(minus)
    why += minus
    hard = [lab for rx, lab in (p.get("hard_minus") or {}).items() if re.search(rx, text)]
    s -= 3 * len(hard)
    why += hard
    age = p.get("age")
    if age:
        a_from, a_to = v.get("age_from"), v.get("age_to")
        if not (a_from or a_to):
            m = re.search(AGE_RANGE, text)
            if m:
                a_from, a_to = int(m.group(1)), int(m.group(2))
        if (a_from and age < a_from) or (a_to and age > a_to):
            s -= 2
            why.append(f"{a_from or ''}–{a_to or ''}")
    return max(1, min(5, s)), why
