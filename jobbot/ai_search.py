"""Optional source: Claude searches the whole web for vacancies that fit one profile.

Works only when ANTHROPIC_API_KEY is set and the `anthropic` package is installed
(the GitHub workflow installs it by itself when the secret exists). Runs once a day per
profile to keep the cost down. Settings live in config.json -> sources.ai.
"""
import json
import os
import re

# models that accept the server-side refusal fallback ("default" routing)
FALLBACK_MODELS = {"claude-opus-5-5", "claude-opus-5", "claude-sonnet-5-5", "claude-fable-5-2", "claude-fable-5-1"}

PROMPT = """Find open job vacancies on the web for one person.

About the person and the work they want:
{brief}

Where: {where}. Remote work: {remote}.
Search in these languages: {langs}.
Only vacancies published in the last {days} days that are still open.
Skip these links, the person has already seen them:
{skip}

Use web search. Prefer the employer's own page or a large job board over reposts.
Never make up a link: every url must come from a search result you saw.

Reply with a JSON array only, best match first, at most {n} items:
[{{"title": "...", "company": "...", "url": "https://...", "location": "...", "posted": "YYYY-MM-DD or empty", "salary": "or empty", "why": "one short reason it fits"}}]
Reply [] if nothing fits."""


def enabled():
    if not os.environ.get("ANTHROPIC_API_KEY"):
        return False
    try:
        import anthropic  # noqa: F401
    except ImportError:
        print("ai: ANTHROPIC_API_KEY is set but the package is missing: pip install anthropic")
        return False
    return True


def search(p, cfg, skip_urls):
    import anthropic

    ai = (cfg.get("sources") or {}).get("ai") or {}
    model = ai.get("model") or "claude-opus-5-5"
    prompt = PROMPT.format(
        brief=p.get("ai_brief") or ", ".join(p.get("queries", [])),
        where=", ".join(p.get("locations_human") or p.get("locations") or ["any"]),
        remote="yes" if p.get("remote_ok") else "no",
        langs=", ".join(p.get("search_languages") or ["English"]),
        days=cfg.get("max_age_days", 7),
        skip="\n".join(list(skip_urls)[-40:]) or "(none)",
        n=ai.get("max_results", 10),
    )
    tool = {"type": "web_search_20260209", "name": "web_search", "max_uses": ai.get("max_searches", 5)}
    loc = p.get("user_location")  # {"city": "Baku", "country": "AZ"} helps local results
    if loc:
        tool["user_location"] = {"type": "approximate", **loc}
    kwargs = dict(model=model, max_tokens=16000, tools=[tool],
                  output_config={"effort": ai.get("effort", "medium")})

    client = anthropic.Anthropic()
    messages = [{"role": "user", "content": prompt}]
    for _ in range(4):  # a long search turn can pause; send it back to continue
        if model in FALLBACK_MODELS:
            resp = client.beta.messages.create(messages=messages, betas=["server-side-fallback-2026-07-01"],
                                               fallbacks="default", **kwargs)
        else:
            resp = client.messages.create(messages=messages, **kwargs)
        if resp.stop_reason != "pause_turn":
            break
        messages = messages + [{"role": "assistant", "content": resp.content}]
    if resp.stop_reason == "refusal":
        print("ai: request declined")
        return []

    text = "".join(getattr(b, "text", "") for b in resp.content if b.type == "text")
    m = re.search(r"\[\s*(\{.*\})?\s*\]", text, re.S)
    try:
        items = json.loads(m.group(0)) if m else []
    except ValueError:
        print("ai: answer was not JSON:", text[:200])
        return []
    out = []
    for it in items:
        url = (it.get("url") or "").strip()
        if not url.startswith("http") or url in skip_urls:
            continue
        out.append({
            "uid": "ai:" + url, "url": url, "title": it.get("title") or "", "company": it.get("company") or "",
            "salary": it.get("salary") or "", "posted": (it.get("posted") or "")[:10], "deadline": "",
            "location": it.get("location") or "", "text": it.get("why") or "", "ai_why": it.get("why") or "",
        })
    return out
