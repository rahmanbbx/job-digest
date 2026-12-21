---
name: job-digest
description: Sets up and tunes a daily job-vacancy digest that arrives in Telegram and runs for free on GitHub Actions. Reads a person's CV, builds a search profile, connects job sources (Jooble, Adzuna, Remotive, public Telegram channels, Azerbaijan job sites, optional Claude web search), sets the GitHub secrets and the schedule, and runs a first test. Use it when someone types /job-digest, asks to set up a job search bot or job alerts from a CV, wants to add another person, tune what the bot sends, or asks why no vacancies came.
---

# Job digest: setup and tuning

You help a person get a daily list of fitting vacancies in Telegram. The bot code is in this repository
(`jobbot/`), runs on GitHub Actions twice a day, and is configured by one file, `config.json`.

Talk to the user in their language (Russian, Azerbaijani, English or other). Keep messages short and
practical; the user may not be a programmer. Give file paths in full. Never ask the user to paste a token,
password or API key into the chat: secrets go into the local `.env` file and into GitHub secrets only.

## Step 0. Say what is needed, before anything else

Start every first-time setup by showing this checklist in the user's language, then ask which of the
items they already have. Do not start building until they have read it.

Required:
1. **A GitHub account** (free). The bot runs there on a schedule; the computer can be off.
2. **Their own private copy of this repository**, made with "Use this template". Not a fork: a fork of a
   public repository is public, and scheduled runs are switched off in forks.
3. **A Telegram bot**: open @BotFather in Telegram, send `/newbot`, pick a name, and keep the token it gives.
   Everyone who should get the digest must open the bot and press **Start** once; for a group, add the bot
   to the group and write any message there.
4. **The CV** of each person the bot searches for (PDF, DOCX or text).
5. **git** and **Python 3.9 or newer** on this computer, to test before the first real run.
   Check with `git --version` and `python --version` (on Windows also `py --version`).

Optional (each one adds sources; all can be added later):
- **Jooble key**, free, about 100 requests a day: worldwide job search engine. The key is tied to one
  country site, so it is requested on that country's page, e.g. `https://de.jooble.org/api/about`.
- **Adzuna keys** (`app_id` + `app_key`), free at `https://developer.adzuna.com`: UK, US, Germany, France,
  Netherlands, Poland, India, Australia, Canada and about ten more countries.
- **Remotive**: remote jobs, no key needed. Turn it on when the person accepts remote work.
- **Anthropic API key** from `https://console.anthropic.com`: paid. Once a day Claude searches the whole web
  for each person. Rough cost per person: about $6 to $10 a month with `claude-opus-5-5` (best results), about
  $2 a month with `claude-haiku-5-5`. Most of the cost is web searches ($10 per 1000) and the pages read.
  Let the user choose the model; never pick the cheaper one for them silently.
- **Employer career sites on Teamtailor** (RSS, no key, any country): useful when the person targets a few
  big employers. A Teamtailor site has "Powered by Teamtailor" in the footer and a feed at `/jobs.rss`.
- Azerbaijan only: jobsearch.az, hellojob.az, position.az, glorri, banker.az, smartjob.az, fed.az and
  work.az are built in and need no keys. (boss.az answers 403 to GitHub servers and futindor stopped updating;
  both were removed in 1.1.0. Part of boss.az still comes through the @bossaz Telegram channel.)

Setup takes about 15 minutes.

## Step 1. Find or get the repository

Check whether the current folder is a copy of this repository: it has `jobbot/run.py` and
`config.example.json`.

If it is not (the skill was installed as a plugin and run elsewhere):
- With `gh` installed and logged in: `gh repo create <name> --template rahmanbbx/job-digest --private --clone`.
- Without `gh`: send the user to `https://github.com/rahmanbbx/job-digest`, button **Use this template** →
  **Create a new repository** → choose **Private** → create. Then clone it:
  `git clone https://github.com/<their-user>/<repo>.git` and continue the work inside that folder.

If `config.json` already exists, this is not a first setup: go to "Later tasks" below.

## Step 2. Local secrets file

Copy `.env.example` to `.env` yourself (it is in `.gitignore`), then give the user its full path and ask
them to paste the Telegram bot token after `TG_BOT_TOKEN=` and any optional keys they have. Wait until
they say it is done. Never print the file's values; to check, run `python jobbot/run.py --check`, which
only says whether each key works.

## Step 3. Chats

Ask everyone who should receive a digest to press Start in the bot (or write in the group with the bot).
Then run `python jobbot/run.py --chats`; it lists chat ids and names. Ask which chat is the **admin**
(gets every digest plus a short report on sources) and which chat gets which person's digest.
Group ids start with `-`. A person can get their own digest; the admin can be the same person.

## Step 4. CV → profile

Ask the user to put the CV into the `cv/` folder of the repository (create it; it is in `.gitignore`, so it
never reaches GitHub). Read it. Then ask only what the CV does not answer, in one short message:
- city and country where they look; is remote work fine (and from which regions);
- which roles they want and which they do not want (e.g. "not a manager", "no sales");
- night shifts fine or not; languages of job ads they can work in;
- the digest language (`en`, `ru`, `az`) and how the person should be named in the header.

Build the profile by the rules in `profile-guide.md` (same folder as this skill). Privacy rules:
- Never copy phone, email, address, birth date, ID numbers or employer contacts into `config.json`.
- `ai_brief` describes skills and wishes in 2 to 4 sentences, without the name or contacts. Claude receives it
  when AI search is on.
- Use `age` only if the user agrees; it lowers ads whose age range excludes the person.

Show the result as a plain summary (what we search, where, what we skip, which sources), not as JSON, and
ask the user to confirm or correct it.

## Step 5. Sources

Write `config.json` from `config.example.json`, keeping only what fits:
- Azerbaijan: `az_sites: true` and the Azerbaijani `telegram_channels` from the example. Keep `other_places`
  in the profile when the person wants Baku only: branch ads name the town only in the title.
- Teamtailor: `sources.teamtailor` maps each career site host to the company name shown in the digest,
  e.g. `{"career.pasha-insurance.az": "PAŞA Sığorta"}`. Check that `https://<host>/jobs.rss` opens. Remove the
  key when not needed.
- Other countries: `az_sites: false`, remove the Azerbaijani channels; set `jooble.host` to the country site
  the key came from (`de.jooble.org`, `uk.jooble.org`, ...; plain `jooble.org` is the US); set
  `adzuna.country` (two-letter code such as `gb`, `de`, `pl`) if Adzuna works there; `remotive: true` for
  remote work. Public Telegram job channels of that city often help: search the web for a few, check they
  post vacancies with links, and add their usernames (the part after `t.me/`).
- AI search: keep `sources.ai` and write the model the user chose. It runs only when `ANTHROPIC_API_KEY`
  exists, once a day.
- `timezone`, `currency`, `language`, `admin_chat`, `max_items` (15 is a good default).

## Step 6. Test locally until the list looks right

1. `python jobbot/run.py --check`: config, regexes, keys, bot token. Fix every problem it shows.
2. `python jobbot/run.py --dry`: collects for real and prints the digests, sends nothing, saves nothing.
   Takes a few minutes. Read it with the user:
   - wrong jobs → add words to `title_exclude`, or narrow `title_include`;
   - too few → add synonyms and other languages to `queries` and `title_include`, check `locations`;
   - good jobs with low score are missing → add skills to `strong`/`weak`, or lower `min_score` to 2.
3. Repeat until the user is happy. Then `python jobbot/run.py --test` sends the digest to the admin chat
   only, so they see how it looks in Telegram.

## Step 7. Schedule

Ask when the digest should arrive (default: 09:17 and 15:17 local time). Convert to UTC and write the cron
lines in `.github/workflows/digest.yml`. Keep the minutes off the hour (e.g. `:17`), because GitHub delays
or drops many runs set for `:00`.

## Step 8. GitHub secrets

The workflow needs the same keys as `.env`, as repository secrets with the same names:
`TG_BOT_TOKEN` (required), `JOOBLE_KEY`, `ADZUNA_APP_ID`, `ADZUNA_APP_KEY`, `ANTHROPIC_API_KEY`.
- With `gh`: `gh secret set -f .env` uploads every line of `.env` at once. Ask the user to delete the
  lines that have no value first, then check the names with `gh secret list` (it never shows values).
- Without `gh`: the user opens `https://github.com/<owner>/<repo>/settings/secrets/actions` →
  **New repository secret**, one per key, values copied from their `.env`.

## Step 9. Save and start

1. Run `git status` and make sure `cv/` and `.env` are not listed. Show the user which files will be
   committed (`config.json`, maybe the workflow), and commit and push only after they say yes.
2. First run on GitHub: repository → **Actions** → **Job digest** → **Run workflow**, mode `--test`
   (admin only). If it arrives, run once more with `real`. From now on it runs by itself.
3. Tell the user: the bot saves its memory (`state/`) into the repository after every run, so before
   editing locally they should `git pull`.

## Later tasks

- **Add a person**: Steps 3 and 4 for the new CV, append a profile with a new `key`, run `--check` and `--dry`.
  Each person has their own memory, so the new person also gets vacancies already sent to others, and
  sources that were resting are checked again.
- **Update an older copy**: see "Updating an older copy" in `README.md`. Remove `az` (boss categories,
  futindor slugs) from profiles and `futindor_az`, `bancoaz` from `telegram_channels`.
- **Tune**: open the last digest or run `--dry`, change the profile as in Step 6.
- **Nothing came**: open Actions → last run log. The admin's report shows each source as new / sent;
  `didn't open` means the site changed or blocked the run. "No new matching jobs" is a normal day.
- **Pause**: Actions → Job digest → `...` → Disable workflow.

## Troubleshooting

- `chat not found` / `bot was blocked`: that person never pressed Start or blocked the bot.
- Jooble `403`: the key belongs to another country site; fix `sources.jooble.host`. `429`: daily limit.
- A source that opens at home answers 403 on GitHub: the site blocks data-centre addresses (boss.az does
  this). Do not try to get around it; remove the source. Test new sources with a `--dry` run on GitHub.
- `pending.json` keeps growing / admin got "Telegram did not take ... messages": a person blocked the bot or
  the bot was removed from a group. Messages are retried for 7 days, then dropped.
- Workflow cannot push `state/`: repository Settings → Actions → General → Workflow permissions →
  "Read and write permissions".
- Scheduled runs stopped: GitHub turns schedules off after 60 days without commits; the state commits
  normally prevent that. Enable the workflow again on the Actions tab.
- A site's collector returns nothing for many days: its page layout changed. The code is in
  `jobbot/sources.py`; fix the parser or remove the source.

## Respect for sites

Do not add sources that forbid automated access in robots.txt or their terms (LinkedIn, vakansiya.biz and
vakansiya.az, for example; a public Telegram channel of such a site is fine). Do not get around blocks such
as Cloudflare: drop the source instead.
Prefer official APIs and RSS feeds. Keep two runs a day; do not raise the frequency.
