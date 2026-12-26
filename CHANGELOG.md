# Changelog

## 1.1.2 (26.12.2026)

- Vacancies over the limit of 150 pages per run wait for the next run. Before, they were scored by title
  alone, often dropped and marked as seen, so they never came.

## 1.1.1 (21.12.2026)

- `--dry` prints the digests even before `admin_chat` is set (it printed nothing before).
- Example profile: tighter title filter, so engineering titles are left out.

## 1.1.0 (21.12.2026)

- jobsearch.az: the site was rebuilt on 20.12.2026 and the old API answers 404. The home page (50 newest
  vacancies) is read instead; `/api/` is closed in robots.txt.
- New Azerbaijani sources: smartjob.az (sitemap, real title from the vacancy page), fed.az (banks, insurers,
  funds), work.az (first page).
- New worldwide source: employer career sites on Teamtailor (`sources.teamtailor`, RSS).
- Removed: boss.az (answers 403 to GitHub servers since 12.12.2026; part of it comes through @bossaz) and
  futindor (catalogue frozen). Example channels: `futindor_az`, `bancoaz` out; `vakansiya_biz`, `crjaz`,
  `tecrubeproqrami` in. The profile field `az` is no longer used.
- Telegram: understands more post formats (🎯, title on the line before the link, salary after the title),
  skips instruction lines, gives the same id as the site's own collector, and drops a post without a company
  when a site already gave the same title.
- Matching ignores case and ə ö ü ğ ı ş ç; capital İ no longer breaks matches.
- New profile fields: `other_places` (drop branch ads in other towns), `company_in` + `company_title_in`
  (entry roles at chosen employers, e.g. banks), `company_strong`.
- Memory per person: a vacancy sent to one person can still reach another. Old shared memory is kept for
  the people already configured.
- A resting source wakes up when the set of people changes; "has not opened for N days" counts days.
- Messages Telegram did not accept are retried for 7 days (`state/pending.json`); the admin is told.
- Weekly report covers 30 days, not 30 runs. Up to 150 vacancy pages read per run (was 80).
- Workflow: `git pull --rebase` before saving `state/`, so a push during the run no longer loses the memory.

## 1.0.1

- Plugin manifest declares the skill path.

## 1.0.0

- First public version.
