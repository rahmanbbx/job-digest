# Profile guide: from a CV to `config.json`

One entry in `profiles` per person. All patterns are Python regular expressions. Matching ignores case and
the letters ə ö ü ğ ı ş ç (and the dot of İ): `şəbəkə` also finds `SEBEKE` and `Şəbəkə`, `\\bit\\b` finds `İT`.
Write patterns in lower case. In JSON a backslash is doubled: `\\b` means `\b`.

## Fields

| Field | What it does |
| --- | --- |
| `key` | Short id, Latin letters: `anna`, `ali2`. Used in the bot's memory. Never change it later. |
| `header` | First line of the digest, Telegram HTML allowed: `🧾 <b>Anna · designer jobs</b>`. |
| `chats` | Chat ids that get this person's digest (strings). The admin gets it anyway when `admin_gets_all` is true. |
| `min_score` | 1 to 5, default 3. Lower to 2 if good jobs go missing. |
| `locations` | Lower-case pieces of the city name as job sites write it: `["bak", "baku"]`, `["berlin"]`, `["warszaw", "warsaw"]`. Jobs with an empty location pass. Empty list = any place. |
| `other_places` | Optional regex of other towns in the same country. A title that names one of them and none of `locations` is dropped (branch ads: `Xaçmaz filialı - kassir`). |
| `locations_human` | Readable place for AI search: `["Berlin, Germany"]`. |
| `search_location` | Place sent to Jooble and Adzuna: `"Berlin"`. |
| `user_location` | Helps AI search find local results: `{"city": "Berlin", "country": "DE", "timezone": "Europe/Berlin"}`. |
| `remote_ok` | true if remote jobs are fine. |
| `remote_regions` | When remote: lower-case words the job's allowed region must contain, e.g. `["worldwide", "europe", "anywhere"]`. Empty = any. |
| `night_block` | true puts night-shift jobs into their own block at the end (for people who accept them). |
| `age` | Number or null. Only with the user's consent. |
| `search_languages` | Languages of ads for AI search: `["German", "English"]`. |
| `ai_brief` | 2 to 4 sentences for AI search: experience, key skills, wanted roles, unwanted roles, place. No name, no contacts. |
| `queries` | 4 to 15 search words for job sites, in every language ads are written in: role names first, then key skills. |
| `api_queries` | 2 to 4 queries for Jooble/Adzuna (they have daily limits). Default: first 4 `queries`. |
| `title_include` | A job is considered only if its title matches. A regex string or a list of regexes. |
| `title_exclude` | Title words that drop the job: seniority the person does not want, other professions that share words. |
| `company_in` | Optional regex of employers (e.g. banks). With it, a title that misses `title_include` still passes when the company matches and the title matches `company_title_in`. |
| `company_title_in` | Entry roles accepted at `company_in` employers: `specialist|operator|analyst|junior|intern`. |
| `company_strong` | `{regex: label}` on the company name, counts like `strong`: `{"bank|insurance": "bank"}`. |
| `core` | Optional regex: titles that are the person's main role get a bonus. |
| `strong` | `{regex: label}`: important skills from the CV. Each hit raises the score; the label is shown in the digest. |
| `weak` | `{regex: label}`: nice-to-have skills, half the weight. |
| `minus` | `{regex: label}`: requirements the person lacks (language, certificate, many years). −1 each, label shown. |
| `hard_minus` | `{regex: label}`: things that rule a job out (e.g. "women only" for a man). −3 each. |

Score = 2 + min(3, (2·strong + weak + 2·core) // 2) − minus − 3·hard_minus − 2 if the age range excludes the
person, kept between 1 and 5.

## How to build it from a CV

1. **Role words**: the current and previous job titles, plus the titles the person wants, in every language
   used by ads in that country (for Baku: Azerbaijani, Russian, English; for Warsaw: Polish, English).
   Include spelling variants without special letters (`illüstrator|illustrator`). These go to `title_include`
   and the first `queries`.
2. **Exclusions**: titles that contain the role word but are not wanted: `chief|head of|director|senior|lead`
   for a junior, `teacher` when the person left teaching, `sales` when they do not want sales.
   Check `title_include` against `title_exclude`: no wanted title may match an exclusion.
3. **Skills**: tools, systems, laws, reports, software from the CV → `strong` (3 to 8 of them). Generic office
   skills → `weak`.
4. **Gaps**: what ads often require that the CV lacks (fluent English, a certificate, 5+ years) → `minus`.
5. Keep regexes simple. Use `\\b` around short words (`\\b1 ?c\\b`, `\\bvat\\b`) so they do not match inside
   other words. Test with `python jobbot/run.py --check` (it compiles every regex).

## Azerbaijan site specifics

- Search words (`queries`) are used by hellojob.az and position.az. jobsearch.az (50 newest), smartjob.az
  and fed.az (last 7 days), work.az (first page), glorri and banker.az are downloaded whole and filtered by
  `title_include`, so the title words matter more than the queries.
- smartjob.az gives only a title made from the link; the real title is read from the vacancy page and
  checked against the filters again.
- Telegram channels in the example config cover most Azerbaijani job sites: `position_az`, `hellojobaz`,
  `smartjobaz`, `bossaz` (boss.az itself blocks GitHub), `vakansiya_biz`, `crjaz` (IT), `tecrubeproqrami`
  (internships).
- For Baku only, keep `other_places` from the example.

## Example of a finished profile (not Azerbaijan)

```json
{
  "key": "marta",
  "header": "💻 <b>Marta · QA jobs</b>",
  "chats": ["123456789"],
  "locations": ["krak", "cracow"],
  "locations_human": ["Kraków, Poland"],
  "search_location": "Kraków",
  "user_location": {"city": "Kraków", "country": "PL", "timezone": "Europe/Warsaw"},
  "remote_ok": true,
  "remote_regions": ["europe", "poland", "worldwide", "anywhere", "emea"],
  "night_block": false,
  "age": null,
  "search_languages": ["Polish", "English"],
  "ai_brief": "QA engineer with 2 years of manual and API testing (Postman, Jira, SQL basics), learning Python automation. Wants junior or mid QA roles in Kraków or remote in Europe. Not interested in team lead roles.",
  "queries": ["tester", "qa engineer", "quality assurance", "test automation", "tester oprogramowania"],
  "api_queries": ["qa engineer", "software tester"],
  "title_include": ["\\bqa\\b", "tester", "test(ing)? engineer", "quality assurance", "testy"],
  "title_exclude": "lead|head of|manager|senior|principal|hardware|medical",
  "core": "\\bqa\\b|tester",
  "strong": {"postman|api test": "API testing", "\\bsql\\b": "SQL", "jira": "Jira", "python|pytest": "Python"},
  "weak": {"agile|scrum": "Agile", "git\\b": "Git"},
  "minus": {"([5-9]|1[0-9])\\+? ?years": "5+ years required", "german": "German required"},
  "hard_minus": {}
}
```
