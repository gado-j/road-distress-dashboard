# Dashboard and local model comparison — December 8, 2026

## December 8 correction and parity result

Shumrose supplied `run_details.json`. All 15 image SHA-256 hashes, the checkpoint
SHA-256, confidence threshold (0.10), NMS IoU (0.50), and image size (960)
match. Her Ultralytics version is 8.4.202 and the local API uses 8.4.209;
her Python version is 3.14.0 and the local model environment uses 3.12.16.

The difference was in the model API's channel order: it gave Ultralytics an
RGB NumPy array, which Ultralytics interprets as BGR. The API now passes a BGR
array. The corrected API produces **85 detections on the 15 images**, with
per-image counts matching Shumrose on **15/15**, including **32 on Sample 10**.
All class IDs and box coordinates match her raw output within 0.001 pixel;
confidences match within 0.000003. Only one confidence in each of Samples 10
and 15 differs by about 0.000002, consistent with small environment variation.

`corrected_predictions_15.csv` and `corrected_parity_summary.json` contain the
corrected local output and comparison. The older files below preserve the
**historical saved results** and the original, incorrect direct rerun. Existing
Supabase analysis runs are not automatically changed by the API code fix and
must be rerun before dashboard reports reflect corrected results. Sample 10's
original upload failed, so it still has no saved dashboard analysis.

These files answer the request for raw predictions and reproducibility details for the 15 PaveTrack U.S. sample images. They are not a ground-truth accuracy evaluation.

## Inference configuration

| Item | Value |
| --- | --- |
| Checkpoint | `YOLO11s_Pavement/weights/best.pt` (`.pt` loaded directly; no ONNX export) |
| Checkpoint SHA-256 | `efda0d81015e9e0a07bce7924fa6c30e5f95b66880ba2da582800823f25304d5` |
| Ultralytics | `8.4.209` in the local model environment |
| Confidence threshold | `0.10` |
| NMS IoU threshold | `0.50` |
| Inference size | `imgsz=960` |
| Device | CPU |
| Input preparation | The dashboard saves the original PNG bytes without compression or resizing. It downloads those same bytes for analysis. The model API opens the image with Pillow, checks format and dimensions, converts it to RGB, then supplies a **BGR NumPy array** to Ultralytics, matching Ultralytics file-path inference. Ultralytics performs its standard resizing/letterboxing to `imgsz=960`. Box coordinates refer to original-image pixels. No tiling, frame extraction, or manual crop is used. |

The dashboard accepts JPEG, PNG, and WebP images up to 20 MiB and 4 million pixels for the model API. The 15 sample files are PNGs. All 15 local sample SHA-256 values match their media records, including the failed Sample 10 record.

## Files

- `dashboard_saved_predictions_14.csv`: saved dashboard detections for Samples 01–09 and 11–15, exported from completed Supabase `analysis_runs` on November 18. One row per box, with class ID, label, confidence, and original-image `xyxy` coordinates.
- `dashboard_saved_summary_14.json`: count, completion timestamp, image SHA-256, and checkpoint SHA-256 per saved image.
- `local_direct_predictions_15.csv`: historical direct rerun through the API **before** the channel-order correction.
- `local_direct_predictions_15.json`: historical direct API responses, including Sample 10, before correction.
- `sample_10_local_result.json`: historical Sample 10 response before correction.
- `corrected_predictions_15.csv`: corrected API boxes on all 15 images.
- `corrected_parity_summary.json`: per-image comparison with Shumrose's raw predictions.

The historical direct rerun matched the dashboard's 14 saved results **exactly**, confirming what the old API did. It produced **34 Crack boxes** on Sample 10. The corrected API produces **32**, matching Shumrose. Neither local Sample 10 result is a saved dashboard run.

## Why Sample 10 is absent from the November report

The original `sample_10_PaveTrack_US.png` media record (`e474b919-b762-41bd-b79e-0e9b9a75a1fd`) was created on November 18 at 15:18:38 UTC with `upload_status=failed`. It has **zero analysis runs**. A search by its full image SHA-256 found no later reupload. Therefore it did not finish on a different date; it never reached inference through the dashboard. The database does not preserve a detailed upload exception for that record, so the exact storage failure cause is not known. The report includes only completed runs with available originals and correctly omitted this failed upload.

## Historical discrepancy and remaining work

Shumrose's December 8 PDF compared her predictions with the historical saved dashboard results: 51 boxes on 14 images versus 53 from her local run. Her later `run_details.json` supplied the missing raw boxes, file hashes, model hash and environment information. Those established the channel-order difference described above.

Existing saved runs must be reanalyzed with the corrected API, and Sample 10 must be uploaded successfully. The full labeled test split and matching evaluation protocol are still required for precision, recall, F1, and mAP. This folder demonstrates prediction parity only.
