"""Tests for global error handlers and response envelope consistency."""

import json


def test_404_returns_json_envelope(client):
    """Test that a 404 for a non-existent route returns the standard JSON envelope."""
    response = client.get("/api/v1/nonexistent-route")
    assert response.status_code == 404
    data = response.get_json()
    assert data["status"] == "error"
    assert data["data"] is None
    assert data["error"]["code"] == "NOT_FOUND"
    assert isinstance(data["error"]["message"], str)
    assert len(data["error"]["message"]) > 0


def test_404_content_type_is_json(client):
    """Test that 404 responses have application/json content type."""
    response = client.get("/api/v1/does-not-exist")
    assert response.content_type == "application/json"


def test_existing_resource_404(client):
    """Test that requesting a non-existent project returns 404 envelope."""
    response = client.get("/api/v1/projects/nonexistent-id-12345")
    assert response.status_code == 404
    data = response.get_json()
    assert data["status"] == "error"
    assert data["data"] is None
    assert data["error"]["code"] == "NOT_FOUND"


def test_cors_headers_present(client):
    """Test that CORS headers are included in responses."""
    response = client.options(
        "/api/v1/projects",
        headers={"Origin": "http://localhost:3000"},
    )
    # flask-cors should add Access-Control-Allow-Origin
    assert "Access-Control-Allow-Origin" in response.headers


def test_error_envelope_structure(client):
    """Test that all error response fields are present (status, data, error)."""
    response = client.get("/api/v1/nothing-here")
    data = response.get_json()
    assert "status" in data
    assert "data" in data
    assert "error" in data
    assert "code" in data["error"]
    assert "message" in data["error"]


def test_400_error_handler(app):
    """Test that 400 errors return the standard envelope with VALIDATION_ERROR code."""
    from flask import abort

    @app.route("/test-400")
    def trigger_400():
        abort(400, description="Missing required field: name")

    with app.test_client() as client:
        response = client.get("/test-400")
        assert response.status_code == 400
        data = response.get_json()
        assert data["status"] == "error"
        assert data["data"] is None
        assert data["error"]["code"] == "VALIDATION_ERROR"
        assert "Missing required field: name" in data["error"]["message"]


def test_409_error_handler(app):
    """Test that 409 errors return the standard envelope with MODEL_NOT_READY code."""
    from flask import abort

    @app.route("/test-409")
    def trigger_409():
        abort(409, description="Reconstruction is still processing")

    with app.test_client() as client:
        response = client.get("/test-409")
        assert response.status_code == 409
        data = response.get_json()
        assert data["status"] == "error"
        assert data["data"] is None
        assert data["error"]["code"] == "MODEL_NOT_READY"
        assert "Reconstruction is still processing" in data["error"]["message"]


def test_500_error_handler(app):
    """Test that 500 errors return a generic message without exposing internals."""

    @app.route("/test-500")
    def trigger_500():
        raise RuntimeError("Database connection failed: password=secret123")

    # Disable exception propagation so the error handler is invoked
    app.config["TESTING"] = False
    app.config["PROPAGATE_EXCEPTIONS"] = False

    with app.test_client() as client:
        response = client.get("/test-500")
        assert response.status_code == 500
        data = response.get_json()
        assert data["status"] == "error"
        assert data["data"] is None
        assert data["error"]["code"] == "INTERNAL_ERROR"
        assert data["error"]["message"] == "An internal server error occurred."
        # Ensure internal details are NOT exposed
        assert "secret123" not in data["error"]["message"]
        assert "Database connection" not in data["error"]["message"]

    # Restore testing config
    app.config["TESTING"] = True
