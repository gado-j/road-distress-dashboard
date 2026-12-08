"""Read-only export of saved detections for comparison with a direct model run."""
import csv
import io

import analysis_report
import storage_backend as storage

FIELDS = (
    'image_id', 'original_filename', 'image_sha256', 'image_width', 'image_height',
    'analysis_run_id', 'completed_at_utc', 'model_name', 'model_sha256',
    'input_size', 'confidence_threshold', 'nms_iou_threshold', 'device',
    'prediction_seconds', 'detection_count', 'detection_index', 'class_id',
    'class_label', 'confidence', 'x1', 'y1', 'x2', 'y2',
)
MAX_RUNS = 5000


def detection_runs(from_date, to_date):
    start, end = analysis_report.date_bounds(from_date, to_date)
    client = storage.client()
    latest = {}
    offset = 0
    while True:
        batch = (client.table('analysis_runs')
                 .select('id,media_id,model_name,model_version,task_type,raw_output,completed_at')
                 .eq('status', 'completed').eq('task_type', 'detection')
                 .gte('completed_at', start).lt('completed_at', end)
                 .order('completed_at', desc=True).order('id', desc=True)
                 .range(offset, offset + 499).execute().data)
        for run in batch:
            latest.setdefault(run['media_id'], run)
        offset += len(batch)
        if len(batch) < 500:
            break
        if offset >= MAX_RUNS:
            raise ValueError('This period contains too many runs. Choose a shorter date range.')
    return list(latest.values())


def rows(from_date, to_date):
    """Latest completed detection run per image in the selected completion period."""
    result = []
    for run in detection_runs(from_date, to_date):
        output = run.get('raw_output') or {}
        if run.get('task_type') != 'detection' or output.get('task_type') != 'detection':
            continue
        media = storage.media_record(run['media_id'])
        if not media or media.get('upload_status') != 'ready':
            continue
        detections = output.get('detections') or []
        base = {
            'image_id': media['id'], 'original_filename': media['original_filename'],
            'image_sha256': media.get('sha256'), 'image_width': media.get('width'),
            'image_height': media.get('height'), 'analysis_run_id': run['id'],
            'completed_at_utc': run.get('completed_at'), 'model_name': run.get('model_name'),
            'model_sha256': run.get('model_version'), 'input_size': output.get('input_size'),
            'confidence_threshold': output.get('confidence_threshold'),
            'nms_iou_threshold': output.get('nms_iou_threshold'), 'device': output.get('device'),
            'prediction_seconds': output.get('prediction_seconds'),
            'detection_count': len(detections),
        }
        for index, detection in enumerate(detections, 1):
            box = detection.get('xyxy') or [None] * 4
            result.append({**base, 'detection_index': index,
                           'class_id': detection.get('class_id'), 'class_label': detection.get('label'),
                           'confidence': detection.get('confidence'),
                           **dict(zip(('x1', 'y1', 'x2', 'y2'), box))})
        if not detections:
            result.append({**base, 'detection_index': None, 'class_id': None,
                           'class_label': None, 'confidence': None,
                           'x1': None, 'y1': None, 'x2': None, 'y2': None})
    return result


def csv_text(items):
    output = io.StringIO(newline='')
    writer = csv.DictWriter(output, fieldnames=FIELDS)
    writer.writeheader()
    for item in items:
        # Prevent untrusted filenames or model labels from becoming spreadsheet formulas.
        safe = {key: ("'" + value if isinstance(value, str) and value.lstrip().startswith(('=', '+', '-', '@'))
                       else value) for key, value in item.items()}
        writer.writerow(safe)
    return output.getvalue()
