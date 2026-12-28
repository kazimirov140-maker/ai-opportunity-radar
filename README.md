# AI Automation Demand Radar

A small working pipeline that runs every day on GitHub Actions and publishes a live dashboard:
**new projects and jobs for n8n automation, AI agents, chatbots and scraping**.

**Live dashboard:** https://kazimirov140-maker.github.io/ai-opportunity-radar/

```
public APIs and RSS ──► normalize ──► dedupe (source ID + company/title fingerprint)
                                        │
                                        ▼
                      rule scoring (transparent keyword weights, no AI cost)
                                        │
                     ┌──────────────────┼──────────────────┐
                     ▼                  ▼                  ▼
            data/history.json    docs/data.json     Telegram digest
            (45-day history)     (dashboard)        (optional secrets)
```

## Why it is built this way

- **Rules before AI.** Most items are noise. Simple keyword rules drop them for free, and every score can be explained by the matched words shown on the dashboard. An LLM step can be added for the few items that pass.
- **Two levels of deduplication.** The same project posted on two boards is counted once.
- **One broken source never stops the run.** Each source fails independently and the error is logged.
- **Tested offline.** `pytest` runs before every collection, with no network calls.

## Sources

Freelancer.com public projects API, Remotive API, Remote OK API, Himalayas API and the We Work Remotely RSS feed. Public data only, fetched once a day, with links back to every source.

## Run locally

```bash
pip install -r requirements.txt
python -m pytest -q
python -m radar          # writes data/history.json and docs/data.json
```

Optional Telegram digest: set `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` as environment variables (or repository secrets).

## Author

Oleksii Kazymyrov, AI Automation Specialist. I build the same kind of pipelines for clients: collect data from many sources, clean and score it, and send only what matters to Telegram, Sheets or a CRM.
