# Resume Shortlister

[Open the live app](https://abhay1410-resume-shortlister.streamlit.app/).

Paste a job description and upload PDF, DOCX, or TXT resumes. [Groq GPT-OSS 120B](https://console.groq.com/docs/model/openai/gpt-oss-120b) compares each resume with the job description and returns the relevance score used to rank candidates. It weighs evidence of the role's duties and requirements, including transferable experience when the job allows it.

Open a candidate's **Why** panel for matched skills with source quotes, important skills with insufficient resume evidence, and a one-sentence explanation. Candidates whose files or assessments fail appear under **Unscored resumes**. The score supports human review.

## Reproduce the semantic scoring check

Paste the [Data Pipeline Operations Engineer job description](examples/semantic-fit/job-description.txt) into the live app. Upload the three synthetic profiles below in one batch, leave additional required skills blank, and select **Analyze resumes**.

| Synthetic profile | Dec 2 live score | Evidence |
| --- | ---: | --- |
| [Transferable experience](examples/semantic-fit/01-transferable-experience.txt) | 85/100 | Owned nightly ETL, fixed a broken import, and replayed missed loads. |
| [Hands-on operator](examples/semantic-fit/02-hands-on-operator.txt) | 80/100 | Diagnosed failures, replayed batches, checked totals, and wrote the runbook. |
| [Demo observer](examples/semantic-fit/03-demo-observer.txt) | 15/100 | Watched a teammate do the same work. The evidence panel flagged the lack of hands-on experience. |

The operator and observer contain the same 39 words with identical frequencies. Swapping “I” and “My teammate” changes who did the work, and the live scores differ by 65 points. In the first run, all three scored 95. The scorer now asks the model to check who performed each cited action before it assigns a score. These are observed scores from one rerun with three synthetic inputs.

The server sends the job description and numbered resume passages to Groq's `openai/gpt-oss-120b` chat completion endpoint. The app ranks by the score returned in that completion. [Groq request](https://github.com/abhay1410/AI-based-Resume-Shortlisting/blob/8cbe788acc2cda4c0b5634c19b80a74230d41e14/resume_scorer.py#L109-L128) · [Score returned to the app](https://github.com/abhay1410/AI-based-Resume-Shortlisting/blob/8cbe788acc2cda4c0b5634c19b80a74230d41e14/resume_scorer.py#L165-L166) · [Ranking](https://github.com/abhay1410/AI-based-Resume-Shortlisting/blob/8cbe788acc2cda4c0b5634c19b80a74230d41e14/main.py#L64-L72)

## Run locally

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and run these commands from the repository root.

```bash
uv sync --locked
uv run streamlit run main.py
```

Set `GROQ_API_KEY` in the server environment or in an ignored `.env` file in the repository root. Groq receives the job description and extracted resume text. Use redacted or authorized resumes.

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

The benchmark measures how many candidates appear in both top-10 lists, regardless of ordering within each list. The runner uses the app's extraction and Groq scoring functions and reports agreement only when all 40 candidates receive a valid score.

On the [December 1 scoring revision](https://github.com/abhay1410/AI-based-Resume-Shortlisting/tree/160425ba858ba8bd406de16e8d82855980122961), Groq scored all **40 profiles** and shared **7 of the top 10** with the combined human reference. The two human annotators shared **6 of their top 10** with each other. This result covers one role and one cohort.

Download the original `CareerCorpus.xlsx` from the dataset page, set `GROQ_API_KEY`, then run:

```bash
uv run --locked python benchmark.py path/to/CareerCorpus.xlsx
```

Use `--prepare-only` to verify the cohort and human reference without a Groq key.

## Deploy on Streamlit Community Cloud

Create an app from this repository with `main.py` as the entry point and Python 3.12. Community Cloud installs the locked Python dependencies and reads `packages.txt` for Tesseract. Set `GROQ_API_KEY` as a top-level value in the app's Streamlit secrets. The app uses that value server-side.

## Tests

```bash
uv run --locked pytest -q
```
