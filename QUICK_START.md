# Quick start: road distress dashboard

Open the main project folder in VS Code, then open two terminals. These commands assume each terminal starts in that folder. Complete the [first-time setup](README.md) if either `.venv` is missing.

## Terminal 1: four-model ensemble API

```bash
cd YOLO11s_Pavement
source .venv/bin/activate
python -m uvicorn ensemble_api:app --host 127.0.0.1 --port 8020
```

The four approved checkpoints are included in `YOLO11s_Pavement/weights/ensemble/`; see [ensemble setup](YOLO11s_Pavement/ENSEMBLE_SETUP.md). Wait for **Application startup complete**. The dashboard's ignored `.env.local` must contain `ROAD_MODEL_NAME=Pavement WBF Ensemble`. If an older model server uses port 8020, stop it with Ctrl+C first. Use only one model server at a time.

## Terminal 2: dashboard

```bash
cd transportation_dashboard
source .venv/bin/activate
python -m uvicorn app:app --host 127.0.0.1 --port 8010
```

Wait for **Application startup complete**, then open http://127.0.0.1:8010/ in your browser. Leave both terminals running. To stop, press Ctrl+C in each.

If you start inside `transportation_dashboard`, use `cd ../YOLO11s_Pavement` to reach the model folder. `pwd` shows your current directory.

## Upload and inspect

1. Select **Upload images**, choose up to 10 JPEG/PNG/WebP files or one ZIP containing up to 50 candidate images, and click **Upload & analyze**. ZIP uploads skip text files, metadata, and invalid image entries; the response reports how many were skipped.
2. Open **Overview → Recent inspections**. The dashboard saves the original and queues analysis automatically.
3. Wait for **Completed**, then open the image. Details show fused class labels, detection counts, per-box combined score and coordinates, and an image with saved boxes drawn over the original.
4. A failed run keeps the original. Fix the cause and click **Retry analysis**. Older records can be analyzed again with YOLO from their details.

## Export analyzed results

Open **Reports** in the sidebar, choose the dates when analysis completed, and select **Open report**. The new tab shows each image's latest saved completed run in that period, its original, annotated result, and model labels. Select **Print / Save as PDF** and choose **Save as PDF** in the browser print dialog. Dates use Central Time. The date range can span up to one year; if it contains more than 200 completed runs, choose a shorter range. The report excludes pending, failed, and unsaved preview results.

The dashboard accepts up to ten direct images per upload, or one ZIP up to 100 MiB with at most 50 candidate images. Each image may be at most 20 MiB; total uncompressed ZIP contents may be at most 200 MiB. Analysis accepts at most 4 million pixels per image. It processes one image at a time. An empty detection result does not prove the pavement is free of distress.

## What happens behind the scenes

```text
Browser upload
  → dashboard :8010 saves original in private Supabase Storage
  → dashboard saves queued analysis run in Supabase Postgres
  → one background worker sends original bytes to YOLO API :8020
  → four YOLO models detect boxes at size 640; weighted boxes fusion combines them
  → API returns labels, combined scores, and boxes in original-image pixel coordinates
  → dashboard saves each detection and completes the run
  → Recent inspections, image details, and crack chart update
```

The ensemble reports Alligator crack, Longitudinal crack, Transverse crack, and Pothole. It does not classify severity. The combined score is not a condition score or PCI. The older six-class YOLO service remains available through `api:app` if you remove `ROAD_MODEL_NAME` from `.env.local`.

Older SegFormer and single-model YOLO results remain readable. New uploads use whichever model API is running on port 8020 and named in `.env.local`.

## If something fails

| Symptom | Check |
|---|---|
| Dashboard cannot open | Terminal 2 is listening on 8010. |
| Analysis fails or model cannot be reached | Terminal 1 is running `ensemble_api:app` from `YOLO11s_Pavement` on 8020, and `.env.local` names the ensemble; then click Retry. |
| Database unavailable | Check the dashboard's ignored `.env.local`, internet connection, and http://127.0.0.1:8010/api/health. Do not share the secret key. |
| Address already in use | Stop the older server in its terminal before starting another on that port. |
| Model says Not Found at `/` | Expected. Open http://127.0.0.1:8020/docs. |
| No boxes on a visibly damaged image | Record the case for the model team; a completed run is not proof of model accuracy. |

For dependency installation and Supabase setup, see [README.md](README.md). The full integration details are in [MODEL_INTEGRATION.md](transportation_dashboard/MODEL_INTEGRATION.md).
