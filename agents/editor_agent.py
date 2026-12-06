import re
from textwrap import shorten


def has_text(value, max_length=800):
    return isinstance(value, str) and 0 < len(value.strip()) <= max_length


def validate_edition(value, size):
    if not isinstance(value, dict):
        return False
    if not all(has_text(value.get(key)) for key in ("intro", "outro", "caption")):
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


def key_points(description):
    sentences = re.split(r"(?<=[.!?])\s+|\n+", description)
    points = []
    for sentence in sentences:
        point = shorten(sentence.strip(), width=235, placeholder="…")
        if len(point.split()) >= 7 and point not in points:
            points.append(point)
        if len(points) == 3:
            break
    return points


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
            'Mỗi summary từ 40 đến 70 từ và tập trung vào ý chính. slide tối đa 35 từ. '
            'narration là lời đọc có diễn biến và ý chính từ nguồn, không chỉ nhắc lại tiêu đề. '
            'JSON: {"intro":"...","outro":"...","caption":"...","hashtags":["#..."],'
            '"items":[{"id":0,"headline":"...","summary":"...","narration":"...","slide":"..."}]}.',
            {"topic": topic, "feedback": feedback[:500], "articles": [
                {"id": index, "title": item["title"], "description": item["description"]}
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
                points = key_points(description)
                note = "Only the headline is available." if language == "en" else "Nguồn chỉ cung cấp tiêu đề."
                lead = points[0] if points else shorten(description, width=235, placeholder="…") or note
                spoken = " ".join(points[:2]) or lead
                attribution = "Source" if language == "en" else "Nguồn"
                story = "Story" if language == "en" else "Tin số"
                result["items"].append({
                    "id": index, "headline": item["title"][:140], "summary": lead,
                    "narration": f"{story} {index + 1}. {item['title']}. {spoken} {attribution}: {item['source']}.",
                    "slide": shorten(lead, width=190, placeholder="…"),
                })
        items = [
            {**original, **edited, "content": original["description"],
             "main_points": key_points(original["description"])}
            for original, edited in zip(articles, result["items"])
        ]
        return {
            **result, "items": items, "topic": topic, "demo": demo, "editor": editor_mode,
            "source_scope": "fixture mô phỏng" if demo else ("RSS và phần nội dung công khai nếu có" if research else "tiêu đề và mô tả RSS"),
            "podcast_script": [result["intro"], *(item["narration"] for item in items), result["outro"]],
            "video_script": [
                {"slide": item["slide"], "narration": item["narration"]} for item in items
            ],
        }
