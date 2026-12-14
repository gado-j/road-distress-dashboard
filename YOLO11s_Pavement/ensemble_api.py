"""Four-checkpoint pavement detection API with weighted boxes fusion.

The WBF confidence mode is currently the library default (``avg``). Confirm
that choice against the training team's original ensemble script before using
the scores as a reproduced research result.
"""
from collections import Counter
from contextlib import asynccontextmanager
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from time import perf_counter
import warnings

import numpy as np
from ensemble_boxes import weighted_boxes_fusion
from fastapi import FastAPI, File, HTTPException, UploadFile
from PIL import Image, UnidentifiedImageError
from ultralytics import YOLO

ROOT = Path(__file__).resolve().parent
MODEL_FILES = [ROOT / 'weights' / 'ensemble' / f'{name}.pt' for name in
               ('yolo11s', 'yolo26n', 'yolo26s', 'yolo26m')]
MODEL_WEIGHTS = [0.2438255995, 0.2435883816, 0.2534991138, 0.2590869051]
CLASS_NAMES = ['Alligator crack', 'Longitudinal crack', 'Transverse crack', 'Pothole']
MODEL_NAME = 'Pavement WBF Ensemble'
INPUT_SIZE = 640
PREDICTION_CONFIDENCE = 0.001
NMS_IOU = 0.70
WBF_IOU = 0.55
DISPLAY_CONFIDENCE = 0.25
MAX_DETECTIONS = 300
MAX_BYTES = 20 * 1024 * 1024
MAX_PIXELS = 4_000_000
models = []
hashes = []


@asynccontextmanager
async def lifespan(app):
    global models, hashes
    if any(not path.is_file() for path in MODEL_FILES):
        raise RuntimeError('One or more ensemble checkpoints are missing from weights/ensemble')
    loaded = [YOLO(str(path)) for path in MODEL_FILES]
    for path, model in zip(MODEL_FILES, loaded):
        names = model.names
        ordered = [names[i] for i in range(len(names))] if isinstance(names, dict) else list(names)
        if model.task != 'detect' or ordered != CLASS_NAMES:
            raise RuntimeError(f'Unexpected task or class mapping in {path.name}: {model.task}, {ordered}')
    hashes = [sha256(path.read_bytes()).hexdigest() for path in MODEL_FILES]
    models = loaded
    yield
    models = []
    hashes = []


app = FastAPI(title='Pavement WBF ensemble', lifespan=lifespan)


@app.get('/health')
def health():
    if len(models) != 4:
        raise HTTPException(503, 'Ensemble is not ready')
    return {'status': 'ready', 'model_name': MODEL_NAME, 'task_type': 'detection',
            'class_names': CLASS_NAMES, 'model_versions': hashes}


@app.post('/analyze')
async def analyze(file: UploadFile = File(...)):
    if len(models) != 4:
        raise HTTPException(503, 'Ensemble is not ready')
    content = await file.read(MAX_BYTES + 1)
    await file.close()
    if len(content) > MAX_BYTES:
        raise HTTPException(413, 'Image exceeds 20 MiB')
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error', Image.DecompressionBombWarning)
            with Image.open(BytesIO(content)) as source:
                if source.format not in ('JPEG', 'PNG', 'WEBP'):
                    raise HTTPException(415, 'Expected JPEG, PNG, or WebP')
                width, height = source.size
                if not width or not height or width * height > MAX_PIXELS:
                    raise HTTPException(413, 'Image exceeds 4 million pixels')
                rgb = source.convert('RGB')
    except HTTPException:
        raise
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError,
            Image.DecompressionBombWarning):
        raise HTTPException(422, 'Invalid image')

    # Ultralytics interprets NumPy inputs as BGR, while Pillow produces RGB.
    image = np.asarray(rgb)[:, :, ::-1].copy()
    boxes_by_model, scores_by_model, labels_by_model = [], [], []
    started = perf_counter()
    for model in models:
        result = model.predict(source=image, imgsz=INPUT_SIZE, conf=PREDICTION_CONFIDENCE,
                               iou=NMS_IOU, max_det=MAX_DETECTIONS, device='cpu', verbose=False)[0]
        boxes, scores, labels = [], [], []
        for item in result.boxes:
            x1, y1, x2, y2 = item.xyxy[0].cpu().tolist()
            box = [max(0.0, min(1.0, float(x1) / width)),
                   max(0.0, min(1.0, float(y1) / height)),
                   max(0.0, min(1.0, float(x2) / width)),
                   max(0.0, min(1.0, float(y2) / height))]
            if box[2] <= box[0] or box[3] <= box[1]:
                continue
            boxes.append(box)
            scores.append(float(item.conf.item()))
            labels.append(int(item.cls.item()))
        boxes_by_model.append(boxes)
        scores_by_model.append(scores)
        labels_by_model.append(labels)

    fused_boxes, fused_scores, fused_labels = weighted_boxes_fusion(
        boxes_by_model, scores_by_model, labels_by_model, weights=MODEL_WEIGHTS,
        iou_thr=WBF_IOU, skip_box_thr=PREDICTION_CONFIDENCE, conf_type='avg')
    detections = []
    for box, score, label in zip(fused_boxes, fused_scores, fused_labels):
        if score < DISPLAY_CONFIDENCE or len(detections) >= MAX_DETECTIONS:
            continue
        class_id = int(label)
        if class_id not in range(len(CLASS_NAMES)):
            raise RuntimeError(f'Unexpected fused class ID: {class_id}')
        xyxy = [float(box[0] * width), float(box[1] * height),
                float(box[2] * width), float(box[3] * height)]
        detections.append({'class_id': class_id, 'label': CLASS_NAMES[class_id],
                           'confidence': float(score), 'xyxy': xyxy})
    counts = Counter(item['class_id'] for item in detections)
    return {'status': 'completed', 'model_name': MODEL_NAME,
            'model_version': sha256(''.join(hashes).encode()).hexdigest(),
            'model_versions': hashes, 'task_type': 'detection',
            'image_width': width, 'image_height': height, 'input_size': INPUT_SIZE,
            'confidence_threshold': PREDICTION_CONFIDENCE, 'nms_iou_threshold': NMS_IOU,
            'wbf_iou_threshold': WBF_IOU, 'display_confidence_threshold': DISPLAY_CONFIDENCE,
            'wbf_conf_type': 'avg', 'max_detections': MAX_DETECTIONS,
            'model_weights': MODEL_WEIGHTS, 'prediction_seconds': perf_counter() - started,
            'device': 'cpu', 'class_names': CLASS_NAMES,
            'classes': [{'class_id': i, 'label': CLASS_NAMES[i], 'detection_count': counts[i]}
                        for i in range(len(CLASS_NAMES)) if counts[i]],
            'detections': detections}
