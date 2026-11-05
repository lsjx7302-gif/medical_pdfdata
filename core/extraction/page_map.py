"""Map positions in normalized text back to PDF page numbers."""

from core.extraction.text import normalize_medical_text


def compact_with_map(text):
    """Remove whitespace while keeping a compact-index -> original-index map."""
    compact_chars = []
    positions = []
    for index, char in enumerate(str(text or "")):
        if char.isspace():
            continue
        if char in "／＼":
            char = "/"
        compact_chars.append(char)
        positions.append(index)
    return "".join(compact_chars), positions


def compact(text):
    return compact_with_map(text)[0]


def page_ranges(document, normalized_text):
    """Return [(page_number, start, end)] over normalized text positions."""
    pages = (document or {}).get("pages") or []
    global_compact, global_map = compact_with_map(normalized_text)
    ranges = []
    cursor = 0
    for fallback_index, page in enumerate(pages, start=1):
        if not isinstance(page, dict):
            continue
        page_compact = compact(normalize_medical_text(page.get("text", "")))
        if not page_compact:
            continue
        index = global_compact.find(page_compact, cursor)
        if index < 0:
            index = global_compact.find(page_compact)
        if index < 0:
            continue
        start = global_map[index]
        end = global_map[index + len(page_compact) - 1] + 1
        ranges.append((page.get("page") or fallback_index, start, end))
        cursor = index + len(page_compact)
    return ranges


def page_number_for_position(ranges, position):
    if position is None:
        return None
    try:
        value = int(position)
    except (TypeError, ValueError):
        return None
    for page_number, start, end in ranges:
        if start <= value < end:
            return page_number
    return None
