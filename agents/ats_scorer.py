#!/usr/bin/env python3
"""Agent 3 — ATS Scorer

Scores a tailored resume against a parsed JD to estimate ATS pass probability.

Usage:
    python agents/ats_scorer.py output/google_ds_content.json output/google_ds_jd.json
"""

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from schemas.parsed_jd import ParsedJD


# ---------------------------------------------------------------------------
# Skill aliases for flexible matching
# ---------------------------------------------------------------------------

SKILL_ALIASES = {
    "machine learning": ["ml", "machine-learning"],
    "ml": ["machine learning", "machine-learning"],
    "natural language processing": ["nlp", "text analytics", "text mining"],
    "nlp": ["natural language processing", "text analytics"],
    "python": ["py"],
    "sql": ["structured query language"],
    "r": ["r programming", "r language"],
    "scikit-learn": ["sklearn", "scikit learn", "sci-kit learn"],
    "power bi": ["powerbi", "power-bi"],
    "tableau": [],
    "a/b testing": ["ab testing", "a-b testing", "experimentation", "split testing"],
    "ab testing": ["a/b testing", "a-b testing", "experimentation"],
    "deep learning": ["dl", "neural networks"],
    "neural networks": ["deep learning", "neural nets"],
    "tensorflow": ["tf"],
    "pytorch": ["torch"],
    "aws": ["amazon web services"],
    "gcp": ["google cloud platform", "google cloud"],
    "azure": ["microsoft azure"],
    "etl": ["extract transform load", "data pipelines"],
    "data pipelines": ["etl", "data pipeline"],
    "bigquery": ["big query"],
    "redshift": ["red shift"],
    "kubernetes": ["k8s"],
    "docker": ["containerization"],
    "statistical modeling": ["statistics", "statistical analysis", "stat modeling"],
    "predictive modeling": ["predictive analytics", "predictive models"],
    "data visualization": ["data viz", "visualization"],
    "excel": ["microsoft excel", "excel (advanced)"],
    "jira": [],
    "confluence": [],
    "git": ["github", "version control"],
    "xgboost": ["xg boost"],
    "catboost": ["cat boost"],
    "lightgbm": ["light gbm"],
    "random forest": [],
    "elasticsearch": ["elastic search"],
    "kafka": [],
    "airflow": ["apache airflow"],
    "spark": ["apache spark", "pyspark"],
    "dbt": [],
    "snowflake": [],
    "looker": [],
    "generative ai": ["genai", "gen ai", "generative artificial intelligence"],
    "genai": ["generative ai", "gen ai"],
    "llm": ["large language model", "large language models"],
    "computer vision": ["cv", "image recognition"],
    "eloqua": [],
    "twilio": [],
    "salesforce": ["sfdc"],
    "google analytics": ["ga", "ga4"],
    "segmentation": ["customer segmentation"],
    "campaign optimization": ["campaign management"],
    "cross-functional": ["cross functional"],
    "stakeholder management": ["stakeholder engagement"],
    "data storytelling": ["data-driven storytelling"],
}


def extract_resume_text(content_dict: dict) -> str:
    """Flatten all resume text into a single lowercase string for matching."""
    parts = []

    summary = content_dict.get("summary", {})
    parts.append(summary.get("tagline", ""))
    parts.append(summary.get("text", ""))

    for row in content_dict.get("core_competencies", []):
        if isinstance(row, list):
            parts.extend(row)
        else:
            parts.append(str(row))

    for exp in content_dict.get("experience", []):
        parts.append(exp.get("company", ""))
        for role in exp.get("roles", []):
            parts.append(role.get("title", ""))
        parts.extend(exp.get("bullets", []))

    for edu in content_dict.get("education", []):
        parts.append(edu.get("degree", ""))
        parts.append(edu.get("institution", ""))

    parts.extend(content_dict.get("certifications", []))

    for tp in content_dict.get("technical_proficiencies", []):
        parts.append(tp.get("category", ""))
        parts.append(tp.get("skills", ""))

    for proj in content_dict.get("projects", []):
        parts.append(proj.get("name", ""))
        parts.append(proj.get("description", ""))

    return " ".join(parts).lower()


def check_skill_present(skill: str, resume_text: str) -> bool:
    """Check if a skill (or any of its aliases) appears in resume text."""
    skill_lower = skill.lower()

    # Direct check
    if skill_lower in resume_text:
        return True

    # Check aliases
    aliases = SKILL_ALIASES.get(skill_lower, [])
    for alias in aliases:
        if alias.lower() in resume_text:
            return True

    # Word boundary check for short terms (avoid false positives like "R" in "Resume")
    if len(skill_lower) <= 2:
        pattern = rf"\b{re.escape(skill_lower)}\b"
        return bool(re.search(pattern, resume_text))

    return False


def score_resume(content_dict: dict, parsed_jd: ParsedJD) -> dict:
    """Score resume against JD with weighted composite.

    Weights:
      - Required skills: 50%
      - Preferred skills: 20%
      - Domain keywords: 15%
      - Soft skills: 15%

    Returns detailed breakdown dict.
    """
    resume_text = extract_resume_text(content_dict)

    # Required skills
    required_matched = []
    required_missing = []
    for se in parsed_jd.required_skills:
        if check_skill_present(se.skill, resume_text):
            required_matched.append(se.skill)
        else:
            required_missing.append(se.skill)

    total_required = len(parsed_jd.required_skills)
    required_pct = len(required_matched) / total_required if total_required else 1.0

    # Preferred skills
    preferred_matched = []
    preferred_missing = []
    for se in parsed_jd.preferred_skills:
        if check_skill_present(se.skill, resume_text):
            preferred_matched.append(se.skill)
        else:
            preferred_missing.append(se.skill)

    total_preferred = len(parsed_jd.preferred_skills)
    preferred_pct = len(preferred_matched) / total_preferred if total_preferred else 1.0

    # Domain keywords
    domain_matched = []
    domain_missing = []
    for kw in parsed_jd.domain_keywords:
        if kw.lower() in resume_text:
            domain_matched.append(kw)
        else:
            domain_missing.append(kw)

    total_domain = len(parsed_jd.domain_keywords)
    domain_pct = len(domain_matched) / total_domain if total_domain else 1.0

    # Soft skills
    soft_matched = []
    soft_missing = []
    for skill in parsed_jd.soft_skills:
        if skill.lower() in resume_text:
            soft_matched.append(skill)
        else:
            soft_missing.append(skill)

    total_soft = len(parsed_jd.soft_skills)
    soft_pct = len(soft_matched) / total_soft if total_soft else 1.0

    # Weighted composite
    composite = (
        required_pct * 0.50
        + preferred_pct * 0.20
        + domain_pct * 0.15
        + soft_pct * 0.15
    )

    # Letter grade
    if composite >= 0.95:
        grade = "A+"
    elif composite >= 0.90:
        grade = "A"
    elif composite >= 0.85:
        grade = "A-"
    elif composite >= 0.80:
        grade = "B+"
    elif composite >= 0.75:
        grade = "B"
    elif composite >= 0.70:
        grade = "B-"
    elif composite >= 0.65:
        grade = "C+"
    elif composite >= 0.60:
        grade = "C"
    elif composite >= 0.55:
        grade = "C-"
    elif composite >= 0.50:
        grade = "D"
    else:
        grade = "F"

    return {
        "composite_score": round(composite * 100, 1),
        "grade": grade,
        "required": {
            "matched": required_matched,
            "missing": required_missing,
            "total": total_required,
            "pct": round(required_pct * 100, 1),
        },
        "preferred": {
            "matched": preferred_matched,
            "missing": preferred_missing,
            "total": total_preferred,
            "pct": round(preferred_pct * 100, 1),
        },
        "domain": {
            "matched": domain_matched,
            "missing": domain_missing,
            "total": total_domain,
            "pct": round(domain_pct * 100, 1),
        },
        "soft_skills": {
            "matched": soft_matched,
            "missing": soft_missing,
            "total": total_soft,
            "pct": round(soft_pct * 100, 1),
        },
    }


def print_score_report(score: dict, parsed_jd: ParsedJD) -> None:
    """Print formatted terminal report with visual bar and actionable suggestions."""
    composite = score["composite_score"]
    grade = score["grade"]

    print("\n" + "=" * 60)
    print("  ATS SCORE REPORT")
    print("=" * 60)
    print(f"  Company:  {parsed_jd.company}")
    print(f"  Role:     {parsed_jd.role_title}")
    print(f"  Type:     {parsed_jd.role_type} | Seniority: {parsed_jd.seniority}")
    print("-" * 60)

    # Visual bar
    bar_width = 40
    filled = int(composite / 100 * bar_width)
    bar = "#" * filled + "-" * (bar_width - filled)
    print(f"\n  Overall: [{bar}] {composite}% ({grade})")

    # Category breakdowns
    for label, key in [
        ("Required Skills (50%)", "required"),
        ("Preferred Skills (20%)", "preferred"),
        ("Domain Keywords (15%)", "domain"),
        ("Soft Skills (15%)", "soft_skills"),
    ]:
        cat = score[key]
        pct = cat["pct"]
        matched = len(cat["matched"])
        total = cat["total"]
        cat_filled = int(pct / 100 * 30)
        cat_bar = "#" * cat_filled + "-" * (30 - cat_filled)
        print(f"\n  {label}")
        print(f"    [{cat_bar}] {pct}% ({matched}/{total})")

        if cat["matched"]:
            print(f"    Matched: {', '.join(cat['matched'])}")
        if cat["missing"]:
            print(f"    Missing: {', '.join(cat['missing'])}")

    # Suggestions
    print("\n" + "-" * 60)
    print("  SUGGESTIONS")
    print("-" * 60)

    suggestions = []
    if score["required"]["missing"]:
        top_missing = score["required"]["missing"][:3]
        suggestions.append(
            f"Add or emphasize these required skills: {', '.join(top_missing)}"
        )
    if score["preferred"]["missing"]:
        top_missing = score["preferred"]["missing"][:3]
        suggestions.append(
            f"Consider adding preferred skills: {', '.join(top_missing)}"
        )
    if score["domain"]["missing"]:
        suggestions.append(
            f"Incorporate domain terms: {', '.join(score['domain']['missing'])}"
        )
    if score["soft_skills"]["missing"]:
        suggestions.append(
            f"Mention soft skills: {', '.join(score['soft_skills']['missing'])}"
        )

    if composite >= 90:
        suggestions.append("Strong match! Focus on tailoring your summary to echo JD language.")
    elif composite >= 75:
        suggestions.append("Good match. Rewriting the summary with JD keywords could push this higher.")
    else:
        suggestions.append("Consider rewriting bullet variations to better match JD terminology.")

    for i, s in enumerate(suggestions, 1):
        print(f"  {i}. {s}")

    print("\n" + "=" * 60)


def main():
    parser = argparse.ArgumentParser(description="Score a resume against a parsed JD")
    parser.add_argument("content_json", help="Path to resume content JSON")
    parser.add_argument("jd_json", help="Path to parsed JD JSON")
    args = parser.parse_args()

    with open(args.content_json) as f:
        content_data = json.load(f)

    # Strip metadata if present
    content_data.pop("_metadata", None)

    parsed_jd = ParsedJD.load(args.jd_json)

    result = score_resume(content_data, parsed_jd)
    print_score_report(result, parsed_jd)


if __name__ == "__main__":
    main()
