"""Server-side Supabase Auth for the shared inspection workspace."""

import os
from urllib.parse import urlsplit

import httpx
from fastapi import HTTPException

ACCESS_COOKIE = "road_dashboard_access"
REFRESH_COOKIE = "road_dashboard_refresh"


def enabled():
    return os.getenv("APP_AUTH_ENABLED", "").lower() in {"1", "true", "yes"} or bool(os.getenv("APP_PUBLIC_ORIGIN"))


def config():
    url = os.getenv("SUPABASE_URL", "").rstrip("/")
    key = os.getenv("SUPABASE_PUBLISHABLE_KEY", "")
    if urlsplit(url).scheme != "https" or not key:
        raise HTTPException(503, "Dashboard login is not configured.")
    return f"{url}/auth/v1", {"apikey": key}


async def sign_in(email: str, password: str):
    url, headers = config()
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.post(f"{url}/token?grant_type=password", headers=headers,
                                         json={"email": email, "password": password})
    except httpx.HTTPError:
        raise HTTPException(503, "Authentication service is unavailable.")
    if response.status_code in (400, 401, 403, 422):
        raise HTTPException(401, "Invalid email or password.")
    if response.status_code != 200:
        raise HTTPException(503, "Authentication service is unavailable.")
    return response.json()


async def get_user(access_token: str):
    url, headers = config()
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.get(f"{url}/user", headers={**headers, "Authorization": f"Bearer {access_token}"})
    except httpx.HTTPError:
        raise HTTPException(503, "Authentication service is unavailable.")
    if response.status_code in (401, 403):
        return None
    if response.status_code != 200:
        raise HTTPException(503, "Authentication service is unavailable.")
    user = response.json()
    if not user.get("id") or user.get("is_anonymous"):
        return None
    return user


async def refresh(refresh_token: str):
    url, headers = config()
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.post(f"{url}/token?grant_type=refresh_token", headers=headers,
                                         json={"refresh_token": refresh_token})
    except httpx.HTTPError:
        raise HTTPException(503, "Authentication service is unavailable.")
    if response.status_code in (400, 401, 403):
        return None
    if response.status_code != 200:
        raise HTTPException(503, "Authentication service is unavailable.")
    return response.json()


async def sign_out(access_token: str):
    url, headers = config()
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            await client.post(f"{url}/logout", headers={**headers, "Authorization": f"Bearer {access_token}"})
    except httpx.HTTPError:
        pass  # Local cookies are cleared even when upstream sign-out is unavailable.


def set_cookies(response, tokens, secure):
    for name, value, max_age in (
        (ACCESS_COOKIE, tokens["access_token"], int(tokens.get("expires_in", 3600))),
        (REFRESH_COOKIE, tokens["refresh_token"], 30 * 86400),
    ):
        response.set_cookie(name, value, max_age=max_age, httponly=True,
                            secure=secure, samesite="lax", path="/")


def clear_cookies(response):
    response.delete_cookie(ACCESS_COOKIE, path="/")
    response.delete_cookie(REFRESH_COOKIE, path="/")
