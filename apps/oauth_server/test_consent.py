"""Consent must retain CSRF/PKCE and allow trusted MCP callback redirects in CSP."""

import base64
import hashlib
from urllib.parse import parse_qs, urlencode, urlsplit

import pytest
from django.test import Client
from oauth2_provider.models import get_application_model, get_grant_model


@pytest.mark.django_db
@pytest.mark.parametrize(
    "callback",
    [
        "https://chatgpt.com/connector/oauth/isolated-test",
        "https://claude.ai/api/mcp/auth_callback",
    ],
)
def test_consent_callback_policy_and_pkce_roundtrip(user, settings, callback):
    settings.CSP_REPORT_ONLY = False
    application_model = get_application_model()
    application = application_model.objects.create(
        name="Isolated MCP client",
        client_type=application_model.CLIENT_PUBLIC,
        authorization_grant_type=application_model.GRANT_AUTHORIZATION_CODE,
        redirect_uris=callback,
    )
    verifier = "v" * 64
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    params = {
        "response_type": "code",
        "client_id": application.client_id,
        "redirect_uri": callback,
        "scope": "mcp",
        "state": "isolated-regression-test",
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    }
    client = Client(enforce_csrf_checks=True)
    client.force_login(user)
    response = client.get("/oauth/authorize/?" + urlencode(params), secure=True)
    assert response.status_code == 200
    policy = response.headers["Content-Security-Policy"]
    form_action = next(
        part.strip().split()[1:] for part in policy.split(";") if part.strip().startswith("form-action ")
    )
    origin = "{0.scheme}://{0.netloc}".format(urlsplit(callback))
    assert origin in form_action
    assert {"https://claude.ai", "https://claude.com", "https://chatgpt.com"} <= set(form_action)
    assert "'self'" in form_action
    assert "*" not in form_action
    assert "https:" not in form_action
    assert "https://evil.example" not in form_action
    form = response.context["form"]
    payload = {field.name: field.value() or "" for field in form if field.is_hidden}
    payload.update(allow="Authorize", csrfmiddlewaretoken=client.cookies["csrftoken"].value)
    assert payload["code_challenge"] == challenge
    response = client.post("/oauth/authorize/", data=payload, secure=True, HTTP_ORIGIN="https://testserver")
    assert response.status_code == 302
    redirected = urlsplit(response.url)
    assert redirected._replace(query="", fragment="").geturl() == callback
    query = parse_qs(redirected.query)
    assert query["state"] == [params["state"]]
    assert query["code"]
    assert get_grant_model().objects.filter(application=application, user=user).exists()
    token = client.post(
        "/oauth/token/",
        data={
            "grant_type": "authorization_code",
            "client_id": application.client_id,
            "code": query["code"][0],
            "redirect_uri": callback,
            "code_verifier": verifier,
        },
        secure=True,
    )
    assert token.status_code == 200
    assert token.json()["scope"] == "mcp"

    # Only consent needs external callbacks; do not relax CSP site-wide.
    unrelated = client.get("/.well-known/oauth-authorization-server", secure=True)
    unrelated_policy = unrelated.headers["Content-Security-Policy"]
    assert "https://chatgpt.com" not in unrelated_policy
    assert "https://claude.ai" not in unrelated_policy


@pytest.mark.django_db
def test_consent_still_requires_csrf(user):
    client = Client(enforce_csrf_checks=True)
    client.force_login(user)
    response = client.post("/oauth/authorize/", data={"allow": "Authorize"}, secure=True)
    assert response.status_code == 403
