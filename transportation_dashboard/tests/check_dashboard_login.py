"""Run with: .venv/bin/python tests/check_dashboard_login.py"""

import os
import sys
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import app


async def fake_sign_in(email, password):
    assert (email, password) == ('reviewer@example.org', 'pass1234')
    return {'access_token': 'test-access', 'refresh_token': 'test-refresh', 'expires_in': 3600}


async def fake_get_user(token):
    return {'id': 'test-user', 'email': 'reviewer@example.org'} if token == 'test-access' else None


async def fake_sign_out(token):
    assert token == 'test-access'


with patch.dict(os.environ, {'APP_AUTH_ENABLED': '1', 'SUPABASE_URL': 'https://example.supabase.co',
                             'SUPABASE_PUBLISHABLE_KEY': 'sb_publishable_test'}), \
     patch.object(app.auth, 'sign_in', fake_sign_in), \
     patch.object(app.auth, 'get_user', fake_get_user), \
     patch.object(app.auth, 'sign_out', fake_sign_out):
    client = TestClient(app.app)
    assert client.get('/', follow_redirects=False).status_code == 303
    assert client.get('/login').status_code == 200
    assert client.get('/static/workspace.js', follow_redirects=False).status_code == 303
    assert client.get('/api/assets').status_code == 401
    assert client.post('/api/auth/login', json={'email': 'reviewer@example.org', 'password': 'pass1234'},
                       headers={'Origin': 'https://other.example'}).status_code == 403
    response = client.post('/api/auth/login', json={'email': 'reviewer@example.org', 'password': 'pass1234'},
                           headers={'Origin': 'http://testserver'})
    assert response.status_code == 200
    assert 'httponly' in response.headers['set-cookie'].lower()
    assert client.get('/api/auth/me').json()['email'] == 'reviewer@example.org'
    assert client.get('/').status_code == 200
    assert client.post('/api/auth/logout', headers={'Origin': 'http://testserver'}).status_code == 200
    assert client.get('/api/auth/me').status_code == 401

print('Dashboard login checks passed')
