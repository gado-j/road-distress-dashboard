# Road Distress Dashboard

A FastAPI application for uploading road images, detecting pavement distress, and reviewing saved results. The responsive dashboard works on laptops and phones. This repository distributes source code; it is not yet a hosted service.

**Current model:** The dashboard uses the four-checkpoint YOLO11s/YOLO26n/YOLO26s/YOLO26m weighted boxes fusion service. It detects alligator crack, longitudinal crack, transverse crack, and pothole. The earlier six-class YOLO11s and SegFormer services remain in the repository for prior results and research. See [ensemble setup](YOLO11s_Pavement/ENSEMBLE_SETUP.md) for checkpoint names, hashes, and inference settings.

Already configured? Use the [short daily run guide](QUICK_START.md).

The upload page now checks model readiness before upload. For a restricted hosted demonstration, see the [deployment plan](DEPLOYMENT.md); local development remains the default.

## Current workflow

Upload an image → save its original in private Supabase Storage → create a queued analysis run → send the image to the local YOLO API → save bounding boxes, labels and confidence in Supabase Postgres → show the result in Recent inspections, image details and charts. Failed analysis retains the original and can be retried. Older SegFormer results remain readable; reanalysis creates a new YOLO run.

The **Reports** page filters completed analyses by completion date in Central Time. It opens a printable report with each image's latest saved result, original, and annotated model output. Use the browser's **Save as PDF** print destination to export it.
The same date controls offer detection comparison downloads in CSV and JSON. They include the latest completed detection run per image, original filename and SHA-256, checkpoint SHA-256, inference settings, and one row per detection with confidence and original-image `xyxy` coordinates. An image with zero detections still has one row with `detection_count=0`. The export is for matching the dashboard against a direct model run; it is not an accuracy score.

Features include searchable inspections, original-image previews, a saved detection-box preview, upload counts by month/quarter/year, and a cracking-label donut with Central Time filters. Upload accepts multiple direct images or a ZIP archive; non-image and invalid entries are skipped, while valid images follow the usual analysis pipeline. The donut keeps TxDOT's four flexible-pavement patterns distinct from broader model labels such as **Crack** and **Linear crack**.

## Requirements

- Python 3.12, Git and internet access for dependencies and Supabase. The current environments were tested on macOS. The ensemble runs on CPU, including on an ARM-based host, but dependency installation and memory use must be checked there.
- A Supabase project with the [seven application tables](transportation_dashboard/supabase/schema.sql) and two private Storage buckets.
- Four supplied checkpoints at `YOLO11s_Pavement/weights/ensemble/yolo11s.pt`, `yolo26n.pt`, `yolo26s.pt`, and `yolo26m.pt`. Weights are **not in this repository**; obtain them from the project team. The model API checks the four-class mapping at startup.
- Two terminals: one for the model API on `127.0.0.1:8020`, one for the dashboard on `127.0.0.1:8010`. Both run in separate Python environments.

## First-time setup

Clone the repository:

```bash
git clone https://github.com/gado-j/road-distress-dashboard.git
cd road-distress-dashboard
```

Create the model environment from the repository root:

```bash
cd YOLO11s_Pavement
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

The model requirements include `ensemble-boxes`. Place the four compatible checkpoint files in `weights/ensemble/` with the exact names above. Verify their SHA-256 hashes against [ensemble setup](YOLO11s_Pavement/ENSEMBLE_SETUP.md). The model lockfile records an earlier tested macOS environment and may not include the ensemble dependency. On Windows PowerShell, create the environment with `py -3.12 -m venv .venv` and activate with `.\.venv\Scripts\Activate.ps1`.

Create the dashboard environment in a second terminal:

```bash
cd transportation_dashboard
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-lock.txt
```

Model packages belong in the YOLO environment; the dashboard environment only needs its own lockfile.

### Supabase setup

For a **new, empty** Supabase project, run [`transportation_dashboard/supabase/schema.sql`](transportation_dashboard/supabase/schema.sql) once in the SQL editor. Do not rerun it in an existing configured database. Create two **private** buckets named `inspection-media` and `analysis-artifacts`. The existing team's project is already configured; a teammate who has access to that project should use its own backend credentials rather than rerun the schema.

Inside `transportation_dashboard`, copy `.env.example` to `.env.local` with `cp .env.example .env.local`, then set your own project URL and backend secret:

```ini
SUPABASE_URL=https://YOUR-PROJECT-REF.supabase.co
SUPABASE_SECRET_KEY=YOUR_BACKEND_SECRET
SUPABASE_PUBLISHABLE_KEY=YOUR_PUBLISHABLE_KEY
SUPABASE_MEDIA_BUCKET=inspection-media
SUPABASE_ARTIFACTS_BUCKET=analysis-artifacts
MODEL_API_URL=http://127.0.0.1:8020
ROAD_MODEL_NAME=Pavement WBF Ensemble
```

Keep `.env.local` on the backend and out of Git and screenshots. See the [database notes](transportation_dashboard/supabase/README.md). The existing Supabase project requires **no new migration** for YOLO or login. For login, set `SUPABASE_PUBLISHABLE_KEY` and `APP_AUTH_ENABLED=1`, disable public sign-up in Supabase Authentication settings, and create each account under Authentication → Users. They sign in at `/login`; no password belongs in the code or `.env.local`. See [team sign-in setup](transportation_dashboard/LOGIN_SETUP.md).

## Run

In the YOLO folder with its environment active:

```bash
python -m uvicorn ensemble_api:app --host 127.0.0.1 --port 8020
```

In the dashboard folder with its environment active:

```bash
python -m uvicorn app:app --host 127.0.0.1 --port 8010
```

Wait for both terminals to say `Application startup complete`. Check http://127.0.0.1:8020/health for four loaded model hashes and http://127.0.0.1:8010/api/health for database/storage health. Open http://127.0.0.1:8010/; when login is enabled, sign in with a Supabase Auth account. The dashboard API is at `/docs`, and the model API at http://127.0.0.1:8020/docs. The model API's `/` returning Not Found is expected. Keep both servers running; stop each with Ctrl+C. If an older model server occupies port 8020, stop it first. Run only one dashboard worker because its analysis queue is local to the process. Keep both local services bound to `127.0.0.1`.

## Use and interpretation

Choose **Upload images**, select up to ten JPEG/PNG/WebP files or one ZIP of up to 50 candidate images, and click **Upload & analyze**. Each file can be at most 20 MiB; the ZIP can be at most 100 MiB with 200 MiB total uncompressed contents. Non-image entries are skipped. Analysis accepts at most 4 million pixels per image. New images are queued automatically. Open **Recent inspections** to see status and the saved result. If analysis fails, click **Retry analysis** in the image details. Older records can be reanalyzed with the active model from the same details.

To export results, open **Reports**, select the analysis completion date range, open the report, then choose **Print / Save as PDF**. The report includes originals, annotated detections, and model labels. The CSV/JSON detection comparison exports include boxes, scores, settings, and hashes for reproducibility.

The current ensemble uses inference size 640, per-model confidence threshold 0.001, NMS IoU 0.70, WBF IoU 0.55, and displays fused detections scoring at least 0.25. It returns boxes in original-image pixel coordinates. Its checkpoint labels are:

| ID | Label |
|---:|---|
| 0 | Alligator crack |
| 1 | Longitudinal crack |
| 2 | Transverse crack |
| 3 | Pothole |

The model service reads class names from the loaded checkpoints and saves the class map with each new run; the cracking chart displays saved labels. Older saved runs remain readable. Fused box confidence is not road risk or crack severity. A completed run with zero detections does not establish healthy pavement. The supplied experimental inverse-box score is **not a validated PCI score** and is not used as road condition in the dashboard. Expert review and public hosting remain future work; local team login is available.

The team's reported precision **58.32%**, recall **72.67%**, mAP@50 **63.45%**, and mAP@50:95 **50.21%** belong to the earlier six-class YOLO11s checkpoint, **not** this four-model ensemble. See [model notes](YOLO11s_Pavement/README.md). For the ensemble, a [10-image repeatability check](validation/ensemble_repeatability_2026-12-13/README.md) compared direct API output with saved dashboard results; this verifies integration consistency, not detection accuracy or agreement with the trainer's WBF implementation.

## Checks

With both servers running, verify the model at `http://127.0.0.1:8020/health` and storage at `http://127.0.0.1:8010/api/health`, then upload one permitted image and confirm its saved detections in Recent inspections and Reports. From `transportation_dashboard`, `.venv/bin/python tests/check_supabase_integration.py` checks the storage connection and cleans up its temporary records. The existing `tests/check_model_integration.py` targets the earlier six-class API and should only be used with `api:app`, not the ensemble. A successful integration check is not an accuracy benchmark.

## Repository contents

- `YOLO11s_Pavement/`: ensemble and earlier YOLO APIs, dependency files, original scoring script and recorded metric notes. Checkpoints and sample photos are local only.
- `transportation_dashboard/`: FastAPI backend, interface, schema and tests.
- `Attain_SegFormer_Portable/`: older segmentation model code for historical results and separate research use. Its checkpoint is also local only.
- `QUICK_START.md`: daily run commands and workflow.

Credentials, Python environments, datasets, original research documents, generated outputs, and model weights are excluded from Git. A software license and public model-weight distribution location have not yet been selected by the team; source availability does not imply permission to redistribute third-party data or checkpoints.
