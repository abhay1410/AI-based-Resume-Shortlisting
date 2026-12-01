# Resume Shortlister

Paste a job description and upload PDF, DOCX, or TXT resumes. [Groq GPT-OSS 120B](https://console.groq.com/docs/model/openai/gpt-oss-120b) compares each resume with the job description and returns the relevance score used to rank candidates. It weighs evidence of the role's duties and requirements, including transferable experience when the job allows it.

Open a candidate's **Why** panel for matched skills with source quotes, important skills with insufficient resume evidence, and a one-sentence explanation. Candidates whose files or assessments fail appear under **Unscored resumes**. The score supports human review.

## Run locally

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and run these commands from the repository root.

```bash
uv sync --locked
uv run streamlit run main.py
```

Enter your Groq API key in the sidebar, or set `GROQ_API_KEY` in an ignored `.env` file. Groq receives the job description and extracted resume text. Use redacted or authorized resumes.

For scanned PDFs, install [Tesseract with English language data](https://tesseract-ocr.github.io/tessdoc/Installation.html) and make `tesseract` available on `PATH`. The app reads common two-column layouts by column, uses OCR on scanned or garbled PDF pages, and repairs common encoding issues in extracted text and TXT uploads. English OCR can miss words in low-resolution scans.

### Scanned PDF before and after

The image-only test fixture contains three lines. Ordinary PDF text extraction returns an empty string. The app runs OCR on page 1 and recovers:

```text
Data Analyst
Built reporting dashboards with Python
Validated monthly revenue totals
```

## Shortlist benchmark

The benchmark uses 40 anonymized, published profiles from the Research Assistant category of [CareerCorpus v1](https://data.mendeley.com/datasets/wzzwn37gmd/1) ([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)). The cohort is source IDs 1–40. The job description in [benchmark.py](benchmark.py) describes an entry-level academic research assistant. The human reference ranks the same candidates by the mean of two independent, published expert annotations. Those annotations assess the broader occupational category. Candidate ID breaks ties for both rankings.

The benchmark measures how many candidates appear in both top-10 lists, regardless of ordering within each list. It uses the same extraction and Groq scoring functions as the app. It reports model agreement only when all 40 candidates receive a valid score.

The two published human shortlists agreed on **6 of their top 10**. The Groq comparison is pending a complete live run.

Download the original `CareerCorpus.xlsx` from the dataset page, set `GROQ_API_KEY`, then run:

```bash
uv run --locked python benchmark.py path/to/CareerCorpus.xlsx
```

Use `--prepare-only` to verify the cohort and human reference without a Groq key.

## Deploy on Streamlit Community Cloud

Create an app from this repository with `main.py` as the entry point and Python 3.12. Community Cloud installs the locked Python dependencies and reads `packages.txt` for Tesseract. The sidebar accepts an individual Groq key when the host has no `GROQ_API_KEY` configured. On a trusted deployment, you can set the key in the host's secrets.

## Tests

```bash
uv run --locked pytest -q
```
