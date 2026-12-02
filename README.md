# recruiter-connect

Takes your resume + a target company and produces a ranked shortlist of
recruiter/talent-acquisition contacts at that company, each with a fit score,
a rationale, and a drafted LinkedIn connection note (<=300 chars). You send
the connections yourself — nothing here automates LinkedIn actions.

Built on top of HackerRank's open-source
[hiring-agent](https://github.com/interviewstreet/hiring-agent), reusing its
resume parsing (PDF to JSON Resume) and LLM-provider plumbing (local Ollama by
default), but inverted: instead of scoring a candidate against a job, it
scores recruiter contacts against your resume. See [Credits](#credits).

## Setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # DEFAULT_MODEL defaults to gemma4:latest via local Ollama
```

Local Ollama needs to be running (`ollama serve`) with `DEFAULT_MODEL` pulled.

## Usage

**No API key needed** — hand-curated/manually-browsed contacts:

```bash
python connect.py resume/sample.pdf --company "Fixture Co" \
  --provider manual_csv --manual-file fixtures/manual_recruiters_sample.csv
```

**Hunter.io Domain Search** (free tier: 25 search requests/month, capped at
10 results per request — sign up at https://hunter.io, set `HUNTER_API_KEY`
in `.env`):

```bash
python connect.py resume/sample.pdf --company "Acme Corp" --domain acme.com
```

The Hunter adapter requests `department=hr` server-side by default. Without
it, large companies return an arbitrary slice of contacts (validated against
a real 100k+-employee domain: the unfiltered top 10 were all directors/
partners, zero recruiters) — the free tier's 10-result cap is only useful
for this purpose when it's actually filtered to HR/recruiting.

Manual CSV/JSON files live in `recruiters/<company-slug>.csv` by default
(columns: `name,title,linkedin_url,email,notes`), or point `--manual-file` at
any path.

Results print to stdout and append to `recruiter_matches_<company-slug>.csv`.
Resume extraction and recruiter-candidate lookups are cached under `cache/`
in dev mode (`config.DEVELOPMENT_MODE`).

Ranking calls are batched (5 candidates per LLM call, `ranking.BATCH_SIZE`)
rather than one call for the whole list — local models (gemma4 in testing)
become unreliable at producing valid structured JSON as the array gets
longer, so smaller batches trade a couple extra LLM calls for much better
reliability. Batches are re-merged and re-sorted by fit score afterward.

## Web UI

A Streamlit front end (`app.py`) wraps `connect.py` unchanged — same
resume-extraction and ranking pipeline, just a form instead of CLI flags:

```bash
streamlit run app.py
```

Upload a resume PDF, enter a company (+ optional domain, provider, role
context, and max-results slider), and submit. Results render as ranked
cards with fit score, rationale, and an editable draft note per contact.
Batches run sequentially against whatever `DEFAULT_MODEL` is configured, so
on local Ollama a 10-contact search still takes several minutes — see Notes
below.

## Notes

- Company -> domain resolution for the Hunter adapter is a naive guess
  (`company.lower().replace(" ", "") + ".com"`) unless you pass `--domain`.
- LinkedIn has no public API for "recruiters at company X" and scraping it
  directly risks account restriction — that's why this uses Hunter.io (or
  your own manually-collected list) instead of touching linkedin.com.
- Ranking is slow on local Ollama: two 5-candidate batches took ~2.5-4.5
  minutes end-to-end in testing (gemma4:latest, CPU inference). Ollama also
  serves one request at a time by default (`-np 1`), so parallelizing the
  batch loop wouldn't speed local runs up — only switching `DEFAULT_MODEL`
  to a cloud provider (Gemini/Anthropic, already supported in
  `providers.json`) would.

## Credits

- `config.py`, `providers.json`, and `pymupdf_rag.py` come unchanged from
  [interviewstreet/hiring-agent](https://github.com/interviewstreet/hiring-agent),
  `llm_utils.py` is lightly modified, and `pdf.py`, `models.py`, and
  `transform.py` are adapted from it. MIT
  License, Copyright (c) 2025 HackerRank; see [`LICENSE-hiring-agent`](LICENSE-hiring-agent).
- `pymupdf_rag.py` is originally from Artifex's PyMuPDF and is licensed under
  the GNU AGPL v3 (see the header in that file).

## License

[GNU AGPL v3](LICENSE). The project includes AGPL-licensed code (`pymupdf_rag.py`) and depends on PyMuPDF, which is also AGPL. Files from hiring-agent keep their MIT notice; see [Credits](#credits).
