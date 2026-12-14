# Restricted hosting plan

## Oracle Cloud status (December 14, 2026)

An Oracle Cloud Always Free trial account, VCN with internet connectivity, public subnet, and a proposed Ubuntu 24.04 `VM.Standard.A1.Flex` instance (2 OCPUs, 12 GB RAM) were configured. **No instance was created:** Oracle returned `Out of capacity for shape VM.Standard.A1.Flex in availability domain AD-1` when Create was submitted. Hosting, SSH access, public HTTPS, and the complete four-model ensemble have not been tested on Oracle. Do not advertise a live hosted URL yet.

When A1 capacity is available, finish the instance creation with a public IPv4 address and a saved private SSH key. The default boot volume counts toward Oracle's Always Free storage allowance; review the account's actual usage before provisioning more storage. Install the four model checkpoints separately from Git, then configure the two local services, private Supabase backend credentials, HTTPS reverse proxy, and login. Keep the model API reachable only from the VM, run one dashboard worker, and verify upload → saved detections → report and unauthenticated access rejection before sharing a link. The [local README](README.md) and [ensemble setup](YOLO11s_Pavement/ENSEMBLE_SETUP.md) supply the run commands and checkpoint layout; public deployment requires additional configuration.

Oracle account registration required a payment card for identity verification. The card used for the initial sign-up is personal; the team should move the deployment to an institution-controlled account and billing identity before treating this as a maintained service. Do not share the Oracle account password, the dashboard Supabase secret, or SSH private keys by email or in this repository.

The application is currently run locally. Do not expose either service by changing the local `127.0.0.1` startup commands to `0.0.0.0` on a personal computer. The dashboard holds a Supabase backend secret, and the model endpoint does not have its own login.

## Render Free feasibility check (December 8, 2026)

Render's free web service has 512 MB RAM and sleeps after 15 minutes without incoming traffic. A free web service cannot receive private-network traffic, so it cannot serve as the private YOLO API in the two-service layout below. In a local macOS process using the supplied `best.pt`, the YOLO model peaked at approximately **573 MB** after one 960-pixel inference (and about 276 MB just after loading). Separate 640- and 512-pixel trials peaked at about 488 MB and 471 MB. Those are local measurements rather than Linux hosting benchmarks, but the 960-pixel result exceeds Render Free's entire memory allowance before including the dashboard. Lowering the input size would change the model's inference setting and would not represent the team's reported 960-pixel configuration.

The 18 MB checkpoint is excluded from GitHub. It also needs a private delivery path at deployment; putting `best.pt` in the public repository is not an acceptable shortcut. Supabase Free currently includes 1 GB of Storage, so a separate private model bucket is one possible delivery path, subject to the team's permission to store that checkpoint there.

**Conclusion:** a free Render dashboard could display existing saved results, but the current full 960-pixel upload-and-analyze workflow should not be presented as ready for Render Free. Use a host with enough memory for the model, or treat a free Render page as an explicitly read-only demonstration until another private model service is available. Verify memory on the final Linux host before announcing a live link.

## Intended service layout

1. Deploy `YOLO11s_Pavement` as a **private** Python service. Install its `requirements.txt`, provision the team's compatible `weights/best.pt` through a private artifact source, and start `uvicorn api:app --host 0.0.0.0 --port $PORT`. Check `/health` after startup. The checkpoint is excluded from Git and must not be committed to make deployment work.
2. Deploy `transportation_dashboard` as the public HTTPS Python service. Install its `requirements.txt` and start **one worker** with `uvicorn app:app --host 0.0.0.0 --port $PORT`. Use `/health/live` for the host's liveness probe. The analysis queue is process local; multiple workers would create competing queues.
3. Set the dashboard service's environment variables: `SUPABASE_URL`, `SUPABASE_SECRET_KEY`, `SUPABASE_PUBLISHABLE_KEY`, `SUPABASE_MEDIA_BUCKET`, `SUPABASE_ARTIFACTS_BUCKET`, `MODEL_API_URL` (the private model service's internal base URL), and `APP_PUBLIC_ORIGIN` (the exact external `https://` origin). Keep the secret key out of Git and screenshots. Create team accounts under Supabase Authentication → Users; disable public sign-up.
4. Keep both Supabase Storage buckets private. The dashboard serves previews through authenticated routes; do not issue public bucket URLs. Start with a separate test Supabase project or non-sensitive sample images for a demonstration.

The dashboard rejects nonlocal hosts unless `APP_PUBLIC_ORIGIN` is configured. In that mode, Supabase Auth email/password sign-in is required. Only the login page, its stylesheet, sign-in API, and `/health/live` are publicly reachable. The host must provide HTTPS at the public edge. The model service must remain private because it has no independent authentication. Auth grants access to the shared workspace; it does not yet provide per-user ownership of inspection records.

## Before making a hosted link available

- Confirm the private service can load the exact checkpoint and reports its SHA-256 fingerprint in `/health`.
- Confirm the dashboard's **Upload images** page says the model is ready, then upload one permitted sample. Confirm the saved run, detection preview, and report. Shut down the model service and confirm the page says unavailable, the original still saves, and **Retry analysis** works when the service returns.
- Confirm an unauthenticated API request gets `401`, the homepage redirects to `/login`, an invited user can sign in and out, and an unrelated `Host` or `Origin` is rejected.
- Confirm that `/health/live` reveals no database, model, or secret details.

Do not select paid hosting or publish a link until the team has chosen the host, funding, checkpoint delivery method, and who should receive credentials. Render's free web services sleep when idle and do not provide private-service access, so the two-service layout requires a paid private service or another host with equivalent private networking.
