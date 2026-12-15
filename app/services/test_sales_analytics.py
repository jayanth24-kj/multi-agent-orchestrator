
from app.services.sales_analytics import generate_sales_insights


def test_average_transaction_value():
    overall = {
        "total_revenue": 100000,
        "total_units_sold": 20,
        "total_transactions": 10,
    }

    insights = generate_sales_insights(
        overall, [], [], []
    )

    insight = next(
        item for item in insights
        if item["title"] == "Average Transaction Value"
    )

    assert insight["value"] == 10000


def test_top_performing_product():
    overall = {
        "total_revenue": 150000,
        "total_units_sold": 30,
        "total_transactions": 10,
    }

    products = [
        {"product": "Laptop", "revenue": 100000, "units_sold": 10},
        {"product": "Mobile", "revenue": 50000, "units_sold": 20},
    ]

    insights = generate_sales_insights(
        overall, products, [], []
    )

    insight = next(
        item for item in insights
        if item["title"] == "Top Performing Product"
    )

    assert insight["value"] == "Laptop"


def test_top_performing_region():
    overall = {
        "total_revenue": 150000,
        "total_units_sold": 30,
        "total_transactions": 10,
    }

    regions = [
        {"region": "South", "revenue": 90000, "units_sold": 15},
        {"region": "North", "revenue": 60000, "units_sold": 15},
    ]

    insights = generate_sales_insights(
        overall, [], regions, []
    )

    insight = next(
        item for item in insights
        if item["title"] == "Top Performing Region"
    )

    assert insight["value"] == "South"


def test_no_sales_data():
    overall = {
        "total_revenue": 0,
        "total_units_sold": 0,
        "total_transactions": 0,
    }

    insights = generate_sales_insights(
        overall, [], [], []
    )

    assert any(
        item["title"] == "No Sales Data"
        for item in insights
    )
