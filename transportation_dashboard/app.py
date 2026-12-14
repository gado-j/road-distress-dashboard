from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Literal
import re
import io
import warnings
import zipfile
import os
from urllib.parse import urlsplit
from uuid import UUID

from PIL import Image, ImageDraw, UnidentifiedImageError
from starlette.concurrency import run_in_threadpool
import storage_backend as storage
import dashboard_auth as auth

from fastapi import FastAPI, File, UploadFile, HTTPException, Request
from fastapi.responses import FileResponse, RedirectResponse, JSONResponse, Response, HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
import asyncio

BASE_DIR = Path(__file__).parent
HAZARDS = ["Alligator Crack", "Longitudinal Crack", "Transverse Crack", "Pothole"]
RISKS = ["Low Risk", "Moderate Risk", "High Risk"]
@asynccontextmanager
async def lifespan(app):
    import analysis_jobs
    try:
        await run_in_threadpool(analysis_jobs.recover)
    except Exception:
        import logging
        logging.getLogger(__name__).warning("Analysis recovery unavailable; check database connection.")
    yield
    await run_in_threadpool(analysis_jobs.shutdown)

app = FastAPI(title="Road distress dashboard", version="1.2.0", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")
_refresh_lock = asyncio.Lock()
_recent_refresh = {}

@app.middleware("http")
async def local_development_only(request: Request, call_next):
    # Local development stays loopback-only. An explicit public origin and
    # Supabase Auth are required before accepting network requests.
    host = request.url.hostname
    origin = request.headers.get("origin")
    local = host in {"127.0.0.1", "localhost", "::1", "testserver"} and request.client and request.client.host in {"127.0.0.1", "::1", "testclient"}
    public_origin = os.environ.get('APP_PUBLIC_ORIGIN', '').rstrip('/')
    expected_host = urlsplit(public_origin).hostname if public_origin.startswith('https://') else None
    if not local:
        if not expected_host or host != expected_host:
            return JSONResponse({"detail": "Public access is not configured for this host."}, status_code=403)
    expected_origin = f"{request.url.scheme}://{request.url.netloc}" if local else public_origin
    if origin and origin != expected_origin:
        return JSONResponse({"detail": "Cross-origin requests are not allowed."}, status_code=403)
    if request.method not in {"GET", "HEAD", "OPTIONS"} and auth.enabled() and origin != expected_origin:
        return JSONResponse({"detail": "Same-origin request required."}, status_code=403)
    tokens = None
    if auth.enabled() and request.url.path not in {'/login', '/api/auth/login', '/health/live', '/static/login.css'}:
        try:
            access = request.cookies.get(auth.ACCESS_COOKIE)
            user = await auth.get_user(access) if access else None
            if not user and request.cookies.get(auth.REFRESH_COOKIE):
                async with _refresh_lock:
                    old = request.cookies[auth.REFRESH_COOKIE]
                    now = datetime.now(timezone.utc).timestamp()
                    for key, (_, deadline) in list(_recent_refresh.items()):
                        if deadline < now:
                            del _recent_refresh[key]
                    tokens = _recent_refresh.get(old, (None, 0))[0]
                    if not tokens:
                        tokens = await auth.refresh(old)
                        if tokens:
                            _recent_refresh[old] = (tokens, now + 30)
                    user = await auth.get_user(tokens['access_token']) if tokens else None
        except HTTPException as exc:
            return JSONResponse({'detail': exc.detail}, status_code=exc.status_code)
        if not user:
            if request.url.path == '/' or request.url.path.startswith('/static/'):
                return RedirectResponse('/login', status_code=303)
            return JSONResponse({'detail': 'Sign in required.'}, status_code=401)
        request.state.user = user
    response = await call_next(request)
    if tokens:
        auth.set_cookies(response, tokens, secure=not local)
    response.headers["Cache-Control"] = "no-store"
    return response


class LoginRequest(BaseModel):
    email: str
    password: str


@app.get('/login', include_in_schema=False)
def login_page():
    if not auth.enabled():
        return RedirectResponse('/')
    return FileResponse(BASE_DIR / 'static' / 'login.html')


@app.post('/api/auth/login', include_in_schema=False)
async def login(payload: LoginRequest, request: Request):
    if not auth.enabled():
        raise HTTPException(404, 'Login is not enabled.')
    if len(payload.email) > 254 or len(payload.password) > 1024:
        raise HTTPException(400, 'Invalid credentials.')
    tokens = await auth.sign_in(payload.email.strip(), payload.password)
    response = JSONResponse({'status': 'signed_in'})
    auth.set_cookies(response, tokens, secure=request.url.hostname not in {'127.0.0.1', 'localhost', 'testserver'})
    return response


@app.get('/api/auth/me', include_in_schema=False)
def current_user(request: Request):
    if not auth.enabled():
        return {'email': None, 'auth_enabled': False}
    return {'email': request.state.user.get('email'), 'auth_enabled': True}


@app.post('/api/auth/logout', include_in_schema=False)
async def logout(request: Request):
    if auth.enabled() and request.cookies.get(auth.ACCESS_COOKIE):
        await auth.sign_out(request.cookies[auth.ACCESS_COOKIE])
    response = JSONResponse({'status': 'signed_out'})
    auth.clear_cookies(response)
    return response

@app.get('/health/live', include_in_schema=False)
def live():
    return {'status': 'ok'}

class PredictionRequest(BaseModel):
    vehicle_id: str = Field(examples=["V-204"])
    speed_kph: float = Field(ge=0, le=160)
    delay_minutes: float = Field(ge=0)
    vehicle_age_years: float = Field(ge=0)
    weather_risk: float = Field(ge=0, le=1)

class PredictionResponse(BaseModel):
    vehicle_id: str
    risk_score: float
    risk_band: Literal["low", "watch", "high"]
    model_name: str
    evaluated_at: datetime

class RiskModel:
    """Replace predict() with a trained sklearn, PyTorch, or TensorFlow model."""
    name = "baseline-operational-risk-v1"
    def predict(self, payload: PredictionRequest) -> float:
        risk = (0.035 * payload.delay_minutes + 0.050 * payload.vehicle_age_years +
                0.45 * payload.weather_risk + (0.12 if payload.speed_kph < 18 else 0))
        return round(min(1.0, max(0.0, risk)), 2)

model = RiskModel()
DATA_FILE = BASE_DIR / "data.csv"
FLEET = [
    {"id":"V-204","route":"Riverside → Central","status":"Delayed","eta":"+11 min","risk":.82,"left":52,"top":34},
    {"id":"V-118","route":"North Loop","status":"On time","eta":"2 min","risk":.21,"left":28,"top":58},
    {"id":"V-307","route":"Airport Express","status":"Weather watch","eta":"+6 min","risk":.63,"left":72,"top":54},
    {"id":"V-091","route":"Harbor Line","status":"On time","eta":"4 min","risk":.14,"left":44,"top":76},
]
ALERTS = [
    {"id":"A-719","severity":"High","title":"V-204 likely to miss Central transfer","detail":"Delay trend crossed the 15-minute intervention threshold.","action":"Dispatch spare from Depot 3","risk":.82},
    {"id":"A-720","severity":"Watch","title":"Airport Express exposure to storm cell","detail":"Rain intensity is rising along the east corridor.","action":"Notify route supervisor","risk":.63},
    {"id":"A-721","severity":"Watch","title":"North Loop headway widening","detail":"Two departures are 7 minutes apart during peak demand.","action":"Hold next departure","risk":.47},
]

@app.get("/", include_in_schema=False)
def dashboard(): return FileResponse(BASE_DIR / "static" / "index.html")

@app.get("/api/overview")
def overview():
    return {"updated_at":datetime.now(timezone.utc).isoformat(), "metrics":{"active_vehicles":48,"on_time_rate":91.4,"open_alerts":len(ALERTS),"estimated_impacts":126}, "fleet":FLEET, "alerts":ALERTS, "demand":[42,46,55,68,79,88,92,84,71,63,52,47], "demand_labels":["06","07","08","09","10","11","12","13","14","15","16","17"]}

@app.post("/api/predict", response_model=PredictionResponse)
def predict(payload: PredictionRequest):
    score=model.predict(payload)
    band: Literal["low","watch","high"] = "high" if score >= .70 else "watch" if score >= .40 else "low"
    return PredictionResponse(vehicle_id=payload.vehicle_id, risk_score=score, risk_band=band, model_name=model.name, evaluated_at=datetime.now(timezone.utc))

@app.get("/api/marks")
def marks_data() -> dict:
    """Read a local id/marks CSV or TSV placed beside app.py."""
    if not DATA_FILE.exists():
        return {"rows": [], "source": None}
    lines = [line.strip() for line in DATA_FILE.read_text(encoding="utf-8-sig").splitlines() if line.strip()]
    rows = []
    for line in lines:
        parts = re.split(r"[,;\t]", line)
        if len(parts) >= 2:
            try:
                if parts[0].strip().lower() == "id":
                    continue
                rows.append({"id": parts[0].strip(), "marks": float(parts[1].strip())})
            except ValueError:
                continue
    return {"rows": rows, "source": DATA_FILE.name}

@app.get("/api/health")
def health():
    try:
        return storage.check_connection()
    except Exception:
        raise HTTPException(503, "Supabase is unavailable or its tables/private buckets are not configured.")

@app.get('/api/model-health')
def model_health():
    """Expose readiness without disclosing the model service's internal address."""
    import httpx
    from test_model_connection import MODEL_API_URL
    try:
        response = httpx.get(f'{MODEL_API_URL}/health', timeout=3.0)
        response.raise_for_status()
        payload = response.json()
        if payload.get('status') != 'ready' or payload.get('task_type') != 'detection':
            raise ValueError('Unexpected model health response')
        return {'status': 'ready', 'model_name': payload.get('model_name', 'YOLO11s Pavement')}
    except (httpx.HTTPError, ValueError):
        return JSONResponse({'status': 'unavailable', 'detail': 'Model service is unavailable. Saved images can be retried later.'}, status_code=503)

@app.get("/api/assets")
def assets():
    try:
        rows = storage.list_assets()
        return {"assets": rows, "count": len(rows), "source": "supabase"}
    except Exception:
        raise HTTPException(503, "Could not load inspection records from Supabase.")


@app.get('/api/reports/analysis', response_class=HTMLResponse)
def analysis_report(from_date: date, to_date: date):
    """Printable report of completed runs, filtered by completion day in Texas time."""
    import analysis_report as report
    try:
        runs = report.completed_runs(from_date, to_date)
        return HTMLResponse(report.render(from_date, to_date, runs))
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    except Exception:
        raise HTTPException(503, 'Could not generate the analysis report from saved records.')


@app.get('/api/reports/comparison')
def comparison_report(from_date: date, to_date: date, format: Literal['csv', 'json'] = 'csv'):
    """Export latest saved detection per image for direct-run comparison."""
    import comparison_export
    try:
        rows = comparison_export.rows(from_date, to_date)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    except Exception:
        raise HTTPException(503, 'Could not export saved detection results.')
    stem = f'detection-comparison-{from_date.isoformat()}-to-{to_date.isoformat()}'
    if format == 'json':
        return JSONResponse({'from_date': from_date.isoformat(), 'to_date': to_date.isoformat(),
                             'date_basis': 'analysis completion in America/Chicago',
                             'rows': rows},
                            headers={'Content-Disposition': f'attachment; filename="{stem}.json"'})
    return Response(comparison_export.csv_text(rows), media_type='text/csv; charset=utf-8',
                    headers={'Content-Disposition': f'attachment; filename="{stem}.csv"'})

@app.post("/api/upload-images")
async def upload_images(files: list[UploadFile] = File(...)):
    if not 1 <= len(files) <= 10:
        raise HTTPException(422, "Select between 1 and 10 images per upload.")
    saved, errors, analysis_errors = [], [], []
    for upload in files:
        name = Path((upload.filename or "image").replace("\\", "/")).name
        try:
            content = await upload.read(20 * 1024 * 1024 + 1)
            if len(content) > 20 * 1024 * 1024:
                errors.append({"name": name, "error": "Image exceeds the 20 MB upload limit."})
                continue
            await save_and_queue_image(content, name, saved, errors, analysis_errors)
        finally:
            await upload.close()
    return JSONResponse({"saved": saved, "count": len(saved), "errors": errors, "analysis_errors": analysis_errors}, status_code=201 if saved else 422)


async def save_and_queue_image(content, name, saved, errors, analysis_errors):
    """Use identical validation, storage, and model queueing for direct and ZIP uploads."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error', Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(content)) as image:
                fmt, (width, height) = image.format, image.size
                image.verify()
        types = {'JPEG': ('image/jpeg', '.jpg'), 'PNG': ('image/png', '.png'), 'WEBP': ('image/webp', '.webp')}
        if fmt not in types:
            raise ValueError('Unsupported image format')
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError, Image.DecompressionBombWarning):
        errors.append({'name': name, 'error': 'Choose a valid JPEG, PNG, or WebP image.'})
        return
    mime, suffix = types[fmt]
    try:
        item = await run_in_threadpool(storage.save_image, content, name, mime, width, height, suffix)
        saved.append(item)
        try:
            import analysis_jobs
            record = await run_in_threadpool(storage.media_record, item['id'])
            item.update(await run_in_threadpool(analysis_jobs.enqueue, record))
            item['analysis_status'] = 'queued'
        except Exception:
            analysis_errors.append({'id': item['id'], 'name': name, 'error': 'Original saved, but analysis could not be queued. Open its details and retry.'})
    except Exception:
        errors.append({'name': name, 'error': 'Could not save image to Supabase.'})


@app.post('/api/upload-zip')
async def upload_zip(file: UploadFile = File(...)):
    """Inspect archive members without extracting paths; save valid images only."""
    saved, errors, analysis_errors, skipped = [], [], [], []
    try:
        if not (file.filename or '').lower().endswith('.zip'):
            raise HTTPException(422, 'Choose a ZIP archive.')
        file.file.seek(0, io.SEEK_END)
        if file.file.tell() > 100 * 1024 * 1024:
            raise HTTPException(413, 'ZIP archive exceeds the 100 MB limit.')
        file.file.seek(0)
        try:
            archive = zipfile.ZipFile(file.file)
        except (zipfile.BadZipFile, OSError):
            raise HTTPException(422, 'ZIP archive is invalid or incomplete.')
        with archive:
            members = [info for info in archive.infolist() if not info.is_dir()]
            if len(members) > 500:
                raise HTTPException(413, 'ZIP contains more than 500 files.')
            if sum(info.file_size for info in members) > 200 * 1024 * 1024:
                raise HTTPException(413, 'ZIP contents exceed the 200 MB uncompressed limit.')
            image_members = []
            for info in members:
                name = Path(info.filename.replace('\\', '/')).name
                if not name or Path(name).suffix.lower() not in {'.jpg', '.jpeg', '.png', '.webp'}:
                    skipped.append({'name': info.filename, 'reason': 'Not an image file.'})
                elif info.file_size > 20 * 1024 * 1024 or (info.compress_size and info.file_size > 200 * info.compress_size):
                    skipped.append({'name': info.filename, 'reason': 'Image exceeds size or compression limits.'})
                elif info.flag_bits & 1:
                    skipped.append({'name': info.filename, 'reason': 'Encrypted image cannot be read.'})
                else:
                    image_members.append((info, name))
            if len(image_members) > 50:
                raise HTTPException(413, 'ZIP contains more than 50 candidate images.')
            for info, name in image_members:
                try:
                    content = archive.read(info)
                except (zipfile.BadZipFile, RuntimeError, OSError, NotImplementedError):
                    skipped.append({'name': info.filename, 'reason': 'Image entry is unreadable.'})
                    continue
                before = len(errors)
                await save_and_queue_image(content, name, saved, errors, analysis_errors)
                if len(errors) > before and errors[-1]['error'].startswith('Choose a valid'):
                    errors.pop()
                    skipped.append({'name': info.filename, 'reason': 'File contents are not a valid supported image.'})
        return JSONResponse({'saved': saved, 'count': len(saved), 'errors': errors,
                             'analysis_errors': analysis_errors, 'skipped': skipped,
                             'skipped_count': len(skipped)}, status_code=201 if saved else 422)
    finally:
        await file.close()

@app.get("/api/assets/{asset_id}/preview")
def preview(asset_id: UUID):
    try:
        record = storage.media_record(asset_id)
        if not record or record['upload_status'] != 'ready':
            raise HTTPException(404, "Image not found")
        return RedirectResponse(storage.preview_url(record))
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(503, "Could not retrieve image preview.")

@app.delete("/api/assets/{asset_id}")
def delete_asset(asset_id: UUID):
    try:
        record = storage.media_record(asset_id)
        if not record:
            raise HTTPException(404, "Image not found")
        if not storage.delete_unanalyzed(record):
            raise HTTPException(409, "This image has analysis or review history and cannot be deleted here.")
        return {"deleted": record['original_filename']}
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(503, "Image cleanup could not be completed. Retry to finish removal.")

@app.post("/api/assets/{asset_id}/annotate")
def annotate(asset_id: UUID):
    # Supabase reviews require a verified auth.users identity, never a typed name.
    raise HTTPException(503, "Expert annotations require reviewer authentication, which is not configured yet.")

@app.get("/api/assets/{asset_id}/history")
def history(asset_id: UUID):
    try:
        if not storage.media_record(asset_id):
            raise HTTPException(404, "Image not found")
        rows = storage.client().table('expert_reviews').select('*').eq('media_id', str(asset_id)).order('created_at', desc=True).execute().data
        return {"history": rows}
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(503, "Could not load review history.")


@app.post("/api/assets/{asset_id}/analyze", status_code=202)
def analyze_asset(asset_id: UUID):
    import analysis_jobs
    try:
        record = storage.media_record(asset_id)
        if not record or record['upload_status'] != 'ready':
            raise HTTPException(404, "Image not found")
        return analysis_jobs.enqueue(record)
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(503, "Could not queue analysis. Original image is safe; retry shortly.")


@app.get('/api/analysis/{run_id}/detections-preview')
def detections_preview(run_id: UUID):
    """Draw saved YOLO boxes over the original; this never reruns inference."""
    try:
        c = storage.client()
        rows = c.table('analysis_runs').select('media_id,status,raw_output').eq('id', str(run_id)).limit(1).execute().data
        if not rows or rows[0]['status'] != 'completed':
            raise HTTPException(404, 'Completed analysis not found')
        result = rows[0].get('raw_output') or {}
        if result.get('task_type') != 'detection' or result.get('model_name') not in ('YOLO11s Pavement', 'Pavement WBF Ensemble'):
            raise HTTPException(404, 'Detection preview not found')
        record = storage.media_record(rows[0]['media_id'])
        if not record or record['upload_status'] != 'ready':
            raise HTTPException(404, 'Original image not found')
        original = c.storage.from_(record['bucket_id']).download(record['object_path'])
        with Image.open(io.BytesIO(original)) as source:
            canvas = source.convert('RGB')
        draw = ImageDraw.Draw(canvas)
        for item in result.get('detections', []):
            box = item['xyxy']
            color = '#db6b4f' if item['label'] == 'Manhole' else '#00a5aa'
            draw.rectangle(box, outline=color, width=max(2, canvas.width // 500))
            label = f"{item['label']} {item['confidence']:.2f}"
            x, y = int(box[0]), max(0, int(box[1])-17)
            draw.rectangle((x,y,min(canvas.width,x+len(label)*7+5),y+15), fill='#102b36')
            draw.text((x+2,y+1), label, fill='white')
        output = io.BytesIO()
        canvas.save(output, format='JPEG', quality=88)
        return Response(output.getvalue(), media_type='image/jpeg', headers={'Cache-Control':'no-store'})
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(503, 'Could not render saved detections.')

@app.get("/api/analysis/{run_id}/{kind}")
def analysis_artifact(run_id: UUID, kind: Literal['mask', 'overlay']):
    try:
        c = storage.client()
        runs = c.table('analysis_runs').select('status').eq('id', str(run_id)).execute().data
        if not runs or runs[0]['status'] != 'completed':
            raise HTTPException(404, "Completed analysis not found")
        rows = c.table('analysis_artifacts').select('*').eq('analysis_run_id', str(run_id)).eq('artifact_type', kind).execute().data
        if not rows:
            raise HTTPException(404, "Artifact not found")
        return RedirectResponse(storage.preview_url(rows[0]))
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(503, "Could not retrieve analysis artifact.")


@app.post("/api/assets/{asset_id}/analyze-preview")
def analyze_preview(asset_id: UUID):
    import httpx
    from test_model_connection import request_analysis_bytes

    # Find the saved image.
    record = storage.media_record(asset_id)

    if not record or record["upload_status"] != "ready":
        raise HTTPException(404, "Image not found.")

    # Retrieve its original bytes.
    try:
        image_bytes = (
            storage.client()
            .storage.from_(record["bucket_id"])
            .download(record["object_path"])
        )
    except Exception:
        raise HTTPException(503, "Could not download the saved image.")

    # Ask the separate model API to analyze it.
    try:
        return request_analysis_bytes(
            image_bytes,
            record["original_filename"],
        )
    except httpx.HTTPStatusError:
        raise HTTPException(502, "The model API rejected the image.")
    except httpx.RequestError:
        raise HTTPException(
            503,
            "Could not reach the model API. Check that port 8020 is running.",
        )
