"""Signing in through the load balancer: only a token it signed is believed, and nobody can act under another name."""

import base64
import hashlib
import hmac
import json
import time
from dataclasses import replace

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

from mip import auth
from mip.config import Settings

REAL_FETCH = auth._fetch_key  # the real one, before the fixture below puts a fake in its place
API = "/api/v1"
ARN = "arn:aws:elasticloadbalancing:eu-central-1:354918374277:loadbalancer/app/evnm-prod-private/50dc6c495c0c9188"
ISSUER = "https://circlek.okta.com/oauth2/default"
KID = "6b2f1c9e-4d7a-4e55-9a0b-3c1d2e4f5a6b"


def _pair():
    key = ec.generate_private_key(ec.SECP256R1())
    private = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    public = key.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
    return private, public


LB_PRIVATE, LB_PUBLIC = _pair()  # the load balancer's key
OTHER_PRIVATE, _ = _pair()       # somebody else's


def make_token(claims=None, header=None, key=LB_PRIVATE, pad=False) -> str:
    payload = {"sub": "00u1abc", "email": "alice@circlek.com", "groups": ["MIP Experts", "Everyone"], "exp": int(time.time()) + 300}
    payload.update(claims or {})
    headers = {"kid": KID, "signer": ARN, "iss": ISSUER, "client": "0oa-client"}
    headers.update(header or {})
    token = jwt.encode(payload, key, algorithm="ES256", headers=headers)
    # the load balancer pads its base64; a JWT does not
    return ".".join(p + "=" * (-len(p) % 4) for p in token.split(".")) if pad else token


@pytest.fixture(autouse=True)
def fetched_keys(monkeypatch):
    """The load balancer's public key, without the network; and what was fetched is counted."""
    fetched = []

    def fake(key_id, region):
        fetched.append(key_id)
        return LB_PUBLIC

    monkeypatch.setattr(auth, "_fetch_key", fake)
    auth._keys.clear()
    yield fetched
    auth._keys.clear()


@pytest.fixture
def signed_in(monkeypatch):
    monkeypatch.setattr(auth, "settings", replace(
        auth.settings, auth_mode="alb-oidc", auth_alb_arn=ARN, auth_issuer=ISSUER, auth_roles={"domain_expert": ["MIP Experts"]}))


def headers(token: str) -> dict:
    return {auth.TOKEN_HEADER: token}


# --------------------------------------------------------------------------- the token

def test_a_token_of_the_load_balancer_gives_the_identity(signed_in):
    who = auth.verify(make_token())
    assert (who.name, who.email, who.subject) == ("alice@circlek.com", "alice@circlek.com", "00u1abc")
    assert who.groups == ("MIP Experts", "Everyone")
    assert who.roles == ("domain_expert",)


def test_the_padding_the_load_balancer_adds_is_accepted(signed_in):
    assert auth.verify(make_token(pad=True)).name == "alice@circlek.com"


def test_without_an_email_the_name_comes_from_what_else_there_is(signed_in):
    assert auth.verify(make_token({"email": None, "preferred_username": "alice"})).name == "alice"
    assert auth.verify(make_token({"email": None, "sub": "00u9"})).name == "00u9"


def test_one_group_as_a_string_is_a_group(signed_in):
    assert auth.verify(make_token({"groups": "MIP Experts"})).roles == ("domain_expert",)


@pytest.mark.parametrize("what, token_kwargs", [
    ("expired", {"claims": {"exp": int(time.time()) - 10}}),
    ("signed with another key", {"key": OTHER_PRIVATE}),
    ("a load balancer of another installation", {"header": {"signer": ARN.replace("354918374277", "999999999999")}}),
    ("another identity provider", {"header": {"iss": "https://evil.example.com"}}),
    ("without an expiry", {"claims": {"exp": None}}),
])
def test_a_token_that_is_not_right_is_refused(signed_in, what, token_kwargs):
    claims = token_kwargs.get("claims") or {}
    if what == "without an expiry":
        payload = {"sub": "x", "email": "a@b.c"}
        token = jwt.encode(payload, LB_PRIVATE, algorithm="ES256", headers={"kid": KID, "signer": ARN, "iss": ISSUER})
    else:
        token = make_token(claims, token_kwargs.get("header"), token_kwargs.get("key", LB_PRIVATE))
    with pytest.raises(auth.AuthError):
        auth.verify(token)


def test_a_changed_payload_is_refused(signed_in):
    head, payload, signature = make_token().split(".")
    body = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    body["email"] = "mallory@circlek.com"
    forged = base64.urlsafe_b64encode(json.dumps(body).encode()).decode().rstrip("=")
    with pytest.raises(auth.AuthError):
        auth.verify(f"{head}.{forged}.{signature}")


def test_a_token_without_a_signature_is_refused(signed_in):
    unsigned = jwt.encode({"sub": "x", "email": "a@b.c", "exp": int(time.time()) + 300}, None, algorithm="none",
                          headers={"kid": KID, "signer": ARN, "iss": ISSUER})
    with pytest.raises(auth.AuthError, match="not signed the way"):
        auth.verify(unsigned)


def test_the_public_key_cannot_be_used_as_a_secret(signed_in):
    """The classic mistake: an HS256 token signed with the PUBLIC key (which everybody has) as the secret."""
    def b64(data: bytes) -> str:
        return base64.urlsafe_b64encode(data).decode().rstrip("=")

    head = b64(json.dumps({"alg": "HS256", "typ": "JWT", "kid": KID, "signer": ARN, "iss": ISSUER}).encode())
    body = b64(json.dumps({"sub": "x", "email": "mallory@circlek.com", "exp": int(time.time()) + 300}).encode())
    signature = b64(hmac.new(LB_PUBLIC, f"{head}.{body}".encode(), hashlib.sha256).digest())
    with pytest.raises(auth.AuthError, match="not signed the way"):
        auth.verify(f"{head}.{body}.{signature}")


@pytest.mark.parametrize("kid", ["../../etc/passwd", "a/b", "x" * 200, "", "key id with spaces", "?x=1"])
def test_a_key_id_cannot_point_anywhere_else(signed_in, fetched_keys, kid):
    with pytest.raises(auth.AuthError):
        auth.verify(make_token(header={"kid": kid}))
    assert fetched_keys == [], "no address was built from it"


def test_a_key_that_cannot_be_fetched_is_a_refusal_not_an_error(signed_in, monkeypatch):
    def down(key_id, region):
        raise OSError("no route")

    monkeypatch.setattr(auth, "_fetch_key", down)
    with pytest.raises(auth.AuthError, match="could not be checked"):
        auth.verify(make_token())


def test_a_key_is_fetched_once(signed_in, fetched_keys):
    for _ in range(3):
        auth.verify(make_token())
    assert fetched_keys == [KID]


def test_garbage_is_refused(signed_in):
    for garbage in ("", "x", "a.b.c", "not a token at all"):
        with pytest.raises(auth.AuthError):
            auth.verify(garbage)


# --------------------------------------------------------------------------- fetching the key of the load balancer

class FakeConnection:
    """Stands in for http.client.HTTPSConnection: records what was asked and answers as told."""

    made: list = []
    status = 200
    body = LB_PUBLIC

    def __init__(self, host, timeout=None):
        FakeConnection.made.append({"host": host, "timeout": timeout, "requests": []})

    def request(self, method, path):
        FakeConnection.made[-1]["requests"].append((method, path))

    def getresponse(self):
        outer = FakeConnection

        class Response:
            status = outer.status

            def read(self, n=-1):
                return outer.body if n < 0 else outer.body[:n]

        return Response()

    def close(self):
        pass


@pytest.fixture
def fake_https(monkeypatch):
    FakeConnection.made, FakeConnection.status, FakeConnection.body = [], 200, LB_PUBLIC
    monkeypatch.setattr(auth.http.client, "HTTPSConnection", FakeConnection)
    return FakeConnection


def test_the_key_comes_from_the_host_of_the_load_balancer_service_over_https(fake_https):
    assert REAL_FETCH(KID, "eu-central-1") == LB_PUBLIC
    (call,) = fake_https.made
    assert call["host"] == "public-keys.auth.elb.eu-central-1.amazonaws.com"
    assert call["requests"] == [("GET", f"/{KID}")]
    assert call["timeout"] == 3


@pytest.mark.parametrize("status", [403, 404, 500])
def test_an_answer_that_is_not_200_is_not_a_key(fake_https, status):
    fake_https.status = status
    with pytest.raises(OSError, match=str(status)):
        REAL_FETCH(KID, "eu-central-1")


@pytest.mark.parametrize("body", [b"<html>captive portal</html>", b"", b"-----BEGIN CERTIFICATE-----\nabc", b"x" * 100_000])
def test_an_answer_that_is_not_a_public_key_is_refused(fake_https, body):
    fake_https.body = body
    with pytest.raises(OSError):
        REAL_FETCH(KID, "eu-central-1")


@pytest.mark.parametrize("region, key_id", [
    ("evil.example.com/x", KID), ("eu-central-1.evil.com", KID), ("", KID), ("EU-CENTRAL-1", KID),
    ("eu-central-1", "../../etc/passwd"), ("eu-central-1", "a/b"), ("eu-central-1", ""),
])
def test_a_region_or_key_id_that_could_change_the_address_opens_no_connection(fake_https, region, key_id):
    with pytest.raises(auth.AuthError):
        REAL_FETCH(key_id, region)
    assert fake_https.made == []


def test_the_module_does_not_use_urllib_which_would_follow_a_file_or_ftp_address():
    import inspect

    import re

    assert not re.search(r"^\s*(import|from)\s+urllib", inspect.getsource(auth), re.MULTILINE)  # a comment may name it

# --------------------------------------------------------------------------- the settings

def test_the_mode_has_to_be_one_that_exists():
    with pytest.raises(ValueError, match="MIP_AUTH_MODE"):
        Settings(auth_mode="oidc")


@pytest.mark.parametrize("region", ["evil.example.com/x", "eu-central-1.evil.com", "", "EU-CENTRAL-1", "eu central 1"])
def test_a_region_that_would_change_the_address_does_not_start(region):
    with pytest.raises(ValueError, match="MIP_AUTH_REGION"):
        Settings(auth_region=region)


def test_signing_in_without_the_load_balancer_that_is_trusted_does_not_start():
    with pytest.raises(ValueError, match="MIP_AUTH_ALB_ARN"):
        Settings(auth_mode="alb-oidc", auth_alb_arn="")


# --------------------------------------------------------------------------- the application

def test_the_api_needs_a_sign_in(client, signed_in):
    r = client.get(f"{API}/projects")
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "unauthenticated"
    assert client.get(f"{API}/projects", headers=headers(make_token())).status_code == 200


def test_a_name_in_the_old_header_is_not_a_sign_in(client, signed_in):
    assert client.get(f"{API}/projects", headers={"X-User": "alice"}).status_code == 401
    me = client.get(f"{API}/me", headers={**headers(make_token()), "X-User": "mallory"}).json()
    assert me["name"] == "alice@circlek.com", "the header is ignored when people sign in"


def test_what_the_load_balancer_checks_itself_stays_open(client, signed_in):
    assert client.get("/health").status_code == 200  # the health check of the target group carries no token
    assert client.head("/health").status_code == 200
    webhook = client.post(f"{API}/webhooks/github", content=b"{}")
    assert webhook.json()["error"]["code"] != "unauthenticated", "GitHub proves itself with a signature, not a login"


def test_a_refused_request_is_counted_and_logged_with_its_id(client, signed_in):
    from prometheus_client import REGISTRY

    def refused():
        return REGISTRY.get_sample_value("mip_http_requests_total", {"method": "GET", "route": "unauthenticated", "status": "401"}) or 0

    before = refused()
    r = client.get(f"{API}/projects")
    assert refused() == before + 1
    assert r.headers["x-request-id"]


def test_me_says_who_signed_in(client, signed_in):
    me = client.get(f"{API}/me", headers=headers(make_token())).json()
    assert me == {"auth": "alb-oidc", "name": "alice@circlek.com", "email": "alice@circlek.com",
                  "groups": ["MIP Experts", "Everyone"], "roles": ["domain_expert"], "read_only": False, "dev_groups": []}


def test_without_a_sign_in_the_name_is_a_claim_as_before(client):
    me = client.get(f"{API}/me", headers={"X-User": "dev"}).json()
    assert (me["auth"], me["name"], me["roles"]) == ("none", "dev", [])
    assert client.get(f"{API}/projects").status_code == 200  # nothing is asked for in development


# --------------------------------------------------------------------------- nobody signs for another

def test_a_decision_is_signed_with_the_name_of_who_signed_in(client, monkeypatch):
    """The body of a review may carry a `reviewer`: once people sign in it is ignored, whatever it says."""
    from mip.api.common import acting_as

    assert acting_as("alice@circlek.com", "mallory") == "mallory"  # development: a tool may decide for a person
    project = client.post(f"{API}/projects", json={"name": "who signs"}).json()
    try:
        apps = {}
        for role, repo, path in (("SOURCE", "customer-service", "samples/app-b/customer-service"),
                                 ("TARGET", "account-service", "samples/app-a/account-service")):
            app = client.post(f"{API}/projects/{project['id']}/applications", json={"name": role, "role": role}).json()
            client.post(f"{API}/applications/{app['id']}/repositories", json={"name": repo, "provider_url": path, "kind": "BACKEND"})
            apps[role] = app
        run = client.post(f"{API}/projects/{project['id']}/analyses", json={
            "source_application_id": apps["SOURCE"]["id"], "target_application_id": apps["TARGET"]["id"], "mapping_provider": "demo"})
        assert run.status_code == 202
        mapping = client.get(f"{API}/projects/{project['id']}/mappings?limit=1").json()["items"][0]

        monkeypatch.setattr(auth, "settings", replace(
            auth.settings, auth_mode="alb-oidc", auth_alb_arn=ARN, auth_issuer=ISSUER))
        r = client.post(f"{API}/mappings/{mapping['id']}/review", headers=headers(make_token()),
                        json={"decision": "ACCEPT_MAPPING", "comment": "ok", "reviewer": "mallory@circlek.com"})
        assert r.status_code == 200, r.text
        assert {d["reviewer"] for d in r.json()["decisions"]} == {"alice@circlek.com"}
        assert acting_as("alice@circlek.com", "mallory") == "alice@circlek.com"
    finally:
        monkeypatch.undo()
        client.delete(f"{API}/projects/{project['id']}")
