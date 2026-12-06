import http.client
import ipaddress
import json
import re
import socket
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

from core.rss_service import plain, wait_for_domain

BOT = "AI-News-Studio"
MAX_PAGE = 350_000


def _read_public(url, limit):
    """Fetch one HTTPS hop from a resolved public IP, while retaining TLS hostname verification."""
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.hostname or parts.username or parts.port not in (None, 443):
        return 0, "", "", b""
    resolved = socket.getaddrinfo(parts.hostname, 443, type=socket.SOCK_STREAM)
    addresses = list(dict.fromkeys(row[4][0] for row in resolved))
    addresses = [ip for ip in addresses if ipaddress.ip_address(ip).is_global and not ipaddress.ip_address(ip).is_multicast]
    if not addresses:
        return 0, "", "", b""
    wait_for_domain(url)
    connection = http.client.HTTPSConnection(parts.hostname, timeout=4)
    connection._create_connection = lambda _address, timeout, source: socket.create_connection(
        (addresses[0], 443), timeout, source
    )
    try:
        path = parts.path or "/"
        connection.request("GET", path + (f"?{parts.query}" if parts.query else ""), headers={
            "User-Agent": BOT, "Accept": "text/html,text/plain", "Accept-Encoding": "identity",
        })
        response = connection.getresponse()
        body = response.read(limit + 1) if response.status == 200 else b""
        if len(body) > limit:
            return 0, "", "", b""
        return response.status, response.getheader("Location", ""), response.getheader("Content-Type", ""), body
    finally:
        connection.close()


def _allowed(url):
    parts = urlsplit(url)
    rules_url = f"{parts.scheme}://{parts.netloc}/robots.txt"
    status, _, _, content = _read_public(rules_url, 55_000)
    if status in (404, 410):
        return True
    if status != 200:
        return False
    rules = RobotFileParser(rules_url)
    rules.parse(content.decode("utf-8", errors="replace").splitlines())
    return rules.can_fetch(BOT, url)


class ArticleParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.article = 0
        self.paragraph = []
        self.collect = False
        self.paragraphs = []
        self.meta = {}
        self.json_ld = False
        self.structured = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "article":
            self.article += 1
        elif tag == "p" and self.article:
            self.collect = True
        elif tag == "meta" and attrs.get("content"):
            self.meta[attrs.get("property") or attrs.get("name")] = attrs["content"]
        elif tag == "script" and attrs.get("type") == "application/ld+json":
            self.json_ld = True

    def handle_data(self, value):
        if self.json_ld:
            try:
                data = json.loads(value)
                records = data.get("@graph", [data]) if isinstance(data, dict) else data
                if isinstance(records, list):
                    self.structured.extend(item for item in records if isinstance(item, dict))
            except ValueError:
                pass
        elif self.collect:
            self.paragraph.append(value)

    def handle_endtag(self, tag):
        if tag == "script":
            self.json_ld = False
        elif tag == "p" and self.collect:
            self.paragraphs.append(" ".join(self.paragraph))
            self.paragraph = []
            self.collect = False
        elif tag == "article":
            self.article = max(0, self.article - 1)


def crawl_article(url):
    try:
        for _ in range(3):
            if not _allowed(url):
                return {}
            code, location, mime, content = _read_public(url, MAX_PAGE)
            if code in (301, 302, 303, 307, 308) and location:
                url = urljoin(url, location)
                continue
            if code != 200 or "text/html" not in mime.lower():
                return {}
            parser = ArticleParser()
            encoding = re.search(r"charset=([\w-]+)", mime, re.I)
            html = content.decode(encoding[1] if encoding else "utf-8", errors="replace")
            parser.feed(html)
            records = [row for row in parser.structured if "article" in str(row.get("@type", "")).lower()]
            if any(str(row.get("isAccessibleForFree")).lower() == "false" for row in records):
                return {}
            record = records[0] if records else {}
            declared = record.get("articleBody")
            full = isinstance(declared, str) and bool(declared.strip()) and str(record.get("isAccessibleForFree")).lower() == "true"
            text = declared
            if not full:
                from trafilatura import extract

                text = extract(html, url=url, favor_precision=True, include_comments=False,
                               include_tables=False) or ""
                if len(text) < 160:
                    from bs4 import BeautifulSoup

                    soup = BeautifulSoup(html, "html.parser")
                    text = " ".join(p.get_text(" ", strip=True) for p in soup.select("article p, main p"))
                if len(text) < 160:
                    text = " ".join(p for p in parser.paragraphs if len(p.strip()) >= 40)
            text = plain(text) or parser.meta.get("og:description", "")
            if not text.strip():
                return {}
            author = record.get("author")
            if isinstance(author, dict):
                author = author.get("name")
            return {"url": url, "description": text[:1600], "content_type": "full_article" if full else "partial_article",
                    "author": parser.meta.get("author") or (author if isinstance(author, str) else None),
                    "published": parser.meta.get("article:published_time") or record.get("datePublished")}
    except (OSError, ValueError, LookupError, http.client.HTTPException):
        return {}
    return {}
