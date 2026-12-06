"""Conservative comparison of edited claims against collected excerpts."""
import re
from decimal import Decimal, InvalidOperation

from core.ai_provider import flag
from core.rss_service import normalize


QUANTITY = re.compile(
    r"(?<!\w)(?:(?P<date>\d{1,2}[/.-]\d{1,2}[/.-]\d{4}|\d{4}-\d{2}-\d{2}|"
    r"\d{1,2}\s+tháng\s+\d{1,2}\s+năm\s+\d{4})|"
    r"(?P<prefix>[$€₫])?(?P<number>\d+(?:[.,]\d+)*)(?:\s*(?P<scale>tỷ|triệu|nghìn|ngàn))?"
    r"(?:\s*(?P<unit>%|phần\s+trăm|USD|VND|EUR|đồng|km²|km|kg|ha|m²|cm|m|tấn|người|năm)(?!\w))?)",
    re.IGNORECASE,
)
CAPITAL = "A-ZÀÁẢÃẠĂẮẰẲẴẶÂẤẦẨẪẬĐÈÉẺẼẸÊẾỀỂỄỆÌÍỈĨỊÒÓỎÕỌÔỐỒỔỖỘƠỚỜỞỠỢÙÚỦŨỤƯỨỪỬỮỰỲÝỶỸỴ"
NAMES = re.compile(rf"(?<!\w)(?:[A-ZĐ]{{2,}}(?!\w)|[{CAPITAL}][^\W\d_]+(?:\s+[{CAPITAL}][^\W\d_]+)+)")


def number_value(value):
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+", value):
        value = value.replace(".", "")
    elif re.fullmatch(r"\d{1,3}(?:,\d{3})+", value):
        return None  # Decimal or grouping separator without a locale.
    elif "." in value and "," in value:
        return None
    try:
        return Decimal(value.replace(",", "."))
    except InvalidOperation:
        return None


def facts(text):
    for match in QUANTITY.finditer(text):
        if match["date"]:
            parts = tuple(map(int, re.findall(r"\d+", match["date"])))
            value = parts if re.match(r"\d{4}-", match["date"]) else parts[::-1]
            kind = "date"
        else:
            value = number_value(match["number"])
            if value is None:
                continue
            scale = {"tỷ": 10**9, "triệu": 10**6, "nghìn": 1000, "ngàn": 1000}
            value *= scale.get((match["scale"] or "").lower(), 1)
            unit = (match["prefix"] or match["unit"] or "").lower()
            kind = {"$": "usd", "€": "eur", "₫": "vnd", "đồng": "vnd",
                    "phần trăm": "%"}.get(unit, unit)
            if not kind:
                kind = "year" if value == int(value) and 1900 <= value <= 2100 else "quantity"
        before = normalize(text[max(0, match.start() - 70):match.start()]).split()
        after = normalize(text[match.end():match.end() + 55]).split()
        yield match.group().strip(), kind, value, tuple(before[-4:]), tuple(after[:2])


def validate_facts(edition):
    if not flag("ENABLE_FACT_VALIDATION", "true"):
        return {"status": "DISABLED", "counts": {}, "claims": []}
    if edition.get("demo"):
        return {"status": "NOT_APPLICABLE", "counts": {}, "claims": []}
    claims = []

    def inspect(content, sources, position):
        evidence = [(url, text, list(facts(text))) for url, text in sources if url and text]
        for claim, kind, value, before, after in facts(content):
            matches = [(url, text) for url, text, entries in evidence
                       if any((kind, value) == row[1:3] for row in entries)]
            differences = [(url, text) for url, text, entries in evidence if len(before) == 4 and len(after) == 2
                           and any(kind == row[1] and value != row[2] and before == row[3] and after == row[4]
                                   for row in entries)]
            if differences and matches:
                status, refs = "needs_review", differences
            elif differences:
                status, refs = "contradicted", differences
            elif matches:
                status, refs = "supported", matches
            else:
                status, refs = "insufficient_evidence", sources
            add(claim, kind, status, refs, position)
        for name in dict.fromkeys(NAMES.findall(content)):
            if QUANTITY.search(name):
                continue
            matched = [(url, text) for url, text, _ in evidence
                       if f" {normalize(name)} " in f" {normalize(text)} "]
            add(name, "name", "supported" if matched else "needs_review", matched or sources, position)

    def add(claim, kind, status, sources, position):
        url, excerpt = sources[0] if sources else (None, "")
        severe = status == "contradicted" or (not url and status == "insufficient_evidence")
        claims.append({"claim": claim, "claim_type": kind, "source_id": url, "source_excerpt": excerpt[:1600],
                       "validation_status": status, "confidence": "lexical_heuristic",
                       "issue": None if status == "supported" else status,
                       "severity": "high" if severe else "info" if status == "supported" else "warning",
                       "suggested_action": None if status == "supported" else "Đối chiếu với đoạn nguồn.",
                       "field": position})

    all_sources = []
    for index, item in enumerate(edition.get("items", [])):
        text = " ".join(value for value in (item.get("title"), item.get("description")) if value)
        sources = [(item.get("source_url") or item.get("url"), text)]
        sources.extend((source.get("url"), source["excerpt"]) for source in item.get("related_sources", [])
                       if source.get("excerpt"))
        all_sources.extend(sources)
        for field in ("headline", "summary", "narration", "slide"):
            inspect(item.get(field, ""), sources, f"items.{index}.{field}")
    for field in ("title", "caption", "intro", "outro"):
        inspect(edition.get(field, ""), all_sources, field)
    counts = {status: sum(entry["validation_status"] == status for entry in claims)
              for status in ("supported", "contradicted", "insufficient_evidence", "needs_review")}
    status = "BLOCKED" if any(entry["severity"] == "high" for entry in claims) else (
        "WARNING" if any(entry["severity"] == "warning" for entry in claims) else "PASS"
    )
    return {"status": status, "counts": counts, "claims": claims}
