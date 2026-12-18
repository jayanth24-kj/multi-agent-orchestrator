
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client



# --------------------------------------------------
# Application lifecycle tests
# --------------------------------------------------

def test_application_startup_and_shutdown_logging(caplog):

    import logging
    from app.config import settings

    with caplog.at_level(logging.INFO, logger="app.main"):
        with TestClient(app):
            messages_during_startup = [
                record.getMessage()
                for record in caplog.records
                if record.name == "app.main"
            ]

        messages_after_shutdown = [
            record.getMessage()
            for record in caplog.records
            if record.name == "app.main"
        ]

    assert any(
        "Multi-Agent Orchestrator starting..." in message
        for message in messages_during_startup
    )

    assert any(
        f"Environment: {settings.APP_ENV}" in message
        for message in messages_during_startup
    )

    assert any(
        "Multi-Agent Orchestrator shutting down..." in message
        for message in messages_after_shutdown
    )

# --------------------------------------------------
# Root and health endpoint tests
# --------------------------------------------------

def test_root_endpoint(client):
    response = client.get("/")

    assert response.status_code == 200
    assert response.json() == {
        "message": "Multi-Agent Orchestrator is running!",
        "status": "healthy"
    }


def test_health_endpoint(client):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "OK"}


# --------------------------------------------------
# Chat API tests
# --------------------------------------------------

def test_chat_success(client, monkeypatch):

    async def mock_process_chat_message(message, conversation_id):
        return {
            "user_message": message,
            "conversation_id": conversation_id,
            "response": {
                "answer": "Laptop has the highest revenue.",
                "data": {"product": "Laptop"},
                "metadata": {"agent": "sql_agent"}
            },
            "provider_usage": {"sql_agent": "groq"},
            "status": "success"
        }

    monkeypatch.setattr(
        "app.routers.chat.process_chat_message",
        mock_process_chat_message
    )

    response = client.post(
        "/chat",
        json={
            "message": "Which product has the highest revenue?",
            "conversation_id": "test-conversation-123"
        }
    )

    assert response.status_code == 200

    result = response.json()

    assert result["status"] == "success"
    assert result["user_message"] == "Which product has the highest revenue?"
    assert result["conversation_id"] == "test-conversation-123"
    assert result["response"]["metadata"]["agent"] == "sql_agent"


def test_chat_generates_conversation_id(client, monkeypatch):

    async def mock_process_chat_message(message, conversation_id):
        return {
            "user_message": message,
            "conversation_id": conversation_id,
            "response": {
                "answer": "Sales summary generated.",
                "data": None,
                "metadata": {"agent": "sales_analytics"}
            },
            "provider_usage": {},
            "status": "success"
        }

    monkeypatch.setattr(
        "app.routers.chat.process_chat_message",
        mock_process_chat_message
    )

    response = client.post(
        "/chat",
        json={"message": "Give me the sales summary"}
    )

    assert response.status_code == 200

    conversation_id = response.json()["conversation_id"]

    assert conversation_id
    UUID(conversation_id)


def test_chat_preserves_existing_conversation_id(client, monkeypatch):

    received = {}

    async def mock_process_chat_message(message, conversation_id):
        received["message"] = message
        received["conversation_id"] = conversation_id

        return {
            "user_message": message,
            "conversation_id": conversation_id,
            "response": {
                "answer": "Laptop sold 35 units.",
                "data": None,
                "metadata": {"agent": "sql_agent"}
            },
            "provider_usage": {},
            "status": "success"
        }

    monkeypatch.setattr(
        "app.routers.chat.process_chat_message",
        mock_process_chat_message
    )

    response = client.post(
        "/chat",
        json={
            "message": "How many units were sold?",
            "conversation_id": "existing-conversation-456"
        }
    )

    assert response.status_code == 200
    assert received["conversation_id"] == "existing-conversation-456"
    assert response.json()["conversation_id"] == "existing-conversation-456"


def test_chat_rejects_empty_message(client):

    response = client.post(
        "/chat",
        json={"message": ""}
    )

    assert response.status_code == 422


def test_chat_rejects_whitespace_message(client):

    response = client.post(
        "/chat",
        json={"message": "   "}
    )

    assert response.status_code == 400
    assert response.json()["detail"] == (
        "Message cannot contain only whitespace"
    )


def test_chat_rejects_message_over_2000_characters(client):

    response = client.post(
        "/chat",
        json={"message": "a" * 2001}
    )

    assert response.status_code == 422


def test_chat_returns_500_when_workflow_fails(client, monkeypatch):

    async def mock_process_chat_message(message, conversation_id):
        return {
            "user_message": message,
            "conversation_id": conversation_id,
            "response": {
                "answer": "Sorry, I couldn't process your request.",
                "data": None,
                "metadata": {"agent": "error"}
            },
            "provider_usage": {},
            "status": "error"
        }

    monkeypatch.setattr(
        "app.routers.chat.process_chat_message",
        mock_process_chat_message
    )

    response = client.post(
        "/chat",
        json={"message": "Analyze the sales data"}
    )

    assert response.status_code == 500
    assert response.json()["detail"] == (
        "Sorry, I couldn't process your request."
    )


# --------------------------------------------------
# Sales analytics API tests
# --------------------------------------------------

def test_sales_summary_success(client, monkeypatch):

    expected_result = {
        "total_revenue": 4067000,
        "total_transactions": 10,
        "total_units_sold": 147
    }

    def mock_get_sales_summary(**kwargs):
        return expected_result

    monkeypatch.setattr(
        "app.routers.analytics.get_sales_summary",
        mock_get_sales_summary
    )

    response = client.get("/analytics/sales-summary")

    assert response.status_code == 200
    assert response.json() == expected_result


def test_sales_summary_with_filters(client, monkeypatch):

    received = {}

    def mock_get_sales_summary(**kwargs):
        received.update(kwargs)
        return {"total_revenue": 100000}

    monkeypatch.setattr(
        "app.routers.analytics.get_sales_summary",
        mock_get_sales_summary
    )

    response = client.get(
        "/analytics/sales-summary",
        params={
            "start_date": "2026-01-01",
            "end_date": "2026-12-31",
            "product": "Laptop",
            "customer_state": "Karnataka",
            "warehouse_state": "Tamil Nadu"
        }
    )

    assert response.status_code == 200

    assert received == {
        "start_date": "2026-01-01",
        "end_date": "2026-12-31",
        "product": "Laptop",
        "customer_state": "Karnataka",
        "warehouse_state": "Tamil Nadu"
    }


def test_sales_summary_rejects_invalid_date_range(client):

    response = client.get(
        "/analytics/sales-summary",
        params={
            "start_date": "2026-12-31",
            "end_date": "2026-01-01"
        }
    )

    assert response.status_code == 400
    assert response.json()["detail"] == (
        "start_date cannot be after end_date"
    )


def test_sales_summary_rejects_invalid_date_format(client):

    response = client.get(
        "/analytics/sales-summary",
        params={"start_date": "invalid-date"}
    )

    assert response.status_code == 422


def test_sales_summary_handles_service_failure(client, monkeypatch):

    def mock_get_sales_summary(**kwargs):
        raise RuntimeError("Database connection failed")

    monkeypatch.setattr(
        "app.routers.analytics.get_sales_summary",
        mock_get_sales_summary
    )

    response = client.get("/analytics/sales-summary")

    assert response.status_code == 500
    assert response.json()["detail"] == (
        "Unable to retrieve sales analytics"
    )


# --------------------------------------------------
# Centralized API error handling tests
# --------------------------------------------------

def test_api_responses_include_request_id(client):

    response = client.get("/")

    assert response.status_code == 200
    assert UUID(response.headers["X-Request-ID"])


def test_validation_errors_are_sanitized(client):

    response = client.post(
        "/chat",
        json={"message": "a" * 2001}
    )

    assert response.status_code == 422

    result = response.json()

    assert result["detail"] == "Request validation failed"
    assert result["errors"]
    assert result["request_id"] == response.headers["X-Request-ID"]

    for error in result["errors"]:
        assert "input" not in error
        assert "ctx" not in error


def test_unexpected_api_exception_returns_safe_response(
    client,
    monkeypatch
):

    async def mock_process_chat_message(message, conversation_id):
        raise RuntimeError("Sensitive internal database details")

    monkeypatch.setattr(
        "app.routers.chat.process_chat_message",
        mock_process_chat_message
    )

    with TestClient(app, raise_server_exceptions=False) as safe_client:
        response = safe_client.post(
            "/chat",
            json={"message": "Analyze sales"}
        )

    assert response.status_code == 500

    result = response.json()

    assert result["detail"] == "Internal server error"
    assert result["request_id"]
    assert result["request_id"] == response.headers["X-Request-ID"]

    assert "Sensitive internal database details" not in response.text



# --------------------------------------------------
# Request lifecycle logging tests
# --------------------------------------------------

def test_request_lifecycle_logging(client, caplog):

    import logging

    with caplog.at_level(logging.INFO, logger="app.main"):
        response = client.get("/health")

    assert response.status_code == 200

    messages = [
        record.getMessage()
        for record in caplog.records
        if record.name == "app.main"
    ]

    assert any(
        "API request started" in message
        and "method=GET" in message
        and "path=/health" in message
        for message in messages
    )

    assert any(
        "API request completed" in message
        and "status=200" in message
        and "duration_ms=" in message
        for message in messages
    )

    assert any(
        "request_id=" in message
        for message in messages
    )

def test_lifespan_disposes_postgres_engines(monkeypatch):

    import asyncio
    from app.config import settings
    from app.main import lifespan

    disposed = []

    monkeypatch.setattr(
        settings,
        "DATABASE_URL",
        "postgresql+psycopg://app:test@postgres:5432/orchestrai_business"
    )
    monkeypatch.setattr(
        settings,
        "CHECKPOINT_DATABASE_URL",
        "postgresql://checkpoint:test@postgres:5432/orchestrai_checkpoints"
    )
    monkeypatch.setattr(
        settings,
        "get_checkpoint_connection_string",
        lambda: (_ for _ in ()).throw(
            AssertionError("Runtime startup must not initialize checkpoint schema.")
        )
    )
    monkeypatch.setattr(
        settings,
        "READONLY_DATABASE_URL",
        "postgresql+psycopg://readonly:test@postgres:5432/orchestrai_business"
    )

    monkeypatch.setattr(
        "app.main.check_postgres_connection",
        lambda: True
    )
    monkeypatch.setattr(
        "app.main.dispose_postgres_engine",
        lambda: disposed.append("application")
    )
    monkeypatch.setattr(
        "app.main.dispose_readonly_postgres_engine",
        lambda: disposed.append("readonly")
    )

    async def exercise_lifespan():
        async with lifespan(app):
            pass

    asyncio.run(exercise_lifespan())

    assert disposed == ["application", "readonly"]
