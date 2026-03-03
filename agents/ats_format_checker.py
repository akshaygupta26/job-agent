#!/usr/bin/env python3
"""Agent 4 — ATS Format Checker

Inspects a .docx resume file for structural issues that may break ATS parsing.
Complements the keyword-based ATS scorer (Agent 3) by validating document format.

Usage:
    python agents/ats_format_checker.py output/resume.docx
"""

import argparse
import os
import re
import sys
from pathlib import Path
from lxml import etree

from docx import Document

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

ATS_SAFE_FONTS = {
    "calibri", "arial", "times new roman", "helvetica", "georgia",
    "garamond", "cambria", "verdana", "tahoma", "trebuchet ms",
    "book antiqua", "palatino linotype", "century gothic",
    "lucida sans unicode", "segoe ui",
}

# Characters that are fine in resumes (beyond basic ASCII)
SAFE_UNICODE = {
    "\u2013",  # en dash
    "\u2014",  # em dash
    "\u2018",  # left single quote
    "\u2019",  # right single quote / apostrophe
    "\u201c",  # left double quote
    "\u201d",  # right double quote
    "\u2022",  # bullet
    "\u2026",  # ellipsis
    "\u00a9",  # copyright
    "\u00ae",  # registered
    "\u2122",  # trademark
    "\u00b7",  # middle dot
    "\u2010",  # hyphen
    "\u00a0",  # non-breaking space
    "\u200b",  # zero-width space (sometimes in copy-paste)
}

STANDARD_SECTION_ORDER = [
    "summary", "competencies", "experience", "projects",
    "education", "certifications", "proficiencies",
]

SECTION_KEYWORDS = {
    "summary": ["professional summary", "summary", "profile", "objective"],
    "competencies": ["core competencies", "competencies", "skills summary", "key skills"],
    "experience": ["professional experience", "experience", "work experience", "employment"],
    "projects": ["projects", "personal projects", "side projects"],
    "education": ["education", "academic"],
    "certifications": ["certifications", "certificates", "licenses"],
    "proficiencies": ["technical proficiencies", "technical skills", "tools", "technologies"],
}

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
WP_NS = "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"
V_NS = "urn:schemas-microsoft-com:vml"
R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


# ---------------------------------------------------------------------------
# Individual checks
# ---------------------------------------------------------------------------

def _finding(check, severity, message, detail=""):
    return {"check": check, "severity": severity, "message": message, "detail": detail}


def check_images_and_shapes(doc, xml_root):
    """ERROR: Detect images, text boxes, and shapes that ATS can't parse."""
    findings = []

    drawing_tags = xml_root.findall(f".//{{{W_NS}}}drawing")
    if drawing_tags:
        findings.append(_finding(
            "images_shapes", "error",
            f"Found {len(drawing_tags)} drawing element(s) (images/shapes)",
            "ATS systems cannot parse images or shapes. Remove them.",
        ))

    anchor_tags = xml_root.findall(f".//{{{WP_NS}}}anchor")
    if anchor_tags:
        findings.append(_finding(
            "images_shapes", "error",
            f"Found {len(anchor_tags)} anchored object(s) (floating images/text boxes)",
            "Floating objects are invisible to most ATS parsers.",
        ))

    pict_tags = xml_root.findall(f".//{{{W_NS}}}pict")
    if pict_tags:
        findings.append(_finding(
            "images_shapes", "error",
            f"Found {len(pict_tags)} legacy picture/shape element(s)",
            "Legacy VML shapes are not ATS-parseable.",
        ))

    vshape_tags = xml_root.findall(f".//{{{V_NS}}}shape")
    if vshape_tags:
        findings.append(_finding(
            "images_shapes", "error",
            f"Found {len(vshape_tags)} VML shape element(s)",
            "VML shapes break ATS parsing.",
        ))

    txbx_tags = xml_root.findall(f".//{{{W_NS}}}txbxContent")
    if txbx_tags:
        findings.append(_finding(
            "images_shapes", "error",
            f"Found {len(txbx_tags)} text box(es)",
            "Text inside text boxes is often invisible to ATS.",
        ))

    return findings


def check_multi_column_layout(doc, xml_root):
    """ERROR: Detect multi-column section layouts."""
    findings = []
    cols_tags = xml_root.findall(f".//{{{W_NS}}}cols")
    for cols in cols_tags:
        num = cols.get(f"{{{W_NS}}}num")
        if num and int(num) > 1:
            findings.append(_finding(
                "multi_column", "error",
                f"Multi-column layout detected ({num} columns)",
                "Multi-column layouts confuse ATS parsers. Use tables or single-column.",
            ))
    return findings


def check_non_standard_fonts(doc, xml_root):
    """ERROR: Flag fonts not in the ATS-safe set."""
    findings = []
    bad_fonts = set()

    # Get default font from document styles
    default_font = None
    styles = xml_root.findall(f".//{{{W_NS}}}docDefaults")
    for sd in styles:
        for rpr in sd.findall(f".//{{{W_NS}}}rFonts"):
            default_font = (
                rpr.get(f"{{{W_NS}}}ascii")
                or rpr.get(f"{{{W_NS}}}hAnsi")
            )

    for para in doc.paragraphs:
        for run in para.runs:
            font_name = run.font.name
            if font_name is None:
                # Falls back to style/document default — that's fine
                continue
            if font_name.lower() not in ATS_SAFE_FONTS:
                bad_fonts.add(font_name)

    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                for para in cell.paragraphs:
                    for run in para.runs:
                        font_name = run.font.name
                        if font_name is None:
                            continue
                        if font_name.lower() not in ATS_SAFE_FONTS:
                            bad_fonts.add(font_name)

    if bad_fonts:
        findings.append(_finding(
            "non_standard_fonts", "error",
            f"Non-standard font(s): {', '.join(sorted(bad_fonts))}",
            f"Use ATS-safe fonts: {', '.join(sorted(f.title() for f in list(ATS_SAFE_FONTS)[:6]))}...",
        ))

    return findings


def check_nested_tables(doc, xml_root):
    """ERROR: Detect tables nested inside other table cells."""
    findings = []
    # Find all table cells, then check if any contain child tables
    tbl_cells = xml_root.findall(f".//{{{W_NS}}}tc")
    nested_count = 0
    for tc in tbl_cells:
        child_tables = tc.findall(f".//{{{W_NS}}}tbl")
        nested_count += len(child_tables)

    if nested_count:
        findings.append(_finding(
            "nested_tables", "error",
            f"Found {nested_count} nested table(s)",
            "Nested tables break ATS parsing. Flatten into a single table or paragraphs.",
        ))

    return findings


def check_link_display_text(doc, xml_root):
    """WARNING: Check header hyperlinks have display text, not bare URLs."""
    findings = []
    hyperlinks = xml_root.findall(f".//{{{W_NS}}}hyperlink")

    for hl in hyperlinks:
        runs = hl.findall(f".//{{{W_NS}}}t")
        display_text = "".join(r.text or "" for r in runs).strip()
        if display_text and re.match(r"https?://", display_text):
            findings.append(_finding(
                "link_display_text", "warning",
                f"Hyperlink displays raw URL: '{display_text[:60]}'",
                "Use descriptive text like 'LinkedIn' instead of the URL.",
            ))

    return findings


def check_section_heading_order(doc, xml_root):
    """WARNING: Verify sections appear in standard resume order."""
    findings = []
    found_sections = []

    for para in doc.paragraphs:
        text = para.text.strip().lower()
        if not text:
            continue
        for section_key, keywords in SECTION_KEYWORDS.items():
            if any(text == kw for kw in keywords):
                if section_key not in found_sections:
                    found_sections.append(section_key)
                break

    if not found_sections:
        return findings

    # Check relative order matches standard order
    standard_positions = {s: i for i, s in enumerate(STANDARD_SECTION_ORDER)}
    prev_pos = -1
    for section in found_sections:
        pos = standard_positions.get(section, -1)
        if pos == -1:
            continue
        if pos < prev_pos:
            findings.append(_finding(
                "section_order", "warning",
                f"Non-standard section order detected",
                f"Found order: {' -> '.join(found_sections)}. "
                f"Standard: Summary -> Competencies -> Experience -> Education -> Certifications -> Proficiencies",
            ))
            break
        prev_pos = pos

    return findings


def check_long_bullets(doc, xml_root):
    """WARNING: Flag bullets exceeding 100 words."""
    findings = []
    long_bullets = []

    for para in doc.paragraphs:
        style_name = para.style.name if para.style else ""
        text = para.text.strip()
        # Detect bullets by style or leading bullet character
        is_bullet = "List" in style_name or "Bullet" in style_name or text.startswith(("\u2022", "-", "*"))
        if is_bullet and text:
            word_count = len(text.split())
            if word_count > 100:
                preview = text[:80] + "..."
                long_bullets.append((word_count, preview))

    if long_bullets:
        for wc, preview in long_bullets:
            findings.append(_finding(
                "long_bullets", "warning",
                f"Bullet has {wc} words (limit: 100)",
                preview,
            ))

    return findings


def check_special_characters(doc, xml_root):
    """WARNING: Flag non-standard Unicode characters."""
    findings = []
    bad_chars = {}

    all_text = []
    for para in doc.paragraphs:
        all_text.append(para.text)
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                for para in cell.paragraphs:
                    all_text.append(para.text)

    full_text = "\n".join(all_text)
    for ch in full_text:
        if ord(ch) > 127 and ch not in SAFE_UNICODE:
            bad_chars[ch] = bad_chars.get(ch, 0) + 1

    if bad_chars:
        char_list = ", ".join(
            f"U+{ord(c):04X} '{c}' (x{n})" for c, n in sorted(bad_chars.items(), key=lambda x: -x[1])
        )
        findings.append(_finding(
            "special_characters", "warning",
            f"Found {len(bad_chars)} non-standard character type(s)",
            char_list,
        ))

    return findings


def check_borderless_tables(doc, xml_root):
    """WARNING: Flag tables with all borders set to nil (layout tables)."""
    findings = []
    tables = xml_root.findall(f".//{{{W_NS}}}tbl")

    for i, tbl in enumerate(tables):
        borders = tbl.findall(f".//{{{W_NS}}}tblBorders")
        cell_borders = tbl.findall(f".//{{{W_NS}}}tcBorders")

        nil_count = 0
        total_border_attrs = 0
        for cb in cell_borders:
            for child in cb:
                total_border_attrs += 1
                if child.get(f"{{{W_NS}}}val") == "nil":
                    nil_count += 1

        if total_border_attrs > 0 and nil_count == total_border_attrs:
            findings.append(_finding(
                "borderless_tables", "warning",
                f"Table {i + 1} has all borders hidden (layout table)",
                "Some ATS systems may not parse borderless layout tables correctly.",
            ))

    return findings


def check_file_size(docx_path):
    """INFO/WARNING/ERROR: Check file size."""
    findings = []
    size_bytes = os.path.getsize(docx_path)
    size_mb = size_bytes / (1024 * 1024)

    if size_mb > 2.0:
        findings.append(_finding(
            "file_size", "error",
            f"File is {size_mb:.1f}MB (max: 2MB)",
            "Many ATS systems reject files over 2MB.",
        ))
    elif size_mb > 1.5:
        findings.append(_finding(
            "file_size", "warning",
            f"File is {size_mb:.1f}MB (recommended: <1.5MB)",
            "Large files may be slow to parse or rejected by some ATS.",
        ))
    else:
        findings.append(_finding(
            "file_size", "info",
            f"File size: {size_bytes / 1024:.0f}KB",
        ))

    return findings


def check_page_breaks(doc, xml_root):
    """INFO: Count page break elements."""
    findings = []
    breaks = xml_root.findall(f".//{{{W_NS}}}br")
    page_breaks = [b for b in breaks if b.get(f"{{{W_NS}}}type") == "page"]

    if page_breaks:
        findings.append(_finding(
            "page_breaks", "info",
            f"Found {len(page_breaks)} explicit page break(s)",
            "Page breaks are fine, just noting for reference.",
        ))

    return findings


def check_header_footer_text(doc, xml_root):
    """INFO: Flag text in header/footer zones (often skipped by ATS)."""
    findings = []

    for section in doc.sections:
        header = section.header
        if header and header.paragraphs:
            header_text = " ".join(p.text.strip() for p in header.paragraphs if p.text.strip())
            if header_text:
                findings.append(_finding(
                    "header_footer", "info",
                    f"Header contains text: '{header_text[:80]}'",
                    "Some ATS systems skip header/footer content.",
                ))

        footer = section.footer
        if footer and footer.paragraphs:
            footer_text = " ".join(p.text.strip() for p in footer.paragraphs if p.text.strip())
            if footer_text:
                findings.append(_finding(
                    "header_footer", "info",
                    f"Footer contains text: '{footer_text[:80]}'",
                    "Some ATS systems skip header/footer content.",
                ))

    return findings


# ---------------------------------------------------------------------------
# Main check_format function
# ---------------------------------------------------------------------------

ALL_CHECKS = [
    ("images_shapes", check_images_and_shapes),
    ("multi_column", check_multi_column_layout),
    ("non_standard_fonts", check_non_standard_fonts),
    ("nested_tables", check_nested_tables),
    ("link_display_text", check_link_display_text),
    ("section_order", check_section_heading_order),
    ("long_bullets", check_long_bullets),
    ("special_characters", check_special_characters),
    ("borderless_tables", check_borderless_tables),
    ("page_breaks", check_page_breaks),
    ("header_footer", check_header_footer_text),
]


def check_format(docx_path):
    """Run all ATS format checks on a .docx file.

    Returns a result dict with format_score, grade, findings, etc.
    """
    docx_path = str(docx_path)

    # File size check doesn't need the document open
    all_findings = check_file_size(docx_path)

    doc = Document(docx_path)
    # Get the raw XML for element-level inspection
    xml_root = doc.element

    for name, check_fn in ALL_CHECKS:
        sig = check_fn.__code__.co_varnames[:check_fn.__code__.co_argcount]
        if "xml_root" in sig:
            all_findings.extend(check_fn(doc, xml_root))
        else:
            all_findings.extend(check_fn(doc, xml_root))

    errors = [f for f in all_findings if f["severity"] == "error"]
    warnings = [f for f in all_findings if f["severity"] == "warning"]
    infos = [f for f in all_findings if f["severity"] == "info"]

    score = max(0, 100 - len(errors) * 10 - len(warnings) * 5)

    if score >= 95:
        grade = "A+"
    elif score >= 90:
        grade = "A"
    elif score >= 85:
        grade = "A-"
    elif score >= 80:
        grade = "B+"
    elif score >= 75:
        grade = "B"
    elif score >= 70:
        grade = "B-"
    elif score >= 65:
        grade = "C+"
    elif score >= 60:
        grade = "C"
    elif score >= 55:
        grade = "C-"
    elif score >= 50:
        grade = "D"
    else:
        grade = "F"

    return {
        "format_score": score,
        "grade": grade,
        "passed": len(errors) == 0,
        "error_count": len(errors),
        "warning_count": len(warnings),
        "info_count": len(infos),
        "errors": errors,
        "warnings": warnings,
        "info": infos,
        "checks_run": len(ALL_CHECKS) + 1,  # +1 for file_size
        "file_path": docx_path,
    }


# ---------------------------------------------------------------------------
# Terminal report
# ---------------------------------------------------------------------------

def print_format_report(result):
    """Print formatted terminal report for ATS format check."""
    score = result["format_score"]
    grade = result["grade"]
    passed = result["passed"]

    print("\n" + "=" * 60)
    print("  ATS FORMAT CHECK")
    print("=" * 60)
    print(f"  File: {result['file_path']}")
    print("-" * 60)

    # Visual bar
    bar_width = 40
    filled = int(score / 100 * bar_width)
    bar = "#" * filled + "-" * (bar_width - filled)
    status = "PASS" if passed else "FAIL"
    print(f"\n  Format Score: [{bar}] {score}% ({grade}) [{status}]")

    print(f"\n  Checks run: {result['checks_run']}")
    print(f"  Errors:   {result['error_count']}")
    print(f"  Warnings: {result['warning_count']}")
    print(f"  Info:     {result['info_count']}")

    # Errors
    if result["errors"]:
        print("\n" + "-" * 60)
        print("  ERRORS (fix these — they break ATS parsing)")
        print("-" * 60)
        for f in result["errors"]:
            print(f"  [ERROR] {f['message']}")
            if f["detail"]:
                print(f"          {f['detail']}")

    # Warnings
    if result["warnings"]:
        print("\n" + "-" * 60)
        print("  WARNINGS (may cause issues on some ATS systems)")
        print("-" * 60)
        for f in result["warnings"]:
            print(f"  [WARN]  {f['message']}")
            if f["detail"]:
                print(f"          {f['detail']}")

    # Info
    if result["info"]:
        print("\n" + "-" * 60)
        print("  INFO")
        print("-" * 60)
        for f in result["info"]:
            print(f"  [INFO]  {f['message']}")
            if f["detail"]:
                print(f"          {f['detail']}")

    print("\n" + "=" * 60)


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="Check a .docx resume for ATS format compatibility"
    )
    parser.add_argument("docx_path", help="Path to .docx resume file")
    args = parser.parse_args()

    docx_path = Path(args.docx_path)
    if not docx_path.exists():
        print(f"Error: file not found: {docx_path}")
        sys.exit(1)
    if not docx_path.suffix.lower() == ".docx":
        print(f"Error: expected .docx file, got {docx_path.suffix}")
        sys.exit(1)

    result = check_format(docx_path)
    print_format_report(result)

    sys.exit(0 if result["passed"] else 1)


if __name__ == "__main__":
    main()
