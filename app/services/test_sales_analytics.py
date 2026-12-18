from app.services.sales_analytics import generate_sales_insights


def _overall():
    return {
        "total_revenue": 150000,
        "total_units_sold": 30,
        "total_transactions": 10,
    }


def test_average_transaction_value():
    insights = generate_sales_insights(
        _overall(), [], [], []
    )

    insight = next(
        item for item in insights
        if item["title"] == "Average Transaction Value"
    )

    assert insight["value"] == 15000


def test_top_performing_product():
    products = [
        {"product": "Laptop", "revenue": 100000, "units_sold": 10},
        {"product": "Mobile", "revenue": 50000, "units_sold": 20},
    ]

    insights = generate_sales_insights(
        _overall(), products, [], []
    )

    insight = next(
        item for item in insights
        if item["title"] == "Top Performing Product"
    )

    assert insight["value"] == "Laptop"


def test_top_performing_customer_state():
    customer_states = [
        {
            "customer_state": "Maharashtra",
            "revenue": 90000,
            "units_sold": 15
        },
        {
            "customer_state": "Karnataka",
            "revenue": 60000,
            "units_sold": 15
        },
    ]

    insights = generate_sales_insights(
        _overall(), [], customer_states, []
    )

    insight = next(
        item for item in insights
        if item["title"] == "Top Customer State"
    )

    assert insight["value"] == "Maharashtra"


def test_top_performing_warehouse_state():
    warehouse_states = [
        {
            "warehouse_state": "Karnataka",
            "revenue": 95000,
            "units_sold": 18
        },
        {
            "warehouse_state": "Tamil Nadu",
            "revenue": 55000,
            "units_sold": 12
        },
    ]

    insights = generate_sales_insights(
        _overall(), [], [], [],
        warehouse_state_performance=warehouse_states
    )

    insight = next(
        item for item in insights
        if item["title"] == "Top Warehouse State"
    )

    assert insight["value"] == "Karnataka"


def test_customer_and_warehouse_states_are_separate():
    customer_states = [
        {
            "customer_state": "Maharashtra",
            "revenue": 90000,
            "units_sold": 15
        }
    ]
    warehouse_states = [
        {
            "warehouse_state": "Karnataka",
            "revenue": 95000,
            "units_sold": 18
        }
    ]

    insights = generate_sales_insights(
        _overall(), [], customer_states, [],
        warehouse_state_performance=warehouse_states
    )

    titles = {item["title"] for item in insights}

    assert "Top Customer State" in titles
    assert "Top Warehouse State" in titles
    assert "Top Performing Region" not in titles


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


def test_monthly_revenue_comparison():
    monthly = [
        {"month": "2026-09", "revenue": 100000},
        {"month": "2026-10", "revenue": 120000},
    ]

    insights = generate_sales_insights(
        _overall(), [], [], monthly
    )

    insight = next(
        item for item in insights
        if item["title"] == "Monthly Revenue Change"
    )

    assert insight["value"] == 20


def test_get_sales_summary_executes_five_postgresql_queries():
    from unittest.mock import MagicMock, patch
    from app.services import sales_analytics

    class FakeResult:
        def __init__(self, data, single=False):
            self.data = data
            self.single = single

        def mappings(self):
            return self

        def one(self):
            assert self.single
            return self.data

        def all(self):
            assert not self.single
            return self.data

    results = [
        FakeResult({
            "total_transactions": 2,
            "total_units_sold": 5,
            "total_revenue": 1250.50,
        }, single=True),
        FakeResult([{"product": "Laptop", "revenue": 1250.50, "units_sold": 5}]),
        FakeResult([{"customer_state": "Karnataka", "revenue": 1250.50}]),
        FakeResult([{"warehouse_state": "Tamil Nadu", "revenue": 1250.50}]),
        FakeResult([{"month": "2026-11", "revenue": 1250.50}]),
    ]

    connection = MagicMock()
    connection.execute.side_effect = results

    connection_context = MagicMock()
    connection_context.__enter__.return_value = connection

    with patch.object(
        sales_analytics,
        "get_readonly_postgres_connection",
        return_value=connection_context,
    ):
        response = sales_analytics.get_sales_summary(
            start_date="2026-11-01",
            end_date="2026-11-30",
            product="Laptop",
            customer_state="Karnataka",
            warehouse_state="Tamil Nadu",
        )

    assert connection.execute.call_count == 5
    assert response["overall"]["total_transactions"] == 2
    assert response["product_performance"][0]["product"] == "Laptop"
    assert response["customer_state_performance"][0]["customer_state"] == "Karnataka"
    assert response["warehouse_state_performance"][0]["warehouse_state"] == "Tamil Nadu"
    assert response["monthly_performance"][0]["month"] == "2026-11"

    for call in connection.execute.call_args_list:
        statement, parameters = call.args
        sql = str(statement)

        assert "public.order_items" in sql
        assert "public.orders" in sql
        assert "line_total" in sql
        assert parameters["start_date"] == "2026-11-01"
        assert parameters["end_date"] == "2026-11-30"
        assert parameters["product"] == "Laptop"
        assert parameters["customer_state"] == "Karnataka"
        assert parameters["warehouse_state"] == "Tamil Nadu"


def test_get_sales_summary_keeps_geography_queries_separate():
    from unittest.mock import MagicMock, patch
    from app.services import sales_analytics

    class FakeResult:
        def __init__(self, data, single=False):
            self.data = data
            self.single = single

        def mappings(self):
            return self

        def one(self):
            return self.data

        def all(self):
            return self.data

    connection = MagicMock()
    connection.execute.side_effect = [
        FakeResult({"total_transactions": 1, "total_units_sold": 1, "total_revenue": 100}, True),
        FakeResult([]),
        FakeResult([{"customer_state": "Karnataka", "revenue": 100}]),
        FakeResult([{"warehouse_state": "Karnataka", "revenue": 100}]),
        FakeResult([]),
    ]

    context = MagicMock()
    context.__enter__.return_value = connection

    with patch.object(
        sales_analytics,
        "get_readonly_postgres_connection",
        return_value=context,
    ):
        response = sales_analytics.get_sales_summary()

    assert "customer_state_performance" in response
    assert "warehouse_state_performance" in response
    assert "region_performance" not in response

    sql_statements = [
        str(call.args[0]).lower()
        for call in connection.execute.call_args_list
    ]

    customer_queries = [
        sql for sql in sql_statements if "customer_state" in sql
    ]
    warehouse_queries = [
        sql for sql in sql_statements if "warehouse_state" in sql
    ]

    assert customer_queries
    assert warehouse_queries
    assert all("customers" in sql for sql in customer_queries)
    assert all("warehouses" in sql for sql in warehouse_queries)
