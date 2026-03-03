#!/usr/bin/env python3
"""
Resume Generator for Job Search Agents

This script takes a JSON file with tailored resume content and generates
a .docx file matching Akshay's resume format exactly.

Usage:
    python generate_resume.py content.json output.docx

The content.json should have this structure:
{
    "personal": {
        "name": "Akshay Gupta",
        "location": "Mountain View, CA",
        "phone": "201-423-5616",
        "email": "akkiannu@gmail.com",
        "linkedin": "https://www.linkedin.com/in/akshay-gupta-stevens/"
    },
    "summary": {
        "tagline": "Vision-driven candidate...",
        "text": "Data-driven analytics professional..."
    },
    "core_competencies": [
        ["Competency 1", "Competency 2", "Competency 3"],
        ["Competency 4", "Competency 5", "Competency 6"],
        ["Competency 7", "Competency 8", "Competency 9"]
    ],
    "experience": [
        {
            "company": "Jackson Hewitt Tax Services",
            "location": "Jersey City, NJ",
            "tenure": "November 2020 – Present",
            "roles": [
                {"title": "Sr. Analytics Manager", "dates": "June 2025 - Present"},
                {"title": "Analytics Manager", "dates": "Nov 2022 - June 2025"}
            ],
            "bullets": [
                "Built and deployed CLV & churn models...",
                "Created nationwide KPI dashboards..."
            ]
        }
    ],
    "education": [
        {
            "degree": "Continued Education – Machine Learning for Business",
            "institution": "Stanford University",
            "location": "Stanford, CA"
        }
    ],
    "certifications": [
        "AWS Certified Cloud Practitioner, 2024",
        "Data Analyst Nanodegree, Udacity, 2020"
    ],
    "technical_proficiencies": [
        {"category": "Programming & Data Science", "skills": "Python, SQL, R..."},
        {"category": "Business Intelligence", "skills": "Power BI, Tableau..."}
    ],
    "projects": [  # Optional
        {
            "name": "Reward Maximizer",
            "description": "Chrome extension that aggregates credit card offers..."
        }
    ]
}
"""

import json
import sys
from docx import Document
from docx.shared import Pt, Inches, Twips
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn
from docx.oxml import OxmlElement


def set_cell_margins(cell, top=0, bottom=0, left=0, right=0):
    """Set cell margins in twips (1/20 of a point)."""
    tc = cell._tc
    tcPr = tc.get_or_add_tcPr()
    tcMar = OxmlElement('w:tcMar')
    for margin_name, margin_value in [('top', top), ('bottom', bottom), 
                                       ('left', left), ('right', right)]:
        node = OxmlElement(f'w:{margin_name}')
        node.set(qn('w:w'), str(margin_value))
        node.set(qn('w:type'), 'dxa')
        tcMar.append(node)
    tcPr.append(tcMar)


def remove_cell_borders(cell):
    """Remove all borders from a cell."""
    tc = cell._tc
    tcPr = tc.get_or_add_tcPr()
    tcBorders = OxmlElement('w:tcBorders')
    for border_name in ['top', 'left', 'bottom', 'right']:
        border = OxmlElement(f'w:{border_name}')
        border.set(qn('w:val'), 'nil')
        tcBorders.append(border)
    tcPr.append(tcBorders)


def add_hyperlink(paragraph, url, text):
    """Add a hyperlink to a paragraph."""
    part = paragraph.part
    r_id = part.relate_to(url, 'http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink', is_external=True)
    
    hyperlink = OxmlElement('w:hyperlink')
    hyperlink.set(qn('r:id'), r_id)
    
    new_run = OxmlElement('w:r')
    rPr = OxmlElement('w:rPr')
    
    # Blue color
    color = OxmlElement('w:color')
    color.set(qn('w:val'), '0563C1')
    rPr.append(color)
    
    # Underline
    u = OxmlElement('w:u')
    u.set(qn('w:val'), 'single')
    rPr.append(u)
    
    # Font size
    sz = OxmlElement('w:sz')
    sz.set(qn('w:val'), '22')  # 11pt
    rPr.append(sz)
    
    new_run.append(rPr)
    
    text_elem = OxmlElement('w:t')
    text_elem.text = text
    new_run.append(text_elem)
    
    hyperlink.append(new_run)
    paragraph._p.append(hyperlink)


def create_resume(content, output_path):
    """Generate a resume document from content."""
    doc = Document()
    
    # Set up page margins (0.5 inch all around for more space)
    for section in doc.sections:
        section.top_margin = Inches(0.5)
        section.bottom_margin = Inches(0.5)
        section.left_margin = Inches(0.5)
        section.right_margin = Inches(0.5)
    
    # =========================================
    # HEADER - Name and Contact Info
    # =========================================
    
    # Name (large, small caps style)
    name_para = doc.add_paragraph()
    name_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
    name_run = name_para.add_run(content['personal']['name'].upper())
    name_run.bold = True
    name_run.font.size = Pt(18)
    name_run.font.name = 'Calibri'
    name_para.paragraph_format.space_after = Pt(2)
    
    # Contact line
    contact_para = doc.add_paragraph()
    contact_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
    
    contact_parts = [
        content['personal']['location'],
        content['personal']['phone'],
        content['personal']['email']
    ]
    contact_text = ' | '.join(contact_parts) + ' | '
    contact_run = contact_para.add_run(contact_text)
    contact_run.font.size = Pt(10)
    contact_run.font.name = 'Calibri'
    
    # LinkedIn hyperlink
    add_hyperlink(contact_para, content['personal']['linkedin'], 'LinkedIn')

    # Website hyperlink (if present)
    if content['personal'].get('website'):
        separator_run = contact_para.add_run(' | ')
        separator_run.font.size = Pt(10)
        separator_run.font.name = 'Calibri'
        add_hyperlink(contact_para, content['personal']['website'], 'Website')

    contact_para.paragraph_format.space_after = Pt(12)
    
    # =========================================
    # PROFESSIONAL SUMMARY
    # =========================================
    
    # Section header
    summary_header = doc.add_paragraph()
    header_run = summary_header.add_run('PROFESSIONAL SUMMARY')
    header_run.bold = True
    header_run.font.size = Pt(11)
    header_run.font.name = 'Calibri'
    summary_header.paragraph_format.space_after = Pt(2)
    # Add bottom border
    pBdr = OxmlElement('w:pBdr')
    bottom = OxmlElement('w:bottom')
    bottom.set(qn('w:val'), 'single')
    bottom.set(qn('w:sz'), '6')
    bottom.set(qn('w:color'), '000000')
    pBdr.append(bottom)
    summary_header.paragraph_format.element.get_or_add_pPr().append(pBdr)
    
    # Tagline (italic)
    if content['summary'].get('tagline'):
        tagline_para = doc.add_paragraph()
        tagline_run = tagline_para.add_run(content['summary']['tagline'])
        tagline_run.italic = True
        tagline_run.font.size = Pt(10)
        tagline_run.font.name = 'Calibri'
        tagline_para.paragraph_format.space_after = Pt(4)
    
    # Summary text
    summary_para = doc.add_paragraph()
    summary_run = summary_para.add_run(content['summary']['text'])
    summary_run.font.size = Pt(10)
    summary_run.font.name = 'Calibri'
    summary_para.paragraph_format.space_after = Pt(12)
    
    # =========================================
    # CORE COMPETENCIES
    # =========================================
    
    comp_header = doc.add_paragraph()
    header_run = comp_header.add_run('CORE COMPETENCIES')
    header_run.bold = True
    header_run.font.size = Pt(11)
    header_run.font.name = 'Calibri'
    comp_header.paragraph_format.space_after = Pt(4)
    # Add bottom border
    pBdr = OxmlElement('w:pBdr')
    bottom = OxmlElement('w:bottom')
    bottom.set(qn('w:val'), 'single')
    bottom.set(qn('w:sz'), '6')
    bottom.set(qn('w:color'), '000000')
    pBdr.append(bottom)
    comp_header.paragraph_format.element.get_or_add_pPr().append(pBdr)
    
    # Create 3-column table for competencies
    competencies = content['core_competencies']
    # Flatten if nested, ensure we have groups of 3
    if competencies and isinstance(competencies[0], list):
        # Already grouped
        comp_rows = competencies
    else:
        # Flat list, group into 3s
        comp_rows = [competencies[i:i+3] for i in range(0, len(competencies), 3)]
    
    table = doc.add_table(rows=len(comp_rows), cols=3)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    
    for row_idx, row_data in enumerate(comp_rows):
        row = table.rows[row_idx]
        for col_idx, comp in enumerate(row_data):
            if col_idx < len(row.cells):
                cell = row.cells[col_idx]
                remove_cell_borders(cell)
                para = cell.paragraphs[0]
                run = para.add_run(f'• {comp}')
                run.font.size = Pt(10)
                run.font.name = 'Calibri'
    
    doc.add_paragraph().paragraph_format.space_after = Pt(8)
    
    # =========================================
    # PROFESSIONAL EXPERIENCE
    # =========================================
    
    exp_header = doc.add_paragraph()
    header_run = exp_header.add_run('PROFESSIONAL EXPERIENCE')
    header_run.bold = True
    header_run.font.size = Pt(11)
    header_run.font.name = 'Calibri'
    exp_header.paragraph_format.space_after = Pt(4)
    # Add bottom border
    pBdr = OxmlElement('w:pBdr')
    bottom = OxmlElement('w:bottom')
    bottom.set(qn('w:val'), 'single')
    bottom.set(qn('w:sz'), '6')
    bottom.set(qn('w:color'), '000000')
    pBdr.append(bottom)
    exp_header.paragraph_format.element.get_or_add_pPr().append(pBdr)
    
    for job in content['experience']:
        # Company header
        company_para = doc.add_paragraph()
        company_run = company_para.add_run(f"{job['company'].upper()}, {job['location'].upper()}, {job['tenure'].upper()}")
        company_run.bold = True
        company_run.font.size = Pt(10)
        company_run.font.name = 'Calibri'
        company_para.paragraph_format.space_after = Pt(2)
        
        # Role titles
        for role in job['roles']:
            role_para = doc.add_paragraph()
            title_run = role_para.add_run(role['title'].upper())
            title_run.bold = True
            title_run.font.size = Pt(10)
            title_run.font.name = 'Calibri'
            dates_run = role_para.add_run(f", {role['dates']}")
            dates_run.font.size = Pt(10)
            dates_run.font.name = 'Calibri'
            role_para.paragraph_format.space_after = Pt(0)
        
        # Bullets
        for bullet in job['bullets']:
            bullet_para = doc.add_paragraph(style='List Bullet')
            bullet_run = bullet_para.add_run(bullet)
            bullet_run.font.size = Pt(10)
            bullet_run.font.name = 'Calibri'
            bullet_para.paragraph_format.space_after = Pt(2)
            bullet_para.paragraph_format.left_indent = Inches(0.25)
        
        doc.add_paragraph().paragraph_format.space_after = Pt(4)
    
    # =========================================
    # PROJECTS (Optional)
    # =========================================
    
    if content.get('projects'):
        proj_header = doc.add_paragraph()
        header_run = proj_header.add_run('PROJECTS')
        header_run.bold = True
        header_run.font.size = Pt(11)
        header_run.font.name = 'Calibri'
        proj_header.paragraph_format.space_after = Pt(4)
        # Add bottom border
        pBdr = OxmlElement('w:pBdr')
        bottom = OxmlElement('w:bottom')
        bottom.set(qn('w:val'), 'single')
        bottom.set(qn('w:sz'), '6')
        bottom.set(qn('w:color'), '000000')
        pBdr.append(bottom)
        proj_header.paragraph_format.element.get_or_add_pPr().append(pBdr)
        
        for project in content['projects']:
            proj_para = doc.add_paragraph()
            name_run = proj_para.add_run(project['name'])
            name_run.bold = True
            name_run.font.size = Pt(10)
            name_run.font.name = 'Calibri'
            desc_run = proj_para.add_run(f" — {project['description']}")
            desc_run.font.size = Pt(10)
            desc_run.font.name = 'Calibri'
            proj_para.paragraph_format.space_after = Pt(4)
    
    # =========================================
    # EDUCATION
    # =========================================
    
    edu_header = doc.add_paragraph()
    header_run = edu_header.add_run('EDUCATION')
    header_run.bold = True
    header_run.font.size = Pt(11)
    header_run.font.name = 'Calibri'
    edu_header.paragraph_format.space_after = Pt(4)
    # Add bottom border
    pBdr = OxmlElement('w:pBdr')
    bottom = OxmlElement('w:bottom')
    bottom.set(qn('w:val'), 'single')
    bottom.set(qn('w:sz'), '6')
    bottom.set(qn('w:color'), '000000')
    pBdr.append(bottom)
    edu_header.paragraph_format.element.get_or_add_pPr().append(pBdr)
    
    for edu in content['education']:
        edu_para = doc.add_paragraph()
        degree_run = edu_para.add_run(edu['degree'].upper())
        degree_run.bold = True
        degree_run.font.size = Pt(10)
        degree_run.font.name = 'Calibri'
        inst_run = edu_para.add_run(f" – {edu['institution'].upper()}, {edu['location'].upper()}")
        inst_run.font.size = Pt(10)
        inst_run.font.name = 'Calibri'
        edu_para.paragraph_format.space_after = Pt(2)
    
    doc.add_paragraph().paragraph_format.space_after = Pt(4)
    
    # =========================================
    # CERTIFICATIONS
    # =========================================
    
    cert_header = doc.add_paragraph()
    header_run = cert_header.add_run('CERTIFICATIONS')
    header_run.bold = True
    header_run.font.size = Pt(11)
    header_run.font.name = 'Calibri'
    cert_header.paragraph_format.space_after = Pt(4)
    # Add bottom border
    pBdr = OxmlElement('w:pBdr')
    bottom = OxmlElement('w:bottom')
    bottom.set(qn('w:val'), 'single')
    bottom.set(qn('w:sz'), '6')
    bottom.set(qn('w:color'), '000000')
    pBdr.append(bottom)
    cert_header.paragraph_format.element.get_or_add_pPr().append(pBdr)
    
    for cert in content['certifications']:
        cert_para = doc.add_paragraph(style='List Bullet')
        cert_run = cert_para.add_run(cert.upper())
        cert_run.font.size = Pt(10)
        cert_run.font.name = 'Calibri'
        cert_para.paragraph_format.space_after = Pt(2)
        cert_para.paragraph_format.left_indent = Inches(0.25)
    
    doc.add_paragraph().paragraph_format.space_after = Pt(4)
    
    # =========================================
    # TECHNICAL PROFICIENCIES
    # =========================================
    
    tech_header = doc.add_paragraph()
    header_run = tech_header.add_run('TECHNICAL PROFICIENCIES')
    header_run.bold = True
    header_run.font.size = Pt(11)
    header_run.font.name = 'Calibri'
    tech_header.paragraph_format.space_after = Pt(4)
    # Add bottom border
    pBdr = OxmlElement('w:pBdr')
    bottom = OxmlElement('w:bottom')
    bottom.set(qn('w:val'), 'single')
    bottom.set(qn('w:sz'), '6')
    bottom.set(qn('w:color'), '000000')
    pBdr.append(bottom)
    tech_header.paragraph_format.element.get_or_add_pPr().append(pBdr)
    
    for prof in content['technical_proficiencies']:
        prof_para = doc.add_paragraph()
        cat_run = prof_para.add_run(f"{prof['category']}: ")
        cat_run.bold = True
        cat_run.font.size = Pt(10)
        cat_run.font.name = 'Calibri'
        skills_run = prof_para.add_run(prof['skills'])
        skills_run.font.size = Pt(10)
        skills_run.font.name = 'Calibri'
        prof_para.paragraph_format.space_after = Pt(2)
    
    # Save the document
    doc.save(output_path)
    print(f"Resume generated: {output_path}")


def main():
    if len(sys.argv) != 3:
        print("Usage: python generate_resume.py content.json output.docx")
        sys.exit(1)
    
    content_path = sys.argv[1]
    output_path = sys.argv[2]
    
    with open(content_path, 'r') as f:
        content = json.load(f)
    
    create_resume(content, output_path)


if __name__ == '__main__':
    main()
