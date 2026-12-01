from fastapi import APIRouter, Depends

router = APIRouter(prefix="/notifications")


@router.get("")
def list_notifications(channel: str | None = None, unread_only: bool = False):
    ...


@router.post("/send")
def send_notification(payload: dict, user=Depends(require_role("ops"))):
    ...


@router.get("/templates")
def list_templates(locale: str | None = None):
    ...


@router.put("/templates/{template_id}")
def update_template(template_id: int, payload: dict, user=Depends(require_role("ops"))):
    ...
