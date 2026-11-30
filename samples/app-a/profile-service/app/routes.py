from fastapi import APIRouter, Depends

router = APIRouter(prefix="/profiles")


@router.get("/{profile_id}/addresses")
def profile_addresses(profile_id: int, user=Depends(get_current_user)):
    ...


@router.put("/{profile_id}/addresses")
def replace_addresses(profile_id: int, user=Depends(get_current_user)):
    ...
