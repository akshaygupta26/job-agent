#!/usr/bin/env python3
"""Agent 2 — Resume Builder

Takes a ParsedJD and the experience bank, scores and selects bullets,
picks variations, and generates a tailored resume (.docx + .pdf).

Usage:
    python agents/resume_builder.py output/google_ds_jd.json [--no-pdf] [--summary "..."]
"""

import argparse
import re
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from schemas.parsed_jd import ParsedJD
from schemas.resume_content import (
    ResumeContent,
    PersonalInfo,
    SummaryInfo,
    ExperienceEntry,
    RoleEntry,
    EducationEntry,
    TechCategory,
    ProjectEntry,
)
from generate_resume import create_resume


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

EXPERIENCE_BANK_PATH = Path(__file__).resolve().parent.parent / "experience_bank.yaml"

# Per-company bullet limits
BULLET_LIMITS = {
    "Jackson Hewitt Tax Services": (6, 8),
    "Deloitte & Touche LLP": (2, 3),
    "Regeneron Pharmaceuticals": (1, 2),
}

# Recency weights (most recent company = highest)
COMPANY_RECENCY = {
    "Jackson Hewitt Tax Services": 3,
    "Deloitte & Touche LLP": 2,
    "Regeneron Pharmaceuticals": 1,
}

# Mapping from role_type to preferred variation key
ROLE_TYPE_TO_VARIATION = {
    "data_science": "data_science_focus",
    "analytics": "analytics_focus",
    "ml_engineering": "ml_engineering_focus",
    "marketing": "marketing_focus",
    "product": "business_focus",
}

# Fallback chain for variation selection
VARIATION_FALLBACK_ORDER = [
    "data_science_focus",
    "analytics_focus",
    "business_focus",
    "ml_engineering_focus",
    "marketing_focus",
    "technical_focus",
    "engineering_focus",
    "strategy_focus",
    "compliance_focus",
    "leadership_focus",
    "bi_focus",
    "martech_focus",
    "ops_focus",
    "experimentation_focus",
    "data_engineering_focus",
    "ad_tech_focus",
    "risk_focus",
    "cloud_focus",
    "consulting_focus",
    "ml_focus",
]

# Keywords that trigger project inclusion
PROJECT_TRIGGERS = {
    "reward-maximizer": [
        "fintech", "chrome extension", "javascript", "product",
        "entrepreneurship", "side project", "consumer", "cashback",
        "browser extension", "web scraping",
    ],
    "job-search-agents": [
        "ai", "llm", "nlp", "automation", "agents", "genai",
        "generative ai", "claude", "openai", "langchain",
        "resume", "natural language",
    ],
}


def load_experience_bank(path: Path | None = None) -> dict:
    """Load the experience bank YAML file."""
    path = path or EXPERIENCE_BANK_PATH
    with open(path) as f:
        return yaml.safe_load(f)


# ---------------------------------------------------------------------------
# Scoring
# ---------------------------------------------------------------------------

def score_bullet(
    bullet: dict,
    company: str,
    required_skills: list[str],
    preferred_skills: list[str],
    domain_keywords: list[str],
) -> float:
    """Score a single bullet against JD requirements.

    Scoring per CLAUDE.md:
      - Required skill match: +10 each
      - Preferred skill match: +5 each
      - Domain keyword overlap: +3 each
      - Has metrics: +2
      - Company recency: +1/2/3
    """
    score = 0.0
    bullet_skills = {s.lower() for s in bullet.get("skills", [])}

    for skill in required_skills:
        if skill.lower() in bullet_skills:
            score += 10

    for skill in preferred_skills:
        if skill.lower() in bullet_skills:
            score += 5

    for kw in domain_keywords:
        if kw.lower() in bullet_skills:
            score += 3

    if bullet.get("metrics") and any(v for v in bullet["metrics"].values() if v):
        score += 2

    score += COMPANY_RECENCY.get(company, 0)

    return score


def select_bullets(
    experience_bank: dict,
    parsed_jd: ParsedJD,
) -> list[tuple[str, dict, float]]:
    """Rank all bullets and select within per-company limits.

    Returns list of (company_name, bullet_dict, score) tuples.
    """
    required = [s.skill for s in parsed_jd.required_skills]
    preferred = [s.skill for s in parsed_jd.preferred_skills]
    domain = parsed_jd.domain_keywords

    # Score all bullets
    scored = []
    for company_entry in experience_bank.get("experience", []):
        company = company_entry["company"]
        for bullet in company_entry.get("bullets", []):
            s = score_bullet(bullet, company, required, preferred, domain)
            scored.append((company, bullet, s))

    # Sort by score descending
    scored.sort(key=lambda x: x[2], reverse=True)

    # Select within company limits
    selected = []
    company_counts = {}

    for company, bullet, s in scored:
        min_bullets, max_bullets = BULLET_LIMITS.get(company, (1, 3))
        count = company_counts.get(company, 0)
        if count < max_bullets:
            selected.append((company, bullet, s))
            company_counts[company] = count + 1

    # Ensure minimums are met — add top-scoring unselected bullets for under-represented companies
    for company_entry in experience_bank.get("experience", []):
        company = company_entry["company"]
        min_bullets, _ = BULLET_LIMITS.get(company, (1, 3))
        current = company_counts.get(company, 0)
        if current < min_bullets:
            for bullet in company_entry.get("bullets", []):
                if bullet not in [b for _, b, _ in selected]:
                    s = score_bullet(bullet, company, required, preferred, domain)
                    selected.append((company, bullet, s))
                    company_counts[company] = company_counts.get(company, 0) + 1
                    if company_counts[company] >= min_bullets:
                        break

    return selected


def pick_variation(bullet: dict, role_type: str) -> tuple[str, str]:
    """Pick the best variation for a bullet given the role type.

    Returns (variation_key, bullet_text).
    Fallback chain: exact match → partial match → first available → raw.
    """
    variations = bullet.get("variations", {})
    raw = bullet.get("raw", "").strip()

    if not variations:
        return "raw", raw

    # Exact match
    preferred_key = ROLE_TYPE_TO_VARIATION.get(role_type, "")
    if preferred_key and preferred_key in variations:
        return preferred_key, variations[preferred_key].strip()

    # Partial match — look for variation keys containing the role type keyword
    role_keyword = role_type.split("_")[0] if role_type else ""
    if role_keyword:
        for key, text in variations.items():
            if role_keyword in key:
                return key, text.strip()

    # Fallback order
    for key in VARIATION_FALLBACK_ORDER:
        if key in variations:
            return key, variations[key].strip()

    # First available
    first_key = next(iter(variations))
    return first_key, variations[first_key].strip()


# ---------------------------------------------------------------------------
# Competencies & Tech Proficiencies
# ---------------------------------------------------------------------------

def select_competencies(
    experience_bank: dict,
    parsed_jd: ParsedJD,
    count: int = 9,
) -> list[list[str]]:
    """Score competencies by JD overlap and return 3-col rows."""
    jd_text = parsed_jd.raw_text.lower()
    all_skills = (
        [s.skill.lower() for s in parsed_jd.required_skills]
        + [s.skill.lower() for s in parsed_jd.preferred_skills]
        + [k.lower() for k in parsed_jd.domain_keywords]
        + [s.lower() for s in parsed_jd.soft_skills]
    )

    scored = []
    for cat in experience_bank.get("core_competencies", []):
        for skill in cat.get("skills", []):
            score = 0
            skill_lower = skill.lower()
            # Exact keyword match
            for jd_skill in all_skills:
                if jd_skill in skill_lower or skill_lower in jd_skill:
                    score += 5
            # Appears in JD text
            words = re.findall(r"\b\w+\b", skill_lower)
            for word in words:
                if len(word) > 3 and word in jd_text:
                    score += 1
            scored.append((skill, score))

    scored.sort(key=lambda x: x[1], reverse=True)
    top = [s[0] for s in scored[:count]]

    # Pad to multiple of 3
    while len(top) % 3 != 0:
        top.append("")

    return [top[i : i + 3] for i in range(0, len(top), 3)]


def select_tech_proficiencies(
    experience_bank: dict,
    parsed_jd: ParsedJD,
) -> list[TechCategory]:
    """Reorder tech categories by JD relevance, exclude overflow."""
    jd_text = parsed_jd.raw_text.lower()
    all_skills = [s.skill.lower() for s in parsed_jd.required_skills] + [
        s.skill.lower() for s in parsed_jd.preferred_skills
    ]

    categories = []
    for cat in experience_bank.get("technical_proficiencies", []):
        if cat["category"] == "Unlisted / Overflow":
            continue
        skills_list = cat["skills"]
        score = 0
        for skill in skills_list:
            skill_lower = skill.lower()
            for jd_skill in all_skills:
                if jd_skill in skill_lower or skill_lower in jd_skill:
                    score += 3
            if skill_lower in jd_text:
                score += 1
        categories.append((cat, score))

    categories.sort(key=lambda x: x[1], reverse=True)
    return [
        TechCategory(category=c["category"], skills=", ".join(c["skills"]))
        for c, _ in categories
    ]


# ---------------------------------------------------------------------------
# Projects
# ---------------------------------------------------------------------------

def should_include_projects(parsed_jd: ParsedJD) -> list[str]:
    """Return list of project IDs to include based on JD keyword triggers."""
    jd_lower = parsed_jd.raw_text.lower()
    all_skills = [s.skill.lower() for s in parsed_jd.required_skills + parsed_jd.preferred_skills]
    search_text = jd_lower + " " + " ".join(all_skills)

    include = []
    for project_id, triggers in PROJECT_TRIGGERS.items():
        if any(t in search_text for t in triggers):
            include.append(project_id)
    return include


def _build_projects(experience_bank: dict, parsed_jd: ParsedJD) -> list[ProjectEntry]:
    """Build project entries for the resume."""
    project_ids = should_include_projects(parsed_jd)
    if not project_ids:
        return []

    projects = []
    for proj in experience_bank.get("projects", []):
        if proj["id"] in project_ids:
            # Pick appropriate variation
            variations = proj.get("variations", {})
            preferred_key = ROLE_TYPE_TO_VARIATION.get(parsed_jd.role_type, "")
            desc = None

            if preferred_key and preferred_key in variations:
                desc = variations[preferred_key].strip()
            else:
                # Try partial match
                role_keyword = parsed_jd.role_type.split("_")[0] if parsed_jd.role_type else ""
                for key, text in variations.items():
                    if role_keyword and role_keyword in key:
                        desc = text.strip()
                        break
                if not desc:
                    # First available variation or raw description
                    if variations:
                        desc = next(iter(variations.values())).strip()
                    else:
                        desc = proj.get("description", "").strip()

            projects.append(ProjectEntry(name=proj["name"], description=desc))

    return projects


# ---------------------------------------------------------------------------
# Main assembly
# ---------------------------------------------------------------------------

def build_resume_content(
    experience_bank: dict,
    parsed_jd: ParsedJD,
    summary_text: str | None = None,
) -> ResumeContent:
    """Assemble a complete ResumeContent from experience bank + parsed JD."""
    personal = experience_bank.get("personal", {})
    prof_summary = experience_bank.get("professional_summary", {})

    # Summary
    tagline = prof_summary.get("tagline", "")
    if summary_text is None:
        summary_text = prof_summary.get("base", "").strip()

    # Select bullets
    selected = select_bullets(experience_bank, parsed_jd)

    # Group selected bullets by company, preserving experience bank order
    company_order = [e["company"] for e in experience_bank.get("experience", [])]
    company_bullets: dict[str, list[tuple[dict, float, str, str]]] = {c: [] for c in company_order}

    bullet_scores = {}
    variation_keys = {}
    selected_ids = []

    for company, bullet, score in selected:
        var_key, var_text = pick_variation(bullet, parsed_jd.role_type)
        bullet_id = bullet.get("id", "")
        bullet_scores[bullet_id] = score
        variation_keys[bullet_id] = var_key
        selected_ids.append(bullet_id)
        company_bullets.setdefault(company, []).append((bullet, score, var_key, var_text))

    # Build experience entries
    experience_entries = []
    for company_entry in experience_bank.get("experience", []):
        company = company_entry["company"]
        if company not in company_bullets or not company_bullets[company]:
            continue
        # Sort bullets within company by score descending
        cb = company_bullets[company]
        cb.sort(key=lambda x: x[1], reverse=True)
        texts = [item[3] for item in cb]

        experience_entries.append(
            ExperienceEntry(
                company=company,
                location=company_entry["location"],
                tenure=company_entry["tenure"],
                roles=[RoleEntry(title=r["title"], dates=r["dates"]) for r in company_entry["roles"]],
                bullets=texts,
            )
        )

    # Competencies
    competencies = select_competencies(experience_bank, parsed_jd)

    # Tech proficiencies
    tech_profs = select_tech_proficiencies(experience_bank, parsed_jd)

    # Education
    education = [
        EducationEntry(
            degree=e.get("degree", ""),
            institution=e.get("institution", ""),
            location=e.get("location", ""),
        )
        for e in experience_bank.get("education", [])
    ]

    # Certifications
    certs = []
    for c in experience_bank.get("certifications", []):
        parts = [c["name"]]
        if c.get("issuer"):
            parts.append(c["issuer"])
        parts.append(str(c.get("year", "")))
        certs.append(", ".join(parts))

    # Projects
    projects = _build_projects(experience_bank, parsed_jd)

    return ResumeContent(
        personal=PersonalInfo(**personal),
        summary=SummaryInfo(tagline=tagline, text=summary_text),
        core_competencies=competencies,
        experience=experience_entries,
        education=education,
        certifications=certs,
        technical_proficiencies=tech_profs,
        projects=projects,
        selected_bullet_ids=selected_ids,
        bullet_scores=bullet_scores,
        variation_keys=variation_keys,
    )


def generate_output_files(
    content: ResumeContent,
    output_base: str,
    generate_pdf: bool = True,
) -> list[str]:
    """Generate .docx (and optionally .pdf) from ResumeContent.

    Args:
        content: The assembled resume content.
        output_base: Base path without extension (e.g., "output/google_ds").
        generate_pdf: Whether to also generate a PDF.

    Returns:
        List of generated file paths.
    """
    output_base = Path(output_base)
    output_base.mkdir(parents=True, exist_ok=True)

    docx_path = str(output_base / "resume.docx")
    content_dict = content.to_content_dict()
    create_resume(content_dict, docx_path)

    generated = [docx_path]

    if generate_pdf:
        try:
            from docx2pdf import convert
            pdf_path = str(output_base / "resume.pdf")
            convert(docx_path, pdf_path)
            generated.append(pdf_path)
            print(f"PDF generated: {pdf_path}")
        except ImportError:
            print("Warning: docx2pdf not installed. Skipping PDF generation.")
            print("Install with: pip install docx2pdf")
        except Exception as e:
            print(f"Warning: PDF generation failed: {e}")
            print("The .docx file was still generated successfully.")

    # Also save the content JSON with metadata
    content_json_path = str(output_base / "content.json")
    content.save(content_json_path)
    generated.append(content_json_path)
    print(f"Content JSON saved: {content_json_path}")

    return generated


def main():
    parser = argparse.ArgumentParser(description="Build a tailored resume from a parsed JD")
    parser.add_argument("jd_json", help="Path to parsed JD JSON file")
    parser.add_argument("--no-pdf", action="store_true", help="Skip PDF generation")
    parser.add_argument("--summary", help="Custom professional summary text")
    parser.add_argument("--experience-bank", help="Path to experience_bank.yaml")
    parser.add_argument("-o", "--output-base", help="Output base path (default: output/<company>_<role>)")
    args = parser.parse_args()

    parsed_jd = ParsedJD.load(args.jd_json)
    bank = load_experience_bank(Path(args.experience_bank) if args.experience_bank else None)

    content = build_resume_content(bank, parsed_jd, summary_text=args.summary)

    # Determine output base
    if args.output_base:
        output_base = args.output_base
    else:
        company_slug = re.sub(r"[^a-z0-9]+", "_", parsed_jd.company.lower()).strip("_")
        role_slug = re.sub(r"[^a-z0-9]+", "_", parsed_jd.role_title.lower()).strip("_")
        output_base = f"output/{company_slug}_{role_slug}"

    files = generate_output_files(content, output_base, generate_pdf=not args.no_pdf)

    print(f"\nGenerated {len(files)} file(s):")
    for f in files:
        print(f"  {f}")
    print(f"\nBullets selected: {len(content.selected_bullet_ids)}")
    print(f"Top scored bullets: {sorted(content.bullet_scores.items(), key=lambda x: x[1], reverse=True)[:5]}")


if __name__ == "__main__":
    main()
