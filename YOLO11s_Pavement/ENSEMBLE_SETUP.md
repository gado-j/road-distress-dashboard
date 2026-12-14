# Four-model pavement ensemble

This service implements Dr. Shuvo's December 2026 ensemble request. It is separate
from `api.py`, the earlier single-checkpoint YOLO11s service. Do not compare the
new four-class output directly with the earlier six-class PaveTrack test metrics.

## Checkpoints

Place the supplied files under `weights/ensemble/` using these names and order:

| Filename | Classifier | SHA-256 of locally received file |
| --- | --- | --- |
| `yolo11s.pt` | YOLO11s | `c2e988af99173d1cde112c1f40c63da12eed34c85d2bbfa4430b2fbaf68706ef` |
| `yolo26n.pt` | YOLO26n | `b39b34dde345b69f1ca6d65bf6bf443026c65dcfe21051408b6824c6c20c97a8` |
| `yolo26s.pt` | YOLO26s | `ef024f1c2bfb14a7f86b11b7da8645766aa6c9539b29c6e46f0b33f7ce395142` |
| `yolo26m.pt` | YOLO26m | `d045d24ddd4725d61e700c5d42064faa01ef434aa176c38f87c93e25899c4418` |

The original YOLO11s file was named `yollo11s_best.pt` in the received folder.
These weight files are ignored by Git and must be transferred separately when
deploying. The service verifies all four checkpoints have class IDs 0–3:
Alligator crack, Longitudinal crack, Transverse crack, Pothole.

## Run locally

From `YOLO11s_Pavement`:

```bash
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m uvicorn ensemble_api:app --host 127.0.0.1 --port 8020
```

The dashboard still uses `MODEL_API_URL=http://127.0.0.1:8020`. In its ignored
`.env.local`, set `ROAD_MODEL_NAME=Pavement WBF Ensemble`, then restart the
dashboard. For the prior single-model service, remove that variable and run
`api:app` on port 8020. Do not run both on the same port.

`GET /health` confirms all four models loaded. `POST /analyze` accepts a JPEG,
PNG, or WebP image up to 20 MiB and 4 million pixels. It runs each model at
`imgsz=640`, `conf=0.001`, `iou=0.70`, `max_det=300` on CPU. Boxes are converted
to normalized coordinates for weighted boxes fusion with the supplied model
weights and `iou_thr=0.55`; fused boxes are converted back to original-image
pixels. The response includes only the highest 300 fused detections whose
combined score is at least 0.25, plus class counts and all four hashes.

**Reproducibility detail to confirm:** Dr. Shuvo's message does not specify
the WBF library, `conf_type`, `skip_box_thr`, or whether the 300-box limit is
before or after fusion. This implementation uses `ensemble-boxes==1.0.9`,
`conf_type='avg'`, `skip_box_thr=0.001`, and both per-model and final caps of
300. Obtain his ensemble script and compare raw and fused boxes on shared
images before reporting matching ensemble metrics. Local smoke checks confirm
the service runs and returns detections; they do not establish accuracy.
