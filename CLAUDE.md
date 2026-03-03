# Job Search Agents — Claude Code Instructions

## Overview

This project helps Akshay tailor his resume for specific job applications. The system takes a job description (JD) and generates a keyword-optimized resume that:

1. Preserves the exact formatting of his resume template
2. Selects the most relevant bullets from his experience bank
3. Uses role-appropriate variations of each bullet
4. Rewrites the professional summary to match JD tone and keywords
5. Maintains truthfulness — only reframes existing experience, never fabricates

## Project Structure

```
job-search-agents/
├── CLAUDE.md                    # This file — instructions for Claude Code
├── experience_bank.yaml         # Master inventory of all experience and skills
├── generate_resume.py           # .docx generator (library + CLI)
├── run.py                       # Orchestrator — chains all three agents
├── requirements.txt             # Python dependencies
├── schemas/
│   ├── __init__.py
│   ├── parsed_jd.py             # ParsedJD dataclass
│   └── resume_content.py        # ResumeContent dataclass
├── agents/
│   ├── __init__.py
│   ├── jd_parser.py             # Agent 1 — JD Parser
│   ├── resume_builder.py        # Agent 2 — Resume Builder
│   ├── ats_scorer.py            # Agent 3 — ATS Scorer
│   └── ats_format_checker.py    # Agent 4 — ATS Format Checker
├── templates/
│   └── resume_template.docx     # Akshay's formatted resume template
├── jobs/                        # Input: job descriptions to apply for
│   └── example_company_role.txt # Plain text JD files
└── output/                      # Output: generated tailored resumes
    └── example_company_role/    # Per-application subfolder
        ├── resume.docx
        ├── resume.pdf
        ├── jd.json
        └── content.json
```

## How to Tailor a Resume

When the user says something like "Tailor my resume for [job]" or pastes a JD:

### Step 1: Parse the Job Description

Extract these fields from the JD:

```yaml
company: "Company Name"
role_title: "Exact Role Title"
location: "City, State"
seniority: "junior|mid|senior|staff|principal"

required_skills:
  - skill: "Python"
    context: "how it's used in the JD"
  - skill: "SQL"
    context: "large-scale data analysis"

preferred_skills:
  - skill: "Spark"
  - skill: "TensorFlow"

domain_keywords: ["ads", "ad tech", "revenue optimization"]

key_responsibilities:
  - "Design ML models for X"
  - "Partner with product teams"

years_experience: "5+"
education: ["MS", "PhD preferred"]

soft_skills: ["cross-functional collaboration", "stakeholder management"]

role_type: "data_science|analytics|ml_engineering|marketing|product"
```

### Step 2: Score Experience Bank Bullets

For each bullet in `experience_bank.yaml`:

```
score = 0

# Required skill match (highest weight)
for skill in bullet.skills:
    if skill matches any required_skill:
        score += 10

# Preferred skill match
for skill in bullet.skills:
    if skill matches any preferred_skill:
        score += 5

# Domain/industry match
if bullet.skills overlap with domain_keywords:
    score += 3

# Metrics boost (quantified impact)
if bullet has metrics (savings, growth, etc.):
    score += 2

# Recency boost (Jackson Hewitt > Deloitte > Regeneron)
score += company_recency_weight
```

### Step 3: Select Bullets for Resume

1. Rank all bullets by score
2. For Jackson Hewitt: Select top 6-8 bullets (most recent, most space)
3. For Deloitte: Select top 2-3 bullets
4. For Regeneron: Select 1-2 bullets (intern role, less emphasis)
5. Ensure total fits on ~2 pages (current resume length)

### Step 4: Choose Bullet Variations

Each bullet in the experience bank has `variations` keyed by focus area:

- `data_science_focus` — emphasizes ML, modeling, algorithms
- `analytics_focus` — emphasizes insights, business impact
- `ml_engineering_focus` — emphasizes pipelines, deployment, scale
- `marketing_focus` — emphasizes campaigns, acquisition, retention
- `business_focus` — emphasizes revenue, stakeholder management
- `technical_focus` — emphasizes tools, engineering, automation
- `compliance_focus` — emphasizes risk, audit, regulatory

Select the variation that best matches the `role_type` and JD tone.

If no matching variation exists, use `raw` and rewrite to incorporate 2-3 JD keywords naturally.

### Step 5: Rewrite Professional Summary

Take the base summary from `experience_bank.yaml` and rewrite to:

1. Lead with the most relevant experience for this role
2. Incorporate 3-5 keywords from the JD naturally
3. Match the seniority level (senior roles emphasize leadership, junior emphasizes hands-on)
4. Keep it to 3-4 sentences

### Step 6: Select Core Competencies

From the `core_competencies` section of `experience_bank.yaml`:

1. Pick 7-9 competencies that appear in or align with the JD
2. Prioritize exact matches to JD language
3. Ensure a mix of technical and business/soft skills

### Step 7: Generate the Resume

Use the template in `templates/resume_template.docx` to generate the final resume.

The template structure:
- Header: Name, location, phone, email, LinkedIn (unchanged)
- Professional Summary: Tagline + rewritten summary
- Core Competencies: 3-column table with selected skills
- Professional Experience: Company/roles header + selected bullets
- Education: Unchanged
- Certifications: Unchanged
- Technical Proficiencies: May slightly reorder based on JD emphasis

Save to: `output/{company}_{role}/resume.docx`

### Step 8: Generate Application Notes (Optional)

If asked, also generate:
- Cover letter talking points
- Interview prep notes (which bullets to expand on)
- Questions to ask the interviewer

## Truthfulness Constraints

CRITICAL: The system must NEVER:
- Add skills Akshay doesn't have
- Fabricate metrics or achievements
- Claim experience at companies he didn't work for
- Exaggerate scope or impact

The system CAN:
- Reframe existing experience using JD language
- Emphasize different aspects of the same achievement
- Use synonyms (e.g., "ML models" vs "predictive models")
- Reorder bullets to prioritize relevance

## Projects Section

When a JD values entrepreneurship, side projects, or specific technical skills that align with Akshay's projects, include the Projects section after Professional Experience:

- **Reward Maximizer** — for fintech, product, Chrome extension, JavaScript roles
- **Job Search Agents** — for AI/ML, automation, NLP roles

Use the appropriate variation from `experience_bank.yaml`.

## Example Workflow

```
User: Tailor my resume for jobs/google_senior_ds.txt

Claude Code:
1. Reads jobs/google_senior_ds.txt
2. Parses JD → extracts skills, requirements, domain
3. Reads experience_bank.yaml
4. Scores bullets → selects top 12-15
5. Picks variations → data_science_focus for Google DS role
6. Rewrites summary with Google/Ads keywords
7. Selects competencies matching JD
8. Generates output/google_senior_ds/resume.docx
9. Confirms: "Created tailored resume. Top keywords matched: [list]"
```

## CLI Usage

### Full Pipeline (Recommended)

```bash
# End-to-end: parse JD → build resume → score → format check
python run.py jobs/google_ds.txt

# Skip PDF generation
python run.py jobs/google_ds.txt --no-pdf

# Provide a custom summary (Claude Code rewrites this)
python run.py jobs/google_ds.txt --summary "Custom summary text here..."

# Use a pre-parsed JD JSON
python run.py jobs/google_ds.txt --jd-json output/google_ds/jd.json

# Custom output path
python run.py jobs/google_ds.txt -o output/google_senior_ds
```

### Individual Agents

```bash
# Agent 1: Parse JD only
python agents/jd_parser.py jobs/google_ds.txt
python agents/jd_parser.py jobs/google_ds.txt -o output/custom_name_jd.json

# Agent 2: Build resume from parsed JD
python agents/resume_builder.py output/google_ds/jd.json
python agents/resume_builder.py output/google_ds/jd.json --no-pdf --summary "..."

# Agent 3: Score resume against JD
python agents/ats_scorer.py output/google_ds/content.json output/google_ds/jd.json

# Agent 4: Check .docx format for ATS compatibility
python agents/ats_format_checker.py output/google_ds/resume.docx
```

### Data Flow

```
JD (.txt) → Agent 1 → parsed_jd.json → Agent 2 → resume.docx + resume.pdf
                                    ↘              ↙           ↓
                                     Agent 3 → Keyword score   Agent 4 → Format score
```

### Output Files

For a JD targeting "Acme Corp / Senior Data Scientist", the pipeline generates:
- `output/acme_corp_senior_data_scientist/jd.json` — parsed JD
- `output/acme_corp_senior_data_scientist/resume.docx` — tailored resume
- `output/acme_corp_senior_data_scientist/resume.pdf` — PDF version
- `output/acme_corp_senior_data_scientist/content.json` — content + metadata (for scoring)

## Maintenance

When Akshay:
- Gets a new job → Update experience_bank.yaml with new company/bullets
- Learns new skills → Add to technical_proficiencies overflow section
- Completes a project → Add to projects section
- Wants different phrasing → Add new variations to existing bullets
