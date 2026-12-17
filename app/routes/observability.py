from fastapi import APIRouter, HTTPException

from app.config import NETPULSE_ENABLE_FAULT_INJECTION

router = APIRouter()


@router.get("/simulate-error", include_in_schema=False)
def simulate_error() -> None:
    if not NETPULSE_ENABLE_FAULT_INJECTION:
        raise HTTPException(status_code=404, detail="Not found")
    raise HTTPException(status_code=500, detail="Simulated backend fault")