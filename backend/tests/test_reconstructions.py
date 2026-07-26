"""Unit tests for reconstruction endpoints and engine dispatch.

Tests cover:
- Job creation returns 202 with job_id (Requirement 3.1)
- Status polling returns correct status values (Requirement 3.3)
- Failed reconstruction stores error details (Requirement 3.5)
- get_engine() returns correct engine based on env var (Requirement 3.6)
- Python pipeline raises appropriate errors on insufficient images (Requirement 3.6)
"""

import os
import tempfile
import uuid
from datetime import datetime, timezone
from unittest.mock import patch, MagicMock

import pytest

from backend import create_app
from backend.db import get_db, init_db
from backend.reconstruction_engine import (
    ReconstructionError,
    ReconstructionEngine,
    get_engine,
)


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


# ---------------------------------------------------------------------------
# Test job creation returns 202 with job_id (Requirement 3.1)
# ---------------------------------------------------------------------------


class TestJobCreation:
    """Tests for POST /api/v1/reconstructions endpoint."""

    @patch("backend.reconstructions._submit_to_task_queue")
    def test_create_reconstruction_returns_202_with_job_id(
        self, mock_submit, client, sample_project
    ):
        """A valid request should return 202 with a job_id in the response."""
        response = client.post(
            "/api/v1/reconstructions",
            json={"project_id": sample_project, "output_format": "gltf"},
        )

        assert response.status_code == 202
        data = response.get_json()
        assert data["status"] == "success"
        assert "job_id" in data["data"]
        # job_id should be a valid UUID string
        uuid.UUID(data["data"]["job_id"])
        # Verify task queue was called
        mock_submit.assert_called_once()

    @patch("backend.reconstructions._submit_to_task_queue")
    def test_create_reconstruction_without_format_defaults_to_gltf(
        self, mock_submit, client, sample_project, app
    ):
        """When output_format is omitted, it should default to gltf."""
        response = client.post(
            "/api/v1/reconstructions",
            json={"project_id": sample_project},
        )

        assert response.status_code == 202
        job_id = response.get_json()["data"]["job_id"]

        # Verify stored format in database
        with app.app_context():
            db = get_db()
            job = db.execute(
                "SELECT output_format FROM reconstruction_jobs WHERE id = ?",
                (job_id,),
            ).fetchone()
            assert job["output_format"] == "gltf"

    @patch("backend.reconstructions._submit_to_task_queue")
    def test_create_reconstruction_missing_project_id_returns_400(
        self, mock_submit, client
    ):
        """Request without project_id should return 400."""
        response = client.post(
            "/api/v1/reconstructions",
            json={"output_format": "gltf"},
        )

        assert response.status_code == 400
        data = response.get_json()
        assert data["status"] == "error"
        assert "project_id" in data["error"]["message"].lower()

    @patch("backend.reconstructions._submit_to_task_queue")
    def test_create_reconstruction_invalid_format_returns_400(
        self, mock_submit, client, sample_project
    ):
        """Request with unsupported output_format should return 400."""
        response = client.post(
            "/api/v1/reconstructions",
            json={"project_id": sample_project, "output_format": "stl"},
        )

        assert response.status_code == 400
        data = response.get_json()
        assert data["status"] == "error"
        assert "unsupported" in data["error"]["message"].lower()

    @patch("backend.reconstructions._submit_to_task_queue")
    def test_create_reconstruction_nonexistent_project_returns_404(
        self, mock_submit, client
    ):
        """Request with a non-existent project_id should return 404."""
        fake_id = str(uuid.uuid4())
        response = client.post(
            "/api/v1/reconstructions",
            json={"project_id": fake_id, "output_format": "gltf"},
        )

        assert response.status_code == 404
        data = response.get_json()
        assert data["status"] == "error"
        assert data["error"]["code"] == "NOT_FOUND"


# ---------------------------------------------------------------------------
# Test status polling returns correct status values (Requirement 3.3)
# ---------------------------------------------------------------------------


class TestStatusPolling:
    """Tests for GET /api/v1/reconstructions/<job_id>/status endpoint."""

    @patch("backend.reconstructions._submit_to_task_queue")
    def test_status_polling_returns_pending_for_new_job(
        self, mock_submit, client, sample_project
    ):
        """A newly created job should have 'pending' status."""
        create_resp = client.post(
            "/api/v1/reconstructions",
            json={"project_id": sample_project},
        )
        job_id = create_resp.get_json()["data"]["job_id"]

        response = client.get(f"/api/v1/reconstructions/{job_id}/status")

        assert response.status_code == 200
        data = response.get_json()
        assert data["status"] == "success"
        assert data["data"]["status"] == "pending"
        assert data["data"]["job_id"] == job_id
        assert data["data"]["project_id"] == sample_project

    @patch("backend.reconstructions._submit_to_task_queue")
    def test_status_polling_returns_processing(
        self, mock_submit, app, client, sample_project
    ):
        """A job in 'processing' state should be reported correctly."""
        create_resp = client.post(
            "/api/v1/reconstructions",
            json={"project_id": sample_project},
        )
        job_id = create_resp.get_json()["data"]["job_id"]

        with app.app_context():
            db = get_db()
            now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
            db.execute(
                "UPDATE reconstruction_jobs SET status = ?, started_at = ? WHERE id = ?",
                ("processing", now, job_id),
            )
            db.commit()

        response = client.get(f"/api/v1/reconstructions/{job_id}/status")
        data = response.get_json()
        assert data["data"]["status"] == "processing"
        assert data["data"]["started_at"] is not None

    @patch("backend.reconstructions._submit_to_task_queue")
    def test_status_polling_returns_completed(
        self, mock_submit, app, client, sample_project
    ):
        """A completed job should report status with completion timestamp."""
        create_resp = client.post(
            "/api/v1/reconstructions",
            json={"project_id": sample_project},
        )
        job_id = create_resp.get_json()["data"]["job_id"]

        with app.app_context():
            db = get_db()
            now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
            db.execute(
                "UPDATE reconstruction_jobs SET status = ?, started_at = ?, completed_at = ? WHERE id = ?",
                ("completed", now, now, job_id),
            )
            db.commit()

        response = client.get(f"/api/v1/reconstructions/{job_id}/status")
        data = response.get_json()
        assert data["data"]["status"] == "completed"
        assert data["data"]["started_at"] is not None
        assert data["data"]["completed_at"] is not None

    def test_status_polling_nonexistent_job_returns_404(self, client):
        """Polling a non-existent job should return 404."""
        fake_id = str(uuid.uuid4())
        response = client.get(f"/api/v1/reconstructions/{fake_id}/status")

        assert response.status_code == 404
        data = response.get_json()
        assert data["status"] == "error"
        assert data["error"]["code"] == "NOT_FOUND"


# ---------------------------------------------------------------------------
# Test failed reconstruction stores error details (Requirement 3.5)
# ---------------------------------------------------------------------------


class TestFailedReconstruction:
    """Tests that failed reconstructions store error details correctly."""

    @patch("backend.reconstructions._submit_to_task_queue")
    def test_failed_job_stores_error_message(
        self, mock_submit, app, client, sample_project
    ):
        """A failed job should include the error message when status is polled."""
        create_resp = client.post(
            "/api/v1/reconstructions",
            json={"project_id": sample_project},
        )
        job_id = create_resp.get_json()["data"]["job_id"]

        error_msg = "Insufficient images for reconstruction. Found 1, minimum required is 2."
        with app.app_context():
            db = get_db()
            now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
            db.execute(
                "UPDATE reconstruction_jobs SET status = ?, started_at = ?, "
                "completed_at = ?, error_message = ? WHERE id = ?",
                ("failed", now, now, error_msg, job_id),
            )
            db.commit()

        response = client.get(f"/api/v1/reconstructions/{job_id}/status")
        data = response.get_json()

        assert data["data"]["status"] == "failed"
        assert data["data"]["error"] == error_msg

    @patch("backend.reconstructions._submit_to_task_queue")
    def test_failed_job_has_timestamps(
        self, mock_submit, app, client, sample_project
    ):
        """A failed job should have both started_at and completed_at timestamps."""
        create_resp = client.post(
            "/api/v1/reconstructions",
            json={"project_id": sample_project},
        )
        job_id = create_resp.get_json()["data"]["job_id"]

        with app.app_context():
            db = get_db()
            now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
            db.execute(
                "UPDATE reconstruction_jobs SET status = ?, started_at = ?, "
                "completed_at = ?, error_message = ? WHERE id = ?",
                ("failed", now, now, "Pipeline error", job_id),
            )
            db.commit()

        response = client.get(f"/api/v1/reconstructions/{job_id}/status")
        data = response.get_json()

        assert data["data"]["started_at"] is not None
        assert data["data"]["completed_at"] is not None


# ---------------------------------------------------------------------------
# Test get_engine() returns correct engine based on env var (Requirement 3.6)
# ---------------------------------------------------------------------------


class TestEngineDispatch:
    """Tests for get_engine() factory function."""

    def test_get_engine_returns_python_pipeline_by_default(self):
        """With no env var set, get_engine() should return PythonPipeline."""
        # Mock the python_pipeline module import inside get_engine
        mock_pipeline_instance = MagicMock(spec=ReconstructionEngine)
        mock_pipeline_class = MagicMock(return_value=mock_pipeline_instance)

        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("RECONSTRUCTION_ENGINE", None)
            with patch(
                "backend.reconstruction_engine.PythonPipeline",
                mock_pipeline_class,
                create=True,
            ):
                # We need to mock the import statement inside get_engine
                import importlib
                import backend.reconstruction_engine as eng_module

                # Patch the lazy import
                with patch.dict(
                    "sys.modules",
                    {"backend.python_pipeline": MagicMock(PythonPipeline=mock_pipeline_class)},
                ):
                    engine = get_engine()

        # Verify the engine is what PythonPipeline() returned
        assert engine == mock_pipeline_instance

    def test_get_engine_returns_python_pipeline_when_set_to_python(self):
        """When RECONSTRUCTION_ENGINE=python, get_engine() returns PythonPipeline."""
        mock_pipeline_instance = MagicMock(spec=ReconstructionEngine)
        mock_pipeline_class = MagicMock(return_value=mock_pipeline_instance)

        with patch.dict(os.environ, {"RECONSTRUCTION_ENGINE": "python"}):
            with patch.dict(
                "sys.modules",
                {"backend.python_pipeline": MagicMock(PythonPipeline=mock_pipeline_class)},
            ):
                engine = get_engine()

        assert engine == mock_pipeline_instance

    def test_get_engine_returns_colmap_pipeline_when_set_to_colmap(self):
        """When RECONSTRUCTION_ENGINE=colmap, get_engine() returns ColmapPipeline."""
        with patch.dict(os.environ, {"RECONSTRUCTION_ENGINE": "colmap"}):
            engine = get_engine()

        from backend.colmap_pipeline import ColmapPipeline

        assert isinstance(engine, ColmapPipeline)
        assert isinstance(engine, ReconstructionEngine)

    def test_get_engine_returns_python_for_unknown_value(self):
        """An unrecognized engine value should default to PythonPipeline."""
        mock_pipeline_instance = MagicMock(spec=ReconstructionEngine)
        mock_pipeline_class = MagicMock(return_value=mock_pipeline_instance)

        with patch.dict(os.environ, {"RECONSTRUCTION_ENGINE": "unknown_engine"}):
            with patch.dict(
                "sys.modules",
                {"backend.python_pipeline": MagicMock(PythonPipeline=mock_pipeline_class)},
            ):
                engine = get_engine()

        assert engine == mock_pipeline_instance


# ---------------------------------------------------------------------------
# Test Python pipeline raises appropriate errors on insufficient images
# (Requirement 3.5, 3.6)
# ---------------------------------------------------------------------------


# Pre-import PythonPipeline with mocked heavy dependencies.
# This must happen once at module level to avoid numpy reload issues.
import sys as _sys

_mocked_modules = {}
for _mod_name in ["open3d", "open3d.geometry", "open3d.utility", "trimesh"]:
    if _mod_name not in _sys.modules:
        _mocked_modules[_mod_name] = MagicMock()

if _mocked_modules:
    _sys.modules.update(_mocked_modules)

try:
    from backend.python_pipeline import PythonPipeline as _PythonPipeline

    _PIPELINE_AVAILABLE = True
except ImportError:
    _PIPELINE_AVAILABLE = False


@pytest.mark.skipif(not _PIPELINE_AVAILABLE, reason="PythonPipeline dependencies unavailable")
class TestPythonPipelineErrors:
    """Tests that PythonPipeline raises ReconstructionError on bad inputs.

    The _load_images method only uses os and the SUPPORTED_EXTENSIONS constant,
    so mocking heavy deps (open3d, trimesh) doesn't affect test validity.
    """

    def test_raises_error_on_nonexistent_directory(self):
        """Pipeline should raise ReconstructionError for a missing input dir."""
        pipeline = _PythonPipeline()
        with pytest.raises(ReconstructionError, match="does not exist"):
            pipeline._load_images("/nonexistent/path/to/nowhere")

    def test_raises_error_on_empty_directory(self):
        """Pipeline should raise ReconstructionError when no images found."""
        pipeline = _PythonPipeline()
        empty_dir = tempfile.mkdtemp()

        with pytest.raises(ReconstructionError, match="Insufficient images"):
            pipeline._load_images(empty_dir)

    def test_raises_error_with_only_one_image(self):
        """Pipeline should raise ReconstructionError with fewer than 2 images."""
        pipeline = _PythonPipeline()
        input_dir = tempfile.mkdtemp()

        # Create a single dummy image file
        with open(os.path.join(input_dir, "image1.jpg"), "wb") as f:
            f.write(b"\xff\xd8\xff\xe0" + b"\x00" * 100)

        with pytest.raises(ReconstructionError, match="Insufficient images"):
            pipeline._load_images(input_dir)

    def test_raises_error_with_non_image_files_only(self):
        """Pipeline should raise ReconstructionError when dir has only non-image files."""
        pipeline = _PythonPipeline()
        input_dir = tempfile.mkdtemp()

        # Create files with unsupported extensions
        for name in ["readme.txt", "data.csv", "notes.pdf"]:
            with open(os.path.join(input_dir, name), "w") as f:
                f.write("not an image")

        with pytest.raises(ReconstructionError, match="Insufficient images"):
            pipeline._load_images(input_dir)
