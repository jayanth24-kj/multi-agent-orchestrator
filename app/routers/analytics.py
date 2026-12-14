
from fastapi import APIRouter, HTTPException

from app.services.sales_analytics import get_sales_summary


router = APIRouter(
    prefix="/analytics",
    tags=["Sales Analytics"]
)


@router.get("/sales-summary")
async def sales_summary():

    try:
        return get_sales_summary()

    except Exception:
        raise HTTPException(
            status_code=500,
            detail="Unable to retrieve sales analytics"
        )
