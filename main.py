import os

import streamlit as st
from dotenv import load_dotenv
from groq import Groq
from streamlit.errors import StreamlitSecretNotFoundError

from resume_parser import MAX_FILE_BYTES, ResumeReadError, extract_resume
from resume_scorer import MODEL, ScoringError, score_resume_against_job, validate_job


def configured_groq_key() -> str:
    key = os.getenv("GROQ_API_KEY", "").strip()
    if key:
        return key
    try:
        return str(st.secrets.get("GROQ_API_KEY", "")).strip()
    except StreamlitSecretNotFoundError:
        return ""


load_dotenv()
st.set_page_config(page_title="Resume Shortlister", layout="wide")
st.title("Resume Shortlister")
st.caption(f"Semantic fit scores from Groq · {MODEL}")

with st.sidebar:
    st.header("Job details")
    job_description = st.text_area(
        "Job description", height=230, placeholder="Paste the responsibilities and qualifications."
    )
    skills_input = st.text_input("Additional required skills (optional)", placeholder="SQL, data modelling")

st.info("Groq receives the job description and extracted resume text. Use redacted or authorized resumes.")
uploads = st.file_uploader(
    "Upload resumes", type=["pdf", "docx", "txt"], accept_multiple_files=True,
    help="10 MB per file. Scanned PDFs use English OCR.",
)

if st.button("Analyze resumes", type="primary"):
    st.session_state.pop("analysis", None)
    job_description = job_description.strip()
    additional_skills = tuple(dict.fromkeys(skill.strip() for skill in skills_input.split(",") if skill.strip()))
    api_key = configured_groq_key()
    try:
        validate_job(job_description, additional_skills)
    except ScoringError as exc:
        st.warning(str(exc))
    else:
        if not uploads:
            st.warning("Upload at least one resume to score.")
        elif not api_key:
            st.error("Scoring is temporarily unavailable. The host needs to configure Groq.")
        else:
            ranked = []
            failures = []
            progress = st.progress(0, text="Reading and scoring resumes…")
            with Groq(api_key=api_key, timeout=35, max_retries=2) as client:
                for index, upload in enumerate(uploads, 1):
                    try:
                        if upload.size > MAX_FILE_BYTES:
                            raise ResumeReadError("The file must be at most 10 MB.")
                        resume = extract_resume(upload.name, upload.getvalue())
                        result = score_resume_against_job(client, job_description, resume.text, additional_skills)
                    except (ResumeReadError, ScoringError) as exc:
                        failures.append((upload.name, str(exc)))
                    else:
                        ranked.append((upload.name, result, resume.ocr_pages))
                    progress.progress(index / len(uploads), text=f"Processed {index} of {len(uploads)} resumes")
            progress.empty()
            ranked.sort(key=lambda candidate: -candidate[1].score)
            st.session_state["analysis"] = (ranked, failures)

if "analysis" in st.session_state:
    ranked, failures = st.session_state["analysis"]
    if ranked:
        st.subheader("Candidate ranking")
        st.dataframe(
            [
                {"Rank": rank, "Resume": name, "Fit score / 100": result.score}
                for rank, (name, result, _) in enumerate(ranked, 1)
            ],
            hide_index=True,
            width="stretch",
        )
        st.subheader("Why each candidate scored this way")
        st.caption("Use the supporting evidence to review each match before making a shortlist decision.")
        for rank, (name, result, ocr_pages) in enumerate(ranked, 1):
            with st.expander(f"{rank}. {name} · {result.score}/100"):
                st.text(result.explanation)
                st.markdown("**Matched skills**")
                for match in result.matched_skills:
                    st.text(f"{match.skill} — “{match.evidence}”")
                if not result.matched_skills:
                    st.text("No matching skills identified.")
                st.markdown("**Missing skills · insufficient resume evidence**")
                st.text(", ".join(result.missing_skills) or "No missing skills identified.")
                if ocr_pages:
                    st.text("OCR pages: " + ", ".join(map(str, ocr_pages)))

    if failures:
        st.subheader("Unscored resumes")
        for name, reason in failures:
            st.text(f"{name} — {reason}")
