# job-digest

A Telegram bot that sends a short list of new vacancies twice a day, picked for one person's CV.
It runs on GitHub Actions for free, so your computer can stay off. A Claude Code skill reads the CV,
asks a few questions, writes the search profile and walks you through the rest.

[Русский](#русский) · [Azərbaycanca](#azərbaycanca)

What a digest looks like:

```
🎨 Anna · graphic designer jobs
01.12.2026 · 6 new jobs

🔥 Closing soon
1. Graphic designer · Example LLC
💰 1200 AZN · ⏳ 04.12 · jobsearch.az
branding, Figma, Adobe tools
🔗 https://jobsearch.az/vacancies/...

✅ Best matches
2. Brand designer · ...
```

## What you need

Required:

1. A GitHub account (free).
2. Your own **private** copy of this repository, made with **Use this template**. Don't fork it: a fork of a
   public repository is public, and GitHub turns off scheduled runs in forks.
3. A Telegram bot. In Telegram open [@BotFather](https://t.me/BotFather), send `/newbot` and keep the token.
   Everyone who should get a digest opens the bot and presses **Start** once.
4. The CV of each person you search for (PDF, DOCX or text).
5. git and Python 3.9+ on your computer, for a test run before the first real one.
6. [Claude Code](https://claude.com/claude-code) for the guided setup. You can also set everything up by hand (see below).

Optional, each adds more vacancies:

| Source | Countries | Key | Cost |
| --- | --- | --- | --- |
| [Jooble](https://jooble.org/api/about) | many countries, one country per key | `JOOBLE_KEY` | free, 100 requests a day |
| [Adzuna](https://developer.adzuna.com) | UK, US, DE, FR, NL, PL, IN, AU, CA and about ten more | `ADZUNA_APP_ID`, `ADZUNA_APP_KEY` | free |
| [Remotive](https://remotive.com) | remote jobs | none | free |
| Public Telegram job channels | any | none | free |
| Employer career sites on Teamtailor (RSS) | any | none | free |
| Azerbaijan: jobsearch.az, hellojob.az, position.az, glorri, banker.az, smartjob.az, fed.az, work.az | Azerbaijan | none | free |
| AI web search with Claude, once a day | any | `ANTHROPIC_API_KEY` | paid, see [Cost](#cost) |

## Install

### Option A: plugin, then let the skill create your copy

In Claude Code:

```
/plugin marketplace add rahmanbbx/job-digest
/plugin install job-digest@job-digest
```

Then run `/job-digest:job-digest`. The skill shows what you need, creates your private copy (with
the [GitHub CLI](https://cli.github.com) if you have it, otherwise it tells you which button to press)
and continues inside it.

### Option B: template first

1. Press **Use this template** → **Create a new repository** → **Private**.
2. Clone your copy and open Claude Code in its folder.
3. Run `/job-digest`. The skill comes with the repository.

The skill then:

1. creates `.env` for your tokens (it is git-ignored; you paste the tokens yourself, never into the chat);
2. finds the chat ids of the people who pressed Start;
3. reads the CV from `cv/` (git-ignored too) and asks what the CV doesn't say: city, remote work, roles to skip;
4. writes `config.json` and shows you the profile in plain words;
5. runs a dry collection so you can see the real list and tune it;
6. sets the schedule and the GitHub secrets, commits after you agree, and starts a test run.

## Manual setup

1. Copy `config.example.json` to `config.json` and edit it. Every field is explained in
   [profile-guide.md](.claude/skills/job-digest/profile-guide.md).
2. Copy `.env.example` to `.env` and fill in `TG_BOT_TOKEN` and any optional keys.
3. Test: `python jobbot/run.py --check`, then `python jobbot/run.py --dry`.
4. Add the same keys as repository secrets: **Settings** → **Secrets and variables** → **Actions**.
5. Set your times in `.github/workflows/digest.yml` (UTC, minutes off the hour, like `17 5 * * *`).
6. Commit `config.json`, push, and run the workflow once from the **Actions** tab with mode `--test`.

## Commands

| Command | What it does |
| --- | --- |
| `python jobbot/run.py --check` | checks config, regexes, keys and the bot token; sends nothing |
| `python jobbot/run.py --chats` | lists chats that wrote to the bot, with their ids |
| `python jobbot/run.py --dry` | collects for real and prints the digests; sends and saves nothing |
| `python jobbot/run.py --test` | sends the digests to the admin chat only; saves nothing |
| `python jobbot/run.py --resend` | builds today's digest again and sends it to the admin |
| `python jobbot/run.py --report` | adds the weekly source report (it also comes by itself on Mondays) |
| `python jobbot/run.py` | the real run: sends to everyone and saves the memory |

The same modes are in the **Run workflow** menu on GitHub.

## How it picks vacancies

Each run collects from every source that is switched on, keeps titles that match the profile, drops
other cities, old ads, closed ads and anything this person already got, then scores the rest from 1 to 5: skills
from the CV raise the score, requirements the person lacks lower it. Matching ignores case and letters like
ə, ş, ı, İ, so `şəbəkə` in a profile also finds `sebeke` in an ad. Only scores of 3 and up are sent, at most
15 a day; the rest wait for the next run.

The bot remembers what it sent in `state/` and commits it back to your repository after every run. Each person
has their own memory, so a vacancy sent to one person can still reach another. Messages Telegram did not
accept (the bot was blocked or removed from a group) are kept and tried again for 7 days, and the admin is told.
The bot also learns which sources help: a source that gave nothing useful for 14 runs is checked every third
day only (adding a person wakes every source up again), and the admin gets a weekly report on sources and on
new job sites seen in Telegram channels.

## Updating an older copy

Your copy does not update itself. To take a new version: `git pull` first, then copy `jobbot/`,
`.github/workflows/digest.yml` and `.claude/skills/` from this repository over yours (or merge the
template as a second remote), and run `--check` and `--dry`. Your `config.json` and `state/` stay as they
are; the old shared memory is still respected for the people you already had. Since 1.1.0 remove
`boss_categories`/`futindor` (`az`) from profiles and `futindor_az`/`bancoaz` from `telegram_channels`
if you have them; they are ignored now.

## Privacy

- The CV stays on your computer in `cv/`. It never goes to GitHub.
- `config.json` holds search words, skills and chat ids, not names, phones or emails. Keep the repository private anyway.
- Tokens live in `.env` locally and in GitHub secrets. Neither is ever committed.
- With AI search on, Claude gets only the short `ai_brief` description from the profile.

## Cost

GitHub Actions is free for this: two runs a day of about 5 minutes each use about 300 of the 2000 free minutes a month
for private repositories. Jooble, Adzuna, Remotive and Telegram are free.

AI search is the only paid part. It runs once a day per person. A rough estimate per person: $6 to $10 a month
with `claude-opus-5-5`, about $2 a month with `claude-haiku-5-5`. Most of it is web search fees
($10 per 1000 searches) and the pages Claude reads. Set the model in `config.json` → `sources.ai.model`
and the limit of searches per run in `max_searches`.

## Good manners

Only sources with an open API, RSS or public pages are used. Sites that forbid automated access, such as
LinkedIn, are not included. Please keep two runs a day.

## Русский

Бот присылает в Telegram подборку свежих вакансий под резюме человека, два раза в день. Работает
бесплатно на GitHub Actions, компьютер может быть выключен.

Что нужно: аккаунт GitHub; своя **приватная** копия этого репозитория (кнопка **Use this template**, не форк);
бот от [@BotFather](https://t.me/BotFather), в котором каждый получатель один раз нажал **Start**; резюме;
git и Python 3.9+; Claude Code для настройки. По желанию: ключ Jooble (бесплатно, почти все страны),
ключи Adzuna (бесплатно, Европа, США и др.), Remotive для удалёнки, карьерные сайты работодателей на Teamtailor, ключ Anthropic для ИИ-поиска по всему
интернету (платно, от $2 до $10 в месяц на человека в зависимости от модели).

Установка: в Claude Code `/plugin marketplace add rahmanbbx/job-digest`, затем
`/plugin install job-digest@job-digest` и `/job-digest:job-digest`. Или сделайте копию из шаблона, откройте её
в Claude Code и запустите `/job-digest`. Скилл сам скажет, чего не хватает, прочитает резюме, задаст пару
вопросов, сделает пробный прогон и настроит расписание. Резюме и токены на GitHub не попадают.

## Azərbaycanca

Bot CV-yə uyğun yeni vakansiyaları gündə iki dəfə Telegram-a göndərir. GitHub Actions-da pulsuz işləyir,
kompüter söndürülü ola bilər.

Lazım olanlar: GitHub hesabı; bu repozitoriyanın öz **gizli (private)** nüsxəsi (**Use this template** düyməsi,
fork yox); [@BotFather](https://t.me/BotFather) ilə yaradılmış bot, hər alıcı botda bir dəfə **Start** basmalıdır;
CV; git və Python 3.9+; quraşdırma üçün Claude Code. İstəyə görə: Jooble açarı (pulsuz), Adzuna açarları
(pulsuz, Avropa, ABŞ və s.), uzaqdan iş üçün Remotive, bütün internetdə AI axtarışı üçün Anthropic açarı
(ödənişli). Azərbaycan saytları (jobsearch.az, hellojob.az, position.az, glorri, banker.az, smartjob.az, fed.az, work.az)
açarsız işləyir.

Quraşdırma: Claude Code-da `/plugin marketplace add rahmanbbx/job-digest`, sonra
`/plugin install job-digest@job-digest` və `/job-digest:job-digest`. Və ya şablondan nüsxə yaradın, Claude Code-da
açın və `/job-digest` yazın. Skill nəyin çatmadığını deyəcək, CV-ni oxuyacaq, bir neçə sual verəcək, sınaq
edəcək və cədvəli quracaq. CV və tokenlər GitHub-a getmir.

## License

MIT
