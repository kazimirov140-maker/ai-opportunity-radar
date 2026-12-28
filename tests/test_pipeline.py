from datetime import datetime, timedelta, timezone

from radar.pipeline import MIN_SCORE, fingerprint, run, score, summary
from radar.sources import parse_remoteok, parse_wwr

NOW = datetime(2026, 12, 28, 8, 0, tzinfo=timezone.utc)


def job(src="Remotive", sid="1", title="n8n Automation Engineer", company="Acme", text=""):
    return {"source": src, "source_id": sid, "title": title, "company": company,
            "url": "https://example.com", "published": NOW.isoformat(), "tags": [], "text": text}


def test_keyword_in_title_scores_higher_than_in_body():
    in_title = score(job(title="AI Agent Developer"))
    in_body = score(job(title="Developer", text="you will build an ai agent"))
    assert in_title["score"] > in_body["score"]
    assert in_title["category"] == "AI agents & LLM"


def test_irrelevant_job_is_dropped():
    hist = run([job(title="Accountant", text="bookkeeping and payroll")], {}, NOW, log=lambda *_: None)
    assert hist["items"] == []
    assert hist["runs"][-1]["low_score"] == 1


def test_same_job_on_two_boards_is_kept_once():
    a = job(src="Remotive", sid="1", title="n8n Automation Engineer", company="Acme Inc")
    b = job(src="Remote OK", sid="99", title="N8N automation engineer", company="acme inc")
    assert fingerprint(a) == fingerprint(b)
    hist = run([a, b], {}, NOW, log=lambda *_: None)
    assert len(hist["items"]) == 1
    assert hist["runs"][-1]["dup_cross"] == 1


def test_second_run_does_not_duplicate_and_old_items_expire():
    first = run([job()], {}, NOW - timedelta(days=60), log=lambda *_: None)
    second = run([job()], first, NOW, log=lambda *_: None)
    # the repeated id is skipped and the 60-day-old item is pruned
    assert second["runs"][-1]["dup_id"] == 1
    assert second["items"] == []


def test_summary_counts_by_category():
    hist = run([job(sid="1", title="n8n Automation Engineer"),
                job(sid="2", title="Chatbot Developer", company="Beta", text="whatsapp chatbot")],
               {}, NOW, log=lambda *_: None)
    s = summary(hist, NOW)
    assert s["last_7d"]["Workflow automation"] == 1
    assert s["last_7d"]["Chatbots & voice"] == 1
    assert all(i["score"] >= MIN_SCORE for i in hist["items"])


def test_parsers_handle_real_shapes():
    ok = parse_remoteok([{"legal": "notice"}, {"id": "5", "position": "AI Engineer", "company": "X",
                                               "url": "u", "epoch": 1798453222, "tags": ["ai"]}])
    assert ok[0]["title"] == "AI Engineer" and ok[0]["published"].startswith("2026")
    rss = """<rss><channel><item><title>Acme: Automation Engineer</title><link>https://wwr/1</link>
    <guid>https://wwr/1</guid><pubDate>Mon, 28 Dec 2026 08:00:00 +0000</pubDate>
    <description>&lt;p&gt;n8n&lt;/p&gt;</description></item></channel></rss>"""
    w = parse_wwr(rss)
    assert w[0]["company"] == "Acme" and w[0]["title"] == "Automation Engineer" and w[0]["text"] == "n8n"


def test_freelancer_parser_reads_budget_and_bids():
    from radar.sources import parse_freelancer
    payload = {"result": {"projects": [{"id": 7, "title": "n8n workflow fix", "seo_url": "x/n8n-fix",
                "time_submitted": 1798456784, "type": "fixed", "currency": {"code": "USD"},
                "budget": {"minimum": 30.0, "maximum": 250.0}, "bid_stats": {"bid_count": 4},
                "jobs": [{"name": "n8n"}], "description": "Fix my n8n flow"}]}}
    p = parse_freelancer(payload)[0]
    assert p["budget"] == "30-250 USD" and p["bids"] == 4 and p["url"].endswith("x/n8n-fix")
