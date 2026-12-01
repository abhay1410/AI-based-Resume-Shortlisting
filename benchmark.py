"""Compare the app's real Groq ranking with CareerCorpus human annotations."""

import argparse
import hashlib
import json
import os
import re
import sys
from decimal import Decimal
from pathlib import Path
from time import sleep

from dotenv import load_dotenv
from groq import Groq
from openpyxl import load_workbook

from resume_parser import extract_resume
from resume_scorer import MODEL, ScoringError, score_resume_against_job

DATASET_SHA256 = "97b1fa6cca1232912dd3f7bc312d71a2478249787168fd41dfbf6c1da90479d3"
COHORT_SIZE = 40
TOP_K = 10
JOB = """Entry-level academic research assistant supporting an applied research team.
Review and synthesize research literature, collect and organize data, analyze it
with appropriate statistical or computational methods, and document methods
and results for reports or publications. Require relevant academic training and
evidence of research or analytical work. Research software, programming, and
prior contributions to publications or presentations are preferred."""
CONTACT_DETAILS = re.compile(r"https?://\S+|www\.\S+|[\w.+-]+@[\w.-]+\.\w+|\+?\d[\d(). -]{7,}\d")


def read_cohort(workbook_path: Path) -> list[tuple[str, str, Decimal, Decimal]]:
    if hashlib.sha256(workbook_path.read_bytes()).hexdigest() != DATASET_SHA256:
        raise ValueError("Use the original CareerCorpus.xlsx from Mendeley version 1.")
    workbook = load_workbook(workbook_path, read_only=True, data_only=True)
    try:
        cohort = []
        for row in workbook.active.iter_rows(min_row=2, values_only=True):
            candidate, domain, education, skills, experience, _, first, second = row[:8]
            if domain != "Research Assistant" or not 1 <= int(candidate) <= COHORT_SIZE:
                continue
            candidate_id = f"RA-{int(candidate):02d}"
            profile = "\n\n".join(
                f"{label}\n{CONTACT_DETAILS.sub('[redacted]', str(value))}"
                for label, value in (("Education", education), ("Skills and achievements", skills),
                                     ("Experience", experience))
                if value
            )
            text = extract_resume(f"{candidate_id}.txt", profile.encode()).text
            cohort.append((candidate_id, text, Decimal(str(first)), Decimal(str(second))))
    finally:
        workbook.close()
    if len(cohort) != COHORT_SIZE or len({record[0] for record in cohort}) != COHORT_SIZE:
        raise ValueError("The workbook does not contain the expected 40 Research Assistant IDs.")
    return sorted(cohort)


def top_ids(scores: dict) -> list[str]:
    return sorted(scores, key=lambda candidate_id: (-scores[candidate_id], candidate_id))[:TOP_K]


def report(workbook_path: Path, prepare_only: bool, pause: float) -> dict:
    cohort = read_cohort(workbook_path)
    first = top_ids({candidate_id: a for candidate_id, _, a, _ in cohort})
    second = top_ids({candidate_id: b for candidate_id, _, _, b in cohort})
    consensus = top_ids({candidate_id: (a + b) / 2 for candidate_id, _, a, b in cohort})
    result = {
        "model": MODEL,
        "cohort_size": len(cohort),
        "top_k": TOP_K,
        "human_annotator_top_10_overlap": len(set(first) & set(second)),
        "reference_top_10": consensus,
        "scored": 0,
        "groq_top_10_overlap_with_reference": None,
    }
    if prepare_only:
        return result

    load_dotenv()
    key = os.getenv("GROQ_API_KEY", "").strip()
    if not key:
        raise ValueError("Set GROQ_API_KEY in the environment or in an ignored .env file.")
    model_scores = {}
    failures = {}
    with Groq(api_key=key, timeout=35, max_retries=2) as client:
        for index, (candidate_id, text, _, _) in enumerate(cohort, 1):
            try:
                model_scores[candidate_id] = score_resume_against_job(client, JOB, text).score
            except ScoringError as exc:
                failures[candidate_id] = str(exc)
            print(f"Processed {index}/{len(cohort)} ({candidate_id})", file=sys.stderr, flush=True)
            if index < len(cohort):
                sleep(pause)

    result["scored"] = len(model_scores)
    result["failures"] = failures
    result["groq_ranked_scores"] = dict(sorted(model_scores.items(), key=lambda item: (-item[1], item[0])))
    if not failures:
        result["groq_top_10"] = top_ids(model_scores)
        result["groq_top_10_overlap_with_reference"] = len(set(result["groq_top_10"]) & set(consensus))
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workbook", type=Path)
    parser.add_argument("--prepare-only", action="store_true", help="Calculate the human baseline without Groq.")
    parser.add_argument("--pause", type=float, default=5, help="Seconds between live requests.")
    args = parser.parse_args()
    if args.pause < 0:
        parser.error("--pause must be nonnegative")
    try:
        result = report(args.workbook, args.prepare_only, args.pause)
    except (ValueError, OSError) as exc:
        parser.exit(1, f"{exc}\n")
    print(json.dumps(result, indent=2))
    if result.get("failures"):
        sys.exit(1)


if __name__ == "__main__":
    main()
