# Universal Dataset Quality Analyzer

A full-stack web application (**React + TypeScript** frontend and **Python + FastAPI** backend) that accepts tabular datasets, analyzes data quality, identifies universal and domain-specific issues, and exports downloadable reports **without ever modifying or deleting the original source records**.

## Core Workflow
1. **Upload Dataset** — Upload a CSV or Excel (`.xlsx`) file *(Version 1 scope; JSON, XML, and YAML planned as later extensions)*.
2. **Parse & Profile** — Validate file type/size, load into a normalized DataFrame, and generate column profiles and summary statistics.
3. **Universal Quality Checks** — Classify every eligible cell into **Valid**, **Invalid**, or **Missing**; detect duplicate rows and flag potential numerical outliers.
4. **Optional Domain Rules** — Apply configurable domain rules (starting with a **Retail / E-commerce** profile) and group findings by severity (`Critical`, `High`, `Medium`, `Low`).
5. **Dashboard & Reports** — View overall/column-wise metrics, charts, and row-level error tables, and export **CSV**, **Excel**, and **PDF** reports.

---

## Technology Stack

| Layer | Technologies | Purpose |
| :--- | :--- | :--- |
| **Frontend** | React, TypeScript, Tailwind CSS | Web UI, file upload, interactive dashboard |
| **Visualization & Tables** | Recharts, TanStack Table | Quality charts, dataset preview, error tables |
| **API Client** | Axios | Frontend-to-backend HTTP communication |
| **Backend API** | Python 3, FastAPI | Upload handling, analysis orchestration, JSON API |
| **Data Processing & Validation** | Pandas, NumPy, SciPy, Pandera, `openpyxl` | Parsing, profiling, statistical & schema checks |
| **Storage & Export** | SQLite, ReportLab | Analysis history and PDF/CSV/Excel exports |
| **Future Format Parsers** | `jsonschema`, `lxml`, `PyYAML` | Planned JSON, XML, and YAML support |

---

## Planned Project Structure

```text
dataset-quality-analyzer/
├── frontend/
│   └── src/
│       ├── components/
│       ├── pages/
│       ├── services/api.ts
│       ├── types/
│       └── App.tsx
├── backend/
│   ├── main.py
│   ├── modules/
│   │   ├── data_loader.py
│   │   ├── profiler.py
│   │   ├── universal_checks.py
│   │   ├── domain_rules/retail.py
│   │   ├── quality_metrics.py
│   │   └── report_generator.py
│   └── tests/
├── data/sample_dataset.csv
├── reports/
├── requirements.txt
├── README.md
└── .gitignore
```

---

## Quality Measurement & Design Rules

- **Cell Classification:** Every eligible cell is assigned to exactly one category:
  - **Valid:** Populated and conforms to the expected type/format and rules.
  - **Invalid:** Populated but violates the expected type/format or validation rule.
  - **Missing:** Empty, null, or whitespace-only *(never double-counted as a type error)*.
- **Overall & Column-Wise Percentages:**
  - `Valid % + Invalid % + Missing % = 100%` (over total eligible cells, excluding structural/non-applicable cells).
  - `Column Valid % + Column Invalid % + Column Missing % = 100%` per column.
  - `Duplicate % = Duplicate rows / Total rows × 100`.
- **No Weighted Scoring:** Universal percentages are reported separately without combining metrics into an arbitrary weighted score.
- **Outliers & Severity:** Numerical outliers are flagged as potential anomalies rather than automatically invalid values. Domain-rule findings are grouped into `Critical`, `High`, `Medium`, and `Low` severities without altering universal percentages.
- **Read-Only Guarantee:** Source datasets are never mutated or silently cleaned.

---

## Setup & Execution *(Once Modules Are Implemented)*

### Backend (FastAPI)
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn backend.main:app --reload
```

### Frontend (React + TypeScript)
```bash
cd frontend
npm install
npm run dev
```

### Tests
```bash
pytest backend/tests
```

---

## Sample Output Overview
When run on a sample retail dataset (e.g., `data/sample_dataset.csv` containing missing customer IDs, negative quantities/prices, duplicate rows, unexpected currencies, invalid order statuses, and order-total mismatches), the analyzer returns a structured JSON response containing:
- `file_info`: file metadata, row/column counts, and denominator details
- `profile`: per-column statistics and inferred types
- `universal_checks`: Valid/Invalid/Missing counts, duplicate row references, and potential anomalies
- `domain_checks`: Retail rule violations with severity (`Critical`/`High`/`Medium`/`Low`) and row references
- `quality_metrics`: overall and column-wise `Valid %`, `Invalid %`, `Missing %`, and `Duplicate %`
