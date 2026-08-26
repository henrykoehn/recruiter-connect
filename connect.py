import argparse
import csv
import json
import logging
import os
import re
from pathlib import Path
from typing import List, Optional

from config import DEVELOPMENT_MODE
from models import JSONResume, RecruiterCandidate, RankingResult
from resume_adapter import extract_resume
from recruiter_providers import get_provider
from ranking import generate_ranked_recruiters
from transform import convert_json_resume_to_text, transform_ranking_to_csv_rows

logger = logging.getLogger(__name__)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)5s - %(levelname)5s - %(message)s",
)


def _slugify(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")


def _load_or_extract_resume(pdf_path: str) -> Optional[JSONResume]:
    cache_filename = f"cache/resumecache_{os.path.basename(pdf_path).replace('.pdf', '')}.json"

    if DEVELOPMENT_MODE and os.path.exists(cache_filename):
        print(f"Loading cached resume data from {cache_filename}")
        try:
            cached = json.loads(Path(cache_filename).read_text(encoding="utf-8"))
            return JSONResume(**cached)
        except Exception as e:
            print(f"⚠️ Warning: Invalid resume cache {cache_filename}: {e}. Reprocessing...")

    resume_data = extract_resume(pdf_path)
    if resume_data and DEVELOPMENT_MODE:
        os.makedirs("cache", exist_ok=True)
        Path(cache_filename).write_text(
            json.dumps(resume_data.model_dump(), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
    return resume_data


def _load_or_fetch_candidates(
    company: str,
    provider_name: str,
    domain: Optional[str],
    manual_file: Optional[str],
    limit: int,
) -> List[RecruiterCandidate]:
    cache_filename = f"cache/recruitercache_{_slugify(company)}.json"

    if DEVELOPMENT_MODE and os.path.exists(cache_filename):
        print(f"Loading cached recruiter-candidate data from {cache_filename}")
        try:
            cached = json.loads(Path(cache_filename).read_text(encoding="utf-8"))
            return [RecruiterCandidate(**c) for c in cached]
        except Exception as e:
            print(f"⚠️ Warning: Invalid recruiter cache {cache_filename}: {e}. Refetching...")

    provider = get_provider(provider_name)
    fetch_kwargs = {"manual_file": manual_file} if provider_name == "manual_csv" else {}
    candidates = provider.fetch(company, domain=domain, limit=limit, **fetch_kwargs)

    if DEVELOPMENT_MODE:
        os.makedirs("cache", exist_ok=True)
        Path(cache_filename).write_text(
            json.dumps([c.model_dump() for c in candidates], indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
    return candidates


def print_ranking_results(ranking: RankingResult):
    print("\n" + "=" * 80)
    print(f"🎯 RECRUITER MATCHES FOR: {ranking.company}")
    print("=" * 80)

    if not ranking.candidates:
        print("❌ No recruiter contacts found/ranked.")
        return

    for i, candidate in enumerate(ranking.candidates, 1):
        note_len = len(candidate.draft_note)
        flag = " ⚠️ AT/NEAR 300-CHAR LIMIT" if note_len >= 290 else ""
        print(f"\n{i}. {candidate.name} — {candidate.title or 'Title unknown'}")
        print(f"   Fit score: {candidate.fit_score:.0f}/100")
        if candidate.linkedin_url:
            print(f"   LinkedIn: {candidate.linkedin_url}")
        if candidate.email:
            print(f"   Email: {candidate.email}")
        print(f"   Rationale: {candidate.rationale}")
        print(f"   Draft note ({note_len} chars){flag}:")
        print(f"     {candidate.draft_note}")

    print("\n" + "=" * 80)


def main(
    pdf_path: str,
    company: str,
    provider_name: str = "hunter",
    domain: Optional[str] = None,
    manual_file: Optional[str] = None,
    target_count: int = 10,
    position_title: Optional[str] = None,
    fetch_limit: int = 25,
) -> RankingResult:
    resume_data = _load_or_extract_resume(pdf_path)
    if resume_data is None:
        print(f"Error: could not extract resume data from {pdf_path}")
        raise SystemExit(1)

    candidates = _load_or_fetch_candidates(
        company, provider_name, domain, manual_file, fetch_limit
    )
    if not candidates:
        print(f"No recruiting contacts found for {company} via '{provider_name}'.")

    resume_text = convert_json_resume_to_text(resume_data)
    ranking = generate_ranked_recruiters(
        candidates,
        resume_text=resume_text,
        company=company,
        target_count=target_count,
        position_title=position_title,
    )

    print_ranking_results(ranking)

    if DEVELOPMENT_MODE:
        csv_path = f"recruiter_matches_{_slugify(company)}.csv"
        rows = transform_ranking_to_csv_rows(company, ranking)
        if rows:
            file_exists = os.path.exists(csv_path)
            with open(csv_path, "a", newline="", encoding="utf-8") as csvfile:
                writer = csv.DictWriter(csvfile, fieldnames=list(rows[0].keys()))
                if not file_exists:
                    writer.writeheader()
                writer.writerows(rows)

    return ranking


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Find and rank recruiter contacts at a company against your resume."
    )
    parser.add_argument("pdf_path", help="Path to your resume PDF")
    parser.add_argument("--company", required=True, help="Target company name")
    parser.add_argument("--domain", help="Company domain (e.g. acme.com); improves Hunter accuracy")
    parser.add_argument(
        "--provider",
        choices=["hunter", "manual_csv"],
        default="hunter",
        help="Recruiter-source adapter to use (default: hunter)",
    )
    parser.add_argument(
        "--manual-file",
        help="Path to a manual CSV/JSON of recruiter contacts (for --provider manual_csv)",
    )
    parser.add_argument(
        "--target-count", type=int, default=10, help="Max ranked recruiters to return"
    )
    parser.add_argument(
        "--position-title",
        help="Optional role context (e.g. 'Senior Backend Engineer') to tailor rationale/notes",
    )
    parser.add_argument(
        "--fetch-limit",
        type=int,
        default=10,
        help="Max raw contacts to fetch from the source (Hunter's free plan caps domain-search "
        "results at 10 regardless of this flag; raise it if you're on a paid Hunter plan)",
    )
    args = parser.parse_args()

    if not os.path.exists(args.pdf_path):
        print(f"Error: File '{args.pdf_path}' does not exist.")
        raise SystemExit(1)

    main(
        pdf_path=args.pdf_path,
        company=args.company,
        provider_name=args.provider,
        domain=args.domain,
        manual_file=args.manual_file,
        target_count=args.target_count,
        position_title=args.position_title,
        fetch_limit=args.fetch_limit,
    )
