# Resume Shortlister

This project is a small resume scoring app built for quick screening and skill validation.

## What it does
- Upload PDF/DOCX resumes
- Paste a target job description
- Score the resume against required skills
- Distinguish skill strength using weighted wording such as `excellent`, `pro`, or `very good`
- Flag suspicious claims that may be inflated or weakly supported

## Run locally

```bash
cd week1/day5
pip install -e .
streamlit run main.py
```

## Scoring logic
The skill strength model gives a higher score to stronger phrasing:

- excellent = 0.95
- pro = 0.90
- very good = 0.80
- good = 0.70
- comfortable = 0.62
- beginner = 0.18

This makes it possible to compare candidates who use similar words but are describing different levels of skill.

## Lie detection approach
The app does not prove deception, but it can estimate risk by checking:
- whether specific claims are backed by evidence words such as `built`, `developed`, `deployed`, `led`
- whether a candidate mentions experience length or concrete outcomes
- whether claims look inflated relative to the supporting text

Use the risk signals as a screening aid, then review the resume manually before rejecting or accepting a candidate.
