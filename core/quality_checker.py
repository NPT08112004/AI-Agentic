from core.rss_service import canonical_url, normalize


def has_media_evidence(edition):
    items = edition["items"]
    return bool(items) and (not edition.get("research") or any(
        item.get("research_status") == "collected" and item.get("description") for item in items
    ))


def can_export_headline_digest(edition):
    items = edition["items"]
    return bool(items and edition.get("research") and not edition.get("demo")) and all(
        item.get("verification_status") == "headline_only"
        and bool(item.get("title", "").strip())
        and bool(item.get("source", "").strip())
        and bool(canonical_url(item.get("url", "")))
        for item in items
    )


def evaluate(edition, expected=5, required=(), produced=()):
    items = edition["items"]
    count = len(items)
    urls = [canonical_url(item.get("url", "")) for item in items]
    titles = [normalize(item.get("title", "")) for item in items]
    related = sum(item.get("relevance", 0) >= 60 for item in items)
    edited = sum(
        all(item.get(key) for key in ("headline", "summary", "narration", "slide"))
        and bool(item.get("description"))
        for item in items
    )
    complete_format = all(edition.get(key) for key in ("intro", "outro", "caption", "hashtags"))
    checks = {
        "count": count >= expected,
        "relevance": bool(count and related == count),
        "unique": bool(count and len(set(urls)) == len(set(titles)) == count),
        "sources": bool(count and all(urls) and all(item.get("source") for item in items)),
        "edited": bool(count and edited == count),
        "format": bool(count and complete_format and set(required) <= set(produced)),
    }
    points = round(30 * min(count, expected) / expected)
    if count:
        points += round(15 * related / count) + round(20 * edited / count)
        points += 10 * checks["unique"] + 15 * checks["sources"] + 10 * checks["format"]
    if any("research_status" in item for item in items):
        checks["research_relevance"] = all(item.get("matched_keyword") for item in items)
        checks["research_dates"] = all(item.get("date_verified") for item in items)
        checks["research_evidence"] = all(
            item.get("research_status") == "collected"
            and item.get("key_facts")
            and all(canonical_url(fact.get("source_url", "")) == item.get("source_url") for fact in item["key_facts"])
            for item in items
        )
        points = max(0, points - 5 * sum(not checks[name] for name in
                                        ("research_relevance", "research_dates", "research_evidence")))
    return {"score": points, "threshold": 80, "checks": checks, "count": count, "expected": expected}
