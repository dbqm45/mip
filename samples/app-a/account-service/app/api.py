from fastapi import APIRouter, Depends

router = APIRouter(prefix="/api/v2/accounts")


@router.get("")
def list_accounts(name: str | None = None, city: str | None = None):
    """Filtering supports only name and city (B supports also status)."""


@router.get("/{account_id}")
def get_account(account_id: int):
    ...


@router.put("/{account_id}")
def update_account(account_id: int, payload: dict):
    ...


@router.delete("/{account_id}")
def delete_account(account_id: int):
    ...


@router.get("/{account_id}/history")
def account_history(account_id: int):
    ...
