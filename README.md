# CadastreAI

A Smart India Hackathon (SIH) project for automating rural land boundary mapping, geometry checks, and QR-verified digital property records from drone survey data.

## Why I built this

In rural land mapping programs like SVAMITVA, drone orthophotos still require a lot of manual CAD tracing and checking. Small mistakes like overlapping plot boundaries, missing gaps, or jagged vertices cause delays and land disputes later on.

I built CadastreAI as a working prototype to take parcel and building data, clean up the geometry automatically, check for overlaps or encroachments, compute 3D terrain-adjusted areas, and generate tamper-evident Patta/Chitta PDFs that anyone can verify with a QR code.

---

## Main Features

- **COGO Boundary Cleanup**: Uses Bowditch traverse adjustment and Douglas-Peucker simplification to clean noisy polygons and snap corners cleanly.
- **Topology & Encroachment Checks**: Uses Shapely and GeoPandas spatial indexing (`STRtree`) to flag invalid geometries, overlaps, gaps, and building encroachments (with area in m²).
- **3D Terrain Area**: Generates slope, aspect, and hillshade views from DEM grids to compare flat 2D area vs. 3D surface area on sloped land.
- **Signed Bilingual Deeds + QR Check**: Generates English/Tamil PDF property records (`ReportLab` + `NotoSansTamil`) backed by a SQLite hash chain (`SHA-256`), `RSA-PSS` signatures, and a public FastAPI `/verify` page for scanning QR codes.
- **Role-Based Demo Access**: Separate permissions for `viewer`, `surveyor`, `officer`, and `admin` using PBKDF2 password hashing.
- **Bhu-Mitra AI Copilot**: A built-in assistant for querying the active parcel fabric and survey concepts (supports OpenAI-compatible/Experiential Labs API via `.env`, or works offline with built-in responses).
- **Two UI Options**: A full 9-page Streamlit workspace (`app.py`), plus a separate FastAPI + Next.js dashboard prototype (`api/` and `frontend/`).

---

## Tech Stack

- **Language & GIS**: Python 3.11, GeoPandas, Shapely, PyProj, Fiona, Rasterio, NumPy, Pandas
- **Web App & Maps**: Streamlit, Folium (`streamlit-folium`), FastAPI, Uvicorn
- **Documents & Security**: ReportLab, `qrcode`, Pillow, `cryptography` (RSA-PSS + SHA-256), SQLite
- **Frontend Prototype (optional)**: Next.js, React, Tailwind CSS, MapLibre GL, GSAP
- **Testing & CI**: `pytest`, GitHub Actions, Docker

---

## Project Structure

```text
.
├── app.py                   # Main Streamlit entry point (login + navigation)
├── verify_service.py        # FastAPI service for scanning/verifying deed QR codes
├── cadastre_core/
│   └── services/            # Core logic: cogo, geo, ai, rules, terrain, docs, store, auth, copilot
├── ui/
│   ├── pages/               # 9 Streamlit workspace tabs (Dashboard, COGO, Topology, Records, etc.)
│   ├── components.py        # Shared maps, cards, and UI helpers
│   ├── theme.py             # Styling and layout CSS
│   └── i18n.py              # English / Tamil UI labels
├── api/                     # FastAPI REST endpoints for the Next.js prototype
├── frontend/                # Next.js + MapLibre web dashboard prototype
├── fonts/                   # NotoSansTamil font used for bilingual PDF generation
├── tests/                   # Unit & integration tests (46 tests)
├── smoke_test.py            # Quick pipeline & import check
├── Dockerfile
└── docker-compose.yml
```

### Streamlit Workspaces (`ui/pages/`)

| Workspace | Role Needed | What it does |
|---|---|---|
| Command Center | `viewer` | Overview metrics, pipeline run, mission map, and audit feed |
| Bhu-Mitra AI Copilot | `viewer` | Q&A assistant grounded on the current parcel data |
| Data Ingestion | `surveyor` | Upload GeoJSON / GeoTIFF / CSV files and export data |
| GeoAI Detection | `viewer` | Feature breakdown, confidence chart, and change check |
| Map Studio & Parcels | `surveyor` | Draw/edit parcels and run split or merge actions |
| Survey & COGO | `viewer` | Traverse checks, Bowditch balancing, and angle math |
| Topology & Compliance | `viewer` | Overlap/gap checks, setback rules, and encroachment table |
| Terrain & DEM | `viewer` | Elevation, slope, aspect, and 2D vs. 3D area comparison |
| Records & Deeds | `officer` | Issue signed Patta/Chitta PDFs and verify deed hashes |

---

## How to Run Locally

### 1. Clone and set up Python

```bash
git clone https://github.com/Krish0579/Cadastre_AI.git
cd Cadastre_AI

python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

*(Optional)* If you want cloud LLM answers in the AI Copilot, create a `.env` file locally (it is gitignored):

```env
EXPLABS_API_KEY=your_api_key_here
```

### 2. Run the Streamlit app

```bash
streamlit run app.py
```

Open `http://localhost:8501` in your browser.

### 3. Run the QR verification service (optional)

In a second terminal (with `.venv` activated):

```bash
uvicorn verify_service:app --host 0.0.0.0 --port 8000
```

Deed QR links resolve to `http://localhost:8000/verify?token=...`.

### 4. Run the Next.js + FastAPI prototype (optional)

```bash
cd frontend
npm install
cd ..
./start.sh
```

This starts FastAPI on port `8000` and Next.js on port `3000`.

---

## Running Tests

```bash
.venv/bin/python -m pytest tests/ -q
.venv/bin/python smoke_test.py
```

---

## Running with Docker

```bash
docker compose up --build
```

This starts the Streamlit app on port `8501` and the verification service on port `8000`.

---

## Demo Login Accounts

| Role | Username | Password |
|---|---|---|
| Admin | `admin` | `Admin@123` |
| Officer | `officer` | `Officer@123` |
| Surveyor | `surveyor` | `Survey@123` |
| Viewer | `viewer` | `View@123` |

---

## Note

This is a student prototype built for learning and hackathon demonstration. The generated deeds and verification outputs are for demo/reference purposes only and are not official legal documents.
