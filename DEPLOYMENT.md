# Restricted hosting plan

The application is currently run locally. Do not expose either service by changing the local `127.0.0.1` startup commands to `0.0.0.0` on a personal computer. The dashboard holds a Supabase backend secret, and the model endpoint does not have its own login.

## Intended service layout

1. Deploy `YOLO11s_Pavement` as a **private** Python service. Install its `requirements.txt`, provision the team's compatible `weights/best.pt` through a private artifact source, and start `uvicorn api:app --host 0.0.0.0 --port $PORT`. Check `/health` after startup. The checkpoint is excluded from Git and must not be committed to make deployment work.
2. Deploy `transportation_dashboard` as the public HTTPS Python service. Install its `requirements.txt` and start **one worker** with `uvicorn app:app --host 0.0.0.0 --port $PORT`. Use `/health/live` for the host's liveness probe. The analysis queue is process local; multiple workers would create competing queues.
3. Set the dashboard service's secret environment variables: `SUPABASE_URL`, `SUPABASE_SECRET_KEY`, `SUPABASE_MEDIA_BUCKET`, `SUPABASE_ARTIFACTS_BUCKET`, `MODEL_API_URL` (the private model service's internal base URL), `APP_PUBLIC_ORIGIN` (the exact external `https://` origin), `APP_BASIC_AUTH_USER`, and a strong `APP_BASIC_AUTH_PASSWORD`. Do not put them in Git or a shared screenshot.
4. Keep both Supabase Storage buckets private. The dashboard serves previews through authenticated routes; do not issue public bucket URLs. Start with a separate test Supabase project or non-sensitive sample images for a demonstration.

The dashboard rejects nonlocal hosts unless `APP_PUBLIC_ORIGIN` is configured. In that mode, every route except `/health/live` requires HTTP Basic authentication. The host must provide HTTPS at the public edge. The model service must remain private because it has no independent authentication. Basic authentication is suitable for a small invited demo with shared credentials; individual accounts and access logs would be needed for a larger release.

## Before making a hosted link available

- Confirm the private service can load the exact checkpoint and reports its SHA-256 fingerprint in `/health`.
- Confirm the dashboard's **Upload images** page says the model is ready, then upload one permitted sample. Confirm the saved run, detection preview, and report. Shut down the model service and confirm the page says unavailable, the original still saves, and **Retry analysis** works when the service returns.
- Confirm an unauthenticated request to the dashboard gets `401`, an authenticated request succeeds, and a request with an unrelated `Host` or `Origin` is rejected.
- Confirm that `/health/live` reveals no database, model, or secret details.

Do not select paid hosting or publish a link until the team has chosen the host, funding, checkpoint delivery method, and who should receive credentials. Render's free web services sleep when idle and do not provide private-service access, so the two-service layout requires a paid private service or another host with equivalent private networking.
