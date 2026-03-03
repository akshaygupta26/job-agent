#!/usr/bin/env python3
"""Orchestrator — chains JD Parser → Resume Builder → ATS Scorer.

Usage:
    python run.py jobs/google_ds.txt [--no-pdf] [--summary "..."] [--jd-json existing.json]
"""

import argparse
import re
import sys
from pathlib import Path

from agents.jd_parser import read_jd, build_parsed_jd_template
from agents.resume_builder import load_experience_bank, build_resume_content, generate_output_files
from agents.ats_scorer import score_resume, print_score_report
from agents.ats_format_checker import check_format, print_format_report
from schemas.parsed_jd import ParsedJD


def main():
    parser = argparse.ArgumentParser(
        description="End-to-end resume tailoring pipeline: parse JD → build resume → score"
    )
    parser.add_argument("jd_path", help="Path to job description .txt file")
    parser.add_argument("--no-pdf", action="store_true", help="Skip PDF generation")
    parser.add_argument("--summary", help="Custom professional summary text")
    parser.add_argument("--jd-json", help="Use existing parsed JD JSON instead of re-parsing")
    parser.add_argument("--experience-bank", help="Path to experience_bank.yaml")
    parser.add_argument("-o", "--output-base", help="Output base path (without extension)")
    args = parser.parse_args()

    # ---------------------------------------------------------------
    # Step 1: Parse JD
    # ---------------------------------------------------------------
    print("=" * 60)
    print("  STEP 1: Parsing Job Description")
    print("=" * 60)

    if args.jd_json:
        print(f"  Loading existing parsed JD: {args.jd_json}")
        parsed_jd = ParsedJD.load(args.jd_json)
    else:
        jd_path = Path(args.jd_path)
        jd_text = read_jd(jd_path)
        parsed_jd = build_parsed_jd_template(jd_text, jd_path)

    warnings = parsed_jd.validate()
    if warnings:
        print("  Validation warnings:")
        for w in warnings:
            print(f"    - {w}")

    print(f"  Company:  {parsed_jd.company}")
    print(f"  Role:     {parsed_jd.role_title}")
    print(f"  Type:     {parsed_jd.role_type} | Seniority: {parsed_jd.seniority}")
    print(f"  Required: {len(parsed_jd.required_skills)} skills")
    print(f"  Preferred: {len(parsed_jd.preferred_skills)} skills")

    # Determine output base
    if args.output_base:
        output_base = args.output_base
    else:
        company_slug = re.sub(r"[^a-z0-9]+", "_", parsed_jd.company.lower()).strip("_") or "unknown"
        role_slug = re.sub(r"[^a-z0-9]+", "_", parsed_jd.role_title.lower()).strip("_") or "role"
        output_base = f"output/{company_slug}_{role_slug}"

    # Save parsed JD
    jd_output = f"{output_base}/jd.json"
    parsed_jd.save(jd_output)
    print(f"  Saved: {jd_output}")

    # ---------------------------------------------------------------
    # Step 2: Build Resume
    # ---------------------------------------------------------------
    print("\n" + "=" * 60)
    print("  STEP 2: Building Tailored Resume")
    print("=" * 60)

    bank_path = Path(args.experience_bank) if args.experience_bank else None
    bank = load_experience_bank(bank_path)
    content = build_resume_content(bank, parsed_jd, summary_text=args.summary)

    print(f"  Bullets selected: {len(content.selected_bullet_ids)}")
    top = sorted(content.bullet_scores.items(), key=lambda x: x[1], reverse=True)[:5]
    print(f"  Top bullets: {[f'{bid}({sc})' for bid, sc in top]}")

    files = generate_output_files(content, output_base, generate_pdf=not args.no_pdf)
    print(f"  Generated {len(files)} file(s):")
    for f in files:
        print(f"    {f}")

    # ---------------------------------------------------------------
    # Step 3: ATS Score
    # ---------------------------------------------------------------
    print("\n" + "=" * 60)
    print("  STEP 3: ATS Scoring")
    print("=" * 60)

    content_dict = content.to_content_dict()
    result = score_resume(content_dict, parsed_jd)
    print_score_report(result, parsed_jd)

    # ---------------------------------------------------------------
    # Step 4: Format Check
    # ---------------------------------------------------------------
    print("\n" + "=" * 60)
    print("  STEP 4: ATS Format Check")
    print("=" * 60)

    docx_path = f"{output_base}/resume.docx"
    if Path(docx_path).exists():
        format_result = check_format(docx_path)
        print_format_report(format_result)

        # Combined summary
        print("\n" + "=" * 60)
        print("  PIPELINE COMPLETE")
        print("=" * 60)
        print(f"  Output base:   {output_base}")
        print(f"  Keyword Score: {result['composite_score']}% ({result['grade']})")
        print(f"  Format Score:  {format_result['format_score']}% ({format_result['grade']}) "
              f"[{'PASS' if format_result['passed'] else 'FAIL'}]")
        print("=" * 60)
    else:
        print(f"  Skipped — {docx_path} not found")
        print(f"\nPipeline complete. Output base: {output_base}")


if __name__ == "__main__":
    main()
