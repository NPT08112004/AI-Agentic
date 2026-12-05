from core.rss_service import FEEDS, KEYWORDS, deduplicate, demo_news, match, normalize, read_feeds, topic_for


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

    def filter(self, topic, articles, seen=(), limit=5):
        candidates = sorted(
            (item for item in deduplicate(articles)
             if item["url"] not in seen and f"title:{normalize(item['title'])}" not in seen),
            key=lambda item: item["published"] or "", reverse=True,
        )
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

    def select(self, topic, seen=()):
        primary = self.collect(topic)
        selected = self.filter(topic, primary, seen)
        if len(selected) < 5:
            backup = self.collect(topic, backup=True)
            if backup:
                selected = self.filter(topic, primary + backup, seen)
        return selected
