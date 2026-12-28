"""Public sources for the radar. Each fetcher returns a list of raw dicts
normalised to: source, source_id, title, company, url, published (ISO), tags, text.

Only public APIs and RSS feeds are used, at most once a day, with attribution
links back to every source on the dashboard (Remote OK and Remotive ask for it).
"""
from __future__ import annotations

import html
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

import requests

UA = {"User-Agent": "ai-opportunity-radar/1.0 (+https://github.com/kazimirov140-maker/ai-opportunity-radar)"}
TIMEOUT = 25

REMOTIVE_QUERIES = ["automation", "ai agent", "n8n", "chatbot", "llm", "scraping"]


def _clean(text: str, limit: int = 1500) -> str:
    text = re.sub(r"<[^>]+>", " ", text or "")
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()[:limit]


def _iso_from_epoch(value) -> str:
    return datetime.fromtimestamp(int(value), tz=timezone.utc).isoformat()


def _iso_from_any(value: str) -> str:
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        dt = parsedate_to_datetime(value)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat()


def parse_remotive(payload: dict) -> list[dict]:
    out = []
    for j in payload.get("jobs", []):
        out.append({
            "source": "Remotive",
            "source_id": str(j["id"]),
            "title": j.get("title", ""),
            "company": j.get("company_name", ""),
            "url": j.get("url", ""),
            "published": _iso_from_any(j.get("publication_date", "")),
            "tags": [t for t in j.get("tags", []) if isinstance(t, str)],
            "text": _clean(j.get("description", "")),
        })
    return out


def parse_remoteok(payload: list) -> list[dict]:
    out = []
    for j in payload:
        if "id" not in j or "position" not in j:
            continue  # first element is the legal notice
        out.append({
            "source": "Remote OK",
            "source_id": str(j["id"]),
            "title": j.get("position", ""),
            "company": j.get("company", ""),
            "url": j.get("url", ""),
            "published": _iso_from_epoch(j.get("epoch", 0)),
            "tags": [t for t in j.get("tags", []) if isinstance(t, str)],
            "text": _clean(j.get("description", "")),
        })
    return out


def parse_himalayas(payload: dict) -> list[dict]:
    out = []
    for j in payload.get("jobs", []):
        out.append({
            "source": "Himalayas",
            "source_id": str(j.get("guid") or j.get("applicationLink")),
            "title": j.get("title", ""),
            "company": j.get("companyName", ""),
            "url": j.get("applicationLink", ""),
            "published": _iso_from_epoch(j.get("pubDate", 0)),
            "tags": [t for t in j.get("categories", []) if isinstance(t, str)],
            "text": _clean(j.get("excerpt", "") + " " + j.get("description", "")),
        })
    return out


def parse_wwr(xml_text: str) -> list[dict]:
    out = []
    root = ET.fromstring(xml_text)
    for item in root.iter("item"):
        title = item.findtext("title") or ""
        company, _, role = title.partition(":")
        out.append({
            "source": "We Work Remotely",
            "source_id": item.findtext("guid") or item.findtext("link") or title,
            "title": role.strip() or title,
            "company": company.strip() if role else "",
            "url": item.findtext("link") or "",
            "published": _iso_from_any(item.findtext("pubDate") or ""),
            "tags": [],
            "text": _clean(item.findtext("description") or ""),
        })
    return out


FREELANCER_QUERIES = ["n8n", "make.com", "zapier", "ai agent", "chatbot", "web scraping",
                      "claude", "llm", "whatsapp bot", "automation"]


def parse_freelancer(payload: dict) -> list[dict]:
    out = []
    for p in payload.get("result", {}).get("projects", []):
        b, cur = p.get("budget") or {}, (p.get("currency") or {}).get("code", "")
        budget = ""
        if b.get("minimum"):
            hi = f"-{int(b['maximum'])}" if b.get("maximum") else "+"
            budget = f"{int(b['minimum'])}{hi} {cur}" + (" /hr" if p.get("type") == "hourly" else "")
        out.append({
            "source": "Freelancer.com",
            "source_id": str(p["id"]),
            "title": p.get("title", ""),
            "company": "",
            "url": "https://www.freelancer.com/projects/" + p.get("seo_url", str(p["id"])),
            "published": _iso_from_epoch(p.get("time_submitted", 0)),
            "tags": [j.get("name", "") for j in p.get("jobs") or []],
            "text": _clean(p.get("description") or p.get("preview_description") or ""),
            "budget": budget,
            "bids": (p.get("bid_stats") or {}).get("bid_count"),
        })
    return out


def fetch_all(log=print) -> list[dict]:
    """Fetch every source. A failing source is logged and skipped, never fatal."""
    items: list[dict] = []
    jobs = [
        ("Freelancer.com", lambda: [x for q in FREELANCER_QUERIES for x in parse_freelancer(
            requests.get("https://www.freelancer.com/api/projects/0.1/projects/active/",
                         params={"query": q, "limit": 50, "full_description": "true", "job_details": "true",
                                 "sort_field": "time_updated"}, headers=UA, timeout=TIMEOUT).json())]),
        ("Remotive", lambda: [x for q in REMOTIVE_QUERIES for x in parse_remotive(
            requests.get("https://remotive.com/api/remote-jobs", params={"search": q, "limit": 50},
                         headers=UA, timeout=TIMEOUT).json())]),
        ("Remote OK", lambda: parse_remoteok(
            requests.get("https://remoteok.com/api", params={"tag": "ai"}, headers=UA, timeout=TIMEOUT).json())),
        ("Himalayas", lambda: parse_himalayas(
            requests.get("https://himalayas.app/jobs/api", params={"limit": 100}, headers=UA, timeout=TIMEOUT).json())),
        ("We Work Remotely", lambda: parse_wwr(
            requests.get("https://weworkremotely.com/categories/remote-programming-jobs.rss",
                         headers=UA, timeout=TIMEOUT).text)),
    ]
    from concurrent.futures import ThreadPoolExecutor

    def safe(entry):
        name, job = entry
        try:
            got = job()
            return name, got, None
        except Exception as exc:  # noqa: BLE001 - one broken source must not stop the run
            return name, [], exc

    with ThreadPoolExecutor(max_workers=5) as pool:
        for name, got, exc in pool.map(safe, jobs):
            if exc:
                log(f"[fetch] {name}: FAILED ({type(exc).__name__}: {exc})")
            else:
                log(f"[fetch] {name}: {len(got)} raw items")
                items.extend(got)
    return items
