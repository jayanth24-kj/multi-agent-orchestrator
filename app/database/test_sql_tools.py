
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

def test_get_sales_by_region_filters_south():
    result = get_sales_by_region(region="South")

    assert isinstance(result, list)
    assert len(result) == 1
    assert result[0]["region"] == "South"
    assert result[0]["total_units"] == 57
    assert result[0]["total_revenue"] == 1446000


def test_get_sales_by_region_filter_is_case_insensitive():
    result = get_sales_by_region(region="south")

    assert len(result) == 1
    assert result[0]["region"] == "South"


def test_get_sales_by_region_unknown_region_returns_empty():
    result = get_sales_by_region(region="Unknown")

    assert result == []
