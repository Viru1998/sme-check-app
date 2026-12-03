# SME Check

[![Live app](https://img.shields.io/badge/live-sme--check.streamlit.app-FF4B4B?logo=streamlit&logoColor=white)](https://sme-check.streamlit.app)
[![CI](https://github.com/Viru1998/sme-check-app/actions/workflows/ci.yml/badge.svg)](https://github.com/Viru1998/sme-check-app/actions/workflows/ci.yml)

**A cybersecurity self-assessment tool for Irish small and medium enterprises, based on NIST CSF 2.0 and empirical threat evidence.**

An SME owner or advisor fills a ten-minute assessment describing their existing security controls; the app returns their coverage score, a personalised list of priority gaps, and (in v1.0) a NIS2 / DORA alignment report as a downloadable PDF.

**Try it now: <https://sme-check.streamlit.app>**. No sign-up needed.

Built on the [csf-sme-coverage](https://github.com/Viru1998/csf-sme-coverage) analytical pipeline.

---

## Status: v0.5 in progress

The app is live with real threat-weighted scoring and a 36-question assessment. The PDF export is the last v0.5 item.

### Shipped

| Milestone | Version | Notes |
|---|---|---|
| Deployed publicly | ✅ Live | Streamlit Community Cloud → [sme-check.streamlit.app](https://sme-check.streamlit.app), redeploys on every push to `main` |
| Streamlit skeleton runnable end-to-end | ✅ v0.1 | Form UI, YAML-loaded questions |
| Real scoring against `csf_sme_coverage` | ✅ v0.5 | Any-tick coverage weighted by a pinned snapshot of `combined_priority.csv` |
| Question set extended to 36 | ✅ v0.5 | 16 new questions across 9 Subcategories |

### Planned

| Milestone | Version | Notes |
|---|---|---|
| PDF report export | ⬜ v0.5 | WeasyPrint + Jinja2 |
| NIS2 / DORA article-level view | ⬜ v0.7 | Reorganise gap list by regulatory obligation |
| User accounts + saved scans | ⬜ v1.0 | Flask-Login + SQLite. The Flask migration replaces the Streamlit Cloud deployment |

---

## Quick start (local)

```bash
git clone https://github.com/Viru1998/sme-check-app.git
cd sme-check-app

# Create a fresh environment (conda or venv - either works)
python -m venv .venv
.venv\Scripts\activate            # Windows
# source .venv/bin/activate       # macOS/Linux

pip install -r requirements.txt       # or requirements-dev.txt for pytest + black

streamlit run app.py
```

The app will open at <http://localhost:8501>. Complete the assessment, click **Get my assessment**, and you'll see your threat-weighted coverage and your top priority gaps.

Run the tests with `pytest`.

---

## Deploy free on Streamlit Cloud

1. Push this repo to GitHub (you're reading it there now).
2. Go to <https://share.streamlit.io> and sign in with your GitHub account.
3. Click **New app**, select this repo, main file `app.py`, and deploy.
4. Your app is live at `https://<your-username>-sme-check-app.streamlit.app` in about 2 minutes.

No credit card, no server management. Streamlit Cloud auto-redeploys on every git push.

---

## Repository layout

```
sme-check-app/
├── app.py                Streamlit entry point and UI
├── scoring.py            Any-tick, threat-weighted scoring
├── ordering.py           Sector-based question ordering
├── api/                  FastAPI + SQLAlchemy API (see "API" below)
├── alembic/              Database migrations for the API
├── data/
│   ├── questions.yml     36-question assessment
│   ├── combined_priority.csv   Priority scores from csf-sme-coverage (pinned snapshot)
│   └── PROVENANCE.md     Source commit of the CSV snapshot
├── tests/                pytest tests for the app
├── tests_api/            pytest tests for the API and migrations
├── requirements.txt      Runtime dependencies
├── requirements-api.txt  API dependencies
├── requirements-dev.txt  Adds pytest, httpx and black
├── LICENSE               MIT
└── README.md             This file
```

---

## Question set

The initial set has 20 questions covering 13 CSF Subcategories drawn from the underlying research, including `PR.IR-01` (network protection), `PR.AA-05` (least privilege), `DE.CM-09` (endpoint monitoring), `PR.DS-11` (backups), `GV.PO-01` (policy), `RS.MA-01` (incident response) and `PR.AT-01` (training).

Each question is mapped to its CSF Subcategory in [`data/questions.yml`](data/questions.yml). Adding a new question is a two-line YAML edit — no code change required. The Subcategory must exist in `data/combined_priority.csv`; `pytest` checks this.

### How coverage is scored

Coverage is scored per CSF Subcategory using any-tick semantics: a Subcategory counts as covered if any of its underlying questions is ticked. This means an SME with MFA on email but not on admin accounts will show `PR.AA-05` as covered. Real-world posture is more granular than this MVP can capture. Treat every covered Subcategory as "partially addressed" rather than "complete".

The headline figure weights each Subcategory by its `combined_score` (Verizon 2026 DBIR threat weight × MTU/NCSC 2025 Irish adoption gap). Some Subcategories score 0 because the source data lacks one of those two figures, not because they don't matter. The plain Subcategory count is shown alongside for that reason.

---

## API

A FastAPI + SQLAlchemy API that scores an assessment, saves it, and returns it later. It uses the same scoring code as the Streamlit app (`scoring.py` and the pinned `combined_priority.csv`), so the same answers always give the same score. The live Streamlit app doesn't use the API yet and still stores nothing.

| Endpoint | What it does |
|---|---|
| `POST /assessments` | Validates the answers, scores them, and saves the assessment and its answers in one transaction. Returns **201**. Unknown question IDs or empty answers return **422**. |
| `GET /assessments/{id}` | Returns a saved assessment, or **404**. Gaps are recomputed from the stored answers each time, not stored. |

Each saved assessment records a `data_version`: a hash of `questions.yml` and `combined_priority.csv`. A stored score can therefore be traced to the data that produced it after either file is refreshed.

**Example request:**

```bash
curl -X POST http://127.0.0.1:8000/assessments \
  -H "Content-Type: application/json" \
  -d '{"sector": "retail", "answers": {"mfa_email": true, "backups_offline": true, "network_segmentation": false}}'
```

**Response** (`201 Created`; 34 gaps, the first two shown):

```json
{
  "id": 1,
  "created_at": "2026-12-03T12:05:05Z",
  "sector": "retail",
  "score": 31.848830886351276,
  "data_version": "q044064fa-pe9547c7e",
  "gaps": [
    {
      "question_id": "network_segmentation",
      "text": "Guest Wi-Fi and business Wi-Fi are on separate networks.",
      "subcategory": "PR.IR-01",
      "weight": 2.0368,
      "subcategory_covered": false
    },
    {
      "question_id": "vpn_remote",
      "text": "Remote workers connect via VPN or a zero-trust access solution.",
      "subcategory": "PR.IR-01",
      "weight": 2.0368,
      "subcategory_covered": false
    }
  ]
}
```

`score` is the threat-weighted coverage from 0 to 100, the same headline as the app. `gaps` lists every unanswered or "no" question, highest `weight` (the Subcategory's `combined_score`) first. Because scoring is any-tick, `subcategory_covered` marks unticked questions whose Subcategory is already covered by another ticked question.

`GET /assessments/1` returns the same body. `GET /assessments/42` returns `404 {"detail": "Assessment 42 not found"}`.

### Run it

From the repo root:

```bash
pip install -r requirements-api.txt -r requirements-dev.txt

alembic upgrade head            # create or update the tables (the API doesn't create them)
uvicorn api.main:app --reload
```

Interactive docs are at <http://127.0.0.1:8000/docs>. The database defaults to a local SQLite file, `sme_check.db` (gitignored); set `DATABASE_URL` to use another.

![SME Check API interactive docs at /docs](docs/images/api-docs.jpg)

### Test it

```bash
pytest tests_api -v
```

The API tests use an in-memory SQLite database per test. `tests_api/test_migrations.py` runs the real Alembic migrations and fails if they don't match the models. CI runs these as a separate job.

### How I reviewed the AI's code

The API was written with an AI coding assistant. I reviewed it as follows:

- **Checked it reuses the real scoring.** I compared the API's score with `scoring.score_assessment` for no, some and all answers, and checked every gap weight against `combined_score` in the CSV. No weights were invented.
- **Probed the error paths and transactions.** I confirmed 201, 404 and 422. Unknown question IDs were accepted at first, so I changed them to return 422 listing the bad IDs. Counting commits showed one per POST, and that rejected or failing requests save nothing.
- **Fixed problems the review found.** SQLite drops time zones, so timestamps came back without UTC; I added a fix. A stored score could disagree with recomputed gaps after a data refresh; I added `data_version`. Creating tables at startup would clash with Alembic; I removed it.
- **Didn't trust the generated migration.** Alembic wrote the timestamp default as SQLite-only text, so I replaced it with `func.now()`. I ran upgrade → downgrade → upgrade, and `alembic check` confirmed the schema matches the models.
- **Deliberately broke the code to prove the tests catch it.** Reversing the gap sort made the sort test fail. Adding a model column without a migration made the migration test fail. Each time, I restored the code and the suite passed again.

---

## Roadmap

Contributions (once v1.0 is out) welcome. Priorities in rough order:

- WeasyPrint PDF report with a branded template (v0.5)
- Sector-specific question sets for the 11 MTU/NCSC 2025 sectors (v0.7)
- NIS2 / DORA article-level alignment view (v0.7)
- Multi-language support: English + Irish Gaeilge (v1.1)

---

## Citation

If you use this tool or the underlying methodology in academic work, please cite:

> Gawde, V.A. (2026). *Measuring the Threat-Informed Effectiveness of NIST CSF 2.0 for SMEs Using MITRE ATT&CK and Empirical Incident Data.* MSc Practicum, School of Computing, National College of Ireland.

---

## Licence

MIT. See [`LICENSE`](LICENSE).

Data files remain the property of their respective publishers (NIST, MITRE, CTID, Verizon, ENISA, MTU, NCSC Ireland) and are used under fair-use for academic reproducibility.

---

## Author

**Viraj Ananda Gawde**
[GitHub: @Viru1998](https://github.com/Viru1998)
