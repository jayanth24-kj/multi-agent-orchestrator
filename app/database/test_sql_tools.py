
from app.tools.sql_tools import (
    get_sales_data,
    get_sales_by_region
)


def test_get_sales_data():

    result = get_sales_data()

    assert isinstance(result, list)
    assert len(result) == 10

    assert result[0]["product"] == "Laptop"
    assert result[0]["region"] == "North"


def test_get_sales_by_region():

    result = get_sales_by_region()

    assert isinstance(result, list)
    assert len(result) == 4

    regions = {
        record["region"]: record
        for record in result
    }

    assert "South" in regions
    assert "North" in regions
    assert "East" in regions
    assert "West" in regions
