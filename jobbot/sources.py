"""Collectors for each vacancy source. Standard library only.

Each collector returns a list of dicts:
  uid (e.g. "boss:276053"), url, title, company, salary, posted (YYYY-MM-DD or ""),
  deadline (YYYY-MM-DD or ""), location, text (plain, may be ""), optional remote, age_from, age_to.

Worldwide sources: jooble (free key), adzuna (free key), remotive (no key).
Azerbaijan sources: jobsearch.az, boss.az, hellojob.az, position.az, glorri, banker.az, futindor.
Telegram: public channel previews (t.me/s/<channel>), any country.
"""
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


# =====================================================================
# Azerbaijan
# =====================================================================

# ---------- jobsearch.az (open JSON API) ----------
JS_H = {"X-Requested-With": "XMLHttpRequest"}


def jobsearch(queries):
    out, seen = [], set()
    for word in queries:
        data = json.loads(get(f"https://jobsearch.az/api-az/vacancies-az?hl=az&q={q(word)}", JS_H))
        for it in data.get("items", []):
            if it["id"] in seen:
                continue
            seen.add(it["id"])
            out.append({
                "uid": f"jobsearch:{it['id']}", "slug": it["slug"],
                "url": f"https://jobsearch.az/vacancies/{it['slug']}",
                "title": it["title"], "company": (it.get("company") or {}).get("title", ""),
                "salary": it.get("salary") or "", "posted": d10(it.get("created_at")),
                "deadline": "", "location": "", "text": "",
            })
    return out


def jobsearch_detail(v):
    d = json.loads(get(f"https://jobsearch.az/api-az/vacancies-az/{v['slug']}?hl=az", JS_H))
    v["text"] = plain(d.get("text"))
    v["deadline"] = d10(d.get("deadline_at"))
    v["salary"] = v["salary"] or d.get("salary") or ""


# ---------- boss.az (Apollo data inside server HTML) ----------
def _boss_nodes(page):
    for m in re.finditer(r'\.push\((\{"rehydrate".*?)\);?</script>', page, re.S):
        try:
            d = json.loads(m.group(1).replace(":undefined", ":null"))
        except ValueError:
            continue
        for v in d.get("rehydrate", {}).values():
            vac = ((v or {}).get("data") or {}).get("vacancies")
            if vac:
                return vac.get("nodes", [])
    return []


def boss(categories):
    out = []
    for cat in categories:
        for n in _boss_nodes(get(f"https://boss.az/search/vacancies?categoryIds={cat}")):
            lo, hi = n.get("salaryFrom"), n.get("salaryTo")
            sal = "–".join(str(x) for x in dict.fromkeys((lo, hi)) if x)
            out.append({
                "uid": f"boss:{n['id']}", "url": f"https://boss.az/vacancies/{n['id']}",
                "title": n.get("positionName") or "", "company": n.get("name") or "",
                "salary": sal, "posted": d10(n.get("createdAt") or n.get("bumpedAt")),
                "deadline": "", "location": n.get("location") or "",
                "text": plain((n.get("requirements") or "") + "\n" + (n.get("responsibilities") or "")),
                "age_from": n.get("ageFrom"), "age_to": n.get("ageTo"),
            })
    return out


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
            data = json.loads(m.group(1))
        except ValueError:
            continue
        for d in data if isinstance(data, list) else [data]:
            if d.get("@type") == "JobPosting":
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


# ---------- futindor.com (aggregator of 11 sites incl. smartjob, ejob, vezife, hrin) ----------
FUT_MAP = {"boss": "boss", "hello": "hellojob", "jobsearch": "jobsearch", "smart": "smartjob",
           "vezife": "vezife", "hrin": "hrin", "ejob": "ejob", "work": "workaz", "azvak": "azvak",
           "staffy": "staffy", "jobfinder": "jobfinder"}


def futindor(pages):
    out, seen = [], set()
    for slug in pages:
        page = get(f"https://futindor.com/is-elanlari/{slug}")
        for card in re.findall(r'<article class="job-card.*?</article>', page, re.S):
            m = re.search(r'<h3[^>]*><a href="(/vakansiya/[^"]+~([a-z]+)-([\w-]+))"[^>]*>(.*?)</a>', card, re.S)
            if not m or m.group(1) in seen:
                continue
            href, site, sid, title = m.groups()
            seen.add(href)
            comp = re.search(r'class="company-name".*?<a[^>]*>(.*?)</a>', card, re.S)
            sal = re.search(r'class="salary"[^>]*>(.*?)</p>', card, re.S)
            sal = plain(sal.group(1)) if sal else ""
            city = re.search(r"Şəhər</dt><dd[^>]*>(.*?)</dd>", card)
            posted = re.search(r'<time datetime="([\d-]+)"', card)
            src = FUT_MAP.get(site, site)
            out.append({
                "uid": f"{src}:{sid}", "url": "https://futindor.com" + href, "title": plain(title),
                "company": plain(comp.group(1)) if comp else "",
                "salary": sal.replace(" AZN", "") if re.search(r"\d", sal) else "",
                "posted": posted.group(1) if posted else "", "deadline": "",
                "location": plain(city.group(1)) if city else "", "text": plain(card), "via": "futindor",
            })
    return out


# =====================================================================
# Telegram channel previews (t.me/s/...), any country
# =====================================================================
KNOWN = {"jobsearch.az": "jobsearch", "boss.az": "boss", "hellojob.az": "hellojob", "position.az": "position",
         "glorri.az": "glorri", "banker.az": "banker", "futindor.com": "futindor", "smartjob.az": "smartjob",
         "t.me": "telegram"}
T_LABEL = r"(vəzifə|vakansiya|вакансия|должность|position|role|job)\s*:\s*"
C_LABEL = r"(şirkət|компания|company|employer)\s*:\s*"
TITLE_LINE = re.compile(r"^(💼|📌|" + T_LABEL + ")", re.I)
COMPANY_LINE = re.compile(r"^(🏢|" + C_LABEL + ")", re.I)


def _field(line, label):
    s = re.sub(r"^[^\w]+", "", line)          # leading emoji and spaces
    s = re.sub("^" + label, "", s, flags=re.I)
    return re.sub(r"https?://\S+", "", s).strip(" -—:|")


def telegram(channels):
    """Returns (vacancies, unknown_domains). Vacancies are taken from posts that list title + link."""
    out, domains = [], {}
    for ch in channels:
        try:
            page = get(f"https://t.me/s/{ch}")
        except Exception:
            continue
        for post, body, dt in re.findall(
                r'data-post="([^"]+)".*?tgme_widget_message_text[^>]*>(.*?)</div>.*?datetime="([^"]+)"', page, re.S):
            text = html.unescape(re.sub(r"<br\s*/?>", "\n", re.sub(r"<(?!br)[^>]+>", "", body)))
            for link in re.findall(r'href="(https?://[^"]+)"', body):
                host = urllib.parse.urlparse(link).netloc.lower().removeprefix("www.")
                if host and not any(host.endswith(k) for k in KNOWN):
                    domains[host] = domains.get(host, 0) + 1
            # split post into vacancy blocks: lines before each link
            title = comp = ""
            for line in (x.strip() for x in text.split("\n")):
                if TITLE_LINE.search(line):
                    title = _field(line, T_LABEL)
                elif COMPANY_LINE.search(line):
                    comp = _field(line, C_LABEL)
                m = re.search(r"https?://\S+", line)
                if m and title:
                    url = m.group(0)
                    host = urllib.parse.urlparse(url).netloc.lower().removeprefix("www.")
                    sid = re.search(r"-(\d+)/?$", url)
                    src = next((v for k, v in KNOWN.items() if host.endswith(k)), host)
                    uid = f"{src}:{sid.group(1)}" if sid else f"tg:{post}:{title}"
                    out.append({"uid": uid, "url": url, "title": title, "company": comp, "salary": "",
                                "posted": dt[:10], "deadline": "", "location": "", "text": "",
                                "via": f"t.me/{ch}"})
                    title = comp = ""
    return out, domains
