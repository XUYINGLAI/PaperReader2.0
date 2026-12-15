import json
import tempfile
import unittest
from pathlib import Path

import pymupdf

from backend.paper_reader.structured import export_document, normal_text


class StructuredReadingTests(unittest.TestCase):
    def test_export_drops_overlapping_fragments_and_keeps_distinct_text(self):
        heading = "7. Findings"
        beginning = "A full paragraph starts before the page break and its final scientific statement continues on"
        continuation = "the next page, where the paragraph ends with the original source intact and no repeated words."
        repeated = "A sentence may legitimately occur in two different positions."
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "example.pdf"
            with pymupdf.open() as pdf:
                page = pdf.new_page(width=720, height=350)
                page.insert_text((42, 70), heading, fontsize=11)
                page.insert_text((42, 300), beginning, fontsize=11)
                page = pdf.new_page(width=720, height=350)
                page.insert_text((42, 45), continuation, fontsize=11)
                page.insert_text((42, 120), repeated, fontsize=11)
                page.insert_text((42, 240), repeated, fontsize=11)
                pdf.save(source)

            original_pages = []
            translated_pages = []
            with pymupdf.open(source) as pdf:
                for page in pdf:
                    entries = []
                    translations = []
                    inverse = ~page.transformation_matrix
                    for index, raw in enumerate(page.get_text("blocks")):
                        text = normal_text(raw[4])
                        rect = tuple(pymupdf.Rect(raw[:4]) * inverse)
                        kind = "title" if text == heading else "body"
                        identifier = f"p{page.number}-r{index}"
                        zh = {
                            heading: "7. 研究结果",
                            beginning: "这一段从页末开始，最后的科学陈述继续到",
                            continuation: "下一页。该段完整结束。",
                            repeated: "同一句话可以出现在两个不同位置。",
                        }[text]
                        self.add_block(entries, translations, identifier, rect, text, zh, kind)
                        if text == heading:
                            x0, y0, x1, y1 = rect
                            self.add_block(entries, translations, "detached-heading",
                                           (x0 + 9, y0 - 5, x1, y1 - 5),
                                           "Findings", "研究结果", "title")
                            self.add_block(entries, translations, "detached-number",
                                           (x0, y0 - 4, x0 + 6, y1 - 4), "7", "7")
                            self.add_block(entries, translations, "detached-dot",
                                           (x0 + 6, y0 - 4, x0 + 9, y1 - 4), ".", ".")
                        if text == beginning:
                            x0, y0, x1, y1 = rect
                            self.add_block(entries, translations, "overlapping-fragment",
                                           (x0 + 20, y0 - 3, x1 - 10, y1 - 3),
                                           "final scientific statement", "最后的科学陈述")
                    original_pages.append({"page_number": page.number, "pdf_paragraph": entries})
                    translated_pages.append({"page_number": page.number, "pdf_paragraph": translations})

            (root / "styles_and_formulas.json").write_text(json.dumps({"page": original_pages}), encoding="utf-8")
            (root / "il_translated.json").write_text(json.dumps({"page": translated_pages}), encoding="utf-8")
            result = export_document(source, root, root)

        self.assertEqual([row["original_text"] for row in result["blocks"]],
                         [heading, f"{beginning} {continuation}", repeated, repeated])
        paragraph = result["blocks"][1]
        self.assertEqual((paragraph["page_number"], paragraph["end_page_number"]), (1, 2))
        self.assertEqual(paragraph["translated_text"], "这一段从页末开始，最后的科学陈述继续到下一页。该段完整结束。")
        self.assertEqual(result["sections"][0]["title_original"], heading)
        self.assertEqual(len(result["block_aliases"]), 5)
        self.assertTrue(set(result["block_aliases"].values()) <= {row["id"] for row in result["blocks"]})

    def test_reassembles_a_word_split_across_styled_fragments(self):
        complete = "Acknowledgments: The authors thank their collaborators."
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "example.pdf"
            original, translated = [], []
            with pymupdf.open() as doc:
                page = doc.new_page()
                page.insert_text((60, 90), complete, fontsize=11)
                raw = page.get_text("blocks")[0]
                x0, y0, x1, y1 = tuple(pymupdf.Rect(raw[:4]) * ~page.transformation_matrix)
                # The right-hand piece sorts first by the slightly different baselines.
                self.add_block(original, translated, "right",
                               (x0 + 42, y0, x1, y1 + 1),
                               "dgments: The authors thank their collaborators.", "谢：作者感谢合作者。")
                self.add_block(original, translated, "left",
                               (x0, y0, x0 + 41, y1), "Acknowle", "致")
                page.insert_text((60, 150), "References", fontsize=11)
                page.insert_text((60, 185), "1. An original bibliography entry with all its text intact.", fontsize=11)
                ref_header, ref_entry = page.get_text("blocks")[1:]
                for index, raw in enumerate((ref_header, ref_entry)):
                    box = tuple(pymupdf.Rect(raw[:4]) * ~page.transformation_matrix)
                    text = normal_text(raw[4])
                    self.add_block(original, translated, f"ref-{index}", box,
                                   text if index == 0 else text.replace("bibliography", "biblio(cid:1)graphy"),
                                   "参考文献" if index == 0 else "", "body" if index == 0 else "reference")
                doc.save(source)
            (root / "styles_and_formulas.json").write_text(
                json.dumps({"page": [{"page_number": 0, "pdf_paragraph": original}]}), encoding="utf-8")
            (root / "il_translated.json").write_text(
                json.dumps({"page": [{"page_number": 0, "pdf_paragraph": translated}]}), encoding="utf-8")
            data = export_document(source, root, root)
        self.assertEqual(data["blocks"][0]["original_text"], complete)
        self.assertEqual(data["blocks"][0]["translated_text"], "致谢：作者感谢合作者。")
        self.assertEqual(data["blocks"][-1]["block_type"], "reference")
        self.assertEqual(data["blocks"][-1]["original_text"], "1. An original bibliography entry with all its text intact.")

    @staticmethod
    def add_block(entries, translations, identifier, rect, text, translated, kind="body"):
        entries.append({"debug_id": identifier, "unicode": text, "layout_label": kind,
                        "box": dict(zip(("x", "y", "x2", "y2"), rect))})
        translations.append({"debug_id": identifier, "unicode": translated})


if __name__ == "__main__":
    unittest.main()
