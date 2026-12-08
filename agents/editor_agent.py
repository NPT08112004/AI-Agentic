import re
from textwrap import shorten


def has_text(value, max_length=800):
    return isinstance(value, str) and 0 < len(value.strip()) <= max_length


def validate_edition(value, size):
    if not isinstance(value, dict):
        return False
    if not all(has_text(value.get(key)) for key in ("intro", "outro", "caption")):
        return False
    if "title" in value and not has_text(value["title"], 140):
        return False
    tags = value.get("hashtags")
    if not isinstance(tags, list) or not 1 <= len(tags) <= 8 or not all(
        isinstance(tag, str) and re.fullmatch(r"#[\w]{1,40}", tag) for tag in tags
    ):
        return False
    entries = value.get("items")
    if not isinstance(entries, list) or len(entries) != size:
        return False
    return all(
        isinstance(item, dict) and type(item.get("id")) is int and item["id"] == index
        and has_text(item.get("headline"), 140) and has_text(item.get("summary"), 650)
        and 35 <= len(item["summary"].split()) <= 75
        and has_text(item.get("narration"), 700) and has_text(item.get("slide"), 280)
        for index, item in enumerate(entries)
    )


def as_headline_digest(edition):
    english = edition.get("research", {}).get("language") == "en"
    label = "Headline roundup" if english else "Điểm tiêu đề"
    note = "Headline from the cited publisher." if english else "Tiêu đề do nguồn công bố."
    intro = (
        f"This is a headline roundup from AI News Studio. Today's topic: {edition['topic']}."
        if english else f"Đây là bản tin điểm tiêu đề của AI News Studio. Chủ đề: {edition['topic']}."
    )
    items = [
        {**item, "headline": item["title"], "summary": note, "slide": note,
         "narration": f"{item['source']}. {item['title']}"}
        for item in edition["items"]
    ]
    return {
        **edition, "media_kind": "headline_digest", "items": items, "intro": intro,
        "caption": f"{label} · {edition['topic']}",
        "podcast_script": [intro, *(item["narration"] for item in items), edition["outro"]],
        "video_script": [{"slide": item["slide"], "narration": item["narration"]} for item in items],
    }


def postcard_title(edition):
    title = edition.get("title") or edition["topic"]
    generic = {"tin tổng hợp", "tin tức tổng hợp", "bản tin tổng hợp", "general news", "news roundup"}
    if title.strip().casefold() in generic and edition.get("items"):
        first = edition["items"][0]
        english = edition.get("research", {}).get("language") == "en"
        suffix = (" and other stories" if english else " và các tin khác") if len(edition["items"]) > 1 else ""
        return shorten(first.get("headline") or first["title"], width=100 - len(suffix), placeholder="…") + suffix
    if title.strip().casefold() == edition["topic"].strip().casefold():
        english = edition.get("research", {}).get("language") == "en"
        label = ("Headline roundup" if english else "Điểm tiêu đề") if edition.get(
            "media_kind") == "headline_digest" else ("News brief" if english else "Tin chính")
        title = f"{label}: {title}"
    return shorten(title, width=100, placeholder="…")


def as_video_postcard(edition, title=None):
    title = shorten((title or "").strip(), width=100, placeholder="…") or postcard_title(edition)
    english = edition.get("research", {}).get("language") == "en"
    headline_only = edition.get("media_kind") == "headline_digest"
    label = ("Headlines from the cited sources." if english else "Điểm tiêu đề từ các nguồn tham khảo.") if headline_only else ""
    intro = f"{title}. {label}".strip()
    outro = "See the source links in the references." if english else "Xem các liên kết nguồn trong phần tham khảo."
    points = []
    for item in edition["items"]:
        if headline_only or item.get("verification_status") == "headline_only":
            point = "Headline only." if english else "Nguồn chỉ cung cấp tiêu đề."
            narration = f"{item['source']}. {item['title']}. {point}"
        else:
            point = item.get("slide") or item.get("summary") or item["title"]
            narration = f"{item['headline']}. {point}"
        points.append({**item, "slide": point, "narration": narration})
    return {
        **edition, "video_style": "postcard", "postcard_title": title, "intro": intro, "outro": outro,
        "items": points, "podcast_script": [intro, *(item["narration"] for item in points), outro],
        "video_script": [{"slide": item["slide"], "narration": item["narration"]} for item in points],
    }


class EditorAgent:
    def __init__(self, ai, log):
        self.ai, self.log = ai, log

    def edit(self, topic, articles, feedback="", *, language="vi"):
        self.log("Editor Agent", f"Biên tập {len(articles)} tin.")
        research = any("content_type" in item for item in articles)
        language_name = "English" if language == "en" else "tiếng Việt"
        result = self.ai.ask(
            f'Biên tập bằng {language_name}. Chỉ dựa vào tiêu đề và nội dung nguồn được cung cấp. '
            'Ghi rõ nếu nguồn chỉ có tiêu đề, không tuyên bố đã đọc toàn bài. '
            'Không thêm thông tin, con số hay nguồn. Giữ đúng thứ tự id. '
            'title là tựa đề chung ngắn và cụ thể cho bản tin, phản ánh các nội dung đã chọn. '
            'Mỗi summary khoảng 45 đến 55 từ, slide tối đa 35 từ. narration là lời đọc cho tin. '
            'Mỗi hashtag bắt đầu bằng #, theo sau là chữ, số hoặc dấu gạch dưới. '
            'Dùng dạng #TinTuc hoặc #CongNghe, không dùng dấu gạch ngang hay khoảng trắng. '
            'JSON: {"title":"...","intro":"...","outro":"...","caption":"...","hashtags":["#..."],'
            '"items":[{"id":0,"headline":"...","summary":"...","narration":"...","slide":"..."}]}.',
            {"topic": topic, "feedback": feedback[:500], "articles": [
                {"id": index, "title": item["title"], "description": item["description"],
                 "source": item["source"], "url": item["url"]}
                for index, item in enumerate(articles)
            ]},
            lambda result: validate_edition(result, len(articles)),
        ) if articles and not all(item.get("research_status") == "limited" for item in articles) else None
        editor_mode = "AI" if result is not None else "quy tắc"
        if research and result:
            for original, edited in zip(articles, result["items"]):
                if original.get("research_status") == "limited":
                    # A headline alone cannot support a new narrative or a 40-word summary.
                    title = original["title"]
                    note = "Only the headline is available." if language == "en" else "Nguồn chỉ cung cấp tiêu đề."
                    edited.update(headline=title[:140], summary=note,
                                  narration=f"{title}. {note}", slide=shorten(title, width=190, placeholder="…"))
        demo = self.ai.mode == "demo"
        if result is None:
            if language == "en":
                intro = f"Welcome to AI News Studio. Today's topic is {topic}."
            else:
                intro = f"Chào mừng bạn đến với AI News Studio. Chủ đề hôm nay là {topic}."
            if demo:
                intro = ("This is a simulated bulletin. " if language == "en" else "Đây là bản tin mô phỏng dùng cho bài tập. ") + intro
            result = {
                "intro": intro, "outro": "Cảm ơn bạn đã theo dõi. Hẹn gặp lại trong bản tin tiếp theo.",
                "caption": f"{'Bản tin mô phỏng' if demo else 'Điểm tin RSS'} về {topic}.",
                "hashtags": ["#AINewsStudio", "#BanTin"],
                "items": [],
            }
            if language == "en":
                label = "Simulated news brief" if demo else "News brief"
                result.update(outro="Thanks for listening. See you in the next bulletin.", caption=f"{label} about {topic}.")
            for index, item in enumerate(articles):
                description = item["description"]
                excerpt = " ".join(description.split()[:47])
                summary = f"{item['source']} giới thiệu: {excerpt}" if excerpt else "Nguồn chỉ cung cấp tiêu đề."
                if language == "en":
                    summary = f"{item['source']} reports: {excerpt}" if excerpt else "Only the headline is available."
                first_sentence = re.split(r"(?<=[.!?])\s+", description or summary, maxsplit=1)[0]
                result["items"].append({
                    "id": index, "headline": item["title"][:140], "summary": summary,
                    "narration": f"{'Story' if language == 'en' else 'Tin số'} {index + 1}. {item['title']}. {summary}",
                    "slide": shorten(first_sentence, width=190, placeholder="…"),
                })
        editable = ("id", "headline", "summary", "narration", "slide")
        items = [{**original, **{name: edited[name] for name in editable}}
                 for original, edited in zip(articles, result["items"])]
        return {
            "title": result.get("title", topic), "intro": result["intro"], "outro": result["outro"],
            "caption": result["caption"], "hashtags": result["hashtags"],
            "items": items, "topic": topic, "demo": demo, "editor": editor_mode,
            "source_scope": "fixture mô phỏng" if demo else ("RSS và phần nội dung công khai nếu có" if research else "tiêu đề và mô tả RSS"),
            "podcast_script": [result["intro"], *(item["narration"] for item in items), result["outro"]],
            "video_script": [
                {"slide": item["slide"], "narration": item["narration"]} for item in items
            ],
        }
