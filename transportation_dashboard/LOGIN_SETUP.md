# Team sign-in setup

The dashboard now uses Supabase Auth email/password accounts. It checks every
protected request on the FastAPI server; the Supabase backend secret remains on
the server. All signed-in users currently access the same inspection workspace.

1. In the **same Supabase project** as `SUPABASE_URL`, open **Authentication → Providers → Email** and turn off public sign-up. Leave email/password sign-in enabled.
2. Open **Authentication → Users → Add user → Create new user** for each teammate and set a unique strong password. Share it through a secure channel. This dashboard currently provides sign-in only; invitation, password-change, and password-reset links need additional flows before those workflows are used.
3. Open **Project Settings → API Keys** and copy the **publishable** key into the ignored `transportation_dashboard/.env.local`:

   ```ini
   SUPABASE_PUBLISHABLE_KEY=sb_publishable_...
   APP_AUTH_ENABLED=1
   ```

   Keep the existing `SUPABASE_URL` and `SUPABASE_SECRET_KEY` on the backend.
   Do not paste either key into chat or commit `.env.local`.
4. Restart the dashboard server and open `http://127.0.0.1:8010/`. It should redirect to `/login`. Sign in with the account created above and use **Sign out** in the top bar when done.

For HTTPS deployment, set `APP_PUBLIC_ORIGIN=https://your-dashboard-host` on
the server. This enables login automatically. Only `/login`, its stylesheet,
`/api/auth/login`, and `/health/live` are public. Keep the model API private.

This is a shared team login, not per-user authorization. Before wider access,
add ownership/roles to inspection records and enforce them in the API or RLS.
