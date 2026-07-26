"""Unit tests for model serving endpoint.

Tests cover:
- Serving a completed model returns binary with correct headers (Requirement 4.1)
- Requesting model for incomplete job returns 409 (Requirement 4.2)
- Range request support returns 206 partial content (Requirement 4.3)
"""

import os
import tempfile
import uuid
from datetime import datetime, timezone

import pytest

from backend import create_app
from backend.db import get_db, init_db


@pytest.fixture
def app():
    """Create a test application with a temporary database."""
    db_fd, db_path = tempfile.mkstemp()
    upload_dir = tempfile.mkdtemp()
    model_dir = tempfile.mkdtemp()

    app = create_app(
        test_config={
            "TESTING": True,
            "DATABASE": db_path,
            "UPLOAD_FOLDER": upload_dir,
            "MODEL_FOLDER": model_dir,
        }
    )

    with app.app_context():
        init_db()

    yield app

    os.close(db_fd)
    os.unlink(db_path)


@pytest.fixture
def client(app):
    """Provide a Flask test client."""
    return app.test_client()


@pytest.fixture
def sample_project(app):
    """Create a sample project in the database and return its ID."""
    project_id = str(uuid.uuid4())
    with app.app_context():
        db = get_db()
        now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        db.execute(
            "INSERT INTO projects (id, name, description, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (project_id, "Test Project", "A test project", now, now),
        )
        db.commit()
    return project_id


def _create_job_with_model(app, project_id, status="completed", ext=".glb"):
    """Helper to create a reconstruction job with an optional model file on disk.

    Returns (job_id, model_file_path).
    """
    job_id = str(uuid.uuid4())
    model_content = b"\x00glTF" + os.urandom(1024)  # fake binary model data

    with app.app_context():
        # Write model file inside instance path
        model_dir = app.config.get("MODEL_FOLDER", app.instance_path)
        os.makedirs(model_dir, exist_ok=True)
        model_filename = f"{job_id}{ext}"
        model_path = os.path.join(model_dir, model_filename)

        with open(model_path, "wb") as f:
            f.write(model_content)

        # Use absolute path so the route can find it
        db = get_db()
        now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        db.execute(
            "INSERT INTO reconstruction_jobs "
            "(id, project_id, status, output_format, model_path, started_at, completed_at, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (job_id, project_id, status, "gltf", model_path, now, now, now),
        )
        db.commit()

    return job_id, model_path, model_content


def _create_job_without_model(app, project_id, status="pending"):
    """Helper to create a reconstruction job without a model file.

    Returns job_id.
    """
    job_id = str(uuid.uuid4())
    with app.app_context():
        db = get_db()
        now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        db.execute(
            "INSERT INTO reconstruction_jobs "
            "(id, project_id, status, output_format, created_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (job_id, project_id, status, "gltf", now),
        )
        db.commit()
    return job_id


# ---------------------------------------------------------------------------
# Test serving a completed model returns binary with correct headers
# (Requirement 4.1)
# ---------------------------------------------------------------------------


class TestModelServingCompleted:
    """Tests for GET /api/v1/models/<job_id> with completed jobs."""

    def test_returns_model_binary_with_200(self, app, client, sample_project):
        """A completed job with a model file should return 200 with file content."""
        job_id, model_path, model_content = _create_job_with_model(
            app, sample_project, status="completed", ext=".glb"
        )

        response = client.get(f"/api/v1/models/{job_id}")

        assert response.status_code == 200
        assert response.data == model_content

    def test_returns_correct_content_type_for_glb(self, app, client, sample_project):
        """A .glb file should be served with content-type model/gltf-binary."""
        job_id, _, _ = _create_job_with_model(
            app, sample_project, status="completed", ext=".glb"
        )

        response = client.get(f"/api/v1/models/{job_id}")

        assert response.status_code == 200
        assert response.content_type == "model/gltf-binary"

    def test_returns_correct_content_type_for_obj(self, app, client, sample_project):
        """A .obj file should be served with content-type text/plain."""
        job_id, _, _ = _create_job_with_model(
            app, sample_project, status="completed", ext=".obj"
        )

        response = client.get(f"/api/v1/models/{job_id}")

        assert response.status_code == 200
        assert "text/plain" in response.content_type

    def test_returns_correct_content_type_for_ply(self, app, client, sample_project):
        """A .ply file should be served with content-type application/octet-stream."""
        job_id, _, _ = _create_job_with_model(
            app, sample_project, status="completed", ext=".ply"
        )

        response = client.get(f"/api/v1/models/{job_id}")

        assert response.status_code == 200
        assert response.content_type == "application/octet-stream"

    def test_returns_correct_content_length(self, app, client, sample_project):
        """Response should include a Content-Length header matching file size."""
        job_id, model_path, model_content = _create_job_with_model(
            app, sample_project, status="completed", ext=".glb"
        )

        response = client.get(f"/api/v1/models/{job_id}")

        assert response.status_code == 200
        assert response.headers.get("Content-Length") == str(len(model_content))

    def test_returns_accept_ranges_header(self, app, client, sample_project):
        """Response should include Accept-Ranges: bytes header."""
        job_id, _, _ = _create_job_with_model(
            app, sample_project, status="completed", ext=".glb"
        )

        response = client.get(f"/api/v1/models/{job_id}")

        assert response.status_code == 200
        assert response.headers.get("Accept-Ranges") == "bytes"

    def test_nonexistent_job_returns_404(self, client):
        """Requesting a model for a non-existent job should return 404."""
        fake_id = str(uuid.uuid4())
        response = client.get(f"/api/v1/models/{fake_id}")

        assert response.status_code == 404
        data = response.get_json()
        assert data["status"] == "error"
        assert data["error"]["code"] == "NOT_FOUND"


# ---------------------------------------------------------------------------
# Test requesting model for incomplete job returns 409
# (Requirement 4.2)
# ---------------------------------------------------------------------------


class TestModelServingIncomplete:
    """Tests that requesting models for non-completed jobs returns 409."""

    def test_pending_job_returns_409(self, app, client, sample_project):
        """A pending job should return 409 MODEL_NOT_READY."""
        job_id = _create_job_without_model(app, sample_project, status="pending")

        response = client.get(f"/api/v1/models/{job_id}")

        assert response.status_code == 409
        data = response.get_json()
        assert data["status"] == "error"
        assert data["error"]["code"] == "MODEL_NOT_READY"

    def test_processing_job_returns_409(self, app, client, sample_project):
        """A processing job should return 409 MODEL_NOT_READY."""
        job_id = _create_job_without_model(app, sample_project, status="processing")

        response = client.get(f"/api/v1/models/{job_id}")

        assert response.status_code == 409
        data = response.get_json()
        assert data["status"] == "error"
        assert data["error"]["code"] == "MODEL_NOT_READY"

    def test_failed_job_returns_409(self, app, client, sample_project):
        """A failed job should return 409 MODEL_NOT_READY."""
        job_id = _create_job_without_model(app, sample_project, status="failed")

        response = client.get(f"/api/v1/models/{job_id}")

        assert response.status_code == 409
        data = response.get_json()
        assert data["status"] == "error"
        assert data["error"]["code"] == "MODEL_NOT_READY"

    def test_409_response_includes_descriptive_message(self, app, client, sample_project):
        """The 409 error should include a message about model not being available."""
        job_id = _create_job_without_model(app, sample_project, status="pending")

        response = client.get(f"/api/v1/models/{job_id}")

        data = response.get_json()
        assert "not" in data["error"]["message"].lower()
        assert "completed" in data["error"]["message"].lower() or "available" in data["error"]["message"].lower()


# ---------------------------------------------------------------------------
# Test range request support (Requirement 4.3)
# ---------------------------------------------------------------------------


class TestRangeRequestSupport:
    """Tests for HTTP Range header support on the model serving endpoint."""

    def test_range_request_returns_206(self, app, client, sample_project):
        """A request with a Range header should return 206 Partial Content."""
        job_id, _, model_content = _create_job_with_model(
            app, sample_project, status="completed", ext=".glb"
        )

        response = client.get(
            f"/api/v1/models/{job_id}",
            headers={"Range": "bytes=0-99"},
        )

        assert response.status_code == 206

    def test_range_request_returns_correct_bytes(self, app, client, sample_project):
        """The partial response should contain exactly the requested byte range."""
        job_id, _, model_content = _create_job_with_model(
            app, sample_project, status="completed", ext=".glb"
        )

        response = client.get(
            f"/api/v1/models/{job_id}",
            headers={"Range": "bytes=0-99"},
        )

        assert response.status_code == 206
        assert response.data == model_content[0:100]

    def test_range_request_content_range_header(self, app, client, sample_project):
        """Response should include Content-Range header with byte range and total size."""
        job_id, _, model_content = _create_job_with_model(
            app, sample_project, status="completed", ext=".glb"
        )
        file_size = len(model_content)

        response = client.get(
            f"/api/v1/models/{job_id}",
            headers={"Range": "bytes=0-99"},
        )

        assert response.status_code == 206
        content_range = response.headers.get("Content-Range")
        assert content_range == f"bytes 0-99/{file_size}"

    def test_range_request_content_length(self, app, client, sample_project):
        """Content-Length in partial response should equal the range length."""
        job_id, _, _ = _create_job_with_model(
            app, sample_project, status="completed", ext=".glb"
        )

        response = client.get(
            f"/api/v1/models/{job_id}",
            headers={"Range": "bytes=0-99"},
        )

        assert response.status_code == 206
        assert response.headers.get("Content-Length") == "100"

    def test_open_ended_range_request(self, app, client, sample_project):
        """A range like 'bytes=500-' should return from byte 500 to end of file."""
        job_id, _, model_content = _create_job_with_model(
            app, sample_project, status="completed", ext=".glb"
        )
        file_size = len(model_content)

        response = client.get(
            f"/api/v1/models/{job_id}",
            headers={"Range": "bytes=500-"},
        )

        assert response.status_code == 206
        expected_data = model_content[500:]
        assert response.data == expected_data
        content_range = response.headers.get("Content-Range")
        assert content_range == f"bytes 500-{file_size - 1}/{file_size}"

    def test_suffix_range_request(self, app, client, sample_project):
        """A range like 'bytes=-200' should return last 200 bytes."""
        job_id, _, model_content = _create_job_with_model(
            app, sample_project, status="completed", ext=".glb"
        )
        file_size = len(model_content)

        response = client.get(
            f"/api/v1/models/{job_id}",
            headers={"Range": "bytes=-200"},
        )

        assert response.status_code == 206
        expected_data = model_content[-200:]
        assert response.data == expected_data

    def test_invalid_range_returns_416(self, app, client, sample_project):
        """A range beyond the file size should return 416 Range Not Satisfiable."""
        job_id, _, model_content = _create_job_with_model(
            app, sample_project, status="completed", ext=".glb"
        )
        file_size = len(model_content)

        response = client.get(
            f"/api/v1/models/{job_id}",
            headers={"Range": f"bytes={file_size + 100}-{file_size + 200}"},
        )

        assert response.status_code == 416
