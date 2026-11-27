# ⌖ CadastreAI Enterprise — Cadastral GeoAI & Autonomous Land Administration

End-to-end, production-grade platform for state/national land modernization programs
(SVAMITVA, Tamil Nilam): drone/satellite ingestion → GeoAI feature extraction → COGO
regularization → topology QA → encroachment intelligence → QR-verified Patta/Chitta deeds.

## Architecture

```
app.py                     Entry: login/RBAC gate, fabric restore, nav, dispatch
verify_service.py          Public FastAPI verification (QR deep links, /verify, /health)
ui/
  theme.py                 Luminous / Midnight design system (CSS injection)
  components.py            Defensive selectors, KPI cards, mission map, draw, RBAC guards
  pages/                   14 workspace pages (each < 500 lines)
cadastre_core/services/
  cogo.py                  Traverse, Bowditch adjustment, angular misclosure, DMS
  geo.py                   Validity repair, spatial-index topology QA, UTM metric areas,
                           encroachment detection (true m², severity triage)
  ai.py                    Heuristic GeoAI engine + true epoch-vs-epoch change detection
  rules.py                 Setback compliance, topology rule packs, WGS84 geod areas
  terrain.py               DEM synthesis, slope/aspect, hillshade, raster previews
  docs.py                  Deeds: SHA-256 chain, RSA-PSS signing, QR deep links,
                           bilingual (EN/Tamil) PDF, CSV exports
  store.py                 SQLite registry: deeds+chain, audit, queue, fabric, users
  auth.py                  PBKDF2 users & roles (viewer/surveyor/officer/admin)
  telemetry.py             Per-stage pipeline timing (data/telemetry.jsonl)
  data.py                  Topologically clean Sulur demo fabric (20 parcels, 12 structures)
tests/test_core.py         19 regression tests (pytest or direct)
Dockerfile                 Multi-stage, libgdal-dev/libgeos-dev/libproj-dev, non-root
.github/workflows/ci.yml   Lint + tests + smoke on push/PR
```

## Workspace pages

| Page | Min role | What it does |
|------|----------|--------------|
| 🛰️ Command Center | viewer | Live KPIs, pipeline w/ telemetry, mission map, audit feed |
| 🗂️ Data Ingestion | surveyor | GeoJSON/GPKG/CSV(+WKT) & GeoTIFF upload + map overlay, exports |
| 🤖 GeoAI Detection | viewer | Class summary, confidence histogram, epoch-vs-epoch change |
| ⛰️ Terrain & DEM | viewer | Shaded relief, hillshade, slope, transect, aspect |
| 📐 COGO Survey | viewer | Traverse, angular check, Bowditch adjustment, course sheet |
| 🗺️ Map Studio | surveyor | Draw parcels/structures on the map, redraw geometry |
| 🧩 Parcel Operations | surveyor | Split/merge/edit/retire with UTM recompute + audit |
| 🧪 Topology QA | viewer | Validity report, configurable rule packs, geodesy check |
| 📏 Compliance & Setbacks | viewer | Setback corridors per land use, editable rules, dispatch |
| 🔥 Encroachment Intelligence | viewer | True-m² conflicts, severity triage, officer dispatch |
| 📜 Patta / Chitta | officer | Signed, chained, QR-verified bilingual deeds |
| 🔐 Deed Verification | viewer | Token/digest/signature/chain verification, public registry |
| 👮 Officer Console | officer | Persistent queue, SLA, durable audit, user admin |
| 📈 Analytics | viewer | Live land-use mix, coverage, confidence scatter, change intel |

**Demo credentials:** `admin/Admin@123` · `officer/Officer@123` · `surveyor/Survey@123` · `viewer/View@123` — rotate in production.

## Engineering guarantees

- Python 3.10+ typing throughout; defensive selectbox index handling (`safe_index`/`pick`)
- All pairwise geometry via the GeoPandas spatial index (no O(n²) loops)
- Areas/severities in auto-detected UTM zones (true m²/ha), cross-checked against WGS84 geodesy
- **Durable SQLite registry** — deeds (RSA-PSS signed, hash-chained), audit, queue, users and the
  working fabric survive restarts; the QR resolves to the public FastAPI verification service
- Role-based access control: viewer < surveyor < officer < admin (PBKDF2, 200k iterations)
- Deterministic AI/terrain outputs (seeded), cached per geometry version; per-stage telemetry
- Pinned deps: `numpy<2`, `shapely>=2.0.4`, `geopandas>=0.14.4`, `folium>=0.17.0`,
  `streamlit-folium>=0.21.0`, `reportlab>=4.2.0`, `qrcode>=7.4.2`, `fastapi`, `cryptography`

## Run (macOS / Linux)

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m streamlit run app.py     # http://localhost:8501
```

## Test

```bash
.venv/bin/python -m pytest tests/ -q     # 12 tests
.venv/bin/python smoke_test.py           # import + pipeline smoke
```

## Services

```bash
python -m streamlit run app.py                                    # workspace  :8501
python -m uvicorn verify_service:app --port 8000                  # public verify :8000
```

## Docker

```bash
docker compose up --build    # workspace :8501 + public verification :8000 (shared registry volume)
```

> Administrative verification copies only — statutory issuance remains subject to the
> competent land authority.
