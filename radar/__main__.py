"""Daily entry point: python -m radar"""
from __future__ import annotations

import json
import os
from pathlib import Path

import requests

from radar.pipeline import run, summary
from radar.sources import fetch_all

ROOT = Path(__file__).resolve().parent.parent
HISTORY = ROOT / "data" / "history.json"
PUBLIC = ROOT / "docs" / "data.json"


def notify_telegram(new_items: list[dict]) -> None:
    """Optional: send the top new items to Telegram if the secrets are set."""
    token, chat = os.getenv("TELEGRAM_BOT_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")
    if not (token and chat and new_items):
        return
    top = sorted(new_items, key=lambda i: i["score"], reverse=True)[:5]
    lines = [f"AI Opportunity Radar: {len(new_items)} new today"]
    for i in top:
        lines.append(f"\n[{i['score']}] {i['title']} at {i['company'] or 'n/a'}\n{i['category']} | {i['url']}")
    requests.post(f"https://api.telegram.org/bot{token}/sendMessage",
                  json={"chat_id": chat, "text": "\n".join(lines), "disable_web_page_preview": True},
                  timeout=20)


def main() -> None:
    history = json.loads(HISTORY.read_text(encoding="utf-8")) if HISTORY.exists() else {}
    before = {i["fp"] for i in history.get("items", [])}
    history = run(fetch_all(), history)
    HISTORY.parent.mkdir(exist_ok=True)
    HISTORY.write_text(json.dumps(history, ensure_ascii=False, indent=1), encoding="utf-8")

    public = {
        "updated": history["updated"],
        "summary": summary(history),
        "runs": history["runs"][-14:],
        "items": history["items"][:200],
    }
    PUBLIC.write_text(json.dumps(public, ensure_ascii=False), encoding="utf-8")
    notify_telegram([i for i in history["items"] if i["fp"] not in before])


if __name__ == "__main__":
    main()
