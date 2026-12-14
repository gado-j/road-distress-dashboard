# Road Distress Dashboard backend and interface

See the [repository README](../README.md) for complete installation and startup
instructions. Start this backend in its own environment on port 8010, alongside
the model API on port 8020.

To use Dr. Shuvo's four-model WBF API, run `ensemble_api:app` from
`YOLO11s_Pavement` on port 8020 and set `ROAD_MODEL_NAME=Pavement WBF Ensemble`
in this dashboard's ignored `.env.local`. See
[ensemble setup](../YOLO11s_Pavement/ENSEMBLE_SETUP.md). Restart both services.

New image uploads are saved to private Supabase Storage and analyzed automatically.
Saved predictions populate recent inspections and charts. Failed analyses retain
the original and can be retried. The model's accuracy is not validated by a
successful run; results require expert review.

- [Database setup](supabase/README.md)
- [Automatic model integration](MODEL_INTEGRATION.md)

Backend credentials belong only in an ignored `.env.local`. Run locally on
127.0.0.1 with one Uvicorn worker. Supabase email/password login is available
with `APP_AUTH_ENABLED=1` and is mandatory when `APP_PUBLIC_ORIGIN` is set.
Add `SUPABASE_PUBLISHABLE_KEY` to `.env.local`, create users in Supabase
Authentication → Users, and disable public sign-up. All signed-in users currently
share the same inspection workspace; per-user data ownership is not implemented.
