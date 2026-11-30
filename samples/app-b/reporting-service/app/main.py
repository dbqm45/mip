from fastapi import APIRouter, Depends

router = APIRouter(prefix="/reports")


@router.get("")
def list_reports():
    ...


@router.post("/generate")
def generate_report(user=Depends(require_role("analyst"))):
    ...
