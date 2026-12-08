# Road Distress Dashboard — validation status

Prepared for project review, December 8, 2026.

## What is available

The public [source repository](https://github.com/gado-j/road-distress-dashboard) contains the FastAPI dashboard, the YOLO11s model API, setup instructions, and integration checks. It is **not a hosted webserver**. Running it requires the team's `best.pt` checkpoint and private Supabase credentials, which are intentionally absent from GitHub.

The dashboard accepts multiple images or one ZIP archive, stores originals privately, queues model analysis, saves detections and annotated previews, displays results in Recent inspections, and produces date-filtered reports. A failed analysis retains the original and can be retried. The current model reports detection classes, boxes, and confidence. It does not supply a validated low/medium/high severity or PCI score.

## Model evaluation supplied by the team

The team reported the following **PaveTrack OD U.S. validation-set detection** values for YOLO11s: precision 58.32%, recall 72.67%, mAP@50 63.45%, and mAP@50:95 50.21%. The reported held-out test mAP@50 is 56.19%. These values came from the model team's evaluation records; they have **not been independently reproduced in this repository**. They are detection metrics, not dashboard accuracy or severity accuracy. The model ZIP lacks the full labeled evaluation set and exact validation run needed for independent reproduction here.

## Dashboard checks completed

- The supplied checkpoint loads through the local model API and `/health` reports ready with its SHA-256 fingerprint.
- The dashboard accepts a model readiness response and its restricted-hosting authentication rejects unauthenticated, unrelated-host, and cross-origin requests in local API checks.
- Detection export checks cover checkpoint-driven class labels, original-image box coordinates, and images with zero detections.
- The dashboard's existing integration checks exercise upload, persisted analysis, empty results, failure/retry, and duplicate requests against Supabase when both services are running. A fresh end-to-end Supabase run was **not performed for this note**.

## Companion report and remaining validation

The dashboard-generated **Analysis report · 2026-11-18 through 2026-11-18.pdf** in the project owner's Downloads is an 11-page, 32 MiB example of saved image analyses. It is suitable to show the report format and model outputs; it is **not** a ground-truth accuracy assessment. Send it as a separate attachment if this is the report discussed in the meeting.

To validate predictions against Shumrose's direct run, compare the same PaveTrack U.S. test images, checkpoint hash, confidence threshold, NMS IoU threshold, input size, per-image class counts, and box coordinates. The dashboard can export its saved detections as CSV or JSON from Reports. The team has not yet delivered the direct-run CSV and annotated images for a completed matched comparison.
