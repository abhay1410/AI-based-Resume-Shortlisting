from pathlib import Path
import sys

import pandas as pd
import streamlit as st
from docx import Document
from pypdf import PdfReader

CURRENT_DIR = Path(__file__).resolve().parent
if str(CURRENT_DIR) not in sys.path:
    sys.path.insert(0, str(CURRENT_DIR))

import resume_scorer
from resume_scorer import detect_resume_risk, extract_job_skills, score_resume_against_job

SKILL_ALIASES = getattr(resume_scorer, "SKILL_ALIASES", {})


def read_pdf_text(file_obj) -> str:
    reader = PdfReader(file_obj)
    pages = []
    for page in reader.pages:
        text = page.extract_text() or ""
        if text.strip():
            pages.append(text)
    return "\n".join(pages)


def read_docx_text(file_obj) -> str:
    document = Document(file_obj)
    parts = []
    for paragraph in document.paragraphs:
        if paragraph.text.strip():
            parts.append(paragraph.text)
    for table in document.tables:
        for row in table.rows:
            for cell in row.cells:
                if cell.text.strip():
                    parts.append(cell.text)
    return "\n".join(parts)


def read_resume_text(file_obj) -> str:
    file_name = getattr(file_obj, "name", "")
    suffix = Path(file_name).suffix.lower()
    if suffix == ".pdf":
        return read_pdf_text(file_obj)
    if suffix == ".docx":
        return read_docx_text(file_obj)
    return ""


st.set_page_config(page_title="Resume Shortlister", page_icon="📄", layout="wide")

st.title("Resume shortlister")
st.caption("Compare resumes against job requirements and rank the best-fit candidates.")

with st.sidebar:
    st.header("Job details")
    job_description = st.text_area(
        "Paste the job description",
        height=220,
        placeholder="Example: Looking for Python, SQL, AWS, C, problem solving, and system design experience."
    )
    additional_skills_input = st.text_input(
        "Additional skills (optional)",
        placeholder="Django, Kubernetes, ML, Tableau",
        help="Use this for extra skills not clearly present in the JD text but still required for the role."
    )
    candidate_notes = st.text_area(
        "Candidate notes or summary",
        height=150,
        placeholder="Optional notes to prepend to every uploaded resume before scoring."
    )

uploaded_files = st.file_uploader("Upload resumes", type=["pdf", "docx"], accept_multiple_files=True)

if st.button("Analyze resumes"):
    if not job_description.strip() and not additional_skills_input.strip():
        st.warning("Please paste a job description or add at least one skill before analyzing.")
    else:
        jd_skills = extract_job_skills(job_description)
        additional_skills = [
            skill.strip() for skill in additional_skills_input.split(",") if skill.strip()
        ]
        job_skills = list(dict.fromkeys(jd_skills + additional_skills))
        if not job_skills:
            st.info("No skill keywords were detected, so the app will try the freeform content as a fallback.")

        if not uploaded_files:
            st.warning("Upload at least one resume to score.")
        else:
            results = []
            for uploaded in uploaded_files:
                resume_text = read_resume_text(uploaded)
                if candidate_notes.strip():
                    resume_text = candidate_notes.strip() + "\n\n" + resume_text

                result = score_resume_against_job(job_skills, resume_text)
                risk = detect_resume_risk(resume_text)
                results.append({
                    "name": uploaded.name,
                    "score": result["score"],
                    "matched": ", ".join(result["matched_skills"]) if result["matched_skills"] else "None",
                    "missing": ", ".join(result["missing_skills"]) if result["missing_skills"] else "None",
                    "risk": risk["risk_score"] * 100,
                    "summary": result["summary"],
                    "risk_summary": risk["summary"],
                    "flags": risk["flags"],
                    "strength": result["skill_strengths"],
                    "weighted_breakdown": result.get("weighted_breakdown", {}),
                })

            st.subheader("Required skills extracted from JD")
            if job_skills:
                st.write(", ".join(job_skills))
            else:
                st.write("No skills extracted from the JD.")

            ranking_df = pd.DataFrame(results).sort_values("score", ascending=False).reset_index(drop=True)
            ranking_df.index = ranking_df.index + 1
            ranking_df = ranking_df.rename(columns={"score": "score %"})

            st.subheader("Candidate ranking")
            st.dataframe(
                ranking_df[["name", "score %", "matched", "risk"]].rename(columns={"risk": "risk %"}),
                use_container_width=True,
                hide_index=False,
            )

            for _, candidate in ranking_df.iterrows():
                with st.expander(f"{candidate['name']} - {candidate['score %']:.1f}%"):
                    st.write(candidate["summary"])
                    st.write(candidate["risk_summary"])
                    st.write("Matched skills:", candidate["matched"])
                    st.write("Missing skills:", candidate["missing"])
                    st.write("Weighted breakdown:", candidate["weighted_breakdown"] or "None")
                    st.write("Risk flags:", candidate["flags"] or "None")
                    st.write("Skill strength:", candidate["strength"] or "None")

                    st.divider()

st.markdown("""
### How the score is calculated
- The app matches actual technical skills from the job description, including short entries like C, C++, Python, SQL, AWS, and Java.
- It checks whether the skill appears in the resume and whether there is supporting evidence.
- It does not rely on vague words such as "excellent" or "very good" as the main ranking rule.

### Why this is useful
- Faster shortlist ranking for many resumes
- Better handling of jobs with niche skills or short named technologies
- Easier manual review for risky or weak claims
""")
