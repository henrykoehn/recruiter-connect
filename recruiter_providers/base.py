"""Pluggable recruiter-source interface.

Mirrors the spirit of config.provider_for() (used for LLM providers), but for
recruiter-contact data sourcing instead — a distinct concern, hence its own
recruiter_sources.json rather than overloading providers.json.
"""

import json
from pathlib import Path
from typing import List, Optional, Protocol, runtime_checkable

from models import RecruiterCandidate

_SOURCES_CONFIG_PATH = Path(__file__).parent.parent / "recruiter_sources.json"


@runtime_checkable
class RecruiterProvider(Protocol):
    def fetch(
        self, company: str, domain: Optional[str] = None, limit: int = 25
    ) -> List[RecruiterCandidate]:
        ...


def _load_sources_config() -> dict:
    with open(_SOURCES_CONFIG_PATH) as f:
        return json.load(f)


def get_provider(name: Optional[str] = None, **overrides) -> RecruiterProvider:
    """Resolve a RecruiterProvider by name (or recruiter_sources.json's default).

    overrides: adapter-specific constructor kwargs (e.g. manual_file=... for
    manual_csv), applied on top of recruiter_sources.json's settings for that
    source, letting a CLI flag override the config-file default per-run.
    """
    # Imported lazily to avoid a hard import-time dependency between adapters.
    from recruiter_providers.hunter import HunterProvider
    from recruiter_providers.manual_csv import ManualCSVProvider

    config = _load_sources_config()
    name = name or config.get("default_source", "hunter")
    source_config = dict(config.get("sources", {}).get(name, {}))
    source_config.update({k: v for k, v in overrides.items() if v is not None})

    if name == "hunter":
        return HunterProvider(**source_config)
    elif name == "manual_csv":
        return ManualCSVProvider(**source_config)
    else:
        raise ValueError(
            f"Unknown recruiter source '{name}'. "
            f"Available: {list(config.get('sources', {}).keys())}"
        )
