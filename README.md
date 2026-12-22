# Universal Dataset Quality Analyzer

A Python-based **Universal Dataset Quality Analyzer** with a **FastAPI** backend and **React + TypeScript** frontend. It analyzes datasets from different domains, identifies data-quality issues, detects column semantics, calculates separate quality metrics, and generates detailed downloadable reports **without modifying the original dataset**.

The system is built around three core analytical engines:
- **Quality Engine** — Detects structural, type, pattern, range, consistency, and statistical issues.
- **Semantic Engine** — Identifies column meanings and requests user confirmation when unclear before applying domain-specific rules.
- **Metrics Engine** — Calculates independent quality measurements without arbitrary weighted scoring.

---

## Technologies Used

| Technology | Purpose |
| :--- | :--- |
| **Python** | Main programming language |
| **Pandas** | Dataset processing and analysis |
| **NumPy** | Numerical operations |
| **SciPy** | Statistical analysis |
| **Regular Expressions** | Pattern and format detection |
| **FastAPI** | Backend API |
| **Pydantic** | Data validation |
| **OpenPyXL** | Excel file processing |
| **React + TypeScript** | Frontend dashboard |
| **Matplotlib / Plotly** | Data visualization |

---

## How the System Works

```text
Dataset Upload (CSV / Excel)
        │
        ▼
Data Processing (Pandas DataFrame)
        │
        ▼
Data Profiling (Types, patterns, statistics, missing values)
        │
        ├──▶ Quality Engine (Detects problems)
        └──▶ Semantic Engine (Identifies meanings + user confirmation)
        │
        ▼
Metrics Engine (Calculates quality measurements)
        │
        ▼
Dashboard and Reports (Results, visualizations, and exports)
```

### Module Communication Workflow (FastAPI)
1. Frontend sends the uploaded CSV or Excel file to **FastAPI**.
2. FastAPI passes the file to the processing module.
3. The processing module converts the dataset into a **Pandas DataFrame**.
4. Profiling analyzes dataset structure, types, patterns, statistics, and missing values.
5. The **Quality Engine** and **Semantic Engine** analyze the dataset.
6. User confirmation is collected when column meaning is unclear.
7. The **Metrics Engine** calculates quality measurements.
8. FastAPI returns the structured results as JSON.
9. The **React + TypeScript** frontend displays findings, visualizations, and export options on the dashboard.

---

## Analytical Engines

### A. Quality Engine
Identifies dataset problems using reusable validation rules in Python, Pandas, NumPy, SciPy, and Regular Expressions:

| Check | Implementation |
| :--- | :--- |
| Missing values | `isna()` |
| Empty values | String checks |
| Duplicate records | `duplicated()` |
| Data types | Pandas dtype and conversion checks |
| Range validation | Minimum / maximum comparisons |
| Pattern validation | Regular expressions |
| Statistical anomalies | IQR and Z-score |
| Cross-column consistency | Custom Python conditions |

**Working process:** Receives the processed dataset → examines column types and characteristics → determines applicable validation rules → executes rules → records findings with row number, column, observed value, rule, and explanation.

### B. Semantic Engine
Distinguishes technical data types from real-world column meanings (e.g., differentiating `salary`, `price`, or `quantity` among numeric columns) using Python dictionaries, regular expressions, Pandas, and custom logic:
1. **Column name analysis** — Synonym dictionaries to identify familiar names.
2. **Value analysis** — Inspect values and recognizable patterns.
3. **Relationship analysis** — Examine relationships between columns.
4. **User confirmation** — Ask the user when a column's meaning is unclear, then apply relevant domain-specific rules once confirmed.

### C. Metrics Engine
Measures overall dataset quality using Pandas and NumPy. Metrics are **reported separately rather than combining them with arbitrary weights**:

| Metric | Calculation |
| :--- | :--- |
| **Completeness** | `Populated eligible cells / Eligible cells` |
| **Validity** | `Valid populated cells / Evaluated populated cells` |
| **Uniqueness** | `Non-duplicate records / Evaluated records` |
| **Consistency** | `Records passing logical checks / Evaluated records` |
| **Anomaly rate** | `Flagged observations / Evaluated observations` |

---

## Final Output
Users receive:
- Dataset summary and column profiles
- Missing-value and duplicate reports
- Invalid-value findings
- Anomaly warnings
- Semantic suggestions requiring confirmation
- Individual quality metrics
- Visualizations
- Downloadable **CSV**, **Excel**, and **PDF** reports

---

## Development Plan

| Phase | Work |
| :--- | :--- |
| **1** | CSV and Excel file processing |
| **2** | Dataset profiling |
| **3** | Universal quality rules |
| **4** | Semantic detection and confirmation |
| **5** | Metrics calculation |
| **6** | FastAPI integration |
| **7** | Dashboard development |
| **8** | Report generation and testing |
