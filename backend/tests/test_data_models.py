"""Tests for data models and validation utilities."""

from datetime import datetime

from backend.data_models import (
    FileFormat,
    FileRecord,
    JobStatus,
    ModelFormat,
    Project,
    ReconstructionJob,
)
from backend.validation import (
    MAX_FILE_SIZE_BYTES,
    SUPPORTED_FORMATS,
    validate_file,
)


class TestEnums:
    """Tests for enum definitions."""

    def test_job_status_values(self):
        assert JobStatus.PENDING.value == "pending"
        assert JobStatus.PROCESSING.value == "processing"
        assert JobStatus.COMPLETED.value == "completed"
        assert JobStatus.FAILED.value == "failed"

    def test_file_format_values(self):
        assert FileFormat.JPEG.value == "jpeg"
        assert FileFormat.PNG.value == "png"
        assert FileFormat.TIFF.value == "tiff"
        assert FileFormat.MP4.value == "mp4"
        assert FileFormat.MOV.value == "mov"

    def test_model_format_values(self):
        assert ModelFormat.GLTF.value == "gltf"
        assert ModelFormat.OBJ.value == "obj"
        assert ModelFormat.PLY.value == "ply"


class TestDataclasses:
    """Tests for dataclass instantiation."""

    def test_project_creation(self):
        now = datetime.now()
        project = Project(
            id="proj-1",
            name="Test Project",
            description="A test",
            created_at=now,
            updated_at=now,
        )
        assert project.id == "proj-1"
        assert project.name == "Test Project"
        assert project.description == "A test"

    def test_project_optional_description(self):
        now = datetime.now()
        project = Project(
            id="proj-2",
            name="No Desc",
            description=None,
            created_at=now,
            updated_at=now,
        )
        assert project.description is None

    def test_file_record_creation(self):
        now = datetime.now()
        record = FileRecord(
            id="file-1",
            project_id="proj-1",
            filename="abc123.jpeg",
            original_filename="photo.jpeg",
            file_path="/uploads/abc123.jpeg",
            file_size=1024,
            file_format=FileFormat.JPEG,
            uploaded_at=now,
        )
        assert record.file_format == FileFormat.JPEG
        assert record.file_size == 1024

    def test_reconstruction_job_creation(self):
        now = datetime.now()
        job = ReconstructionJob(
            id="job-1",
            project_id="proj-1",
            status=JobStatus.PENDING,
            output_format=ModelFormat.GLTF,
            model_path=None,
            started_at=None,
            completed_at=None,
            error_message=None,
            created_at=now,
        )
        assert job.status == JobStatus.PENDING
        assert job.model_path is None


class TestValidation:
    """Tests for file validation."""

    def test_valid_jpeg(self):
        is_valid, error = validate_file("photo.jpeg", 1024)
        assert is_valid is True
        assert error is None

    def test_valid_jpg(self):
        is_valid, error = validate_file("photo.jpg", 1024)
        assert is_valid is True
        assert error is None

    def test_valid_png(self):
        is_valid, error = validate_file("image.png", 2048)
        assert is_valid is True
        assert error is None

    def test_valid_tiff(self):
        is_valid, error = validate_file("scan.tiff", 5000)
        assert is_valid is True
        assert error is None

    def test_valid_tif(self):
        is_valid, error = validate_file("scan.tif", 5000)
        assert is_valid is True
        assert error is None

    def test_valid_mp4(self):
        is_valid, error = validate_file("video.mp4", 10000)
        assert is_valid is True
        assert error is None

    def test_valid_mov(self):
        is_valid, error = validate_file("clip.mov", 10000)
        assert is_valid is True
        assert error is None

    def test_unsupported_format(self):
        is_valid, error = validate_file("document.pdf", 1024)
        assert is_valid is False
        assert "Unsupported format" in error
        assert ".pdf" in error

    def test_no_extension(self):
        is_valid, error = validate_file("noextension", 1024)
        assert is_valid is False
        assert "Unsupported format" in error

    def test_file_too_large(self):
        over_limit = MAX_FILE_SIZE_BYTES + 1
        is_valid, error = validate_file("photo.jpeg", over_limit)
        assert is_valid is False
        assert "exceeds maximum" in error

    def test_file_at_exact_limit(self):
        is_valid, error = validate_file("photo.png", MAX_FILE_SIZE_BYTES)
        assert is_valid is True
        assert error is None

    def test_case_insensitive_extension(self):
        is_valid, error = validate_file("photo.JPEG", 1024)
        assert is_valid is True
        assert error is None

    def test_supported_formats_contains_all(self):
        expected = {"jpeg", "jpg", "png", "tiff", "tif", "mp4", "mov"}
        assert SUPPORTED_FORMATS == expected
