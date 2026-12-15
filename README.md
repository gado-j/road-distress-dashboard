# Road Distress Dashboard

A FastAPI application for uploading road images, detecting pavement distress, and reviewing saved results. The dashboard and model API run locally on your computer. This repository distributes source code; it is not a hosted service.

**Current model:** The dashboard uses the four-checkpoint YOLO11s/YOLO26n/YOLO26s/YOLO26m weighted boxes fusion service. It detects alligator crack, longitudinal crack, transverse crack, and pothole. The earlier six-class YOLO11s and SegFormer services remain in the repository for prior results and research. See [ensemble setup](YOLO11s_Pavement/ENSEMBLE_SETUP.md) for checkpoint names, hashes, and inference settings.

Already configured? Use the [short daily run guide](QUICK_START.md).

**Before you begin:** a clone alone cannot run inference. The four trained checkpoint files are not included in GitHub. The dashboard also needs a Supabase project for its database and private image storage. Obtain the checkpoint files from the project team and either create your own Supabase project or get authorized access to an existing one. No account password or secret key is distributed with this repository.

## Current workflow

Upload an image → save its original in private Supabase Storage → create a queued analysis run → send the image to the local YOLO API → save bounding boxes, labels and confidence in Supabase Postgres → show the result in Recent inspections, image details and charts. Failed analysis retains the original and can be retried. Older SegFormer results remain readable; reanalysis creates a new YOLO run.

The **Reports** page filters completed analyses by completion date in Central Time. It opens a printable report with each image's latest saved result, original, and annotated model output. Use the browser's **Save as PDF** print destination to export it.
The same date controls offer detection comparison downloads in CSV and JSON. They include the latest completed detection run per image, original filename and SHA-256, checkpoint SHA-256, inference settings, and one row per detection with confidence and original-image `xyxy` coordinates. An image with zero detections still has one row with `detection_count=0`. The export is for matching the dashboard against a direct model run; it is not an accuracy score.

Features include searchable inspections, original-image previews, a saved detection-box preview, upload counts by month/quarter/year, and a cracking-label donut with Central Time filters. Upload accepts multiple direct images or a ZIP archive; non-image and invalid entries are skipped, while valid images follow the usual analysis pipeline. The donut keeps TxDOT's four flexible-pavement patterns distinct from broader model labels such as **Crack** and **Linear crack**.

## Requirements

- Python 3.12, Git, and internet access for package installation and Supabase. The current environment was tested on macOS with Python 3.12.16. Linux and Windows users should install from `requirements.txt` as described below; those platforms have not been verified with this exact environment.
- A Supabase project with the [seven application tables](transportation_dashboard/supabase/schema.sql) and two private Storage buckets.
- Four supplied checkpoints at `YOLO11s_Pavement/weights/ensemble/yolo11s.pt`, `yolo26n.pt`, `yolo26s.pt`, and `yolo26m.pt`. Weights are **not in this repository**; obtain them from the project team. The model API checks the four-class mapping at startup.
- Two terminals: one for the model API on `127.0.0.1:8020`, one for the dashboard on `127.0.0.1:8010`. Both run in separate Python environments.

## First-time setup

Clone the repository:

```bash
git clone https://github.com/gado-j/road-distress-dashboard.git
cd road-distress-dashboard
```

Create the model environment from the repository root. On macOS/Linux:

```bash
cd YOLO11s_Pavement
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

The model requirements include `ensemble-boxes`. Create `weights/ensemble/` and place the four compatible checkpoint files there with the exact names above. Verify their SHA-256 hashes against [ensemble setup](YOLO11s_Pavement/ENSEMBLE_SETUP.md). The model lockfile records an earlier macOS environment and does not include the newer ensemble dependency. On Windows PowerShell, use `py -3.12 -m venv .venv`, `.\.venv\Scripts\Activate.ps1`, then the two `python -m pip` commands above.

Open a **second terminal at the repository root** and create the dashboard environment. On macOS/Linux:

```bash
cd transportation_dashboard
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

On Windows PowerShell, use `py -3.12 -m venv .venv`, `.\.venv\Scripts\Activate.ps1`, then the two `python -m pip` commands above. Do not install both services into the same environment. `requirements-lock.txt` records the tested macOS dashboard environment for reproducibility; use `requirements.txt` for a first install on a different operating system.

### Supabase setup

For a **new, empty** Supabase project:

1. Create a project in the [Supabase dashboard](https://supabase.com/dashboard), then open **SQL Editor** and run [`transportation_dashboard/supabase/schema.sql`](transportation_dashboard/supabase/schema.sql) once. Do not rerun it in an existing configured database.
2. In **Storage**, create two buckets named `inspection-media` and `analysis-artifacts`. Leave both **private**. Set the file limit to at least 25 MB so the app's 20 MiB maximum image can fit.
3. Run [`transportation_dashboard/supabase/verify.sql`](transportation_dashboard/supabase/verify.sql) in SQL Editor. It checks the seven tables and private buckets.
4. In the project's API key settings, copy the **Project URL**, backend **secret key** (or legacy `service_role` key if that is what the project provides), and **publishable key**. The backend key is server-only. [Supabase API key guide](https://supabase.com/docs/guides/getting-started/api-keys).

The existing team's Supabase project is already configured; an authorized teammate can use it without rerunning the schema. Each installation should keep its own `.env.local`.

Inside `transportation_dashboard`, copy `.env.example` to `.env.local` with `cp .env.example .env.local` on macOS/Linux or `Copy-Item .env.example .env.local` in PowerShell, then set your own project URL and backend secret:

```ini
SUPABASE_URL=https://YOUR-PROJECT-REF.supabase.co
SUPABASE_SECRET_KEY=YOUR_BACKEND_SECRET
SUPABASE_PUBLISHABLE_KEY=YOUR_PUBLISHABLE_KEY
SUPABASE_MEDIA_BUCKET=inspection-media
SUPABASE_ARTIFACTS_BUCKET=analysis-artifacts
MODEL_API_URL=http://127.0.0.1:8020
ROAD_MODEL_NAME=Pavement WBF Ensemble
```

Keep `.env.local` on the backend and out of Git and screenshots. See the [database notes](transportation_dashboard/supabase/README.md). Login is optional for a loopback-only local run. If you enable it, add `APP_AUTH_ENABLED=1` to `.env.local`, disable public sign-up in Supabase Authentication settings, and create a user under Authentication → Users before opening the app. That user signs in at `/login`. Do not set `APP_PUBLIC_ORIGIN` for local use. See [team sign-in setup](transportation_dashboard/LOGIN_SETUP.md).

## Run

In terminal 1, from `YOLO11s_Pavement` with its environment active:

```bash
python -m uvicorn ensemble_api:app --host 127.0.0.1 --port 8020
```

In terminal 2, from `transportation_dashboard` with its environment active:

```bash
python -m uvicorn app:app --host 127.0.0.1 --port 8010
```

On Windows, activate each folder's environment with `.\.venv\Scripts\Activate.ps1` in its own PowerShell terminal before running the same `python -m uvicorn` commands. Wait for both terminals to say `Application startup complete`; the ensemble may take longer while loading four checkpoints. Check http://127.0.0.1:8020/health for four loaded model hashes and http://127.0.0.1:8010/api/health for database/storage health. Open http://127.0.0.1:8010/; when login is enabled, sign in with a Supabase Auth account. The dashboard API is at `/docs`, and the model API at http://127.0.0.1:8020/docs. The model API's `/` returning Not Found is expected. Keep both servers running; stop each with Ctrl+C. If an older model server occupies port 8020, stop it first. Run only one dashboard worker because its analysis queue is local to the process. Keep both local services bound to `127.0.0.1`.

### Common startup problems

| What you see | Check |
| --- | --- |
| Model startup says checkpoints are missing | Put all four `.pt` files in `YOLO11s_Pavement/weights/ensemble/` with the filenames in [ensemble setup](YOLO11s_Pavement/ENSEMBLE_SETUP.md). |
| Model startup says class mapping is unexpected | The files are from a different training run; check their hashes and obtain the four matching checkpoints. |
| `No module named ensemble_boxes` | Activate the **model** environment and run `python -m pip install -r requirements.txt` there. |
| Dashboard says backend Supabase configuration is missing | Fill in `transportation_dashboard/.env.local`; do not enter the backend key in browser code. |
| Dashboard storage check fails | Confirm the project URL, backend key, seven tables, and both private bucket names. |
| Analysis fails while upload succeeds | Check the model terminal and `http://127.0.0.1:8020/health`, then use **Retry analysis**. |
| Address already in use | Stop the earlier server using that port before restarting. |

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
