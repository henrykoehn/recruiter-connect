"""Manual CSV/JSON adapter — zero-dependency fallback for companies Hunter
doesn't cover well, or for a hand-curated shortlist the user browsed
themselves on LinkedIn. No network call, no API key, no keyword filtering
(the user already curated the list, so everything in the file is trusted
as-is)."""

import csv
import json
import re
from pathlib import Path
from typing import List, Optional

from models import RecruiterCandidate


def _slugify(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")


class ManualCSVProvider:
    def __init__(self, default_dir: str = "recruiters"):
        self.default_dir = default_dir

    def _resolve_path(self, company: str, manual_file: Optional[str]) -> Path:
        if manual_file:
            return Path(manual_file)
        return Path(self.default_dir) / f"{_slugify(company)}.csv"

    def fetch(
        self,
        company: str,
        domain: Optional[str] = None,
        limit: Optional[int] = None,
        manual_file: Optional[str] = None,
    ) -> List[RecruiterCandidate]:
        path = self._resolve_path(company, manual_file)
        if not path.exists():
            raise FileNotFoundError(
                f"Manual recruiter file not found: {path}\n"
                f"Create a CSV with columns: name,title,linkedin_url,email,notes "
                f"(or pass --manual-file to point at a different one)."
            )

        if path.suffix.lower() == ".json":
            rows = json.loads(path.read_text(encoding="utf-8"))
        else:
            with path.open(newline="", encoding="utf-8") as f:
                rows = list(csv.DictReader(f))

        candidates = []
        for row in rows:
            name = (row.get("name") or "").strip()
            if not name:
                continue
            candidates.append(
                RecruiterCandidate(
                    name=name,
                    title=(row.get("title") or "").strip() or None,
                    department=None,
                    company=company,
                    email=(row.get("email") or "").strip() or None,
                    linkedin_url=(row.get("linkedin_url") or "").strip() or None,
                    confidence=None,
                    source="manual",
                    notes=(row.get("notes") or "").strip() or None,
                )
            )

        if limit:
            candidates = candidates[:limit]

        print(f"✅ Loaded {len(candidates)} manually-entered contacts from {path}")
        return candidates
