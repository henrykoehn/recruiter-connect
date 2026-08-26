"""Streamlit front end for recruiter-connect.

Thin UI over connect.main() — no new business logic, just file-upload
plumbing and rendering for what connect.py already does on the CLI.
"""
import tempfile
from pathlib import Path

import streamlit as st

from connect import main as run_connect

st.set_page_config(page_title="recruiter-connect", page_icon="🎯", layout="centered")
st.title("🎯 recruiter-connect")
st.caption(
    "Upload your resume, pick a target company, get a ranked shortlist of "
    "recruiter contacts with draft connection notes."
)

with st.form("search_form"):
    resume_file = st.file_uploader("Resume (PDF)", type=["pdf"])
    company = st.text_input("Target company", placeholder="Acme Corp")
    provider = st.selectbox("Contact source", ["hunter", "manual_csv"])

    domain = None
    manual_upload = None
    if provider == "hunter":
        domain = st.text_input(
            "Company domain (optional)",
            placeholder="acme.com",
            help="Improves Hunter.io accuracy; guessed from company name if left blank.",
        )
    else:
        manual_upload = st.file_uploader(
            "Recruiter contacts CSV",
            type=["csv"],
            help="Columns: name,title,linkedin_url,email,notes",
        )

    position_title = st.text_input("Role context (optional)", placeholder="Senior Backend Engineer")
    target_count = st.slider("Max ranked contacts", min_value=1, max_value=20, value=10)

    submitted = st.form_submit_button("Find recruiters", type="primary")

if submitted:
    if not resume_file:
        st.error("Upload a resume PDF first.")
        st.stop()
    if not company:
        st.error("Enter a target company.")
        st.stop()
    if provider == "manual_csv" and not manual_upload:
        st.error("Upload a manual contacts CSV, or switch source to 'hunter'.")
        st.stop()

    with tempfile.TemporaryDirectory() as tmpdir:
        resume_path = Path(tmpdir) / resume_file.name
        resume_path.write_bytes(resume_file.getvalue())

        manual_path = None
        if manual_upload:
            manual_path = Path(tmpdir) / manual_upload.name
            manual_path.write_bytes(manual_upload.getvalue())

        with st.spinner(f"Finding and ranking recruiters at {company}…"):
            try:
                ranking = run_connect(
                    pdf_path=str(resume_path),
                    company=company,
                    provider_name=provider,
                    domain=domain or None,
                    manual_file=str(manual_path) if manual_path else None,
                    target_count=target_count,
                    position_title=position_title or None,
                )
            except SystemExit as e:
                st.error(f"connect.py exited early (code {e.code}) — check the resume PDF is valid.")
                st.stop()
            except Exception as e:
                st.error(f"Run failed: {e}")
                st.stop()

    if not ranking.candidates:
        st.warning("No recruiter contacts found/ranked for that company.")
    else:
        st.success(f"Found {len(ranking.candidates)} ranked contacts at {ranking.company}.")
        for i, c in enumerate(ranking.candidates, 1):
            with st.container(border=True):
                col1, col2 = st.columns([4, 1])
                with col1:
                    st.subheader(f"{i}. {c.name}")
                    st.caption(c.title or "Title unknown")
                with col2:
                    st.metric("Fit", f"{c.fit_score:.0f}/100")

                links = []
                if c.linkedin_url:
                    links.append(f"[LinkedIn]({c.linkedin_url})")
                if c.email:
                    links.append(c.email)
                if links:
                    st.write(" · ".join(links))

                st.write(f"**Rationale:** {c.rationale}")

                note_len = len(c.draft_note)
                label = f"Draft note ({note_len}/300 chars)"
                if note_len >= 290:
                    label += " ⚠️ near limit"
                st.text_area(label, c.draft_note, height=80, key=f"note_{i}")
