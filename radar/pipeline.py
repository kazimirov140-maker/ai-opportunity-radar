"""Collect -> deduplicate -> score with transparent rules -> keep history.

No AI is needed for this demo: every score can be explained by the matched
keywords, which is the same "rules first" approach used in client projects.
"""
from __future__ import annotations

import hashlib
import re
from datetime import datetime, timedelta, timezone

# Category -> keyword -> weight. Matching is on whole words in title + tags + text.
CATEGORIES: dict[str, dict[str, int]] = {
    "Workflow automation": {"n8n": 5, "make.com": 4, "zapier": 4, "workflow automation": 4,
                            "automation": 2, "integromat": 3, "airtable": 1, "hubspot": 1},
    "AI agents & LLM": {"ai agent": 5, "ai agents": 5, "agentic": 4, "llm": 3, "claude": 3,
                        "openai": 3, "gpt": 2, "rag": 3, "mcp": 4, "langchain": 3, "prompt": 2},
    "Chatbots & voice": {"chatbot": 5, "chat bot": 5, "conversational ai": 4, "voice agent": 5,
                         "voice ai": 4, "whatsapp": 3, "customer support": 1},
    "Scraping & data": {"web scraping": 5, "scraping": 4, "scraper": 4, "data extraction": 4,
                        "crawler": 3, "etl": 2, "data pipeline": 3},
}
TITLE_BONUS = 2          # a keyword in the title counts extra
MIN_SCORE = 6            # below this an item is noise for this radar
HISTORY_DAYS = 45        # how long items stay in data/history.json


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9.+ ]", " ", (text or "").lower())).strip()


def fingerprint(item: dict) -> str:
    """Same job posted on two boards -> same fingerprint (company + title)."""
    key = _norm(item.get("company", "")) + "|" + _norm(item.get("title", ""))
    return hashlib.sha256(key.encode()).hexdigest()[:16]


def score(item: dict) -> dict:
    title = " " + _norm(item.get("title", "")) + " "
    body = " " + _norm(" ".join(item.get("tags", [])) + " " + item.get("text", "")) + " "
    total, cats, hits = 0, {}, []
    for cat, words in CATEGORIES.items():
        cat_score = 0
        for word, weight in words.items():
            pat = f" {word} "
            if pat in title:
                cat_score += weight + TITLE_BONUS
                hits.append(word)
            elif pat in body:
                cat_score += weight
                hits.append(word)
        if cat_score:
            cats[cat] = cat_score
            total += cat_score
    main = max(cats, key=cats.get) if cats else None
    return {**item, "score": total, "category": main, "matched": sorted(set(hits))}


def run(raw: list[dict], history: dict, now: datetime | None = None, log=print) -> dict:
    """Merge one run into history. Returns the new history dict."""
    now = now or datetime.now(timezone.utc)
    seen_ids = {(i["source"], i["source_id"]) for i in history.get("items", [])}
    seen_fp = {i["fp"] for i in history.get("items", [])}
    stats = {"raw": len(raw), "dup_id": 0, "dup_cross": 0, "low_score": 0, "new": 0}

    batch_fp: set[str] = set()
    new_items = []
    for item in raw:
        if (item["source"], item["source_id"]) in seen_ids:
            stats["dup_id"] += 1
            continue
        fp = fingerprint(item)
        if fp in seen_fp or fp in batch_fp:
            stats["dup_cross"] += 1
            continue
        batch_fp.add(fp)
        scored = score(item)
        if scored["score"] < MIN_SCORE:
            stats["low_score"] += 1
            continue
        scored.update(fp=fp, first_seen=now.isoformat())
        scored.pop("text", None)  # keep the public data file small
        new_items.append(scored)
    stats["new"] = len(new_items)

    cutoff = now - timedelta(days=HISTORY_DAYS)
    kept = [i for i in history.get("items", []) if datetime.fromisoformat(i["first_seen"]) >= cutoff]
    items = sorted(kept + new_items, key=lambda i: i["first_seen"], reverse=True)

    runs = (history.get("runs", []) + [{"at": now.isoformat(), **stats}])[-60:]
    log(f"[run] raw={stats['raw']} dup_id={stats['dup_id']} dup_cross={stats['dup_cross']} "
        f"low_score={stats['low_score']} new={stats['new']} total_kept={len(items)}")
    return {"updated": now.isoformat(), "items": items, "runs": runs}


def summary(history: dict, now: datetime | None = None) -> dict:
    """Counts per category for the last 7 and 30 days, used by the dashboard."""
    now = now or datetime.now(timezone.utc)
    out = {}
    for days in (7, 30):
        cutoff = now - timedelta(days=days)
        counts = {c: 0 for c in CATEGORIES}
        for i in history["items"]:
            if i.get("category") and datetime.fromisoformat(i["first_seen"]) >= cutoff:
                counts[i["category"]] += 1
        out[f"last_{days}d"] = counts
    return out
