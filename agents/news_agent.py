from random import shuffle as shuffle_rows
from urllib.parse import urlsplit

from core.research_options import published_datetime
from core.event_deduplicator import group_events, seen_event
from core.rss_service import FEEDS, KEYWORDS, article_identity, deduplicate, demo_news, match, normalize, read_feeds, topic_for


def valid_ranking(result, size):
    if not isinstance(result, dict) or not isinstance(result.get("matches"), list):
        return False
    matches = result["matches"]
    return len(matches) <= size and all(
        isinstance(item, dict)
        and type(item.get("id")) is int and 0 <= item["id"] < size
        and type(item.get("score")) is int and 60 <= item["score"] <= 100
        for item in matches
    ) and len({item["id"] for item in matches}) == len(matches)


class NewsAgent:
    def __init__(self, ai, log):
        self.ai, self.log = ai, log

    def collect(self, topic, backup=False):
        self.log("News Agent", f"Thu thập chủ đề {topic} | {'nguồn bổ sung' if backup else 'nguồn chính'}")
        if self.ai.mode == "demo":
            self.log("RSS", "Đọc fixture mô phỏng từ data/demo_topics.json.")
            articles = [] if backup else demo_news(topic_for(topic))
        else:
            feeds = FEEDS["fallback"] if backup else FEEDS[topic_for(topic)]
            articles = read_feeds(feeds, self.log)
        self.log("News Agent", f"Tìm được {len(articles)} bài.")
        return articles

    def general_candidates(self, google, seen, cutoff, now, limit, *, shuffle=False):
        feeds = {}
        for topic, sources in FEEDS.items():
            for name, url in sources:
                if name != "Hacker News":
                    feeds.setdefault((name, url), topic)
        categories = {url: topic for (_, url), topic in feeds.items()}
        publisher = read_feeds(feeds, self.log)
        self.publisher_count = len(publisher)
        by_title = {normalize(item["title"]): item for item in reversed(publisher)}
        candidates = []
        for item in google + publisher:
            if item.get("channel") == "google-news":
                direct = by_title.get(normalize(item["title"]))
                if direct:
                    item = {**item, **direct}
                elif item.get("original_url"):
                    item = {**item, "url": item["original_url"]}
            if article_identity(item) & seen:
                continue
            date = published_datetime(item["published"])
            if date and cutoff <= date <= now and item["url"].startswith("https://"):
                category = categories.get(item.get("feed_url"))
                candidates.append({**item, "category": category if category not in (None, "fallback")
                                   else topic_for(item["title"])})
        candidates = deduplicate(candidates)
        if shuffle:
            shuffle_rows(candidates)
        candidates.sort(key=lambda item: (
            item.get("content_type") == "full_article", len(item["description"]) >= 120,
            urlsplit(item["url"]).hostname != "news.google.com",
        ), reverse=True)
        groups = {}
        for item in candidates:
            groups.setdefault(item["category"], []).append(item)
        ordered = [group[index] for index in range(limit) for group in groups.values() if index < len(group)][:limit]
        self.log("News Agent", f"{len(ordered)} ứng viên mới hợp lệ · {len(groups)} nhóm chủ đề.")
        return ordered

    def filter(self, topic, articles, seen=(), limit=5, *, event_history=()):
        candidates = sorted(
            (item for item in deduplicate(articles)
             if item["url"] not in seen and f"title:{normalize(item['title'])}" not in seen
             and not seen_event(item, event_history)),
            key=lambda item: item["published"] or "", reverse=True,
        )
        candidates = group_events(candidates)
        keywords = (*KEYWORDS[topic_for(topic)], topic)
        hits = [
            sum(match(f"{item['title']} {item['description']}", word) for word in set(keywords))
            for item in candidates
        ]
        order = sorted(range(len(candidates)), key=lambda index: -hits[index])[:36]
        candidates = [candidates[index] for index in order]
        hits = [hits[index] for index in order]
        if not candidates:
            return []

        result = self.ai.ask(
            'Chấm độ liên quan theo chủ đề. Chỉ trả tin liên quan (60–100). '
            'Có thể trả ít hơn 5 hoặc rỗng. Dạng {"matches":[{"id":0,"score":95}]}.',
            {"topic": topic, "articles": [
                {"id": index, "title": item["title"], "description": item["description"][:300]}
                for index, item in enumerate(candidates)
            ]},
            lambda result: valid_ranking(result, len(candidates)),
        )
        scores = {item["id"]: item["score"] for item in result["matches"]} if result is not None else {
            index: 65 + min(25, hits[index] * 5)
            for index, item in enumerate(candidates) if hits[index] or item.get("demo")
        }
        method = "AI" if result is not None else "quy tắc"
        selected = [
            {**candidates[index], "relevance": scores[index], "ranking": method}
            for index in sorted(scores, key=lambda index: (-scores[index], index))[:limit]
        ]
        self.log("News Agent", f"Chọn {len(selected)}/{len(candidates)} tin | xếp hạng bằng {method}.")
        for item in selected:
            self.log("Tin đã chọn", f"{item['title']} | {item['source']}")
        return selected

    def select(self, topic, seen=(), *, event_history=()):
        primary = self.collect(topic)
        selected = self.filter(topic, primary, seen, event_history=event_history)
        if len(selected) < 5:
            backup = self.collect(topic, backup=True)
            if backup:
                selected = self.filter(topic, primary + backup, seen, event_history=event_history)
        return selected
