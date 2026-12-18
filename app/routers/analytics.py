
from datetime import date

from fastapi import APIRouter, HTTPException

from app.services.sales_analytics import get_sales_summary


router = APIRouter(
    prefix="/analytics",
    tags=["Sales Analytics"]
)


@router.get("/sales-summary")
async def sales_summary(
    start_date: date | None = None,
    end_date: date | None = None,
    product: str | None = None,
    customer_state: str | None = None,
    warehouse_state: str | None = None
):
    try:
        if start_date and end_date and start_date > end_date:
            raise HTTPException(
                status_code=400,
                detail="start_date cannot be after end_date"
            )

        return get_sales_summary(
            start_date=start_date.isoformat() if start_date else None,
            end_date=end_date.isoformat() if end_date else None,
            product=product,
            customer_state=customer_state,
            warehouse_state=warehouse_state
        )

    except HTTPException:
        raise

    except Exception:
        raise HTTPException(
            status_code=500,
            detail="Unable to retrieve sales analytics"
        )
