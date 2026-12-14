# Ensemble dashboard repeatability check

Compared ten unchanged images uploaded through the dashboard with new direct API runs on the same localhost ensemble. Matched dashboard records by filename and checked the original SHA-256 in Supabase. Compared checkpoint hashes, settings, class summaries, per-box classes, scores (tolerance 1e-6) and original-image coordinates (tolerance 1e-4 px).

**Result: 10/10 passed.** Details and package versions are in `comparison.json`; direct responses are in `direct_predictions.json`. This tests dashboard persistence versus our local API, not parity with Dr. Shuvo's original WBF script or model accuracy.
