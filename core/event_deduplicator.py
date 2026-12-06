"""Bounded, conservative event matching over publisher titles and excerpts."""
import hashlib
import os
import re
from difflib import SequenceMatcher

from core.ai_provider import flag
from core.research_options import published_datetime
from core.rss_service import canonical_url, normalize

STOP = set("va cua cho cac nhung mot trong voi ve tai tu tren den la duoc da moi nay sau theo the of to and in a for on".split())
UPDATES = re.compile(r"\b(?:cap nhat|dien bien moi|mo lai|huy bo|xac nhan|ket qua|sua doi|tiep tuc|update|revised|confirmed|cancelled)\b")


def tokens(text):
    return set(normalize(text).split()) - STOP


def overlap(left, right):
    return len(left & right) / len(left | right) if left and right else 0


def same_event(left, right, threshold):
    first = published_datetime(left.get("published"))
    second = published_datetime(right.get("published"))
    if not first or not second or abs((first - second).total_seconds()) > 36 * 3600:
        return 0
    titles = tuple(normalize(item["title"]) for item in (left, right))
    if set(UPDATES.findall(titles[0])) != set(UPDATES.findall(titles[1])):
        return 0
    if set(re.findall(r"\b\d+\b", titles[0])) != set(re.findall(r"\b\d+\b", titles[1])):
        return 0
    a, b = (tokens(title) for title in titles)
    title_score = overlap(a, b)
    if len(a & b) < 5 or title_score < threshold - .12:
        return 0
    prose_score = overlap(*(tokens(item.get("description", "")[:1000]) for item in (left, right)))
    sequence = SequenceMatcher(None, *titles, autojunk=False).ratio()
    if (title_score >= threshold and sequence >= .72) or (prose_score >= .45 and title_score >= threshold - .08):
        return max(title_score, .7 * title_score + .3 * prose_score)
    return 0


def threshold():
    return min(.98, max(.55, float(os.getenv("EVENT_SIMILARITY_THRESHOLD", ".78"))))


def seen_event(item, history):
    return flag("ENABLE_EVENT_GROUPING", "true") and any(
        same_event(item, prior, threshold()) for prior in history
    )


def group_events(items):
    if not flag("ENABLE_EVENT_GROUPING", "true"):
        return items
    groups = []
    cutoff = threshold()
    for item in items:
        if not published_datetime(item.get("published")):
            groups.append(dict(item))
            continue
        for index, primary in enumerate(groups):
            score = same_event(primary, item, cutoff)
            if score <= 0:
                continue
            preferred, other = sorted((primary, item), key=lambda article: (
                article.get("content_type") == "full_article", article.get("content_type") == "partial_article",
                min(1200, len(article.get("description", ""))),
            ), reverse=True)
            refs = {source["url"]: source for source in (
                *primary.get("related_sources", []), *item.get("related_sources", []),
                {"name": other["source"], "url": other["url"], "excerpt": other.get("description", "")},
            ) if canonical_url(source["url"]) and source["url"] != preferred["url"]}
            groups[index] = {**preferred, "event_id": primary["event_id"],
                             "event_group_size": primary.get("event_group_size", 1) + item.get("event_group_size", 1),
                             "related_sources": list(refs.values())[:4],
                             "similarity_score": round(score, 3), "grouping_reason": "Tiêu đề, nội dung và giờ đăng gần nhau"}
            break
        else:
            groups.append({**item, "event_id": item.get("event_id") or hashlib.sha256(
                normalize(item["title"]).encode()).hexdigest()[:16]})
    return groups
