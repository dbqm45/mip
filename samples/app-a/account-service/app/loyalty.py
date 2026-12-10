from fastapi import APIRouter

# New in A: customer loyalty programme. Application B has no equivalent (target-only feature).
router = APIRouter(prefix="/api/v2/loyalty")


@router.get("/{account_id}/points")
def loyalty_points(account_id: int):
    """Current loyalty point balance of an account."""


@router.post("/{account_id}/points/redeem")
def redeem_loyalty_points(account_id: int, payload: dict):
    """Redeem loyalty points against a future invoice."""


@router.get("/{account_id}/points/history")
def loyalty_points_history(account_id: int):
    """Earned and redeemed loyalty points."""
