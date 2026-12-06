import re
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from html.parser import HTMLParser
from threading import Lock
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit

import feedparser
import requests

from core.storage import DATA, read_json

FEEDS = read_json(DATA / "feeds.json")
TOPICS = tuple(topic for topic in FEEDS if topic != "fallback")
KEYWORDS = {
    "Công nghệ": ("công nghệ", "điện thoại", "smartphone", "chip", "phần mềm", "technology"),
    "Trí tuệ nhân tạo": ("trí tuệ nhân tạo", "ai", "llm", "chatgpt", "gemini", "openai", "llama", "machine learning"),
    "Lập trình": ("lập trình", "python", "github", "javascript", "developer", "programming", "mã nguồn", "coding"),
    "Kinh doanh": ("kinh doanh", "doanh nghiệp", "kinh tế", "thị trường", "đầu tư", "business"),
    "Giáo dục": ("giáo dục", "học sinh", "sinh viên", "tuyển sinh", "đại học", "education"),
    "Thể thao": ("thể thao", "bóng đá", "cầu thủ", "trận đấu", "quần vợt", "football"),
}
_domain_lock = Lock()
_domain_next = {}


def wait_for_domain(url):
    host = urlsplit(url).hostname
    with _domain_lock:
        now = time.monotonic()
        slot = max(now, _domain_next.get(host, now))
        _domain_next[host] = slot + 1
    time.sleep(slot - now)


class PlainText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)


def plain(value):
    parser = PlainText()
    parser.feed(value or "")
    return " ".join(" ".join(parser.parts).split())


def normalize(value):
    value = unicodedata.normalize("NFKD", value.lower().replace("đ", "d"))
    return " ".join(re.findall(r"[a-z0-9]+", value.encode("ascii", "ignore").decode()))


def match(text, term):
    return f" {normalize(term)} " in f" {normalize(text)} "


def topic_for(text):
    scores = {topic: sum(match(text, key) for key in keys) for topic, keys in KEYWORDS.items()}
    return max(scores, key=scores.get) if any(scores.values()) else TOPICS[0]


def canonical_url(url):
    try:
        parts = urlsplit(url)
        if parts.scheme not in {"https", "http"} or not parts.hostname or parts.username:
            return ""
        query = [
            (key, value) for key, value in parse_qsl(parts.query)
            if not key.lower().startswith("utm_") and key.lower() not in {"fbclid", "gclid"}
        ]
        return urlunsplit((parts.scheme, parts.netloc.lower(), parts.path or "/", urlencode(sorted(query)), ""))
    except ValueError:
        return ""


def article_identity(item):
    return {canonical_url(item["url"]), "title:" + normalize(item["title"])}


def parse_feed(content, source, feed_url=""):
    parsed = feedparser.parse(content)
    news = []
    for entry in parsed.entries[:18]:
        url = canonical_url(urljoin(feed_url, entry.get("link", ""))) if entry.get("link") else ""
        title = plain(entry.get("title"))
        if not url or not title:
            continue
        date = entry.get("published_parsed")
        published = datetime(*date[:6], tzinfo=timezone.utc).isoformat() if date else None
        bodies = (plain(part.get("value")) for part in entry.get("content", []))
        body = next((value for value in bodies if len(value) >= 300), "")
        author = plain(entry.get("author"))
        news.append({
            "title": title[:280], "description": (body or plain(entry.get("summary")))[:1600],
            "url": url, "source": source, "published": published,
            **({"feed_url": feed_url} if feed_url else {}),
            **({"author": author} if author else {}),
            **({"content_type": "full_article"} if body else {}),
        })
    return news


def deduplicate(news):
    urls, titles, unique = set(), set(), []
    for item in news:
        url = canonical_url(item["url"])
        title = normalize(item["title"])
        if url and url not in urls and title not in titles:
            urls.add(url)
            titles.add(title)
            unique.append(item)
    return unique


def read_feeds(feeds, log):
    def fetch(feed):
        source, url = feed
        try:
            wait_for_domain(url)
            response = requests.get(url, timeout=(4, 8), allow_redirects=False,
                                    headers={"User-Agent": "AI News Studio RSS Reader/1.0"})
            response.raise_for_status()
            if response.status_code != 200:
                return [], f"{source} | {url} | HTTP {response.status_code}"
            items = parse_feed(response.content, source, url)
            return items, f"{source} | {url} | {len(items)} tin"
        except requests.RequestException as error:
            return [], f"{source} | {url} | {type(error).__name__}"

    with ThreadPoolExecutor(max_workers=4) as pool:
        articles = []
        for items, detail in pool.map(fetch, feeds):
            log("RSS", detail)
            articles.extend(items)
    return articles


def demo_news(topic):
    lessons = read_json(DATA / "demo_topics.json")
    return [
        {
            "title": title, "description": description, "source": "Dữ liệu mô phỏng",
            "url": f"https://example.org/demo/{TOPICS.index(topic) + 1}/{number}",
            "published": None, "demo": True,
        }
        for number, (title, description) in enumerate(lessons[topic], 1)
    ]
