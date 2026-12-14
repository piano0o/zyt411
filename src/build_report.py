"""Build the DOCX report from the distilled coursework template.

This script performs document layout only. It does not fit models or modify the
numerical experiment; it combines the audited result tables, figures and written
content into the supplied coursework format.
"""

from __future__ import division, print_function

import json
import os
import re
import shutil
from copy import deepcopy

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor


BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEMPLATE = os.path.join(BASE_DIR, "work", "reference_template.docx")
CONTENT = os.path.join(BASE_DIR, "work", "paper_content.json")
OUTPUT = os.path.join(
    BASE_DIR, "MFE411TC_EBM_Leakage_Paper_Yutong_Zhu.docx"
)


def set_run_font(run, size=None, bold=None, italic=None, color=None):
    run.font.name = "Georgia"
    run._element.rPr.rFonts.set(qn("w:eastAsia"), "Georgia")
    if size is not None:
        run.font.size = Pt(size)
    if bold is not None:
        run.bold = bold
    if italic is not None:
        run.italic = italic
    if color is not None:
        run.font.color.rgb = RGBColor(*color)


def replace_paragraph_text(paragraph, text):
    """Replace plain text while retaining the first run's direct formatting."""
    runs = list(paragraph.runs)
    if not runs:
        run = paragraph.add_run(text)
        set_run_font(run)
        return
    runs[0].text = text
    for run in runs[1:]:
        run._element.getparent().remove(run._element)


def disable_numbering(paragraph):
    """Suppress automatic list numbering for the unnumbered References heading."""
    p_pr = paragraph._p.get_or_add_pPr()
    existing = p_pr.find(qn("w:numPr"))
    if existing is not None:
        p_pr.remove(existing)
    num_pr = OxmlElement("w:numPr")
    num_id = OxmlElement("w:numId")
    num_id.set(qn("w:val"), "0")
    num_pr.append(num_id)
    p_pr.append(num_pr)


def add_hyperlink(paragraph, text, url, size=8):
    """Insert a live external hyperlink while preserving document formatting."""
    part = paragraph.part
    relationship_id = part.relate_to(
        url,
        "http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink",
        is_external=True,
    )
    hyperlink = OxmlElement("w:hyperlink")
    hyperlink.set(qn("r:id"), relationship_id)

    run_element = OxmlElement("w:r")
    run_properties = OxmlElement("w:rPr")

    color = OxmlElement("w:color")
    color.set(qn("w:val"), "0563C1")
    run_properties.append(color)

    underline = OxmlElement("w:u")
    underline.set(qn("w:val"), "single")
    run_properties.append(underline)

    size_element = OxmlElement("w:sz")
    size_element.set(qn("w:val"), str(int(size * 2)))
    run_properties.append(size_element)

    fonts = OxmlElement("w:rFonts")
    fonts.set(qn("w:ascii"), "Georgia")
    fonts.set(qn("w:hAnsi"), "Georgia")
    run_properties.append(fonts)

    text_element = OxmlElement("w:t")
    text_element.text = text
    run_element.append(run_properties)
    run_element.append(text_element)
    hyperlink.append(run_element)
    paragraph._p.append(hyperlink)


def add_body_paragraph(sentinel, text, style):
    """Insert body text immediately before the retained section sentinel."""
    paragraph = sentinel.insert_paragraph_before("", style=style)
    paragraph.add_run(text)
    paragraph.paragraph_format.space_after = Pt(2)
    paragraph.paragraph_format.line_spacing = 1.0
    return paragraph


def add_heading(sentinel, text, style="IEEE Heading 1", numbered=True):
    """Insert a template-style heading and keep it with the following content."""
    paragraph = sentinel.insert_paragraph_before("", style=style)
    paragraph.add_run(text)
    paragraph.paragraph_format.keep_with_next = True
    if not numbered:
        disable_numbering(paragraph)
    return paragraph


def set_cell_shading(cell, fill):
    tc_properties = cell._tc.get_or_add_tcPr()
    shading = tc_properties.find(qn("w:shd"))
    if shading is None:
        shading = OxmlElement("w:shd")
        tc_properties.append(shading)
    shading.set(qn("w:fill"), fill)


def set_table_borders(table):
    table_properties = table._tbl.tblPr
    borders = table_properties.first_child_found_in("w:tblBorders")
    if borders is None:
        borders = OxmlElement("w:tblBorders")
        table_properties.append(borders)
    for edge in ["top", "left", "bottom", "right", "insideH", "insideV"]:
        tag = "w:{}".format(edge)
        element = borders.find(qn(tag))
        if element is None:
            element = OxmlElement(tag)
            borders.append(element)
        element.set(qn("w:val"), "single")
        element.set(qn("w:sz"), "4")
        element.set(qn("w:space"), "0")
        element.set(qn("w:color"), "000000")


def set_repeat_table_header(row):
    tr_properties = row._tr.get_or_add_trPr()
    table_header = OxmlElement("w:tblHeader")
    table_header.set(qn("w:val"), "true")
    tr_properties.append(table_header)
    cannot_split = OxmlElement("w:cantSplit")
    tr_properties.append(cannot_split)


def add_table_before(sentinel, document, spec):
    """Insert a compact column-width table before the report body sentinel."""
    caption = sentinel.insert_paragraph_before("", style="IEEE Table Caption")
    caption.add_run(spec["caption"])
    caption.alignment = WD_ALIGN_PARAGRAPH.CENTER
    caption.paragraph_format.keep_with_next = True

    rows = [spec["columns"]] + spec["rows"]
    table = document.add_table(rows=len(rows), cols=len(spec["columns"]))
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    sentinel._p.addprevious(table._tbl)
    set_table_borders(table)

    raw_widths = spec.get("widths") or [1.0] * len(spec["columns"])
    target_width = 3.42
    scale = target_width / sum(raw_widths)
    widths = [value * scale for value in raw_widths]

    for row_index, row_values in enumerate(rows):
        for column_index, value in enumerate(row_values):
            cell = table.cell(row_index, column_index)
            cell.width = Inches(widths[column_index])
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            cell.text = ""
            paragraph = cell.paragraphs[0]
            paragraph.alignment = (
                WD_ALIGN_PARAGRAPH.CENTER
                if row_index == 0 or column_index > 0
                else WD_ALIGN_PARAGRAPH.LEFT
            )
            paragraph.paragraph_format.space_after = Pt(0)
            paragraph.paragraph_format.line_spacing = 1.0
            run = paragraph.add_run(str(value))
            set_run_font(
                run,
                size=float(spec.get("font_size", 7.2)),
                bold=(row_index == 0),
            )
            if row_index == 0:
                set_cell_shading(cell, "E7E6E6")

    for column_index, width in enumerate(widths):
        for cell in table.columns[column_index].cells:
            cell.width = Inches(width)
    set_repeat_table_header(table.rows[0])
    table.rows[0].height = None


def add_figure_before(sentinel, spec):
    """Insert a centered image and keep its caption on the same page."""
    image_path = os.path.join(BASE_DIR, spec["path"])
    if not os.path.exists(image_path):
        raise FileNotFoundError(image_path)
    paragraph = sentinel.insert_paragraph_before("", style="IEEE Figure")
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    paragraph.paragraph_format.space_before = Pt(3)
    paragraph.paragraph_format.space_after = Pt(1)
    paragraph.paragraph_format.keep_with_next = True
    paragraph.add_run().add_picture(
        image_path, width=Inches(spec.get("width_inches", 3.15))
    )
    caption = sentinel.insert_paragraph_before(
        "", style="IEEE Figure Caption Multi-Lines"
    )
    caption.add_run(spec["caption"])
    caption.alignment = WD_ALIGN_PARAGRAPH.CENTER
    caption.paragraph_format.keep_with_next = False
    caption.paragraph_format.space_after = Pt(4)


def locate_body_section(doc):
    """Replace the sample body while preserving the template's title and layout."""
    body = doc.element.body
    section_break_paragraphs = []
    for child in body.iterchildren():
        if child.tag != qn("w:p"):
            continue
        p_pr = child.find(qn("w:pPr"))
        if p_pr is not None and p_pr.find(qn("w:sectPr")) is not None:
            section_break_paragraphs.append(child)
    if len(section_break_paragraphs) < 3:
        raise RuntimeError("Unexpected template section structure.")

    # The second break ends the single-column title page. The third break is
    # the final paragraph of the two-column report body and is retained as an
    # insertion sentinel while all sample body content before it is removed.
    start_break = section_break_paragraphs[1]
    end_break = section_break_paragraphs[2]
    removing = False
    for child in list(body.iterchildren()):
        if child is start_break:
            removing = True
            continue
        if child is end_break:
            removing = False
        elif removing:
            body.remove(child)

    # The sample appendix text follows the third section break. Remove this
    # leftover content while retaining the final section properties.
    reached_end_break = False
    for child in list(body.iterchildren()):
        if child is end_break:
            reached_end_break = True
            continue
        if reached_end_break and child.tag != qn("w:sectPr"):
            body.remove(child)

    from docx.text.paragraph import Paragraph

    return Paragraph(end_break, doc)


def fill_student_table(document):
    """Populate known cover fields without inventing an unavailable email."""
    if len(document.tables) < 2:
        return
    table = document.tables[1]
    values = {
        (1, 0): "Yutong Zhu",
        (1, 1): "2686444",
        (3, 0): "School of Intelligent Manufacturing Ecosystem",
        (3, 1): "[Insert student email]",
    }
    for key, value in values.items():
        table.cell(*key).text = value
        for paragraph in table.cell(*key).paragraphs:
            for run in paragraph.runs:
                set_run_font(run, size=9)


def build_reference_markdown(content):
    path = os.path.join(BASE_DIR, "references_APA.md")
    lines = ["# Verified references in APA 7 format", ""]
    for reference in content["references"]:
        lines.append("- {}".format(reference))
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines))


def build():
    shutil.copy2(TEMPLATE, OUTPUT)
    with open(CONTENT, "r", encoding="utf-8") as handle:
        content = json.load(handle)

    document = Document(OUTPUT)
    document.core_properties.title = content["title"]
    document.core_properties.author = content["author"]
    document.core_properties.subject = (
        "MFE411TC Coursework 1: leakage-resistant HTC prediction analysis"
    )
    document.core_properties.keywords = content["keywords"]

    fill_student_table(document)

    replace_paragraph_text(
        next(p for p in document.paragraphs if "Sample Paper for MFE411TC" in p.text),
        content["title"],
    )
    replace_paragraph_text(
        next(p for p in document.paragraphs if p.text.strip() == "Author"),
        content["author"],
    )
    replace_paragraph_text(
        next(p for p in document.paragraphs if "Department, University" in p.text),
        content["affiliation"],
    )
    replace_paragraph_text(
        next(p for p in document.paragraphs if "first.author" in p.text),
        content["email"],
    )

    sentinel = locate_body_section(document)

    abstract = sentinel.insert_paragraph_before("", style="IEEE Abtract")
    abstract_run = abstract.add_run("Abstract - ")
    set_run_font(abstract_run, size=9, bold=True, italic=True)
    abstract_text = abstract.add_run(content["abstract"])
    set_run_font(abstract_text, size=9)
    abstract.paragraph_format.space_after = Pt(3)
    abstract.paragraph_format.line_spacing = 1.0

    keyword = sentinel.insert_paragraph_before("", style="Normal")
    keyword_run = keyword.add_run("Keywords - ")
    set_run_font(keyword_run, size=9, bold=True, italic=True)
    keyword_text = keyword.add_run(content["keywords"])
    set_run_font(keyword_text, size=9)
    keyword.paragraph_format.space_after = Pt(5)
    keyword.paragraph_format.line_spacing = 1.0

    for section in content["sections"]:
        add_heading(sentinel, section["heading"], numbered=True)
        for item in section["items"]:
            if item["type"] == "paragraph":
                add_body_paragraph(sentinel, item["text"], "IEEE Paragraph")
            elif item["type"] == "table":
                add_table_before(sentinel, document, item)
            elif item["type"] == "figure":
                add_figure_before(sentinel, item)
            else:
                raise ValueError("Unsupported item type: {}".format(item["type"]))

    references_heading = add_heading(
        sentinel, "References", style="IEEE Heading 1", numbered=False
    )
    references_heading.paragraph_format.space_before = Pt(5)
    for reference in content["references"]:
        paragraph = sentinel.insert_paragraph_before("", style="Normal")
        prefix, separator, url = reference.rpartition(" https://")
        if separator:
            run = paragraph.add_run(prefix + " ")
            set_run_font(run, size=8)
            add_hyperlink(paragraph, "https://" + url, "https://" + url, size=8)
        else:
            run = paragraph.add_run(reference)
            set_run_font(run, size=8)
        paragraph.paragraph_format.space_after = Pt(1)
        paragraph.paragraph_format.line_spacing = 1.0
        paragraph.paragraph_format.left_indent = Inches(0.18)
        paragraph.paragraph_format.first_line_indent = Inches(-0.18)

    appendix_heading = add_heading(
        sentinel, "Appendix", style="IEEE Heading 1", numbered=False
    )
    appendix_heading.paragraph_format.space_before = Pt(5)
    for item in content["appendix"]:
        paragraph = sentinel.insert_paragraph_before("", style="Normal")
        run = paragraph.add_run(item)
        set_run_font(run, size=8)
        paragraph.paragraph_format.space_after = Pt(2)
        paragraph.paragraph_format.line_spacing = 1.0
        paragraph.paragraph_format.left_indent = Inches(0.18)
        paragraph.paragraph_format.first_line_indent = Inches(-0.18)

    # The source template contains an instruction-only placeholder after its
    # final section break. It is not part of the retained cover or body layout.
    for paragraph in list(document.paragraphs):
        if paragraph.text.strip() == "place your GitHub repository link here":
            paragraph._element.getparent().remove(paragraph._element)

    # Retain the template's final empty section. It carries the inherited page
    # setup but no visible content, preserving the four-section architecture.
    body = document.element.body
    final_section_properties = next(
        child for child in reversed(list(body.iterchildren()))
        if child.tag == qn("w:sectPr")
    )
    final_section_properties.addprevious(OxmlElement("w:p"))

    document.save(OUTPUT)
    build_reference_markdown(content)
    print(OUTPUT)


if __name__ == "__main__":
    build()
