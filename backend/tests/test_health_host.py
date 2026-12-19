from django.test import Client, override_settings


@override_settings(ALLOWED_HOSTS=["api.example.com"], SECURE_SSL_REDIRECT=True)
def test_health_answers_for_a_private_host_name(db):
    # Render's probe uses its private address as the Host header; it must still get 200.
    r = Client().get("/api/health", HTTP_HOST="10.237.25.41:10000")
    assert r.status_code == 200 and r.json() == {"status": "ok"}


@override_settings(ALLOWED_HOSTS=["api.example.com"])
def test_other_paths_still_check_the_host(db):
    r = Client().get("/api/auth/csrf", HTTP_HOST="10.237.25.41:10000")
    assert r.status_code == 400


import pytest


@pytest.mark.django_db
def test_api_answers_are_never_cached(client):
    r = client.get("/api/auth/csrf")
    assert r["Cache-Control"] == "no-store"
