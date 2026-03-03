#!/usr/bin/env python3
"""Agent 1 — JD Parser

Reads a job description text file and extracts structured fields into a ParsedJD object.
Uses best-effort regex/keyword extraction to build a starting template that Claude Code
can refine inline.

Usage:
    python agents/jd_parser.py jobs/google_ds.txt [-o output.json]
"""

import argparse
import re
import sys
from pathlib import Path

# Allow running as standalone script or as package import
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from schemas.parsed_jd import ParsedJD, SkillEntry


# ---------------------------------------------------------------------------
# Keyword dictionaries for heuristic extraction
# ---------------------------------------------------------------------------

TECHNICAL_SKILLS = [
    "python", "sql", "r", "sas", "java", "scala", "spark", "hadoop",
    "tensorflow", "pytorch", "keras", "scikit-learn", "pandas", "numpy",
    "power bi", "tableau", "looker", "qliksense", "excel",
    "aws", "gcp", "azure", "redshift", "bigquery", "snowflake",
    "docker", "kubernetes", "airflow", "dbt", "git",
    "machine learning", "deep learning", "nlp", "natural language processing",
    "computer vision", "statistical modeling", "a/b testing",
    "etl", "data pipelines", "data engineering", "data warehousing",
    "regression", "classification", "clustering", "time series",
    "xgboost", "catboost", "lightgbm", "random forest",
    "neural networks", "transformers", "llm", "genai", "generative ai",
    "eloqua", "twilio", "salesforce", "hubspot", "marketo",
    "google analytics", "adobe analytics", "segment",
    "jira", "confluence", "agile", "scrum",
    "javascript", "html", "css", "react", "node.js",
    "c++", "go", "rust", "matlab", "stata",
    "mongodb", "postgresql", "mysql", "redis", "elasticsearch",
    "kafka", "rabbitmq", "linux", "bash",
]

SENIORITY_PATTERNS = {
    "principal": r"\b(principal|distinguished|fellow)\b",
    "staff": r"\b(staff)\b",
    "senior": r"\b(senior|sr\.?|lead)\b",
    "mid": r"\b(mid[- ]?level|[3-5]\+?\s*years)\b",
    "junior": r"\b(junior|jr\.?|entry[- ]?level|associate|[0-2]\+?\s*years)\b",
}

ROLE_TYPE_PATTERNS = {
    "data_science": r"\b(data scien|machine learning|ml engineer|predictive model|deep learning)\b",
    "analytics": r"\b(analy(?:tics|st)|business intelligence|bi developer|reporting)\b",
    "ml_engineering": r"\b(ml(?:ops| platform| infra)|machine learning engineer|model(?:ing)? deploy)\b",
    "marketing": r"\b(marketing|growth|acquisition|retention|crm|campaign|digital market)\b",
    "product": r"\b(product manag|product analy|product data)\b",
}

SOFT_SKILL_PATTERNS = [
    "cross-functional", "stakeholder management", "communication",
    "leadership", "mentoring", "collaboration", "presentation",
    "problem solving", "critical thinking", "project management",
    "team management", "strategic thinking", "influence",
    "data storytelling", "executive presence",
]

DOMAIN_KEYWORDS = [
    "ad tech", "ads", "advertising", "fintech", "finance", "banking",
    "healthcare", "pharma", "e-commerce", "retail", "saas", "b2b", "b2c",
    "supply chain", "logistics", "insurance", "tax", "compliance",
    "cybersecurity", "gaming", "media", "entertainment", "education",
    "real estate", "energy", "manufacturing", "telecom",
    "social media", "search", "marketplace", "payments",
    "revenue optimization", "monetization",
]


def read_jd(path: str | Path) -> str:
    """Read a job description from a text file."""
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"JD file not found: {path}")
    return path.read_text(encoding="utf-8")


def _extract_company(text: str, file_path: str | Path | None = None) -> str:
    """Try to extract company name from JD text or filename."""
    # Try common patterns in text
    patterns = [
        r"(?:company|employer|organization)\s*:\s*(.+)",
        r"(?:about|join)\s+([A-Z][A-Za-z\s&]+?)(?:\n|\.|\s+is\b)",
    ]
    for pat in patterns:
        m = re.search(pat, text, re.IGNORECASE)
        if m:
            return m.group(1).strip()

    # Fallback to filename
    if file_path:
        stem = Path(file_path).stem
        parts = stem.replace("_", " ").replace("-", " ").split()
        # Drop common suffixes like "ds", "jd", "role"
        filtered = [p for p in parts if p.lower() not in ("jd", "ds", "role", "job", "description")]
        if filtered:
            return " ".join(filtered).title()

    return ""


def _extract_role_title(text: str) -> str:
    """Try to extract role title from JD text."""
    patterns = [
        r"(?:job\s*title|position|role)\s*:\s*(.+)",
        r"^(.+?(?:manager|engineer|scientist|analyst|director|lead|architect|developer|consultant).*)$",
    ]
    for pat in patterns:
        m = re.search(pat, text, re.IGNORECASE | re.MULTILINE)
        if m:
            return m.group(1).strip().rstrip(".")
    return ""


def _extract_location(text: str) -> str:
    """Try to extract location from JD text."""
    patterns = [
        r"(?:location|office|based in)\s*:\s*(.+)",
        r"((?:[A-Z][a-z]+(?:\s[A-Z][a-z]+)*),\s*(?:CA|NY|TX|WA|IL|MA|GA|FL|NJ|PA|OH|CO|VA|NC|OR|MD|AZ|MN|WI|CT|MO|IN|TN|MI|UT|DC))",
    ]
    for pat in patterns:
        m = re.search(pat, text, re.IGNORECASE)
        if m:
            return m.group(1).strip()
    if re.search(r"\bremote\b", text, re.IGNORECASE):
        return "Remote"
    return ""


def _extract_years(text: str) -> str:
    """Try to extract years of experience requirement."""
    m = re.search(r"(\d+)\+?\s*(?:years?|yrs?)\s*(?:of\s+)?(?:experience|exp)", text, re.IGNORECASE)
    if m:
        return f"{m.group(1)}+"
    return ""


def _extract_education(text: str) -> list[str]:
    """Extract education requirements."""
    results = []
    patterns = [
        (r"\b(Ph\.?D\.?|doctorate)\b", "PhD"),
        (r"\b(Master(?:'s)?|M\.?S\.?|M\.?A\.?|MBA)\b", "MS"),
        (r"\b(Bachelor(?:'s)?|B\.?S\.?|B\.?A\.?)\b", "BS"),
    ]
    for pat, label in patterns:
        if re.search(pat, text, re.IGNORECASE):
            results.append(label)
    return results


def _detect_seniority(text: str) -> str:
    """Detect seniority level from keywords."""
    text_lower = text.lower()
    for level, pattern in SENIORITY_PATTERNS.items():
        if re.search(pattern, text_lower):
            return level
    return "mid"


def _detect_role_type(text: str) -> str:
    """Detect role type from keywords."""
    text_lower = text.lower()
    scores = {}
    for rtype, pattern in ROLE_TYPE_PATTERNS.items():
        matches = re.findall(pattern, text_lower)
        if matches:
            scores[rtype] = len(matches)
    if scores:
        return max(scores, key=scores.get)
    return "analytics"


def _extract_skills(text: str) -> tuple[list[SkillEntry], list[SkillEntry]]:
    """Extract required and preferred skills from JD text.

    Skills found in 'required'/'must have' sections are required;
    skills found in 'preferred'/'nice to have' sections are preferred;
    other matches default to required.
    """
    text_lower = text.lower()

    # Split into sections heuristically
    required_section = ""
    preferred_section = ""
    other_text = text_lower

    # Look for required/preferred section markers
    req_markers = [r"required\s*(?:skills|qualifications|experience)", r"must\s*have", r"requirements", r"what you['']ll need"]
    pref_markers = [r"preferred\s*(?:skills|qualifications|experience)", r"nice\s*to\s*have", r"bonus", r"what['']s nice to have"]

    for marker in req_markers:
        m = re.search(marker, text_lower)
        if m:
            # Take text from this marker until next section header or end
            start = m.end()
            end = len(text_lower)
            for pm in pref_markers:
                pm_match = re.search(pm, text_lower[start:])
                if pm_match:
                    end = min(end, start + pm_match.start())
            required_section += text_lower[start:end] + " "

    for marker in pref_markers:
        m = re.search(marker, text_lower)
        if m:
            start = m.end()
            preferred_section += text_lower[start:] + " "

    required = []
    preferred = []
    seen = set()

    for skill in TECHNICAL_SKILLS:
        skill_lower = skill.lower()
        # Use word boundary matching for short skills
        if len(skill) <= 3:
            pattern = rf"\b{re.escape(skill_lower)}\b"
        else:
            pattern = re.escape(skill_lower)

        if re.search(pattern, text_lower) and skill_lower not in seen:
            seen.add(skill_lower)
            # Grab surrounding context (up to 60 chars around the match)
            match = re.search(pattern, text_lower)
            ctx_start = max(0, match.start() - 30)
            ctx_end = min(len(text_lower), match.end() + 30)
            context = text_lower[ctx_start:ctx_end].strip()

            entry = SkillEntry(skill=skill, context=context)

            if re.search(pattern, required_section):
                required.append(entry)
            elif re.search(pattern, preferred_section):
                preferred.append(entry)
            else:
                required.append(entry)

    return required, preferred


def _extract_soft_skills(text: str) -> list[str]:
    """Extract soft skills mentioned in the JD."""
    text_lower = text.lower()
    found = []
    for skill in SOFT_SKILL_PATTERNS:
        if skill.lower() in text_lower:
            found.append(skill)
    return found


def _extract_domain_keywords(text: str) -> list[str]:
    """Extract domain/industry keywords."""
    text_lower = text.lower()
    found = []
    for kw in DOMAIN_KEYWORDS:
        if kw.lower() in text_lower:
            found.append(kw)
    return found


def _extract_responsibilities(text: str) -> list[str]:
    """Extract key responsibilities from bullet points."""
    results = []
    # Look for bulleted or numbered items after common headers
    sections = re.split(r"(?:responsibilities|what you['']ll do|role overview|about the role)\s*:?\s*\n", text, flags=re.IGNORECASE)
    if len(sections) > 1:
        body = sections[1]
    else:
        body = text

    # Match bullet lines
    for line in body.split("\n"):
        line = line.strip()
        cleaned = re.sub(r"^[\-\*\•\▪\◦\d+\.]+\s*", "", line).strip()
        if 20 < len(cleaned) < 300 and not re.match(r"^(about|we |our )", cleaned, re.IGNORECASE):
            results.append(cleaned)
        if len(results) >= 10:
            break

    return results


def build_parsed_jd_template(jd_text: str, file_path: str | Path | None = None) -> ParsedJD:
    """Build a best-effort ParsedJD from raw JD text using regex extraction.

    This provides a starting template. Claude Code refines it inline for accuracy.
    """
    required, preferred = _extract_skills(jd_text)

    return ParsedJD(
        company=_extract_company(jd_text, file_path),
        role_title=_extract_role_title(jd_text),
        location=_extract_location(jd_text),
        seniority=_detect_seniority(jd_text),
        role_type=_detect_role_type(jd_text),
        required_skills=required,
        preferred_skills=preferred,
        domain_keywords=_extract_domain_keywords(jd_text),
        key_responsibilities=_extract_responsibilities(jd_text),
        soft_skills=_extract_soft_skills(jd_text),
        years_experience=_extract_years(jd_text),
        education=_extract_education(jd_text),
        raw_text=jd_text,
    )


def main():
    parser = argparse.ArgumentParser(description="Parse a job description into structured JSON")
    parser.add_argument("jd_path", help="Path to job description .txt file")
    parser.add_argument("-o", "--output", help="Output JSON path (default: output/<stem>_jd.json)")
    args = parser.parse_args()

    jd_path = Path(args.jd_path)
    jd_text = read_jd(jd_path)
    parsed = build_parsed_jd_template(jd_text, jd_path)

    warnings = parsed.validate()
    if warnings:
        print("Validation warnings:")
        for w in warnings:
            print(f"  - {w}")

    output_path = args.output or f"output/{jd_path.stem}/jd.json"
    parsed.save(output_path)
    print(f"Parsed JD saved to: {output_path}")
    print(f"  Company: {parsed.company}")
    print(f"  Role: {parsed.role_title}")
    print(f"  Type: {parsed.role_type} | Seniority: {parsed.seniority}")
    print(f"  Required skills: {len(parsed.required_skills)}")
    print(f"  Preferred skills: {len(parsed.preferred_skills)}")
    print(f"  Domain keywords: {parsed.domain_keywords}")


if __name__ == "__main__":
    main()
