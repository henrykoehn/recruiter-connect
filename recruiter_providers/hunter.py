"""Hunter.io Domain Search adapter.

Given a company (and optionally an explicit domain), calls Hunter's Domain
Search API and filters the returned contacts down to recruiting-related
titles/departments. Mirrors github.py's _fetch_github_api cache-first pattern
from hiring-agent, but fails fast on quota exhaustion instead of retrying —
Hunter's free tier resets monthly, so sleeping doesn't help.
"""

import json
import os
import re
from pathlib import Path
from typing import List, Optional

import requests

from config import DEVELOPMENT_MODE
from models import RecruiterCandidate

RECRUITING_KEYWORDS = [
    "recruiter",
    "recruiting",
    "talent acquisition",
    "talent",
    "sourcer",
    "sourcing",
    "staffing",
    "people",
    "hr",
    "human resources",
]


def _slugify(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")


def _resolve_domain(company: str, domain: Optional[str]) -> str:
    """Resolve a company name to a domain for Hunter's Domain Search.

    If `domain` is explicitly passed, use it as-is. Otherwise fall back to a
    naive heuristic that only works for simple, single-brand, .com companies —
    callers should pass --domain explicitly for anything else (multi-word
    names, non-.com TLDs, holding-company vs. brand-name mismatches).
    """
    if domain:
        return domain
    naive = company.lower().replace(" ", "") + ".com"
    print(
        f"⚠️  No --domain given; guessing '{naive}' from company name '{company}'. "
        f"Pass --domain explicitly if this is wrong."
    )
    return naive


def _cache_filename(domain: str, department: Optional[str]) -> str:
    suffix = f"_{department}" if department else ""
    return f"cache/huntercache_{_slugify(domain)}{suffix}.json"


def _fetch_hunter_domain_search(
    domain: str, api_key: str, limit: int, department: Optional[str] = "hr"
) -> dict:
    """department uses Hunter's own server-side department filter (e.g. "hr").
    Without it, large companies return an arbitrary/executive-skewed slice —
    observed empirically against pwc.com, where the unfiltered top 10 of
    110k+ contacts were all directors/partners and zero were recruiting
    contacts. Filtering server-side, rather than only client-side by keyword
    after the fact, is what actually makes the free tier's 10-result cap
    useful for large companies."""
    cache_filename = _cache_filename(domain, department)
    if DEVELOPMENT_MODE and os.path.exists(cache_filename):
        print(f"Loading cached Hunter data from {cache_filename}")
        try:
            cached_data = json.loads(Path(cache_filename).read_text(encoding="utf-8"))
            if cached_data:
                return cached_data
        except Exception as e:
            print(f"⚠️ Warning: Error reading cache file {cache_filename}: {e}")

    params = {"domain": domain, "api_key": api_key, "limit": limit}
    if department:
        params["department"] = department

    # api_key is sent as a query param (Hunter's API requires this — there's no
    # header-based auth for v2). To keep it out of logs/tracebacks, we never
    # call response.raise_for_status() (its message embeds response.url, key
    # included) and never print/log the request URL anywhere below.
    response = requests.get(
        "https://api.hunter.io/v2/domain-search",
        params=params,
        timeout=15,
    )

    if response.status_code == 429:
        raise RuntimeError(
            "Hunter.io monthly search quota exhausted (HTTP 429). "
            "The free tier resets monthly — retrying now won't help. "
            "Use --provider manual_csv in the meantime."
        )
    if response.status_code == 401:
        raise RuntimeError(
            "Hunter.io rejected the API key (HTTP 401). Check HUNTER_API_KEY in .env."
        )
    if response.status_code >= 400:
        try:
            body = response.json()
        except ValueError:
            body = {}
        detail = (body.get("errors") or [{}])[0].get("details", response.reason)
        raise RuntimeError(
            f"Hunter.io API error (HTTP {response.status_code}): {detail}"
        )
    data = response.json()

    if DEVELOPMENT_MODE:
        try:
            os.makedirs("cache", exist_ok=True)
            Path(cache_filename).write_text(
                json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8"
            )
        except Exception as e:
            print(f"⚠️ Warning: Error caching Hunter data to {cache_filename}: {e}")

    return data


def _is_recruiting_contact(position: Optional[str], department: Optional[str]) -> bool:
    haystack = f"{position or ''} {department or ''}".lower()
    return any(keyword in haystack for keyword in RECRUITING_KEYWORDS)


def _normalize_hunter_response(data: dict, company: str) -> List[RecruiterCandidate]:
    emails = (data.get("data") or {}).get("emails") or []
    candidates = []
    for entry in emails:
        position = entry.get("position")
        department = entry.get("department")
        if not _is_recruiting_contact(position, department):
            continue

        first_name = entry.get("first_name") or ""
        last_name = entry.get("last_name") or ""
        name = f"{first_name} {last_name}".strip() or entry.get("value", "Unknown")

        candidates.append(
            RecruiterCandidate(
                name=name,
                title=position,
                department=department,
                company=company,
                email=entry.get("value"),
                linkedin_url=entry.get("linkedin"),
                confidence=entry.get("confidence"),
                source="hunter",
                notes=None,
            )
        )
    return candidates


class HunterProvider:
    def __init__(self, api_key_env: str = "HUNTER_API_KEY"):
        self.api_key_env = api_key_env

    def fetch(
        self,
        company: str,
        domain: Optional[str] = None,
        limit: int = 10,
        department: Optional[str] = "hr",
    ) -> List[RecruiterCandidate]:
        api_key = os.getenv(self.api_key_env)
        if not api_key:
            raise RuntimeError(
                f"HunterProvider requires env var '{self.api_key_env}' to be set. "
                f"Sign up at https://hunter.io and set it in .env, or use --provider manual_csv."
            )

        resolved_domain = _resolve_domain(company, domain)
        data = _fetch_hunter_domain_search(resolved_domain, api_key, limit, department)
        candidates = _normalize_hunter_response(data, company)
        print(
            f"✅ Hunter returned {len((data.get('data') or {}).get('emails') or [])} contacts "
            f"for {resolved_domain}; {len(candidates)} matched recruiting-related titles"
        )
        return candidates
