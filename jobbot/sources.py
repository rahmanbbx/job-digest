"""Collectors for each vacancy source. Standard library only.

Each collector returns a list of dicts:
  uid (e.g. "hellojob:17918605"), url, title, company, salary, posted (YYYY-MM-DD or ""),
  deadline (YYYY-MM-DD or ""), location, text (plain, may be ""), optional remote, age_from, age_to.

Worldwide sources: jooble (free key), adzuna (free key), remotive (no key), Teamtailor career sites (RSS).
Azerbaijan sources: jobsearch.az, hellojob.az, position.az, glorri, banker.az, smartjob.az, fed.az, work.az.
boss.az (403 to GitHub servers since 12.12.2026) and futindor (catalogue frozen) were removed on 21.12.2026.
Telegram: public channel previews (t.me/s/<channel>), any country.
"""
import datetime as dt
import html
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/130 Safari/537.36"


def get(url, headers=None, tries=3, data=None):
    req = urllib.request.Request(url, data=data, headers={"User-Agent": UA, **(headers or {})})
    for i in range(tries):
        try:
            return urllib.request.urlopen(req, timeout=40).read().decode("utf-8", "replace")
        except urllib.error.HTTPError:
            raise
        except OSError:
            if i == tries - 1:
                raise
            time.sleep(3)


def plain(s):
    s = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", s or "", flags=re.S | re.I)
    s = re.sub(r"<br\s*/?>|</p>|</li>|</div>", "\n", s, flags=re.I)
    s = html.unescape(re.sub(r"<[^>]+>", " ", s))
    return re.sub(r"[ \t\xa0]+", " ", re.sub(r"\n\s*\n+", "\n", s)).strip()


def d10(s):
    return (s or "")[:10]


def q(s):
    return urllib.parse.quote(s)


# =====================================================================
# Worldwide
# =====================================================================

# ---------- Jooble (free REST API, key per country site, 100 requests/day) ----------
def jooble(queries, location, key, host="jooble.org"):
    out, seen = [], set()
    for word in queries:
        body = json.dumps({"keywords": word, "location": location or "", "page": 1}).encode()
        data = json.loads(get(f"https://{host}/api/{key}", {"Content-Type": "application/json"}, data=body))
        for j in data.get("jobs", []):
            if j.get("id") in seen:
                continue
            seen.add(j.get("id"))
            out.append({
                "uid": f"jooble:{j.get('id')}", "url": j.get("link", ""),
                "title": plain(j.get("title")), "company": j.get("company") or "",
                "salary": j.get("salary") or "", "posted": d10(j.get("updated")),
                "deadline": "", "location": j.get("location") or "", "text": plain(j.get("snippet")),
                "via": j.get("source") or "",
            })
        time.sleep(0.5)
    return out


# ---------- Adzuna (free API key; gb, us, de, fr, nl, pl, in, au, ca and ~10 more) ----------
def adzuna(queries, where, country, app_id, app_key):
    out, seen = [], set()
    for word in queries:
        params = urllib.parse.urlencode({
            "app_id": app_id, "app_key": app_key, "what": word, "where": where or "",
            "results_per_page": 50, "max_days_old": 7, "content-type": "application/json"})
        data = json.loads(get(f"https://api.adzuna.com/v1/api/jobs/{country}/search/1?{params}"))
        for j in data.get("results", []):
            if j.get("id") in seen:
                continue
            seen.add(j.get("id"))
            lo, hi = j.get("salary_min"), j.get("salary_max")
            sal = "" if j.get("salary_is_predicted") in ("1", 1) else "–".join(
                str(int(x)) for x in dict.fromkeys((lo, hi)) if x)
            out.append({
                "uid": f"adzuna:{j.get('id')}", "url": j.get("redirect_url", ""),
                "title": plain(j.get("title")), "company": (j.get("company") or {}).get("display_name", ""),
                "salary": sal, "posted": d10(j.get("created")), "deadline": "",
                "location": (j.get("location") or {}).get("display_name", ""),
                "text": plain(j.get("description")),
            })
        time.sleep(0.5)
    return out


# ---------- Remotive (remote jobs, open API; asks for few calls a day, so one download per run) ----------
def remotive():
    data = json.loads(get("https://remotive.com/api/remote-jobs?limit=400"))
    out = []
    for j in data.get("jobs", []):
        out.append({
            "uid": f"remotive:{j.get('id')}", "url": j.get("url", ""), "title": j.get("title", ""),
            "company": j.get("company_name", ""), "salary": j.get("salary") or "",
            "posted": d10(j.get("publication_date")), "deadline": "",
            "location": j.get("candidate_required_location") or "", "text": plain(j.get("description"))[:6000],
            "remote": True, "via": "remotive.com",
        })
    return out


# ---------- Teamtailor career sites (open RSS feed /jobs.rss), any country ----------
# config: "sources": {"teamtailor": {"career.pasha-insurance.az": "PAŞA Sığorta"}}, host -> company name.
# Many employers host their career page on Teamtailor; the page footer says "Powered by Teamtailor".
def teamtailor(sites):
    out = []
    for host, company in sites.items():
        root = ET.fromstring(get(f"https://{host}/jobs.rss"))
        for it in root.iter("item"):
            link = it.findtext("link") or ""
            city = next(it.iter("{https://teamtailor.com/locations}city"), None)
            out.append({
                "uid": "teamtailor:" + re.sub(r"\D.*", "", link.rstrip("/").rsplit("/", 1)[-1]), "url": link,
                "title": (it.findtext("title") or "").strip(), "company": company, "salary": "",
                # the feed lists only open jobs, so an old date is no reason to skip; memory handles repeats
                "posted": "", "deadline": "", "location": city.text if city is not None and city.text else "",
                "text": plain(it.findtext("description") or "")[:6000],
            })
    return out


# =====================================================================
# Azerbaijan
# =====================================================================

# ---------- jobsearch.az (server HTML; the site was rebuilt on 20.12.2026, robots.txt closes /api/) ----------
# The home page lists the 50 newest vacancies (3-4 days), enough for two runs a day.
MONTHS = {"yan": 1, "fev": 2, "mar": 3, "apr": 4, "may": 5, "iyn": 6, "iyun": 6, "iyl": 7, "iyul": 7,
          "avq": 8, "sen": 9, "okt": 10, "noy": 11, "dek": 12}


def az_date(s, today=None):
    """'Bu gün', 'Dünən', '18 dek' or '20 yan 2027' -> YYYY-MM-DD, '' if unknown."""
    today = today or dt.date.today()
    s = (s or "").strip().lower()
    if s.startswith("bu gün"):
        return str(today)
    if s.startswith("dünən"):
        return str(today - dt.timedelta(days=1))
    m = re.match(r"(\d{1,2})\s+([^\W\d]+)\.?(?:\s+(\d{4}))?", s)
    mon = m and (MONTHS.get(m.group(2)) or MONTHS.get(m.group(2)[:3]))
    if not mon:
        return ""
    try:
        d = dt.date(int(m.group(3) or today.year), mon, int(m.group(1)))
    except ValueError:
        return ""
    if not m.group(3) and d > today:  # "30 dek" seen in January is last year
        d = d.replace(year=d.year - 1)
    return str(d)


def jobsearch():
    out, seen = [], set()
    for card in re.split(r'<div class="list__item[ "]', get("https://jobsearch.az/"))[1:]:
        m = re.search(r'href="/vacancies/([^"?]+-(\d+))"', card)
        t = re.search(r'<h3 class="list__item__title">(.*?)</h3>(.*?)</a>', card, re.S)
        if not m or not t or m.group(2) in seen:
            continue
        seen.add(m.group(2))
        dates = (az_date(html.unescape(x)) for x in re.findall(r"<span>([^<]+)</span>", card))
        sal = re.search(r'<li class="money">(.*?)</li>', card, re.S)
        sal = plain(sal.group(1)) if sal else ""
        out.append({
            "uid": f"jobsearch:{m.group(2)}", "url": f"https://jobsearch.az/vacancies/{m.group(1)}",
            "title": plain(t.group(1)), "company": plain(t.group(2)),
            "salary": sal if re.search(r"\d", sal) else "", "posted": next((d for d in dates if d), ""),
            "deadline": "", "location": "", "text": "",
        })
    if not out:  # a changed layout must show up as an error, not as "nothing new"
        raise ValueError("no vacancies on the home page, layout changed?")
    return out


def jobsearch_detail(v):
    page = get(v["url"])
    m = re.search(r'class="content-text"[^>]*>(.*?)<div class="tab__buttons', page, re.S)
    if not m:
        raise ValueError("no vacancy text, layout changed?")
    v["text"] = plain(m.group(1))
    d = re.search(r'class="vacancy__deadline">(.*?)</div>', page, re.S)
    d = re.search(r"\d{1,2}\s+[^\W\d]+\s+\d{4}", plain(d.group(1))) if d else None
    v["deadline"] = az_date(d.group(0)) if d else ""


# ---------- hellojob.az (server HTML + JSON-LD on detail) ----------
def hellojob(queries):
    out, seen = [], set()
    for word in queries:
        page = get(f"https://www.hellojob.az/vakansiyalar?q={q(word)}")
        for block in page.split('class="vacancies__item')[1:]:
            m = re.search(r'href="(https://www\.hellojob\.az/vakansiya/[^"]+)"', block)
            t = re.search(r'vacancies__title[^>]*>([^<]+)<', block)
            if not m or not t or m.group(1) in seen:
                continue
            seen.add(m.group(1))
            c = re.search(r'vacancies__company-name[^>]*>([^<]+)<', block)
            uid = re.search(r"-(\d+)$", m.group(1))
            out.append({
                "uid": "hellojob:" + (uid.group(1) if uid else m.group(1).rsplit("/", 1)[-1]),
                "url": m.group(1), "title": html.unescape(t.group(1).strip()),
                "company": html.unescape(c.group(1).strip()) if c else "",
                "salary": "", "posted": "", "deadline": "", "location": "", "text": "",
            })
    return out


def jsonld_detail(v):
    page = get(v["url"])
    for m in re.finditer(r'<script type="application/ld\+json">(.*?)</script>', page, re.S):
        try:
            d = json.loads(m.group(1))
        except ValueError:
            continue
        for d in d if isinstance(d, list) else [d]:
            if d.get("@type") == "JobPosting":
                if v.pop("slug_title", False):
                    v["title"] = plain(d.get("title")) or v["title"]
                    v["company"] = v["company"] or plain((d.get("hiringOrganization") or {}).get("name"))
                v["posted"] = v["posted"] or d10(d.get("datePosted"))
                v["deadline"] = v["deadline"] or d10(d.get("validThrough"))
                loc = d.get("jobLocation") or {}
                loc = loc[0] if isinstance(loc, list) and loc else loc
                v["location"] = v["location"] or ((loc.get("address") or {}).get("addressLocality") or "")
                bs = (d.get("baseSalary") or {}).get("value") or {}
                if isinstance(bs, dict) and (bs.get("minValue") or bs.get("value")):
                    v["salary"] = v["salary"] or "–".join(
                        str(int(x)) for x in (bs.get("minValue") or bs.get("value"), bs.get("maxValue")) if x)
                v["text"] = plain(d.get("description"))
                return
    main = re.search(r"<main.*?</main>", page, re.S)
    v["text"] = plain(main.group(0) if main else page)[:6000]


# ---------- position.az (server HTML table) ----------
def position(queries):
    out, seen = [], set()
    for word in queries:
        page = get(f"https://position.az/az/search?search={q(word)}")
        for row in re.findall(r"<tr[^>]*>(.*?)</tr>", page, re.S):
            cells = re.findall(r'<a href="(https://position\.az/az/vacancy/[^"]+)">\s*(.*?)\s*</a>', row, re.S)
            if len(cells) < 2 or cells[0][0] in seen:
                continue
            url = cells[0][0]
            seen.add(url)
            dates = re.findall(r"\d{4}-\d{2}-\d{2}", row)
            out.append({
                "uid": "position:" + url.rsplit("-", 1)[-1], "url": url,
                "title": html.unescape(plain(cells[0][1])), "company": html.unescape(plain(cells[1][1])),
                "salary": "", "posted": dates[0] if dates else "",
                "deadline": dates[1] if len(dates) > 1 else "", "location": "", "text": "",
            })
    return out


def position_detail(v):
    page = get(v["url"])
    main = re.search(r'class="[^"]*vacancy[^"]*".*?</(section|article)>', page, re.S)
    v["text"] = plain(main.group(0) if main else page)[:6000]


# ---------- jobs.glorri.az (open JSON API, banks and big companies) ----------
def glorri():
    out, off = [], 0
    while True:
        d = json.loads(get(f"https://api.glorri.az/job-service-v2/jobs/public?offset={off}&limit=20"))
        ents = d.get("entities", [])
        for e in ents:
            comp = e.get("company") or {}
            out.append({
                "uid": f"glorri:{e['slug']}",
                "url": f"https://jobs.glorri.az/vacancies/{comp.get('slug', '')}/{e['slug']}",
                "title": e.get("title", ""), "company": comp.get("name", ""), "salary": "",
                "posted": d10(e.get("postedDate")), "deadline": "",
                "location": e.get("location") or "", "text": e.get("jobFunction") or "",
                "remote": e.get("isRemote"),
            })
        off += 20
        if not ents or off >= d.get("totalCount", 0) or off > 2000:
            return out
        time.sleep(0.3)


# ---------- banker.az (RSS, banks) ----------
def banker():
    root = ET.fromstring(get("https://banker.az/jobs/feed/"))
    out = []
    for it in root.iter("item"):
        title = html.unescape(it.findtext("title") or "")
        comp = ""
        if "–" in title:
            title, comp = [x.strip() for x in title.rsplit("–", 1)]
        link = it.findtext("link") or ""
        pub = it.findtext("pubDate") or ""
        try:
            posted = time.strftime("%Y-%m-%d", time.strptime(pub[5:16], "%d %b %Y"))
        except ValueError:
            posted = ""
        out.append({
            "uid": "banker:" + link.rstrip("/").rsplit("/", 1)[-1], "url": link, "title": title,
            "company": comp, "salary": "", "posted": posted, "deadline": "", "location": "",
            "text": plain(it.findtext("{http://purl.org/rss/1.0/modules/content/}encoded") or it.findtext("description") or ""),
        })
    return out


# ---------- smartjob.az (sitemap: every vacancy with its last change date) ----------
# robots.txt closes /api/, so the open sitemap is used; title comes from the link, details from JSON-LD.
FRESH_DAYS = 7


def _sitemap(url):
    """[(loc, lastmod YYYY-MM-DD)] from a sitemap urlset."""
    return re.findall(r"<loc>\s*([^<\s]+)\s*</loc>\s*<lastmod>\s*(\d{4}-\d{2}-\d{2})", get(url))


def _recent(day):
    try:
        return (dt.date.today() - dt.date.fromisoformat(day)).days <= FRESH_DAYS
    except ValueError:
        return False


def smartjob():
    out = []
    for loc, day in _sitemap("https://smartjob.az/sitemaps/jobs/1"):
        if not _recent(day):
            continue
        slug = loc.rstrip("/").rsplit("/", 1)[-1]
        words, _, sid = slug.rpartition("-")
        out.append({
            "uid": f"smartjob:{sid}", "url": loc, "title": (words or slug).replace("-", " ").capitalize(),
            "slug_title": True, "company": "", "salary": "", "posted": day, "deadline": "", "location": "",
            "text": "",
        })
    return out


# ---------- fed.az (finance news site: vacancies of banks, insurers, funds) ----------
# Search pages are closed in robots.txt; the vacancy sitemap and the article pages are open.
FED_MAX = 40   # article pages per run


def fed():
    out = []
    items = [(loc, day) for loc, day in _sitemap("https://fed.az/az/sitemap-vakansiyalar.xml") if _recent(day)]
    for loc, day in sorted(items, key=lambda x: x[1], reverse=True)[:FED_MAX]:
        page = get(loc)
        body = re.search(r'itemprop="articleBody">(.*?)</div>', page, re.S)
        if not body:
            continue
        paras = [plain(p) for p in re.findall(r"<p>(.*?)</p>", body.group(1), re.S)]
        paras = [p for p in paras if p]
        if len(paras) < 2:
            continue
        text = plain(body.group(1))
        dl = re.search(r"son tarix\W*(\d{1,2}\s+[^\W\d]+\.?\s+\d{4})", text.lower())
        out.append({
            "uid": "fed:" + loc.rstrip("/").rsplit("-", 1)[-1], "url": loc, "title": paras[1][:200],
            "company": paras[0][:120], "salary": "", "posted": day,
            "deadline": az_date(dl.group(1)) if dl else "", "location": "", "text": text[:6000],
        })
        time.sleep(0.5)
    return out


# ---------- work.az (server HTML: the newest vacancies on the first page) ----------
def workaz():
    out = []
    page = get("https://www.work.az/vakansiyalar")
    today = dt.date.today()
    for href, card in re.findall(r'<a class="relative w-full[^"]*" href="(/vakansiyalar/[^"]+)">(.*?)</a>', page, re.S):
        texts = [t for t in (plain(x) for x in re.split(r"<[^>]+>", card)) if len(t) > 2]  # skip logo letters
        if len(texts) < 2:
            continue
        posted = ""
        m = re.search(r"\b(\d{1,2}) (yan|fev|mar|apr|may|iyn|iyl|avq|sen|okt|noy|dek)", " ".join(texts).lower())
        if m:
            mon = MONTHS[m.group(2)]
            year = today.year - (1 if mon > today.month else 0)
            try:
                posted = dt.date(year, mon, int(m.group(1))).isoformat()
            except ValueError:
                pass
        out.append({
            "uid": "workaz:" + href.rsplit("/", 1)[-1], "url": "https://www.work.az" + href, "title": texts[0],
            "company": texts[1], "salary": "", "posted": posted, "deadline": "", "location": "", "text": "",
        })
    return out


# =====================================================================
# Telegram channel previews (t.me/s/...), any country
# =====================================================================
KNOWN = {"jobsearch.az": "jobsearch", "boss.az": "boss", "hellojob.az": "hellojob", "position.az": "position",
         "glorri.az": "glorri", "banker.az": "banker", "smartjob.az": "smartjob", "fed.az": "fed",
         "work.az": "workaz", "vakansiya.biz": "vakansiya.biz", "tinyurl.com": "telegram", "t.me": "telegram"}
T_LABEL = r"(vəzifə|vakansiya|вакансия|должность|position|role|job)\s*:\s*"
C_LABEL = r"(şirkət|компания|company|employer)\s*:\s*"
TITLE_LINE = re.compile(r"^(💼|🎯|📌|" + T_LABEL + ")", re.I)
COMPANY_LINE = re.compile(r"^(🏢|" + C_LABEL + ")", re.I)
URL_RX = re.compile(r"https?://\S+")
# lines that are instructions, not a vacancy title ("send your CV to ...", "apply here")
NOT_TITLE = re.compile(r"\bcv\b|cv-|@|göndər|müraciət|qeyd et|ətraflı|link:|apply|send|details|отправ|резюме|подробн|ссылк")


def _field(line, label):
    s = re.sub(r"^[^\w]+", "", line)          # leading emoji and spaces
    s = re.sub("^" + label, "", s, flags=re.I)
    return URL_RX.sub("", s).strip(" -—:|")


def tg_uid(url, src, post, title):
    """Same uid as the direct collector gives, so one vacancy is not sent twice."""
    path = urllib.parse.urlparse(url).path.rstrip("/")
    if src == "boss":
        m = re.search(r"/vacancies/(\d+)", path)
        if m:
            return f"boss:{m.group(1)}"
    if src == "hellojob":
        m = re.search(r"-(\d+)$", path)
        return "hellojob:" + (m.group(1) if m else path.rsplit("/", 1)[-1])
    if src in ("position", "smartjob"):
        return f"{src}:" + path.rsplit("-", 1)[-1]
    m = re.search(r"-(\d+)$", path)
    return f"{src}:{m.group(1)}" if m else f"tg:{post}:{title}"


def telegram(channels):
    """Returns (vacancies, unknown_domains).

    Posts list vacancies as a title line (💼, 🎯, 📌, "Vəzifə:", "Position:", "Должность:" ... or just the line
    before the link), an optional company line (🏢, "Şirkət:", "Company:", "Компания:") and a line with the link.
    """
    out, domains = [], {}
    for ch in channels:
        try:
            page = get(f"https://t.me/s/{ch}")
        except Exception:
            continue
        for post, body, when in re.findall(
                r'data-post="([^"]+)".*?tgme_widget_message_text[^>]*>(.*?)</div>.*?datetime="([^"]+)"', page, re.S):
            text = html.unescape(re.sub(r"<br\s*/?>", "\n", re.sub(r"<(?!br)[^>]+>", "", body)))
            for link in re.findall(r'href="(https?://[^"]+)"', body):
                host = urllib.parse.urlparse(link).netloc.lower().removeprefix("www.")
                if host and not any(host.endswith(k) for k in KNOWN):
                    domains[host] = domains.get(host, 0) + 1
            title = comp = prev = ""
            for line in (x.strip() for x in text.split("\n")):
                m = URL_RX.search(line)
                if TITLE_LINE.search(line):
                    title = _field(line, T_LABEL)
                elif COMPANY_LINE.search(line):
                    comp = _field(line, C_LABEL)
                elif line and not m and not NOT_TITLE.search(line.lower()):
                    prev = line
                if m and (title or prev):
                    url = m.group(0)
                    t = re.sub(r"\s+-\s+(əmək haqqı|maaş|salary|зарплата|[\d\s.,–-]+\s*azn).*$", "", title or prev,
                               flags=re.I)
                    t = re.sub(r"^[^\w(«\"]+", "", t).strip()  # leading emoji, dashes, bullets
                    host = urllib.parse.urlparse(url).netloc.lower().removeprefix("www.")
                    src = next((v for k, v in KNOWN.items() if host.endswith(k)), host)
                    out.append({"uid": tg_uid(url, src, post, t), "url": url, "title": t, "company": comp,
                                "salary": "", "posted": when[:10], "deadline": "", "location": "", "text": "",
                                "via": f"t.me/{ch}"})
                    title = comp = prev = ""
    return out, domains
