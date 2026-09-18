from resume_scorer import (
    detect_resume_risk,
    estimate_skill_strength,
    extract_job_skills,
    score_resume_against_job,
    skill_is_present,
)


def test_skill_strength_ignores_adjective_only_claims():
    assert estimate_skill_strength("excellent in python") == 1.0
    assert estimate_skill_strength("very good in python") == 1.0
    assert estimate_skill_strength("pro in python") == 1.0


def test_resume_risk_flags_inconsistent_claims():
    resume_text = """
    Python expert with 8 years in ML. Built production systems in Java and AWS.
    Skills: Python, SQL
    """
    risk = detect_resume_risk(resume_text)
    assert risk["risk_score"] >= 0.3
    assert "low_evidence" in risk["flags"] or "inflated_claims" in risk["flags"]


def test_job_score_matches_required_skills_and_c_skill():
    job_skills = ["python", "sql", "aws", "c"]
    resume_text = """
    Built Python APIs using SQL and AWS.
    Worked with C in embedded projects.
    """
    result = score_resume_against_job(job_skills, resume_text)
    assert result["score"] > 70
    assert set(result["matched_skills"]) >= {"python", "sql", "aws", "c"}
    assert all(value > 0.5 for value in result["skill_strengths"].values())


def test_extract_job_skills_handles_short_skill_names():
    extracted = extract_job_skills("Looking for C, C++, Python, AWS, Java")
    assert "c" in extracted
    assert "c++" in extracted


def test_skill_matching_avoids_false_sql_matches_and_keeps_present_skills():
    resume = "Worked on a Python data pipeline and built a SQL report system for the database team."
    assert skill_is_present(resume, "python") is True
    assert skill_is_present(resume, "sql") is True
    assert skill_is_present("Used a database for analytics and reporting tools", "sql") is False


def test_weighted_score_uses_skill_project_education_and_experience_mix():
    job_skills = ["python", "sql", "aws"]
    resume = """
    Education: B.Tech in Computer Science, CGPA 8.7; 10th: 91%, 12th: 88%.
    Experience: 2 years as a Data Engineer, building Python and SQL pipelines on AWS.
    Project: Built a real-time analytics platform using Python, SQL, and AWS for forecasting.
    """
    result = score_resume_against_job(job_skills, resume)
    assert result["score"] >= 80
    assert result["weighted_breakdown"]["skills"] > 0
    assert result["weighted_breakdown"]["project"] > 0
    assert result["weighted_breakdown"]["education"] >= 4
    assert result["weighted_breakdown"]["experience"] >= 5
