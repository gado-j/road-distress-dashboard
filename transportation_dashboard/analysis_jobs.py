"""Local, single-process analysis queue using the model HTTP API on port 8020.

Queued runs are persisted before scheduling. A single executor serializes model
requests. On restart queued work resumes, while interrupted processing runs are
marked failed so the user can retry. Run one dashboard Uvicorn worker only.
"""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import logging
import math
import os
import threading

import httpx
import storage_backend as storage
from test_model_connection import request_analysis_bytes

MODEL_NAME = 'YOLO11s Pavement'
ENSEMBLE_NAME = 'Pavement WBF Ensemble'
ACTIVE_MODEL_NAME = os.environ.get('ROAD_MODEL_NAME', MODEL_NAME)
if ACTIVE_MODEL_NAME not in (MODEL_NAME, ENSEMBLE_NAME):
    raise RuntimeError('ROAD_MODEL_NAME must select a supported model API')
ENSEMBLE_CLASSES = ['Alligator crack', 'Longitudinal crack', 'Transverse crack', 'Pothole']
ENSEMBLE_WEIGHTS = [0.2438255995, 0.2435883816, 0.2534991138, 0.2590869051]
SETTINGS = ({'input_size': 640, 'confidence_threshold': 0.001,
             'nms_iou_threshold': 0.70, 'wbf_iou_threshold': 0.55,
             'display_confidence_threshold': 0.25, 'max_detections': 300}
            if ACTIVE_MODEL_NAME == ENSEMBLE_NAME else
            {'input_size': 960, 'confidence_threshold': 0.10, 'nms_iou_threshold': 0.50})
ENGINE = 'http-yolo-v2'
OLDER_ENGINE = 'http-auto-v1'
_lock = threading.RLock()
_executor = None
_active = {}
log = logging.getLogger(__name__)


def now():
    return datetime.now(timezone.utc).isoformat()


def _submit(record, run_id):
    global _executor
    if _executor is None:
        _executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix='road-analysis')
    future = _executor.submit(_process, record, run_id)
    _active[record['id']] = (run_id, future)
    def finished(_):
        with _lock:
            if _active.get(record['id'], (None,))[0] == run_id:
                _active.pop(record['id'], None)
    future.add_done_callback(finished)


def enqueue(record):
    """Create one durable queued run per active image; repeated clicks reuse it."""
    with _lock:
        existing = _active.get(record['id'])
        if existing:
            return {'analysis_run_id': existing[0], 'status': 'queued'}
        c = storage.client()
        # Work stranded by an earlier process must not remain processing forever.
        for old in c.table('analysis_runs').select('id,preprocessing').eq('media_id', record['id']).in_('status', ['queued', 'processing']).execute().data:
            if old.get('preprocessing', {}).get('engine') in (ENGINE, OLDER_ENGINE):
                c.table('analysis_runs').update({'status': 'failed', 'error_message': 'Analysis was interrupted. A new attempt has been queued.', 'completed_at': now()}).eq('id', old['id']).execute()
        run = c.table('analysis_runs').insert({
            'media_id': record['id'], 'model_name': ACTIVE_MODEL_NAME,
            'model_version': 'pending-model-api', 'task_type': 'detection',
            'status': 'queued', 'preprocessing': {'engine': ENGINE, **SETTINGS,
                'max_original_pixels': 4_000_000}
        }).execute().data[0]
        try:
            _submit(record, run['id'])
        except Exception:
            c.table('analysis_runs').update({'status':'failed','error_message':'Could not schedule analysis. Retry from image details.','completed_at':now()}).eq('id',run['id']).execute()
            raise
        return {'analysis_run_id': run['id'], 'status': 'queued'}


def normalize_result(response, record):
    """Validate YOLO detections, geometry and class totals before saving."""
    if response.get('status') != 'completed' or response.get('model_name') != ACTIVE_MODEL_NAME or response.get('task_type') != 'detection':
        raise ValueError('Unexpected model status/name/task')
    width, height = response.get('image_width'), response.get('image_height')
    if (width, height) != (record['width'], record['height']):
        raise ValueError('Model output dimensions do not match original')
    if any(response.get(key) != value for key, value in SETTINGS.items()):
        raise ValueError('Unexpected inference settings')
    detections, classes, class_names = response.get('detections'), response.get('classes'), response.get('class_names')
    if ACTIVE_MODEL_NAME == ENSEMBLE_NAME:
        if class_names != ENSEMBLE_CLASSES or response.get('model_weights') != ENSEMBLE_WEIGHTS or response.get('wbf_conf_type') != 'avg':
            raise ValueError('Unexpected ensemble class mapping or fusion settings')
        versions = response.get('model_versions')
        if not isinstance(versions, list) or len(versions) != 4 or any(not isinstance(v, str) or len(v) != 64 or any(c not in '0123456789abcdef' for c in v) for v in versions):
            raise ValueError('Ensemble checkpoint fingerprints missing')
    if (not isinstance(detections, list) or not isinstance(classes, list)
            or not isinstance(class_names, list) or not class_names or len(class_names) > 1000
            or any(not isinstance(name, str) or not name.strip() or len(name) > 120 for name in class_names)
            or len(set(class_names)) != len(class_names)):
        raise ValueError('Invalid detections')
    counts = {}
    for item in detections:
        if not isinstance(item, dict):
            raise ValueError('Invalid detection')
        key, confidence, box = item.get('class_id'), item.get('confidence'), item.get('xyxy')
        if type(key) is not int or key not in range(len(class_names)) or item.get('label') != class_names[key]:
            raise ValueError('Unexpected detection class')
        if type(confidence) not in (int, float) or not math.isfinite(confidence) or not 0 <= confidence <= 1:
            raise ValueError('Invalid confidence')
        if ACTIVE_MODEL_NAME == ENSEMBLE_NAME and confidence < 0.25:
            raise ValueError('Ensemble detection below display threshold')
        if (not isinstance(box, list) or len(box) != 4 or any(type(v) not in (int, float) or not math.isfinite(v) for v in box)
                or not (0 <= box[0] < box[2] <= width and 0 <= box[1] < box[3] <= height)):
            raise ValueError('Invalid bounding box')
        counts[key] = counts.get(key, 0) + 1
    reported = {}
    for item in classes:
        if not isinstance(item, dict):
            raise ValueError('Invalid class summary')
        key = item.get('class_id')
        if (type(key) is not int or key not in range(len(class_names)) or key in reported
                or item.get('label') != class_names[key] or type(item.get('detection_count')) is not int
                or item['detection_count'] <= 0):
            raise ValueError('Invalid class summary')
        reported[key] = item['detection_count']
    if reported != counts:
        raise ValueError('Class counts do not match detections')
    version = response.get('model_version')
    if not isinstance(version,str) or len(version) != 64 or any(c not in '0123456789abcdef' for c in version):
        raise ValueError('Model checkpoint fingerprint missing')
    seconds = response.get('prediction_seconds')
    if type(seconds) not in (int,float) or not math.isfinite(seconds) or seconds < 0:
        raise ValueError('Prediction timing missing')
    return {'model_name': ACTIVE_MODEL_NAME, 'model_version': version, 'task_type': 'detection',
            'class_names': class_names, 'classes': classes, 'detections': detections, 'width': width, 'height': height,
            'prediction_seconds': seconds, 'device': response.get('device','unknown'),
            **SETTINGS, 'model_versions': response.get('model_versions'),
            'model_weights': response.get('model_weights'),
            'wbf_conf_type': response.get('wbf_conf_type'), 'artifacts_available': False}


def _process(record, run_id):
    c = storage.client()
    try:
        c.table('analysis_runs').update({'status':'processing','started_at':now()}).eq('id',run_id).execute()
        if record['width'] * record['height'] > 4_000_000:
            raise OverflowError('Original exceeds local model pixel limit')
        original = c.storage.from_(record['bucket_id']).download(record['object_path'])
        result = normalize_result(request_analysis_bytes(original, record['original_filename']), record)
        predictions = [{'analysis_run_id':run_id, 'media_id':record['id'],
                        'hazard_type':item['label'], 'confidence':item['confidence'],
                        'geometry':{'coordinate_space':'original_image_pixels', 'xyxy':item['xyxy']},
                        'output':item} for item in result['detections']]
        if predictions:
            c.table('predictions').insert(predictions).execute()
        c.table('analysis_runs').update({'status':'completed','completed_at':now(),
            'model_version':result['model_version'],'raw_output':result,'error_message':None}).eq('id',run_id).execute()
    except Exception as exc:
        if isinstance(exc, httpx.RequestError):
            message = 'Model API unavailable or timed out. Check model availability on the Upload page, then retry.'
        elif isinstance(exc, (OverflowError,)) or isinstance(exc,httpx.HTTPStatusError) and exc.response.status_code == 413:
            message = 'Original saved, but analysis requires at most 4 million pixels and 20 MB. Use a smaller image copy.'
        elif isinstance(exc, ValueError):
            message = 'Unexpected YOLO model response. Check the deployed model and checkpoint, then retry.'
        else:
            message = 'Analysis could not complete. Original image is safe. Check both servers and retry.'
        log.warning('Analysis run %s failed (%s)', run_id, type(exc).__name__)
        try:
            c.table('analysis_runs').update({'status':'failed','completed_at':now(),'error_message':message}).eq('id',run_id).execute()
        except Exception:
            log.error('Could not persist failure for run %s; restart recovery can repair it',run_id)


def recover():
    """Resume queued work; make interrupted runs explicitly retryable."""
    c = storage.client()
    pending = []
    offset = 0
    while True:
        batch = c.table('analysis_runs').select('*').in_('status',['queued','processing']).order('created_at').order('id').range(offset,offset+499).execute().data
        pending.extend(batch)
        if len(batch)<500: break
        offset += 500
    with _lock:
        for run in pending:
            engine = run.get('preprocessing',{}).get('engine')
            if engine == OLDER_ENGINE:
                c.table('analysis_runs').update({'status':'failed','error_message':'Previous model run was interrupted. Retry with the current YOLO model.','completed_at':now()}).eq('id',run['id']).execute()
                continue
            if engine != ENGINE: continue
            if run['status']=='processing':
                c.table('analysis_runs').update({'status':'failed','error_message':'Dashboard restarted during analysis. Retry this image.','completed_at':now()}).eq('id',run['id']).execute()
            else:
                record=storage.media_record(run['media_id'])
                if record and record['upload_status']=='ready': _submit(record,run['id'])


def shutdown():
    global _executor
    if _executor:
        _executor.shutdown(wait=True)
        _executor=None
