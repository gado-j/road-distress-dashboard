"""Offline checks for checkpoint-driven labels and reproducible exports."""
import csv
import io
import sys
from datetime import date
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import analysis_jobs
import comparison_export

record = {'width': 1200, 'height': 900}
response = {
    'status': 'completed', 'model_name': 'YOLO11s Pavement', 'task_type': 'detection',
    'image_width': 1200, 'image_height': 900, 'input_size': 960,
    'confidence_threshold': 0.10, 'nms_iou_threshold': 0.50,
    'model_version': 'a' * 64, 'prediction_seconds': 1.2, 'device': 'cpu',
    'class_names': ['Crack', 'New distress'],
    'classes': [{'class_id': 1, 'label': 'New distress', 'detection_count': 1}],
    'detections': [{'class_id': 1, 'label': 'New distress', 'confidence': 0.74,
                    'xyxy': [10.2, 20.3, 50.4, 60.5]}],
}
normalized = analysis_jobs.normalize_result(response, record)
assert normalized['class_names'] == ['Crack', 'New distress']
try:
    analysis_jobs.normalize_result({**response, 'detections': [{**response['detections'][0], 'label': 'Wrong'}]}, record)
    raise AssertionError('Mismatched checkpoint label was accepted')
except ValueError:
    pass

run = {'id': 'run-1', 'media_id': 'image-1', 'task_type': 'detection',
       'model_name': 'YOLO11s Pavement', 'model_version': 'a' * 64,
       'completed_at': '2026-12-07T15:00:00+00:00', 'raw_output': normalized}
media = {'id': 'image-1', 'original_filename': '=road.jpg', 'sha256': 'b' * 64,
         'width': 1200, 'height': 900, 'upload_status': 'ready'}
class Query:
    def __init__(self): self.filters = []
    def select(self, *_): return self
    def eq(self, key, value): self.filters.append((key, value)); return self
    def gte(self, *_): return self
    def lt(self, *_): return self
    def order(self, *_ , **__): return self
    def range(self, *_): return self
    def execute(self): return type('Result', (), {'data': [run, {**run, 'id': 'older'}]})()
query = Query()
with patch.object(comparison_export.storage, 'client', return_value=type('Client', (), {'table': lambda _self, _name: query})()):
    latest = comparison_export.detection_runs(date(2026, 12, 7), date(2026, 12, 7))
assert len(latest) == 1 and latest[0]['id'] == 'run-1'
assert ('task_type', 'detection') in query.filters
with patch.object(comparison_export, 'detection_runs', return_value=[run]), \
        patch.object(comparison_export.storage, 'media_record', return_value=media):
    items = comparison_export.rows(date(2026, 12, 7), date(2026, 12, 7))
assert len(items) == 1 and items[0]['class_id'] == 1
assert items[0]['model_sha256'] == 'a' * 64 and items[0]['image_sha256'] == 'b' * 64
assert [items[0][k] for k in ('x1', 'y1', 'x2', 'y2')] == [10.2, 20.3, 50.4, 60.5]
csv_rows = list(csv.DictReader(io.StringIO(comparison_export.csv_text(items))))
assert csv_rows[0]['original_filename'] == "'=road.jpg"
assert csv_rows[0]['class_label'] == 'New distress'

with patch.object(comparison_export, 'detection_runs', return_value=[
        {**run, 'raw_output': {**normalized, 'detections': []}}]), \
        patch.object(comparison_export.storage, 'media_record', return_value=media):
    empty = comparison_export.rows(date(2026, 12, 7), date(2026, 12, 7))
assert len(empty) == 1 and empty[0]['detection_count'] == 0 and empty[0]['class_id'] is None
print('Checkpoint-driven labels, detection export, and zero-detection rows passed')
