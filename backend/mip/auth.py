"""Who is using the application.

On the platform the **load balancer** signs the user in (Okta, `authenticate-oidc` on the listener rule) and passes the
request on with the header `x-amzn-oidc-data`: a JWT, signed with ES256 by the load balancer, holding what the identity
provider knows of the user. The application does not log anybody in; it only believes that header, and only after checking
it. Whoever can reach the application without going through the load balancer cannot make one: the token is signed with a
key of the load balancer, and the header of the token names which load balancer signed it (`signer`), which has to be
the one this installation trusts (`MIP_AUTH_ALB_ARN`), so a token of another account's load balancer is refused.

Checked: the algorithm (ES256 only: `none` or an HMAC with the public key as the secret are refused), the key (fetched by
its id from the public address of the load balancer service, the id being checked so it cannot point elsewhere), the
signature, the expiry, the signer and, when set, the issuer.

`MIP_AUTH_MODE=none` (the default) is for development: the name is whatever the `X-User` header says.

`MIP_AUTH_MODE=dev` is for trying the sign-in and the roles on a laptop, where there is no load balancer: a person signs in as
whoever the headers `X-User` and `X-Groups` (comma separated) say, and the roles follow from the groups as they would from a
token. That is no sign-in at all, so it refuses to start unless `MIP_AUTH_DEV_CONFIRM` carries a fixed sentence, and it says so
in the log when it starts.
"""

from __future__ import annotations

import http.client
import logging
import re
import threading
from dataclasses import dataclass, field
from typing import Any

import jwt

from .config import settings

log = logging.getLogger("mip.auth")

TOKEN_HEADER = "x-amzn-oidc-data"
# Not behind a login: the webhook of GitHub proves itself with a signature of its own.
OPEN_PATHS = ("/api/v1/webhooks/github",)
_KEY_ID = re.compile(r"^[0-9A-Za-z-]{8,64}$")
_REGION = re.compile(r"^[a-z]{2}(-[a-z]+)+-[0-9]{1,2}$")  # eu-central-1: it becomes part of a host name
_MAX_KEY_BYTES = 4096  # a public key of the load balancer is about 180 bytes


class AuthError(Exception):
    """The request has no valid sign-in. The message is safe to show to the caller."""


@dataclass(frozen=True)
class Identity:
    name: str  # what is written on a decision: the e-mail, or else the user name, or else the subject
    subject: str
    email: str | None = None
    groups: tuple[str, ...] = ()
    roles: tuple[str, ...] = field(default=())


def enabled() -> bool:
    return settings.auth_mode != "none"


def requires_sign_in(path: str) -> bool:
    return enabled() and path.startswith("/api/") and path not in OPEN_PATHS


_keys: dict[tuple[str, str], bytes] = {}
_lock = threading.Lock()


def _fetch_key(key_id: str, region: str) -> bytes:  # separate, so that a test can put a key in without the network
    """The public key (PEM) the load balancer signs with. Only HTTPS, only the host of the load balancer service in the
    given region, only a path that is a checked key id: a connection of `http.client`, which knows no other scheme (urllib
    would follow a `file://` or an `ftp://` address)."""
    if not _REGION.match(region) or not _KEY_ID.match(key_id):
        raise AuthError("The sign-in could not be checked")
    connection = http.client.HTTPSConnection(f"public-keys.auth.elb.{region}.amazonaws.com", timeout=3)
    try:
        connection.request("GET", f"/{key_id}")
        response = connection.getresponse()
        body = response.read(_MAX_KEY_BYTES + 1)
    finally:
        connection.close()
    if response.status != 200:
        raise OSError(f"the public key service answered {response.status}")
    if len(body) > _MAX_KEY_BYTES or not body.lstrip().startswith(b"-----BEGIN PUBLIC KEY-----"):
        raise OSError("the answer is not a public key")
    return body


def _public_key(key_id: str) -> bytes:
    cache_key = (settings.auth_region, key_id)
    with _lock:
        if cache_key not in _keys:
            try:
                _keys[cache_key] = _fetch_key(key_id, settings.auth_region)
            except Exception as exc:  # noqa: BLE001 - nothing is believed that could not be checked
                log.warning("could not fetch the key %s of the load balancer: %s", key_id, exc)
                raise AuthError("The sign-in could not be checked") from exc
        return _keys[cache_key]


ROLE_VIEWER = "viewer"  # a person who reads: a tech lead, a delivery manager. Nothing is changed by a viewer.
ROLE_DOMAIN_EXPERT = "domain_expert"


def read_only(identity: "Identity | None") -> bool:
    """A viewer may only read. Somebody who is a viewer and also a domain expert is an expert: a viewer who can decide would not be
    one, and the role that allows more is the one the person was given on purpose."""
    return identity is not None and ROLE_VIEWER in identity.roles and ROLE_DOMAIN_EXPERT not in identity.roles


def _roles(groups: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(sorted(role for role, members in settings.auth_roles.items() if set(members) & set(groups)))


def verify(token: str) -> Identity:
    """The identity in a token of the load balancer, or AuthError."""
    # The load balancer pads its base64 (a JWT does not); the padding is not part of the content.
    token = ".".join(part.rstrip("=") for part in token.strip().split("."))
    try:
        header = jwt.get_unverified_header(token)
    except jwt.PyJWTError as exc:
        raise AuthError("The sign-in is not a valid token") from exc
    if header.get("alg") != "ES256":
        raise AuthError("The sign-in is not signed the way the load balancer signs")
    key_id = str(header.get("kid") or "")
    if not _KEY_ID.match(key_id):
        raise AuthError("The sign-in names no valid key")
    if header.get("signer") != settings.auth_alb_arn:
        raise AuthError("The sign-in was not made by the load balancer of this installation")
    if settings.auth_issuer and header.get("iss") != settings.auth_issuer:
        raise AuthError("The sign-in was not issued by the identity provider of this installation")
    try:
        claims: dict[str, Any] = jwt.decode(token, _public_key(key_id), algorithms=["ES256"],
                                           options={"require": ["exp"], "verify_aud": False})
    except jwt.ExpiredSignatureError as exc:
        raise AuthError("The sign-in has expired") from exc
    except jwt.PyJWTError as exc:
        raise AuthError("The sign-in could not be verified") from exc
    subject = str(claims.get("sub") or "")
    email = claims.get("email")
    name = str(email or claims.get("preferred_username") or claims.get("name") or subject)[:200]
    if not name:
        raise AuthError("The sign-in says nobody")
    raw = claims.get(settings.auth_groups_claim) or []
    groups = tuple(str(g) for g in ([raw] if isinstance(raw, str) else raw))
    return Identity(name=name, subject=subject, email=str(email) if email else None, groups=groups, roles=_roles(groups))


def _dev_identity(headers) -> Identity:
    name = (headers.get("x-user") or "").strip()[:200] or "dev"  # nobody is asked who they are: the interface has a picker
    groups = tuple(g.strip() for g in (headers.get("x-groups") or "").split(",") if g.strip())
    return Identity(name=name, subject=name, email=None, groups=groups, roles=_roles(groups))


def identity_of(headers) -> Identity:
    if settings.auth_mode == "dev":
        return _dev_identity(headers)
    token = headers.get(TOKEN_HEADER)
    if not token:
        raise AuthError("Not signed in")
    return verify(token)
