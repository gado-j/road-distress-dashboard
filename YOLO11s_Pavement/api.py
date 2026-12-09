"""Local YOLO11s detection API for the road distress dashboard.

Uses the supplied checkpoint and the original inference settings (CPU,
confidence 0.10, NMS IoU 0.50, input size 960). No condition score is inferred.
"""
from contextlib import asynccontextmanager
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from time import perf_counter
import warnings

from fastapi import FastAPI, File, HTTPException, UploadFile
from PIL import Image, UnidentifiedImageError
from ultralytics import YOLO

ROOT = Path(__file__).resolve().parent
WEIGHTS = ROOT / 'weights' / 'best.pt'
MAX_BYTES = 20 * 1024 * 1024
MAX_PIXELS = 4_000_000
model = None
fingerprint = None
class_names = None


@asynccontextmanager
async def lifespan(app):
    global model, fingerprint, class_names
    if not WEIGHTS.is_file():
        raise RuntimeError('YOLO checkpoint missing: weights/best.pt')
    model = YOLO(str(WEIGHTS))
    names = model.names
    if isinstance(names, dict):
        if sorted(names) != list(range(len(names))):
            raise RuntimeError('Checkpoint class IDs must be consecutive from zero')
        names = [names[i] for i in range(len(names))]
    if (model.task != 'detect' or not isinstance(names, (list, tuple)) or not names
            or any(not isinstance(name, str) or not name.strip() for name in names)
            or len(set(names)) != len(names)):
        raise RuntimeError(f'Unexpected YOLO checkpoint task or class mapping: {model.task}, {names}')
    class_names = list(names)
    fingerprint = sha256(WEIGHTS.read_bytes()).hexdigest()
    yield
    model = None
    class_names = None


app = FastAPI(title='YOLO11s pavement detection', lifespan=lifespan)


@app.get('/health')
def health():
    if model is None or not class_names or not fingerprint:
        raise HTTPException(503, 'Model is not ready')
    return {'status': 'ready', 'model_name': 'YOLO11s Pavement',
            'model_version': fingerprint, 'task_type': 'detection',
            'class_names': class_names}


@app.post('/analyze')
async def analyze(file: UploadFile = File(...)):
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
                image = source.convert('RGB')
    except HTTPException:
        raise
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise HTTPException(422, 'Invalid image')
    import numpy as np
    start = perf_counter()
    # Ultralytics treats NumPy image inputs as BGR. Pillow supplies RGB, so
    # swap channels to match its file-path inference and the validation run.
    bgr_image = np.asarray(image)[:, :, ::-1].copy()
    result = model.predict(source=bgr_image, conf=0.10, iou=0.50,
                           imgsz=960, device='cpu', verbose=False)[0]
    seconds = perf_counter() - start
    detections = []
    for box in result.boxes:
        class_id = int(box.cls.item())
        confidence = float(box.conf.item())
        xyxy = [max(0.0, min(float(limit), float(value))) for value, limit in
                zip(box.xyxy[0].cpu().tolist(), (width, height, width, height))]
        if class_id not in range(len(class_names)) or xyxy[2] <= xyxy[0] or xyxy[3] <= xyxy[1]:
            continue
        detections.append({'class_id': class_id, 'label': class_names[class_id],
                           'confidence': confidence, 'xyxy': xyxy})
    classes = [{'class_id': i, 'label': name,
                'detection_count': sum(d['class_id'] == i for d in detections)}
               for i, name in enumerate(class_names)
               if any(d['class_id'] == i for d in detections)]
    return {'status': 'completed', 'model_name': 'YOLO11s Pavement',
            'model_version': fingerprint, 'task_type': 'detection',
            'image_width': width, 'image_height': height, 'input_size': 960,
            'confidence_threshold': 0.10, 'nms_iou_threshold': 0.50,
            'prediction_seconds': seconds, 'device': 'cpu',
            'class_names': class_names, 'classes': classes, 'detections': detections}
