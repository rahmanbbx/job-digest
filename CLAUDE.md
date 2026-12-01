# job-digest

Daily Telegram digest of job vacancies picked for a person's CV, run by GitHub Actions.

- Setup and tuning: the `/job-digest` skill (`.claude/skills/job-digest/SKILL.md`). Follow it for any
  setup, "add a person", "tune" or "why no vacancies" request.
- Code: `jobbot/` (Python standard library only; `anthropic` is installed by the workflow only when
  `ANTHROPIC_API_KEY` is set). `run.py` main and modes, `sources.py` collectors, `scoring.py` filters and
  score, `ai_search.py` optional Claude web search, `i18n.py` digest texts (en, ru, az).
- Config: `config.json` (from `config.example.json`), field reference in
  `.claude/skills/job-digest/profile-guide.md`.
- Never commit `cv/`, `.env` or any CV file; never print secret values.
- The workflow commits `state/` after every run: `git pull` before local edits.
- Template repository: `rahmanbbx/job-digest` (public). The workflow skips that repository itself and
  runs only in copies.
- Plugin: the repo root is both the marketplace (`.claude-plugin/marketplace.json`) and the plugin
  (`.claude-plugin/plugin.json`, which holds the skill path). On a release bump `version` in `plugin.json`
  and check with `claude plugin validate .`; users update with `/plugin marketplace update job-digest`.
