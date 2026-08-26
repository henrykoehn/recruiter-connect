"""LLM-ranking step — the generate_projects_json analog from hiring-agent's
github.py. Given a list of RecruiterCandidate and the candidate's resume text,
makes one structured-output LLM call PER BATCH of candidates, asking only for
a fit score + rationale + draft LinkedIn connection note per named contact
(never title/linkedin_url/email — see CandidateJudgment in models.py for why),
then merges across batches and applies the same
dedupe -> backfill -> hard-fallback reliability pattern used in github.py.

Batching exists because local models (observed with gemma4 via Ollama) become
unreliable at producing valid structured JSON as the requested array gets
longer — sometimes a stray missing comma, sometimes silently truncating to
fewer entries than asked for. Splitting into small batches keeps each
response short enough to stay reliable, and isolates a bad batch's failure
from the rest (rather than an all-or-nothing fallback for the whole request)."""

import json
import logging
from typing import Dict, List, Optional

from config import DEFAULT_MODEL, MODEL_PARAMETERS
from llm_utils import initialize_llm_provider, extract_json_from_response
from models import (
    RecruiterCandidate,
    RankedRecruiter,
    RankingResult,
    JudgmentBatch,
)
from prompts.template_manager import TemplateManager

logger = logging.getLogger(__name__)

NOTE_CHAR_LIMIT = 300
BATCH_SIZE = 5


def _enforce_note_limit(note: str) -> str:
    if len(note) > NOTE_CHAR_LIMIT:
        logger.warning(
            f"⚠️ draft_note exceeded {NOTE_CHAR_LIMIT} chars ({len(note)}); truncating. "
            f"Consider tuning the ranking prompt if this happens often."
        )
        return note[:NOTE_CHAR_LIMIT]
    return note


def _placeholder_ranked(candidate: RecruiterCandidate, rationale: str) -> RankedRecruiter:
    return RankedRecruiter(
        name=candidate.name,
        title=candidate.title,
        linkedin_url=candidate.linkedin_url,
        email=candidate.email,
        fit_score=0,
        rationale=rationale,
        draft_note=(
            "Not LLM-evaluated — write your own personalized note before connecting."
        ),
    )


def _judgments_to_ranked(
    judgments: List[Dict], source_by_name: Dict[str, RecruiterCandidate]
) -> List[RankedRecruiter]:
    """Pair each LLM judgment (name/fit_score/rationale/draft_note) with its
    source RecruiterCandidate's factual fields, looked up by name. A judgment
    for a name not in the source list (hallucinated) is dropped."""
    ranked = []
    for j in judgments:
        name = (j.get("name") or "").strip()
        src = source_by_name.get(name.lower())
        if not src:
            logger.warning(f"⚠️ LLM judged a name not in the source list, dropping: {name!r}")
            continue
        ranked.append(
            RankedRecruiter(
                name=src.name,
                title=src.title,
                linkedin_url=src.linkedin_url,
                email=src.email,
                fit_score=j["fit_score"],
                rationale=j["rationale"],
                draft_note=_enforce_note_limit(j["draft_note"]),
            )
        )
    return ranked


def _dedupe(ranked: List[RankedRecruiter]) -> List[RankedRecruiter]:
    unique: List[RankedRecruiter] = []
    seen = set()
    for item in ranked:
        key = item.name.strip().lower()
        if key and key not in seen:
            unique.append(item)
            seen.add(key)
    return unique


def _backfill(
    ranked: List[RankedRecruiter], source: List[RecruiterCandidate], target_count: int
) -> List[RankedRecruiter]:
    """Backfill from the original candidate list if fewer than target_count
    unique results survived — mirrors generate_projects_json's
    dedupe-by-name + backfill-from-source pattern in hiring-agent's github.py."""
    if len(ranked) >= target_count:
        return ranked
    seen = {r.name.strip().lower() for r in ranked}
    logger.warning(
        f"⚠️ Only {len(ranked)} ranked results available; backfilling from source "
        f"list to reach {target_count}."
    )
    for candidate in source:
        if len(ranked) >= target_count:
            break
        key = candidate.name.strip().lower()
        if key and key not in seen:
            ranked.append(
                _placeholder_ranked(
                    candidate,
                    rationale=(
                        "Backfilled: the LLM did not return a ranking for this "
                        "contact, so it wasn't evaluated for fit."
                    ),
                )
            )
            seen.add(key)
    return ranked


def _chunk(items: List, size: int) -> List[List]:
    return [items[i : i + size] for i in range(0, len(items), size)]


def _rank_batch(
    batch: List[RecruiterCandidate],
    resume_text: str,
    company: str,
    position_title: Optional[str],
    model_name: str,
    template_manager: TemplateManager,
) -> Optional[List[Dict]]:
    """One structured-output LLM call for a single small batch, with one
    retry. Returns None (never raises) if both attempts fail to parse."""
    candidates_json = json.dumps(
        [c.model_dump() for c in batch], indent=2, ensure_ascii=False
    )
    prompt = template_manager.render_template(
        "recruiter_ranking",
        company=company,
        resume_text=resume_text,
        candidates_data=candidates_json,
        target_count=len(batch),
        position_title=position_title,
    )
    system_message = template_manager.render_template("recruiter_system_message")
    if not prompt or not system_message:
        logger.error("❌ Failed to render ranking templates for this batch.")
        return None

    provider = initialize_llm_provider(model_name)
    model_params = MODEL_PARAMETERS.get(model_name, {"temperature": 0.3, "top_p": 0.9})
    chat_params = {
        "model": model_name,
        "messages": [
            {"role": "system", "content": system_message},
            {"role": "user", "content": prompt},
        ],
        "options": {
            "stream": False,
            "temperature": model_params.get("temperature", 0.3),
            "top_p": model_params.get("top_p", 0.9),
        },
    }

    last_error: Optional[Exception] = None
    for attempt in range(2):
        try:
            response = provider.chat(
                **chat_params, format=JudgmentBatch.model_json_schema()
            )
            response_text = extract_json_from_response(response["message"]["content"])

            json_start = response_text.find("{")
            json_end = response_text.rfind("}")
            if json_start != -1 and json_end != -1:
                response_text = response_text[json_start : json_end + 1]

            parsed = json.loads(response_text)
            validated = JudgmentBatch(**parsed)
            return [j.model_dump() for j in validated.candidates]
        except Exception as e:
            last_error = e
            if attempt == 0:
                logger.warning(f"🔁 Retrying ranking batch after error: {e}")

    logger.error(f"❌ Ranking batch failed after retry, will backfill this batch: {last_error}")
    return None


def generate_ranked_recruiters(
    candidates: List[RecruiterCandidate],
    resume_text: str,
    company: str,
    target_count: int = 10,
    position_title: Optional[str] = None,
    model_name: str = DEFAULT_MODEL,
) -> RankingResult:
    if not candidates:
        return RankingResult(company=company, candidates=[])

    template_manager = TemplateManager()
    source_by_name = {c.name.strip().lower(): c for c in candidates}

    ranked: List[RankedRecruiter] = []
    for batch in _chunk(candidates, BATCH_SIZE):
        judgments = _rank_batch(
            batch, resume_text, company, position_title, model_name, template_manager
        )
        if judgments is None:
            # This batch failed outright — backfill just its own candidates as
            # placeholders rather than discarding every other batch's results.
            ranked.extend(
                _placeholder_ranked(
                    c, rationale="LLM ranking failed for this batch; unranked."
                )
                for c in batch
            )
        else:
            ranked.extend(_judgments_to_ranked(judgments, source_by_name))

    ranked = _dedupe(ranked)
    ranked.sort(key=lambda r: r.fit_score, reverse=True)
    ranked = ranked[:target_count]
    ranked = _backfill(ranked, candidates, target_count)

    return RankingResult(company=company, candidates=ranked)
