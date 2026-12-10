"""Who the application thinks the caller is: for the interface, which shows it instead of asking for a name."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request

from .. import auth
from .common import current_user

router = APIRouter(tags=["me"])


@router.get("/me")
def me(request: Request, user: str = Depends(current_user)):
    """`auth` says how the user was identified: `none` means the name is a claim of the user (development)."""
    identity = getattr(request.state, "identity", None)
    return {
        "auth": auth.settings.auth_mode,
        "name": user,
        "email": identity.email if identity else None,
        "groups": list(identity.groups) if identity else [],
        "roles": list(identity.roles) if identity else [],
        "read_only": auth.read_only(identity),  # a viewer: the interface shows it and the server refuses every change
        # dev sign-in only: the groups the roles come from, to choose among
        "dev_groups": sorted({g for members in auth.settings.auth_roles.values() for g in members}) if auth.settings.auth_mode == "dev" else [],
    }
