import re
from collections import OrderedDict

STOP_WORDS = {
    "the", "and", "with", "from", "into", "for", "your", "this", "that",
    "have", "has", "been", "more", "most", "experienced", "skills", "resume",
    "candidate", "work", "experience", "about", "using", "across", "level",
    "years", "year", "strong", "expertise"
}

SKILL_ALIASES = OrderedDict([
    ("c++", ["c++", "cpp", "c plus plus"]),
    ("c#", ["c#", "c sharp", "csharp"]),
    ("c", ["c"]),
    ("python", ["python", "py"]),
    ("sql", ["sql", "mysql", "postgresql", "postgres"]),
    ("aws", ["aws", "amazon web services"]),
    ("java", ["java"]),
    ("javascript", ["javascript", "js"]),
    ("typescript", ["typescript", "ts"]),
    ("react", ["react", "reactjs"]),
    ("node", ["node", "nodejs", "node.js"]),
    ("docker", ["docker"]),
    ("kubernetes", ["kubernetes", "k8s"]),
    ("machine learning", ["machine learning", "ml"]),
    ("deep learning", ["deep learning", "dl"]),
    ("nlp", ["nlp", "natural language processing"]),
    ("llm", ["llm", "large language model"]),
    ("ai", ["ai", "artificial intelligence"]),
    ("fastapi", ["fastapi"]),
    ("flask", ["flask"]),
    ("mongodb", ["mongodb"]),
    ("mysql", ["mysql"]),
    ("redis", ["redis"]),
    ("pandas", ["pandas"]),
    ("numpy", ["numpy"]),
    ("tableau", ["tableau"]),
    ("power bi", ["power bi", "powerbi"]),
    ("go", ["go", "golang"]),
    ("rust", ["rust"]),
    ("spark", ["spark"]),
    ("git", ["git"]),
    ("linux", ["linux"]),
    ("bash", ["bash", "shell scripting"]),
    ("azure", ["azure"]),
    ("gcp", ["gcp", "google cloud"]),
    ("tensorflow", ["tensorflow"]),
    ("pytorch", ["pytorch"]),
    ("scikit-learn", ["scikit-learn", "sklearn"]),
    ("excel", ["excel"]),
    ("api", ["api", "rest api", "restful api"]),
    ("system design", ["system design", "system-design"]),
    ("communication", ["communication", "verbal communication"]),
    ("problem solving", ["problem solving", "problem-solving"]),
])

EVIDENCE_WORDS = {
    "built", "developed", "implemented", "designed", "deployed", "led", "managed",
    "optimized", "created", "shipped", "delivered", "integrated", "engineered",
    "automated", "worked", "maintained", "architected", "launched"
}

__all__ = [
    "SKILL_ALIASES",
    "detect_resume_risk",
    "estimate_skill_strength",
    "extract_job_skills",
    "score_resume_against_job",
]


def normalize_skill(value: str) -> str:
    if not value:
        return ""
    text = str(value).lower().strip()
    text = text.replace("&", " and ")
    text = re.sub(r"[^a-z0-9+.#\s/-]", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def _alias_matches(text: str, alias: str) -> bool:
    alias_norm = normalize_skill(alias)
    if not alias_norm:
        return False
    if alias_norm == "c":
        pattern = r"(?<![a-z0-9])c(?![a-z0-9])"
    else:
        pattern = r"(?<![a-z0-9])" + re.escape(alias_norm) + r"(?![a-z0-9])"
    return bool(re.search(pattern, text))


def skill_is_present(text: str, skill_name: str) -> bool:
    normalized_text = normalize_skill(text)
    normalized_skill = normalize_skill(skill_name)
    if not normalized_skill:
        return False

    aliases = [normalize_skill(item) for item in SKILL_ALIASES.get(skill_name, [skill_name])]
    for alias in aliases:
        if _alias_matches(normalized_text, alias):
            return True

    if normalized_skill in {"c++", "c#"}:
        return _alias_matches(normalized_text, normalized_skill)

    return False


def estimate_skill_strength(text: str) -> float:
    if not text or not str(text).strip():
        return 0.0

    text_norm = normalize_skill(text)
    for skill_name, aliases in SKILL_ALIASES.items():
        for alias in aliases:
            if _alias_matches(text_norm, alias):
                return 1.0
    return 0.0


def extract_job_skills(job_description: str) -> list[str]:
    if not job_description:
        return []

    text = normalize_skill(job_description)
    found = []
    for skill_name, aliases in SKILL_ALIASES.items():
        for alias in aliases:
            if _alias_matches(text, alias):
                if skill_name not in found:
                    found.append(skill_name)
                    break

    if found:
        return found

    tokens = [
        token for token in re.findall(r"[a-z0-9+.#/-]+", text)
        if token not in STOP_WORDS and len(token) > 1
    ]
    unique_tokens = []
    for token in tokens:
        if token not in unique_tokens:
            unique_tokens.append(token)
    return unique_tokens[:10]


def _evidence_score_for_skill(skill: str, sentence: str) -> float:
    if not skill_is_present(sentence, skill):
        return 0.0
    return 1.0


def _education_score_from_resume(resume_text: str) -> float:
    text = normalize_skill(resume_text or "")
    values = []

    cgpa_match = re.search(r"\b(?:cgpa|gpa)\s*[:=]?\s*(\d+(?:\.\d+)?)\b", text)
    if cgpa_match:
        cgpa = float(cgpa_match.group(1))
        if cgpa > 0:
            cgpa_pct = min(100.0, cgpa * 10.0)
            values.append(cgpa_pct)

    for label in ["10th", "10th standard", "ssc", "class 10", "12th", "12th standard", "hsc", "class 12"]:
        label_norm = normalize_skill(label)
        pattern = rf"\b{re.escape(label_norm)}\s*[:=]?\s*(\d+(?:\.\d+)?)\s*%?\b"
        match = re.search(pattern, text)
        if match:
            percent = float(match.group(1))
            values.append(percent)

    if not values:
        return 0.0

    qualifying = [value for value in values if value >= 75]
    if not qualifying:
        return 0.0

    normalized = [min(10.0, (value / 100.0) * 10.0) for value in qualifying]
    return round(min(10.0, sum(normalized) / len(normalized)), 2)


def _experience_score_from_resume(resume_text: str, matched_skills: list[str]) -> float:
    sentences = re.split(r"(?<=[.!?])\s+|\n+", (resume_text or ""))
    experience_markers = [
        "experience", "worked", "worked as", "intern", "internship", "engineer", "developer",
        "analyst", "specialist", "professional", "role"
    ]
    relevant_sentences = []
    for sentence in sentences:
        sentence_norm = normalize_skill(sentence)
        if not sentence_norm:
            continue
        has_marker = any(re.search(rf"\b{re.escape(normalize_skill(marker))}\b", sentence_norm) for marker in experience_markers)
        has_skill = any(skill in sentence_norm for skill in [normalize_skill(skill) for skill in matched_skills])
        if has_marker and has_skill:
            relevant_sentences.append(sentence)

    if not relevant_sentences:
        return 0.0

    year_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:\+)?\s*(?:year|years|yr|yrs)", normalize_skill(resume_text or ""))
    if year_match:
        years = float(year_match.group(1))
        return round(min(10.0, 5.0 + years * 2.0), 2)
    return 10.0


def _project_score_from_resume(resume_text: str, matched_skills: list[str]) -> float:
    sentences = re.split(r"(?<=[.!?])\s+|\n+", (resume_text or ""))
    project_markers = [
        "project", "projects", "built", "developed", "implemented", "created", "designed",
        "engineered", "deployed", "launched", "integrated", "automated"
    ]
    relevant_project_sentences = []
    normalized_matched = [normalize_skill(skill) for skill in matched_skills]
    for sentence in sentences:
        sentence_norm = normalize_skill(sentence)
        if not sentence_norm:
            continue
        has_marker = any(re.search(rf"\b{re.escape(normalize_skill(marker))}\b", sentence_norm) for marker in project_markers)
        has_skill = any(skill in sentence_norm for skill in normalized_matched)
        if has_marker and has_skill:
            relevant_project_sentences.append(sentence)

    if not relevant_project_sentences:
        return 0.0

    matched_project_skills = []
    for skill in matched_skills:
        skill_norm = normalize_skill(skill)
        for sentence in relevant_project_sentences:
            if skill_norm in normalize_skill(sentence):
                matched_project_skills.append(skill)
                break

    score = 10.0 + (5.0 * min(len(matched_project_skills), 4))
    if len(relevant_project_sentences) > 1:
        score += 5.0
    return round(min(30.0, score), 2)


def score_resume_against_job(job_skills: list[str], resume_text: str) -> dict:
    job_skills = [skill for skill in (job_skills or []) if skill and str(skill).strip()]
    if not job_skills:
        job_skills = extract_job_skills(resume_text or "")

    if not job_skills:
        return {
            "score": 0.0,
            "matched_skills": [],
            "missing_skills": [],
            "skill_strengths": {},
            "weighted_breakdown": {"skills": 0.0, "project": 0.0, "education": 0.0, "experience": 0.0},
            "summary": "No relevant skills were detected in the resume or job description."
        }

    resume_sentences = re.split(r"(?<=[.!?])\s+|\n+", (resume_text or ""))
    matched = []
    missing = []
    strengths = {}

    for skill in job_skills:
        skill_score = 0.0
        for sentence in resume_sentences:
            sentence_score = _evidence_score_for_skill(skill, sentence)
            if sentence_score > skill_score:
                skill_score = sentence_score

        if skill_score > 0.5:
            matched.append(skill)
            strengths[skill] = round(skill_score, 2)
        else:
            missing.append(skill)

    skill_component = (len(matched) / max(len(job_skills), 1)) * 50.0
    project_component = _project_score_from_resume(resume_text, matched)
    education_component = _education_score_from_resume(resume_text)
    experience_component = _experience_score_from_resume(resume_text, matched)
    total_score = min(100.0, round(skill_component + project_component + education_component + experience_component, 2))

    if not matched:
        summary = "The candidate does not clearly show the required skills in the document."
    elif total_score >= 85:
        summary = "Excellent fit: the candidate strongly matches the required skills and has solid project, education, and experience evidence."
    elif total_score >= 70:
        summary = "Strong fit: the candidate matches the role well, with good projects and relevant background evidence."
    elif total_score >= 55:
        summary = "Moderate fit: the candidate has relevant overlap but still needs stronger proof in projects or experience."
    elif total_score >= 40:
        summary = "Partial fit: the candidate shows some relevant skills but the overall role match is limited."
    else:
        summary = "Weak fit: the candidate has limited alignment with the role and would need stronger evidence in skills, projects, or experience."

    return {
        "score": total_score,
        "matched_skills": matched,
        "missing_skills": missing,
        "skill_strengths": strengths,
        "weighted_breakdown": {
            "skills": round(skill_component, 2),
            "project": round(project_component, 2),
            "education": round(education_component, 2),
            "experience": round(experience_component, 2),
        },
        "summary": summary,
    }


def detect_resume_risk(resume_text: str) -> dict:
    if not resume_text or not str(resume_text).strip():
        return {
            "risk_score": 1.0,
            "flags": ["low_evidence"],
            "summary": "No resume content was provided, so the evidence level is too low to trust the claim."
        }

    normalized = normalize_skill(resume_text)
    flags = []
    risk = 0.0

    evidence_hits = sum(1 for word in EVIDENCE_WORDS if re.search(rf"\b{re.escape(word)}\b", normalized))
    if evidence_hits < 2:
        flags.append("low_evidence")
        risk += 0.35

    if re.search(r"\b(expert|pro|excellent|very good|very good at|advanced)\b", normalized):
        if not re.search(r"\b\d+\s*(year|years|yrs|yr)\b", normalized):
            flags.append("inflated_claims")
            risk += 0.25

    has_skill_keyword = any(skill for skill, aliases in SKILL_ALIASES.items() if skill in normalized or any(alias in normalized for alias in aliases))
    if not has_skill_keyword:
        flags.append("low_evidence")
        risk += 0.2

    if not re.search(r"\b(project|experience|worked|intern|role|education|skills)\b", normalized):
        flags.append("low_evidence")
        risk += 0.2

    flags = list(dict.fromkeys(flags))
    risk = min(1.0, round(risk, 2))

    if not flags:
        summary = "The resume looks internally consistent and provides enough evidence for major claims."
    elif risk >= 0.7:
        summary = "High risk: the resume contains strong claims without enough supporting proof and should be reviewed manually."
    elif risk >= 0.4:
        summary = "Medium risk: some skill claims look stronger than the supporting evidence and may need a manual check."
    else:
        summary = "Low risk: the resume is reasonably supported, though some claims could still be verified for extra confidence."

    return {
        "risk_score": risk,
        "flags": flags,
        "summary": summary,
    }
