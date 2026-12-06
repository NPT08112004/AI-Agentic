from dataclasses import dataclass
import re
from datetime import date, datetime

MODES = {"rss": "RSS", "google-news": "Google News", "hybrid": "Hybrid"}
LANGUAGES = {"vi": "Tiếng Việt", "en": "English"}


@dataclass(frozen=True)
class ResearchOptions:
    mode: str = "rss"
    days: int = 7
    count: int = 5
    language: str = "vi"
    crawl: bool = True
    live: bool = False
    require_content: bool = False

    def __post_init__(self):
        if self.mode not in (*MODES, "auto") or self.language not in LANGUAGES:
            raise ValueError("Nguồn hoặc ngôn ngữ không hợp lệ.")
        if not (1 <= self.days <= 365 and 1 <= self.count <= 5):
            raise ValueError("Chọn 1–365 ngày và 1–5 tin.")


def add_research_args(parser, *, auto=False):
    parser.add_argument("--source", choices=[*MODES, *(["auto"] if auto else [])])
    parser.add_argument("--days", type=int)
    parser.add_argument("--count", type=int)
    parser.add_argument("--language", choices=tuple(LANGUAGES))
    parser.add_argument("--no-crawl", action="store_true")
    parser.add_argument("--require-content", action="store_true",
                        help="Chỉ chọn tin có nội dung ngoài tiêu đề.")


def research_options(args):
    if not (any(getattr(args, name) is not None for name in ("source", "days", "count", "language"))
            or args.no_crawl or args.require_content):
        return None
    return ResearchOptions(
        mode=args.source or "rss", days=args.days if args.days is not None else 7,
        count=args.count if args.count is not None else 5,
        language=args.language or "vi", crawl=not args.no_crawl,
        live=args.source in {"google-news", "hybrid"}, require_content=args.require_content,
    )


def published_datetime(value):
    try:
        return datetime.fromisoformat(value).astimezone()
    except (TypeError, ValueError, OverflowError):
        return None


def actual_keyword(goal):
    # Preserve proper names and arbitrary subjects when no explicit keyword was supplied.
    topic = re.sub(r"^\s*(?:hãy\s+)?(?:thu thập|tìm kiếm|tìm|nghiên cứu|tổng hợp)\s+", "", goal, flags=re.I)
    topic = re.sub(r"^(?:[1-5]\s+)?(?:bản tin|tin tức|tin)(?:\s+mới)?(?:\s+về)?\s+", "", topic, flags=re.I)
    return re.split(r"\s+(?:và tạo|rồi tạo|dưới dạng|dạng văn bản)\b", topic, maxsplit=1, flags=re.I)[0].strip()[:120]
