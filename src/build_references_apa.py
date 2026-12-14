"""Build a standalone APA 7 reference list with proper italics and live links."""

from __future__ import annotations

import os

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUTPUT_DOCX = os.path.join(ROOT, "References_APA7_Yutong_Zhu.docx")
OUTPUT_MD = os.path.join(ROOT, "references_APA_italic.md")


REFERENCES = [
    {
        "segments": [
            (
                "Agustiarini, N., Hoang, H. N., Oh, J.-T., & Kim, J. K. (2023). "
                "Predictive modeling for the boiling heat transfer coefficient of "
                "R1234yf inside a multiport minichannel tube. ",
                False,
            ),
            ("International Journal of Heat and Mass Transfer, 211", True),
            (", 124188. ", False),
        ],
        "url": "https://doi.org/10.1016/j.ijheatmasstransfer.2023.124188",
    },
    {
        "segments": [
            (
                "Bard, A., Qiu, Y., Kharangate, C. R., & French, R. (2022). "
                "Consolidated modeling and prediction of heat transfer coefficients "
                "for saturated flow boiling in mini/micro-channels using machine "
                "learning methods. ",
                False,
            ),
            ("Applied Thermal Engineering, 210", True),
            (", 118305. ", False),
        ],
        "url": "https://doi.org/10.1016/j.applthermaleng.2022.118305",
    },
    {
        "segments": [
            (
                "Bertsch, S. S., Groll, E. A., & Garimella, S. V. (2009). Effects of "
                "heat flux, mass flux, vapor quality, and saturation temperature on "
                "flow boiling heat transfer in microchannels. ",
                False,
            ),
            ("International Journal of Multiphase Flow, 35", True),
            ("(2), 142–154. ", False),
        ],
        "url": "https://doi.org/10.1016/j.ijmultiphaseflow.2008.10.004",
    },
    {
        "segments": [
            (
                "Charnay, R., Revellin, R., & Bonjour, J. (2015). Flow boiling heat "
                "transfer in minichannels at high saturation temperatures: Part I – "
                "Experimental investigation and analysis of the heat transfer "
                "mechanisms. ",
                False,
            ),
            ("International Journal of Heat and Mass Transfer, 87", True),
            (", 636–652. ", False),
        ],
        "url": "https://doi.org/10.1016/j.ijheatmasstransfer.2015.03.081",
    },
    {
        "segments": [
            (
                "Chen, T., & Guestrin, C. (2016). XGBoost: A scalable tree boosting "
                "system. In ",
                False,
            ),
            (
                "Proceedings of the 22nd ACM SIGKDD International Conference on "
                "Knowledge Discovery and Data Mining",
                True,
            ),
            (" (pp. 785–794). Association for Computing Machinery. ", False),
        ],
        "url": "https://doi.org/10.1145/2939672.2939785",
    },
    {
        "segments": [
            (
                "Hunter, J. D. (2007). Matplotlib: A 2D graphics environment. ",
                False,
            ),
            ("Computing in Science & Engineering, 9", True),
            ("(3), 90–95. ", False),
        ],
        "url": "https://doi.org/10.1109/MCSE.2007.55",
    },
    {
        "segments": [
            (
                "Kandlikar, S. G. (2005). High flux heat removal with microchannels—"
                "A roadmap of challenges and opportunities. ",
                False,
            ),
            ("Heat Transfer Engineering, 26", True),
            ("(8), 5–14. ", False),
        ],
        "url": "https://doi.org/10.1080/01457630591003655",
    },
    {
        "segments": [
            (
                "Kapoor, S., & Narayanan, A. (2023). Leakage and the reproducibility "
                "crisis in machine-learning-based science. ",
                False,
            ),
            ("Patterns, 4", True),
            ("(9), 100804. ", False),
        ],
        "url": "https://doi.org/10.1016/j.patter.2023.100804",
    },
    {
        "segments": [
            (
                "Kim, S.-M., & Mudawar, I. (2013). Universal approach to predicting "
                "saturated flow boiling heat transfer in mini/micro-channels – Part "
                "II. Two-phase heat transfer coefficient. ",
                False,
            ),
            ("International Journal of Heat and Mass Transfer, 64", True),
            (", 1239–1256. ", False),
        ],
        "url": "https://doi.org/10.1016/j.ijheatmasstransfer.2013.04.014",
    },
    {
        "segments": [
            (
                "McKinney, W. (2010). Data structures for statistical computing in "
                "Python. In S. van der Walt & J. Millman (Eds.), ",
                False,
            ),
            ("Proceedings of the 9th Python in Science Conference", True),
            (" (pp. 56–61). SciPy. ", False),
        ],
        "url": "https://doi.org/10.25080/Majora-92bf1922-00a",
    },
    {
        "segments": [
            (
                "Nori, H., Jenkins, S., Koch, P., & Caruana, R. (2019). ",
                False,
            ),
            ("InterpretML: A unified framework for machine learning interpretability", True),
            (" (arXiv:1909.09223) [Preprint]. arXiv. ", False),
        ],
        "url": "https://arxiv.org/abs/1909.09223",
    },
    {
        "segments": [
            (
                "Qiu, Y., Garg, D., Zhou, L., Kharangate, C. R., Kim, S.-M., & "
                "Mudawar, I. (2020). An artificial neural network model to predict "
                "mini/micro-channels saturated flow boiling heat transfer coefficient "
                "based on universal consolidated data. ",
                False,
            ),
            ("International Journal of Heat and Mass Transfer, 149", True),
            (", 119211. ", False),
        ],
        "url": "https://doi.org/10.1016/j.ijheatmasstransfer.2019.119211",
    },
    {
        "segments": [
            (
                "Rudin, C. (2019). Stop explaining black box machine learning models "
                "for high stakes decisions and use interpretable models instead. ",
                False,
            ),
            ("Nature Machine Intelligence, 1", True),
            ("(5), 206–215. ", False),
        ],
        "url": "https://doi.org/10.1038/s42256-019-0048-x",
    },
    {
        "segments": [
            (
                "Sempértegui-Tapia, D. F., & Ribatski, G. (2017). Flow boiling heat "
                "transfer of R134a and low GWP refrigerants in a horizontal "
                "micro-scale channel. ",
                False,
            ),
            ("International Journal of Heat and Mass Transfer, 108", True),
            (", 2417–2432. ", False),
        ],
        "url": "https://doi.org/10.1016/j.ijheatmasstransfer.2017.01.036",
    },
    {
        "segments": [
            (
                "Xia, R., Yang, D., & Huang, L. (2026). Interpretable machine "
                "learning for predicting the heat transfer coefficient in "
                "micro-channel flow boiling. ",
                False,
            ),
            (
                "International Communications in Heat and Mass Transfer, 173",
                True,
            ),
            (", 110893. ", False),
        ],
        "url": "https://doi.org/10.1016/j.icheatmasstransfer.2026.110893",
    },
]


def set_font(run, size=12, bold=False, italic=False, color=None):
    run.font.name = "Times New Roman"
    run._element.rPr.rFonts.set(qn("w:eastAsia"), "Times New Roman")
    run.font.size = Pt(size)
    run.bold = bold
    run.italic = italic
    if color is not None:
        run.font.color.rgb = RGBColor(*color)


def add_hyperlink(paragraph, text, url):
    relationship_id = paragraph.part.relate_to(
        url,
        "http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink",
        is_external=True,
    )
    hyperlink = OxmlElement("w:hyperlink")
    hyperlink.set(qn("r:id"), relationship_id)

    run = OxmlElement("w:r")
    run_properties = OxmlElement("w:rPr")

    fonts = OxmlElement("w:rFonts")
    fonts.set(qn("w:ascii"), "Times New Roman")
    fonts.set(qn("w:hAnsi"), "Times New Roman")
    fonts.set(qn("w:eastAsia"), "Times New Roman")
    run_properties.append(fonts)

    color = OxmlElement("w:color")
    color.set(qn("w:val"), "0563C1")
    run_properties.append(color)

    underline = OxmlElement("w:u")
    underline.set(qn("w:val"), "single")
    run_properties.append(underline)

    size = OxmlElement("w:sz")
    size.set(qn("w:val"), "24")
    run_properties.append(size)

    text_element = OxmlElement("w:t")
    text_element.text = text
    run.append(run_properties)
    run.append(text_element)
    hyperlink.append(run)
    paragraph._p.append(hyperlink)


def add_page_number(paragraph):
    paragraph.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    field = OxmlElement("w:fldSimple")
    field.set(qn("w:instr"), "PAGE")
    run = OxmlElement("w:r")
    run_properties = OxmlElement("w:rPr")
    fonts = OxmlElement("w:rFonts")
    fonts.set(qn("w:ascii"), "Times New Roman")
    fonts.set(qn("w:hAnsi"), "Times New Roman")
    run_properties.append(fonts)
    size = OxmlElement("w:sz")
    size.set(qn("w:val"), "24")
    run_properties.append(size)
    run.append(run_properties)
    field.append(run)
    paragraph._p.append(field)


def build_docx():
    document = Document()
    section = document.sections[0]
    section.page_width = Inches(8.27)
    section.page_height = Inches(11.69)
    section.top_margin = Inches(1.0)
    section.bottom_margin = Inches(1.0)
    section.left_margin = Inches(1.0)
    section.right_margin = Inches(1.0)
    section.header_distance = Inches(0.5)

    normal = document.styles["Normal"]
    normal.font.name = "Times New Roman"
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), "Times New Roman")
    normal.font.size = Pt(12)
    normal.paragraph_format.line_spacing = 2.0
    normal.paragraph_format.space_before = Pt(0)
    normal.paragraph_format.space_after = Pt(0)

    add_page_number(section.header.paragraphs[0])

    title = document.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title.paragraph_format.space_after = Pt(0)
    title.paragraph_format.line_spacing = 1.0
    title_run = title.add_run("References")
    set_font(title_run, size=17, bold=True)

    author = document.add_paragraph()
    author.alignment = WD_ALIGN_PARAGRAPH.CENTER
    author.paragraph_format.space_after = Pt(12)
    author.paragraph_format.line_spacing = 1.0
    author_run = author.add_run("Yutong Zhu")
    set_font(author_run, size=12)

    for reference in REFERENCES:
        paragraph = document.add_paragraph()
        paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT
        paragraph.paragraph_format.left_indent = Inches(0.5)
        paragraph.paragraph_format.first_line_indent = Inches(-0.5)
        paragraph.paragraph_format.line_spacing = 2.0
        paragraph.paragraph_format.space_before = Pt(0)
        paragraph.paragraph_format.space_after = Pt(0)
        paragraph.paragraph_format.keep_together = True

        for text, italic in reference["segments"]:
            run = paragraph.add_run(text)
            set_font(run, size=12, italic=italic)
        add_hyperlink(paragraph, reference["url"], reference["url"])

    document.core_properties.title = "References"
    document.core_properties.author = "Yutong Zhu"
    document.core_properties.subject = "APA 7 reference list"
    document.save(OUTPUT_DOCX)


def build_markdown():
    lines = ["# References", ""]
    for reference in REFERENCES:
        parts = []
        for text, italic in reference["segments"]:
            parts.append(f"*{text}*" if italic else text)
        lines.append("".join(parts) + reference["url"])
        lines.append("")
    with open(OUTPUT_MD, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines))


if __name__ == "__main__":
    build_docx()
    build_markdown()
    print(OUTPUT_DOCX)
    print(OUTPUT_MD)
