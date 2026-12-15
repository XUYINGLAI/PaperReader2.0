"""将 BabelDOC 的段落和版面快照转换为网页阅读数据。"""
import hashlib
import html
import json
import re
import unicodedata
from collections import defaultdict
from difflib import SequenceMatcher
from pathlib import Path

import pymupdf

VISUAL = {
    "figure": "figure", "image": "figure", "picture": "figure", "table": "table",
    "isolate_formula": "formula", "isolated formula": "formula", "formula": "formula",
}
STYLE = re.compile(r"</?style(?:\s+id\s*=\s*['\"]?\d+['\"]?)?\s*>", re.I)
CID = re.compile(r"\(cid:\d+\)")
LEADING_STYLE = re.compile(r"^\s*<style\s+id=[^>]+>(.*?)</style>", re.I | re.S)
SECTION_NUMBER = re.compile(r"^\d+(?:\.\d+)*\.")
FORMULA_PLACEHOLDER = re.compile(r"\{\s*v\s*\d+\s*\}")
CJK = re.compile(r"[\u3400-\u9fff]")
SECTION = re.compile(
    r"^(?:\d+(?:\.\d+)*[.)]?\s+.{2,100}|abstract|introduction|methods?|results?|"
    r"discussion|conclusions?|references|acknowledg(?:e)?ments?|keywords)$", re.I,
)


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def box_of(item):
    box = item.get("box") or {}
    try:
        values = tuple(float(box[key]) for key in ("x", "y", "x2", "y2"))
    except (KeyError, ValueError, TypeError):
        return None
    if values[0] < values[2] and values[1] < values[3]:
        return values
    return None


def normal_text(value):
    return " ".join(str(value or "").split())


def composition_text(compositions):
    """Read the runs BabelDOC has already restored for its PDF writer."""
    pieces = []
    for entry in compositions:
        if (run := entry.get("pdf_same_style_unicode_characters")) is not None:
            text = run.get("unicode")
        elif (char := entry.get("pdf_character")) is not None:
            text = char.get("char_unicode")
        else:
            run = next((entry[key] for key in ("pdf_formula", "pdf_same_style_characters", "pdf_line")
                        if entry.get(key) is not None), None)
            if run is None:
                return ""
            chars = [char.get("char_unicode") for char in run.get("pdf_character", [])]
            if not chars or any(not isinstance(char, str) for char in chars):
                return ""
            text = "".join(chars)
        if not isinstance(text, str) or "(cid:" in text or "\ufffd" in text:
            return ""
        pieces.append(text)
    return "".join(pieces)


def translated_text(original, paragraph, tracking):
    target = paragraph.get("unicode") or ""
    if not target or original == target:
        return ""
    candidate = tracking.get((original, target))
    cleaned = STYLE.sub("", target)
    if candidate:
        for entry in candidate.get("placeholders", []):
            if entry.get("type") == "formula" and entry.get("placeholder") and entry.get("formula_chars"):
                cleaned = cleaned.replace(entry["placeholder"], entry["formula_chars"])
    if FORMULA_PLACEHOLDER.search(cleaned):
        cleaned = composition_text(paragraph.get("pdf_paragraph_composition", []))
        if FORMULA_PLACEHOLDER.search(cleaned):
            return ""
    return html.unescape(cleaned).strip()


def area_overlap(first, second):
    return (
        max(0, min(first[2], second[2]) - max(first[0], second[0]))
        * max(0, min(first[3], second[3]) - max(first[1], second[1]))
    )


def reading_order(entries, page_width):
    # 通栏段落和图表分隔阅读区。只有窄块明确落在两栏时才分栏排序。
    top_down = sorted(entries, key=lambda row: (-row["bbox"][3], row["bbox"][0]))
    if not top_down:
        return []
    left_edge = min(row["bbox"][0] for row in top_down)
    right_edge = max(row["bbox"][2] for row in top_down)
    center = (left_edge + right_edge) / 2
    gap = page_width * .012
    left = [row for row in top_down if row["bbox"][2] <= center + gap]
    right = [row for row in top_down if row["bbox"][0] >= center - gap]
    matching_height = any(
        a["bbox"][3] >= b["bbox"][1] and b["bbox"][3] >= a["bbox"][1]
        for a in left for b in right
    )
    if len(left) < 2 or len(right) < 2 or not matching_height:
        return top_down
    out, band_left, band_right = [], [], []
    for row in top_down:
        x0, _, x1, _ = row["bbox"]
        if x1 <= center + gap:
            band_left.append(row)
        elif x0 >= center - gap:
            band_right.append(row)
        else:
            out.extend(band_left + band_right + [row])
            band_left.clear()
            band_right.clear()
    out.extend(band_left + band_right)
    return out


def text_key(text):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", text))


def box_coverage(first, second):
    def area(box):
        return (box[2] - box[0]) * (box[3] - box[1])

    smallest = min(area(first), area(second))
    return area_overlap(first, second) / smallest if smallest > 0 else 0.0


def covered_fragment(row, key, ref):
    """Confirm a fragment can be read inside a nearby, complete source block."""
    box, original = row["bbox"], ref["bbox"]
    within = (box[0] >= original[0] - 4 and box[2] <= original[2] + 4
              and box[1] >= original[1] - 12 and box[3] <= original[3] + 12)
    if not within:
        return False
    if key in ref["key"]:
        return True
    # The shadow text sometimes splits the punctuation within a single number or term.
    return (row.get("translation_status") == "unchanged" and len(key) <= 3
            and not any(char.isalnum() for char in key)
            and all(char in ref["key"] for char in key))


def overlaps_same_paragraph(row, key, ref):
    """Compare long strings only when their PDF regions substantially coincide."""
    if row["block_type"] != ref["row"]["block_type"]:
        return False
    if box_coverage(row["bbox"], ref["bbox"]) < .86:
        return False
    comparison = SequenceMatcher(None, key, ref["key"], autojunk=False)
    return comparison.real_quick_ratio() >= .978 and comparison.quick_ratio() >= .978 and comparison.ratio() >= .978


def physical_text_blocks(page):
    inverse = ~page.transformation_matrix
    for raw in page.get_text("blocks"):
        if raw[6] == 0 and raw[4].strip():
            yield tuple(pymupdf.Rect(raw[:4]) * inverse), normal_text(unicodedata.normalize("NFKC", raw[4]))


def assemble_physical_block(original, candidates):
    """Return fragments in source-text order only if they cover the complete block."""
    remainder = text_key(original)
    parts = []
    while remainder:
        matches = [row for row in candidates if remainder.startswith(text_key(row["original_text"]))]
        if not matches:
            return []
        part = max(matches, key=lambda row: len(text_key(row["original_text"])))
        parts.append(part)
        candidates = [row for row in candidates if row is not part]
        remainder = remainder[len(text_key(part["original_text"])):]
    return parts


def text_from_source(original, box, physical):
    # A missing glyph marker is not grounds to discard an entire source block.
    key = text_key(CID.sub("", original))
    for area, text in physical:
        if box_coverage(box, area) < .9:
            continue
        match = SequenceMatcher(None, key, text_key(text), autojunk=False)
        if match.quick_ratio() >= .985 and match.ratio() >= .985:
            return text
    return ""


def normalize_reading_blocks(pdf, blocks):
    """Use the source PDF's physical text only to resolve overlapping IR blocks."""
    by_page = defaultdict(list)
    for block in blocks:
        by_page[block["page_number"]].append(block)

    anchors = {}
    physical_titles = {}
    physical_pages = {}
    canonical = set()
    for page_number, rows in by_page.items():
        page = pdf[page_number - 1]
        physical = list(physical_text_blocks(page))
        physical_pages[page_number] = physical
        candidates = defaultdict(list)
        for row in rows:
            if row.get("original_text"):
                candidates[text_key(row["original_text"])].append(row)
        refs = []
        for box, text in physical:
            key = text_key(text)
            matches = [row for row in candidates[key] if box_coverage(row["bbox"], box) >= .72]
            if not matches:
                continue
            chosen = max(matches, key=lambda row: (bool(row.get("translated_text")),
                                                   area_overlap(row["bbox"], box)))
            refs.append({"key": key, "bbox": box, "row": chosen})
            canonical.add(chosen["id"])
            if chosen["block_type"] in {"heading", "title", "abstract"}:
                physical_titles[chosen["id"]] = text
        anchors[page_number] = reading_order(refs, page.rect.width)

    aliases = {}
    kept = []
    for page_number, rows in by_page.items():
        refs = anchors[page_number]
        next_refs = anchors.get(page_number + 1, [])
        for row in rows:
            if row.get("asset") or row["id"] in canonical or not row.get("original_text"):
                kept.append(row)
                continue
            box = row["bbox"]
            key = text_key(row["original_text"])
            # Select only physical anchors on this line or nearby lines in the same column.
            nearby = [ref for ref in refs
                      if min(box[2], ref["bbox"][2]) - max(box[0], ref["bbox"][0]) >
                      .65 * min(box[2] - box[0], ref["bbox"][2] - ref["bbox"][0])
                      and box[3] >= ref["bbox"][1] - 12 and box[1] <= ref["bbox"][3] + 12]
            covering = next((ref for ref in nearby
                             if key == ref["key"] and box_coverage(box, ref["bbox"]) >= .5), None)
            if row["block_type"] in {"heading", "title", "abstract"}:
                covering = next((ref for ref in nearby
                                 if ref["row"]["block_type"] == row["block_type"]
                                 and (key in (ref["key"], SECTION_NUMBER.sub("", ref["key"]))
                                      or len(key) >= 5 and ref["key"].startswith(key))
                                 and covered_fragment(row, key, ref)), None)
                if not covering:
                    kept.append(row)
                    continue
            elif not covering and len(key) < 20:
                fragments = [ref for ref in nearby if covered_fragment(row, key, ref)]
                if fragments:
                    covering = max(fragments, key=lambda ref: area_overlap(box, ref["bbox"]))
            elif not covering and len(key) >= 100:
                covering = next((ref for ref in nearby if overlaps_same_paragraph(row, key, ref)), None)
            if not covering and len(key) >= 16 and nearby:
                if key in "".join(ref["key"] for ref in nearby):
                    covering = max(nearby, key=lambda ref: area_overlap(box, ref["bbox"]))
            # A lower shadow layer can wrap into the margin with text from the next page.
            if not covering and len(key) >= 24 and refs and next_refs:
                last, first = refs[-1], next_refs[0]
                if (box[3] <= last["bbox"][1] + 18 and box[1] >= last["bbox"][1] - 42
                        and key in last["key"] + first["key"] and key not in last["key"]):
                    covering = last
            if covering:
                aliases[row["id"]] = covering["row"]["id"]
                continue
            kept.append(row)

    # Handle coincident text where the original is itself split across PDF spans.
    result = []
    duplicates = defaultdict(list)
    for row in kept:
        if row.get("asset") or not row.get("original_text"):
            result.append(row)
            continue
        key = (row["page_number"], row["block_type"], text_key(row["original_text"]))
        group = duplicates[key]
        threshold = .68 if row["block_type"] == "caption" else .72
        match = next((index for index in group
                      if box_coverage(result[index]["bbox"], row["bbox"]) >= threshold), None)
        if match is None:
            group.append(len(result))
            result.append(row)
        elif row.get("translated_text") and not result[match].get("translated_text"):
            aliases[result[match]["id"]] = row["id"]
            result[match] = row
        else:
            aliases[row["id"]] = result[match]["id"]

    # Restore paragraphs or captions split by styling, including splits inside a word.
    # Match parts to the source text rather than the small vertical offsets between fonts.
    assembled = {}
    for page_number, physical in physical_pages.items():
        rows = [row for row in result if row["page_number"] == page_number]
        for box, original in physical:
            caption = bool(re.match(r"^(?:Scheme|Figure|Fig\.|Table)\s+\d", original, re.I))
            kind = "caption" if caption else "paragraph"
            candidates = [row for row in rows if row["id"] not in aliases and row["id"] not in assembled
                          and row.get("original_text") and not row.get("asset")
                          and (row["block_type"] == kind and row.get("translated_text")
                               or caption and row.get("translation_status") == "unchanged")
                          and box_coverage(box, row["bbox"]) >= .65]
            parts = assemble_physical_block(original, candidates)
            if len(parts) < 2 or parts[0]["block_type"] != kind:
                continue
            first, *rest = parts
            assembled[first["id"]] = {**first, "original_text": original, "bbox": box,
                                       "translated_text": "".join(row.get("translated_text", "") for row in parts)}
            aliases.update({row["id"]: first["id"] for row in rest})

    joined = []
    for row in result:
        if row["id"] in aliases:
            continue
        source_row = row
        row = assembled.get(row["id"], row)
        if row["id"] in physical_titles:
            row = {**row, "original_text": physical_titles[row["id"]]}
        previous = joined[-1] if joined else None
        if (previous and previous["block_type"] == row["block_type"] == "paragraph"
                and previous["page_number"] + 1 == row["page_number"]
                and previous["id"] in canonical and row["id"] in canonical
                and previous is anchors[previous["page_number"]][-1]["row"]
                and source_row is anchors[row["page_number"]][0]["row"]
                and len(previous["original_text"]) >= 80 and len(row["original_text"]) >= 80
                and previous.get("translated_text") and row.get("translated_text")
                and re.search(r"[A-Za-z]$", previous["original_text"])
                and re.match(r"(?:[a-z]|\d{1,3}\s+[a-z])", row["original_text"])
                and not re.search(r"[。！？.!?]$", previous["translated_text"])
                and abs(previous["bbox"][0] - row["bbox"][0]) < 12):
            aliases[row["id"]] = previous["id"]
            joined[-1] = {**previous, "end_page_number": row["page_number"],
                          "original_text": previous["original_text"] + " " + row["original_text"],
                          "translated_text": previous["translated_text"] + row["translated_text"]}
        else:
            joined.append(row)
    for key, target in aliases.items():
        while target in aliases:
            target = aliases[target]
        aliases[key] = target
    return joined, aliases


def save_asset(page, bbox, output, block_id):
    # IL 使用 PDF 底部为原点，PyMuPDF 渲染使用顶部为原点。
    clip = pymupdf.Rect(bbox) * page.transformation_matrix
    clip &= page.rect
    if clip.width < 1 or clip.height < 1:
        return None
    path = f"assets/{block_id}.png"
    dest = output / path
    dest.parent.mkdir(parents=True, exist_ok=True)
    scale = min(2.5, 1900 / max(clip.width, clip.height))
    page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), clip=clip, alpha=False).save(dest)
    return path


def block_id(page, kind, bbox, content=""):
    payload = f"{page}|{kind}|{tuple(round(n, 2) for n in bbox)}|{content}"
    return "b-" + hashlib.sha256(payload.encode()).hexdigest()[:20]


def split_embedded_heading(block, target, physical):
    original, translated = block["original_text"], block["translated_text"]
    number = SECTION_NUMBER.match(original)
    style = LEADING_STYLE.match(target.get("unicode") or "")
    if not number or not style:
        return None
    label = html.unescape(STYLE.sub("", style[1])).strip()
    if not label.startswith(number[0]) or not translated.startswith(label):
        return None
    for box, heading in physical:
        if (not original.startswith(heading + " ") or not SECTION.fullmatch(heading)
                or box[1] < block["bbox"][3] - 2 or box[1] > block["bbox"][3] + 24
                or abs(box[0] - block["bbox"][0]) > 12):
            continue
        body = translated[len(label):].lstrip()
        if not body:
            return None
        block.update(original_text=original[len(heading):].lstrip(), translated_text=body)
        return {**block, "id": block_id(block["page_number"], "heading", box, heading),
                "block_type": "heading", "bbox": box, "original_text": heading, "translated_text": label}
    return None


def convert_page(page_il, target_il, tracking, pdf, output, title_seen):
    page_nr = int(page_il["page_number"]) + 1
    page = pdf[page_nr - 1]
    if page.rotation:
        page.set_rotation(0)
    physical = list(physical_text_blocks(page))
    target = {row["debug_id"]: row for row in target_il.get("pdf_paragraph", []) if row.get("debug_id")}
    layout = page_il.get("page_layout", [])
    entries = []
    for region in layout:
        kind = VISUAL.get(str(region.get("class_name", "")).lower())
        bbox = box_of(region)
        if not kind or not bbox:
            continue
        identity = block_id(page_nr, kind, bbox)
        asset = save_asset(page, bbox, output, identity)
        if asset:
            entries.append(dict(id=identity, block_type=kind, asset=asset, bbox=bbox, page_number=page_nr))
    image_regions = [row["bbox"] for row in entries]
    for para in page_il.get("pdf_paragraph", []):
        identity, bbox = para.get("debug_id"), box_of(para)
        original = normal_text(para.get("unicode"))
        role = str(para.get("layout_label") or "").lower()
        if not identity or not bbox or not original or role in {"abandon", "page_header", "page_footer"}:
            continue
        if CID.search(original):
            original = text_from_source(original, bbox, physical)
            if not original:
                continue
        if re.fullmatch(r"\d+\s+(?:of|/)\s+\d+", original, re.I):
            continue
        standalone_citation = bool(re.fullmatch(r"\[\d+(?:[,–-]\s*\d+)*\][.,;]?", original))
        area = (bbox[2] - bbox[0]) * (bbox[3] - bbox[1])
        if any(area_overlap(bbox, visual) / area > .65 for visual in image_regions):
            continue
        kind = "paragraph"
        if "caption" in role or re.match(r"^(?:Figure|Fig\.|Table)\s+\d", original, re.I):
            kind = "caption"
        elif "reference" in role:
            kind = "reference"
        elif not standalone_citation and ((role == "title" and 10 <= len(original) < 160) or SECTION.fullmatch(original)):
            kind = "heading"
        elif re.match(r"^abstract\s*[:.]", original, re.I):
            kind = "abstract"
        elif "footnote" in role:
            kind = "footnote"
        if kind == "heading" and role == "title" and page_nr == 1 and not title_seen and len(original) > 30:
            kind, title_seen = "title", True
        target_para = target.get(identity, {})
        translated = translated_text(original, target_para, tracking)
        unchanged = normal_text(target_para.get("unicode")) == original and len(original) < 8
        status = "translated" if translated else "unchanged" if unchanged else "untranslated"
        block = dict(
            id=block_id(page_nr, kind, bbox, original), block_type=kind, bbox=bbox,
            page_number=page_nr, original_text=original, translated_text=translated,
            translation_status=status,
        )
        if kind == "paragraph":
            heading = split_embedded_heading(block, target_para, physical)
            if heading:
                entries.append(heading)
        entries.append(block)
    return reading_order(entries, page.rect.width), title_seen


def stage_snapshot(snapshots, stage, legacy):
    if (snapshots / legacy).is_file():
        return read_json(snapshots / legacy)
    from backports import zstd
    from babeldoc.rust_debug_service import _decode_python_values
    from ijson import items
    captures = list(snapshots.rglob(stage + ".json.zst"))
    if len(captures) != 1:
        raise RuntimeError(f"BabelDOC 未生成唯一的 {stage} 捕获文件")
    # Decode one page at a time so the full uncompressed capture and all the
    # writer-only drawing data never reside in Python at once.
    with zstd.open(captures[0], "rb") as compressed:
        pages = [project_snapshot_page(page, stage) for page in items(compressed, "document.page.item")]
    return _decode_python_values({"page": pages})


def project_snapshot_page(page, stage):
    projected = {"page_number": page["page_number"]}
    if stage == "styles":
        projected["page_layout"] = [
            {key: row[key] for key in ("box", "class_name") if key in row}
            for row in page.get("page_layout", [])
        ]
        fields = ("debug_id", "unicode", "box", "layout_label")
    else:
        fields = ("debug_id", "unicode")
    projected["pdf_paragraph"] = [
        {key: row[key] for key in fields if key in row}
        for row in page.get("pdf_paragraph", [])
    ]
    if stage == "translation":
        for row, paragraph in zip(page.get("pdf_paragraph", []), projected["pdf_paragraph"]):
            if not FORMULA_PLACEHOLDER.search(str(row.get("unicode", ""))):
                continue
            runs = []
            for entry in row.get("pdf_paragraph_composition", []):
                run = {}
                for key, value in entry.items():
                    if not value:
                        continue
                    if key == "pdf_same_style_unicode_characters":
                        run[key] = {"unicode": value.get("unicode")}
                    elif key == "pdf_character":
                        run[key] = {"char_unicode": value.get("char_unicode")}
                    elif key in {"pdf_formula", "pdf_same_style_characters", "pdf_line"}:
                        run[key] = {"pdf_character": [
                            {"char_unicode": char.get("char_unicode")}
                            for char in value.get("pdf_character", [])
                        ]}
                runs.append(run)
            paragraph["pdf_paragraph_composition"] = runs
    return projected


def export_document(source: Path, output: Path, snapshots: Path):
    original = stage_snapshot(snapshots, "styles", "styles_and_formulas.json")
    translated = stage_snapshot(snapshots, "translation", "il_translated.json")
    target_pages = {p["page_number"]: p for p in translated["page"]}
    tracking_path = snapshots / "translate_tracking.json"
    tracking_pages = read_json(tracking_path).get("page", []) if tracking_path.exists() else []
    blocks = []
    title_seen = False
    with pymupdf.open(source) as pdf:
        expected = set(range(len(pdf)))
        if {p["page_number"] for p in original["page"]} != expected or set(target_pages) != expected:
            raise RuntimeError("BabelDOC 的结构化处理结果未覆盖全部页码")
        bookmarks = {normal_text(t): level for level, t, _page in pdf.get_toc()}
        metadata = {key: (pdf.metadata or {}).get(key, "") for key in ("title", "author", "keywords")}
        for snap in sorted(original["page"], key=lambda p: p["page_number"]):
            n = snap["page_number"]
            trackers = tracking_pages[n].get("paragraph", []) if n < len(tracking_pages) else []
            pairs = {(normal_text(row.get("pdf_unicode")), row.get("output")): row for row in trackers}
            page, title_seen = convert_page(snap, target_pages[n], pairs, pdf, output, title_seen)
            blocks.extend(page)
        blocks, aliases = normalize_reading_blocks(pdf, blocks)
        sections, title = assign_sections(blocks, bookmarks)
        format_references(pdf, blocks)
    data = dict(
        schema_version="1.0", page_count=len(expected), source_language="en", target_language="zh-CN",
        title=title, metadata=metadata, sections=sections, blocks=blocks,
        translated_blocks=count_translated(blocks), block_aliases=aliases,
    )
    if not data["translated_blocks"]:
        raise RuntimeError("翻译任务未返回可用的简体中文段落")
    tmp = output / "document.tmp"
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    tmp.replace(output / "document.json")
    return data


def format_references(pdf, blocks):
    by_page = defaultdict(list)
    for block in blocks:
        if block["block_type"] == "reference":
            by_page[block["page_number"]].append(block)
    for page_number, rows in by_page.items():
        page = pdf[page_number - 1]
        inverse = ~page.transformation_matrix
        for raw in page.get_text("blocks"):
            if raw[6] != 0:
                continue
            entries = []
            for line in raw[4].splitlines():
                text = unicodedata.normalize("NFKC", line).strip()
                if re.fullmatch(r"\d+\.", text):
                    entries.append(text)
                elif entries and text:
                    entries[-1] += " " + text
            if len(entries) < 2:
                continue
            number = entries[0].split()[0] + " "
            box = tuple(pymupdf.Rect(raw[:4]) * inverse)
            for row in rows:
                if row["original_text"].startswith(number) and box_coverage(box, row["bbox"]) >= .88:
                    row["original_text"] = "\n".join(entries)
                    break


def count_translated(blocks):
    return sum(bool(row.get("translated_text") and CJK.search(row["translated_text"])) for row in blocks)


def assign_sections(blocks, bookmarks):
    sections = []
    section_names = {}
    current = None
    references = False
    title = next((row for row in blocks if row["block_type"] == "title"), None)
    for row in blocks:
        raw = row.get("original_text") or ""
        kind = row["block_type"]
        if kind in {"heading", "abstract"}:
            label = "Abstract" if kind == "abstract" else raw
            numbered = re.match(r"^(\d+(?:\.\d+)*)[.)]?\s", label)
            level = min(3, bookmarks.get(label, numbered.group(1).count(".") + 1 if numbered else 1))
            references = bool(re.match(r"^(?:\d+\.?\s+)?references\b", label, re.I))
            section_key = label.casefold()
            if section_key in section_names:
                current = section_names[section_key]
                row["section_id"] = current
                continue
            current = row["id"]
            section_names[section_key] = current
            sections.append(dict(
                id=current, level=level, title_original=label,
                title_translation="摘要" if kind == "abstract" else row.get("translated_text", ""),
                page=row["page_number"],
            ))
        elif references and kind == "paragraph":
            row["block_type"] = "reference"
        row["section_id"] = current
    return sections, title
