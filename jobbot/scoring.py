"""Which vacancy fits which person: title filter, location filter and a 1-5 score.

A profile comes from config.json (built by the /job-digest skill from the CV). It holds only
role keywords, never names, phones or emails. All patterns are Python regexes.

Matching ignores case and Azerbaijani/Turkish letters: "şəbəkə" in a rule also finds "sebeke" in an ad,
and "İT" (whose Python lower() is "i̇t", two characters) is found by "it". Always compare with has().

Score: 2 + min(3, (2*strong + weak + 2*core_title) // 2), minus 1 per "minus" hit,
minus 3 per "hard_minus" hit, minus 2 when the ad's age range excludes the person.
Clamped to 1..5. Only score >= profile["min_score"] (default 3) is sent.
"""
import functools
import re

FOLD = str.maketrans("əöüğışç", "eougisc")
NIGHT = r"gecə|gece|night|ночн|nacht|nuit|noche"
AGE_RANGE = r"(\d{2})\s*[-–—]\s*(\d{2})\s*(yas|age|лет|years)"


def fold(s):
    """Lower case without Azerbaijani/Turkish letters; also drops the dot that lower() adds to "İ"."""
    return (s or "").lower().replace("\u0307", "").translate(FOLD)


@functools.lru_cache(maxsize=None)
def _compile(rx):
    # fold the letters but keep escapes such as \D, \S, \W as written
    return re.compile(re.sub(r"\\.|[^\\]+", lambda m: m.group(0) if m.group(0)[0] == "\\" else fold(m.group(0)), rx))


def has(rx, text):
    return bool(rx) and _compile(rx).search(fold(text)) is not None


def _rx(p, key):
    v = p.get(key)
    if isinstance(v, list):  # a list of patterns is joined into one
        v = "|".join(f"(?:{x})" for x in v if x)
    return v or None


def title_match(p, v):
    """v: vacancy dict (title, company).

    The title must match title_include and not title_exclude. With company_in set, a title that misses
    title_include still passes when the company matches company_in and the title matches company_title_in
    (e.g. any entry role in a bank).
    """
    title = v.get("title") or ""
    if has(_rx(p, "title_exclude"), title):
        return False
    inc = _rx(p, "title_include")
    if not inc or has(inc, title):
        return True
    return has(_rx(p, "company_in"), v.get("company")) and has(_rx(p, "company_title_in") or ".", title)


def location_ok(p, v):
    """Empty location passes (many sites omit it). Remote jobs pass when the profile allows them.

    other_places: optional regex of other towns; branch ads often name the town only in the title
    ("Xaçmaz filialı - kassir"). Such a title is dropped unless it also names one of the profile's locations.
    """
    title = v.get("title") or ""
    words = [w.lower() for w in p.get("locations") or []]
    if has(_rx(p, "other_places"), title) and not any(has(re.escape(w), title) for w in words):
        return False
    loc = fold(v.get("location"))
    local = not loc or not words or any(fold(w) in loc for w in words)
    if v.get("remote") and p.get("remote_ok"):
        regions = [fold(r) for r in p.get("remote_regions") or []]
        return local or not regions or any(r in loc for r in regions)
    if v.get("remote") and v.get("uid", "").startswith("remotive:"):
        return False  # remote-only board, and the person wants local work
    return local


def score(p, v):
    """Return (score 1-5, reasons list). v has title, company, text, optional age_from/age_to."""
    title = v.get("title") or ""
    text = title + "\n" + (v.get("text") or "")
    strong = [lab for rx, lab in (p.get("strong") or {}).items() if has(rx, text)]
    strong += [lab for rx, lab in (p.get("company_strong") or {}).items() if has(rx, v.get("company"))]
    weak = [lab for rx, lab in (p.get("weak") or {}).items() if has(rx, text)]
    core = 1 if has(_rx(p, "core"), title) else 0
    s = 2 + min(3, (2 * len(strong) + len(weak) + 2 * core) // 2)
    why = (strong + weak)[:4]
    minus = [lab for rx, lab in (p.get("minus") or {}).items() if has(rx, text)]
    s -= len(minus)
    why += minus
    hard = [lab for rx, lab in (p.get("hard_minus") or {}).items() if has(rx, text)]
    s -= 3 * len(hard)
    why += hard
    age = p.get("age")
    if age:
        a_from, a_to = v.get("age_from"), v.get("age_to")
        if not (a_from or a_to):
            m = re.search(AGE_RANGE, fold(text))
            if m:
                a_from, a_to = int(m.group(1)), int(m.group(2))
        if (a_from and age < a_from) or (a_to and age > a_to):
            s -= 2
            why.append(f"{a_from or ''}–{a_to or ''}")
    return max(1, min(5, s)), why
