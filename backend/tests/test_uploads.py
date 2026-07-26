"""Unit tests for the upload endpoint.

Tests cover:
- Successful upload of valid image and video files (Requirements 1.1, 1.2)
- Rejection of unsupported formats (Requirement 1.5)
- Rejection of oversized files (Requirements 1.3, 1.6)
- File listing for a project (Requirement 1.7)
"""

import io
import json

import pytest


def _create_project(client, name="Test Project"):
    """Helper to create a project and return its ID."""
    response = client.post(
        "/api/v1/projects",
        json={"name": name, "description": "Test project for uploads"},
    )
    data = json.loads(response.data)
    return data["data"]["id"]


def _upload_file(client, project_id, filename, content=b"fakecontent", content_type="application/octet-stream"):
    """Helper to upload a file to a project."""
    data = {
        "file": (io.BytesIO(content), filename),
    }
    return client.post(
        f"/api/v1/projects/{project_id}/upload",
        data=data,
        content_type="multipart/form-data",
    )


class TestUploadValidImages:
    """Test successful upload of valid image files (Requirement 1.1)."""

    def test_upload_jpeg(self, client):
        project_id = _create_project(client)
        response = _upload_file(client, project_id, "photo.jpeg")
        data = json.loads(response.data)

        assert response.status_code == 201
        assert data["status"] == "success"
        assert len(data["data"]["files"]) == 1
        assert data["data"]["files"][0]["format"] == "jpeg"
        assert data["data"]["files"][0]["filename"] == "photo.jpeg"

    def test_upload_jpg(self, client):
        project_id = _create_project(client)
        response = _upload_file(client, project_id, "image.jpg")
        data = json.loads(response.data)

        assert response.status_code == 201
        assert data["data"]["files"][0]["format"] == "jpg"

    def test_upload_png(self, client):
        project_id = _create_project(client)
        response = _upload_file(client, project_id, "screenshot.png")
        data = json.loads(response.data)

        assert response.status_code == 201
        assert data["data"]["files"][0]["format"] == "png"

    def test_upload_tiff(self, client):
        project_id = _create_project(client)
        response = _upload_file(client, project_id, "scan.tiff")
        data = json.loads(response.data)

        assert response.status_code == 201
        assert data["data"]["files"][0]["format"] == "tiff"

    def test_upload_tif(self, client):
        project_id = _create_project(client)
        response = _upload_file(client, project_id, "scan.tif")
        data = json.loads(response.data)

        assert response.status_code == 201
        assert data["data"]["files"][0]["format"] == "tif"


class TestUploadValidVideos:
    """Test successful upload of valid video files (Requirement 1.2)."""

    def test_upload_mp4(self, client):
        project_id = _create_project(client)
        response = _upload_file(client, project_id, "recording.mp4")
        data = json.loads(response.data)

        assert response.status_code == 201
        assert data["data"]["files"][0]["format"] == "mp4"
        assert data["data"]["files"][0]["filename"] == "recording.mp4"

    def test_upload_mov(self, client):
        project_id = _create_project(client)
        response = _upload_file(client, project_id, "clip.mov")
        data = json.loads(response.data)

        assert response.status_code == 201
        assert data["data"]["files"][0]["format"] == "mov"


class TestUploadReturnsFileId:
    """Test that successful uploads return a unique file identifier (Requirement 1.4)."""

    def test_upload_returns_id(self, client):
        project_id = _create_project(client)
        response = _upload_file(client, project_id, "photo.jpeg")
        data = json.loads(response.data)

        assert response.status_code == 201
        file_record = data["data"]["files"][0]
        assert "id" in file_record
        assert len(file_record["id"]) > 0

    def test_upload_returns_size(self, client):
        project_id = _create_project(client)
        content = b"x" * 256
        response = _upload_file(client, project_id, "photo.png", content=content)
        data = json.loads(response.data)

        assert data["data"]["files"][0]["size"] == 256


class TestUploadUnsupportedFormats:
    """Test rejection of unsupported file formats (Requirement 1.5)."""

    def test_reject_pdf(self, client):
        project_id = _create_project(client)
        response = _upload_file(client, project_id, "document.pdf")
        data = json.loads(response.data)

        assert response.status_code == 400
        assert data["status"] == "error"
        assert data["error"]["code"] == "UNSUPPORTED_FORMAT"
        assert "Unsupported format" in data["error"]["message"]

    def test_reject_gif(self, client):
        project_id = _create_project(client)
        response = _upload_file(client, project_id, "animation.gif")
        data = json.loads(response.data)

        assert response.status_code == 400
        assert data["error"]["code"] == "UNSUPPORTED_FORMAT"

    def test_reject_avi(self, client):
        project_id = _create_project(client)
        response = _upload_file(client, project_id, "video.avi")
        data = json.loads(response.data)

        assert response.status_code == 400
        assert data["error"]["code"] == "UNSUPPORTED_FORMAT"

    def test_reject_no_extension(self, client):
        project_id = _create_project(client)
        response = _upload_file(client, project_id, "noextension")
        data = json.loads(response.data)

        assert response.status_code == 400
        assert data["error"]["code"] == "UNSUPPORTED_FORMAT"

    def test_error_message_lists_supported_formats(self, client):
        project_id = _create_project(client)
        response = _upload_file(client, project_id, "file.xyz")
        data = json.loads(response.data)

        message = data["error"]["message"]
        assert "Supported:" in message


class TestUploadOversizedFiles:
    """Test rejection of files exceeding 500 MB (Requirements 1.3, 1.6)."""

    def test_accept_file_at_size_limit(self, client, monkeypatch):
        """File at exactly 500 MB should be accepted."""
        from backend import validation

        # Temporarily lower the limit to make testing practical
        monkeypatch.setattr(validation, "MAX_FILE_SIZE_BYTES", 1024)

        project_id = _create_project(client)
        content = b"x" * 1024  # Exactly at the (monkeypatched) limit
        response = _upload_file(client, project_id, "photo.jpeg", content=content)
        data = json.loads(response.data)

        assert response.status_code == 201
        assert data["status"] == "success"

    def test_reject_file_over_size_limit(self, client, monkeypatch):
        """File exceeding the size limit should be rejected."""
        from backend import validation

        # Temporarily lower the limit to make testing practical
        monkeypatch.setattr(validation, "MAX_FILE_SIZE_BYTES", 1024)

        project_id = _create_project(client)
        content = b"x" * 1025  # 1 byte over the (monkeypatched) limit
        response = _upload_file(client, project_id, "photo.jpeg", content=content)
        data = json.loads(response.data)

        assert response.status_code == 400
        assert data["status"] == "error"
        assert data["error"]["code"] == "FILE_TOO_LARGE"
        assert "exceeds maximum" in data["error"]["message"]


class TestFileListingForProject:
    """Test file listing endpoint for a project (Requirement 1.7)."""

    def test_list_files_empty_project(self, client):
        project_id = _create_project(client)
        response = client.get(f"/api/v1/projects/{project_id}/files")
        data = json.loads(response.data)

        assert response.status_code == 200
        assert data["status"] == "success"
        assert data["data"] == []

    def test_list_files_after_upload(self, client):
        project_id = _create_project(client)
        _upload_file(client, project_id, "photo1.jpeg", content=b"image1")
        _upload_file(client, project_id, "photo2.png", content=b"image2")

        response = client.get(f"/api/v1/projects/{project_id}/files")
        data = json.loads(response.data)

        assert response.status_code == 200
        assert len(data["data"]) == 2

        filenames = [f["filename"] for f in data["data"]]
        assert "photo1.jpeg" in filenames
        assert "photo2.png" in filenames

    def test_list_files_contains_expected_fields(self, client):
        project_id = _create_project(client)
        _upload_file(client, project_id, "photo.jpeg", content=b"testcontent")

        response = client.get(f"/api/v1/projects/{project_id}/files")
        data = json.loads(response.data)

        file_entry = data["data"][0]
        assert "id" in file_entry
        assert "filename" in file_entry
        assert "size" in file_entry
        assert "format" in file_entry
        assert "uploaded_at" in file_entry

    def test_list_files_nonexistent_project(self, client):
        response = client.get("/api/v1/projects/nonexistent-id/files")
        data = json.loads(response.data)

        assert response.status_code == 404
        assert data["status"] == "error"
        assert data["error"]["code"] == "NOT_FOUND"


class TestUploadEdgeCases:
    """Test upload edge cases and error handling."""

    def test_upload_to_nonexistent_project(self, client):
        response = _upload_file(client, "nonexistent-project-id", "photo.jpeg")
        data = json.loads(response.data)

        assert response.status_code == 404
        assert data["error"]["code"] == "NOT_FOUND"

    def test_upload_no_file_field(self, client):
        project_id = _create_project(client)
        response = client.post(
            f"/api/v1/projects/{project_id}/upload",
            data={},
            content_type="multipart/form-data",
        )
        data = json.loads(response.data)

        assert response.status_code == 400
        assert data["status"] == "error"

    def test_upload_case_insensitive_extension(self, client):
        project_id = _create_project(client)
        response = _upload_file(client, project_id, "PHOTO.JPEG")
        data = json.loads(response.data)

        assert response.status_code == 201
        assert data["data"]["files"][0]["format"] == "jpeg"

    def test_upload_multiple_files(self, client):
        project_id = _create_project(client)
        data = {
            "file": [
                (io.BytesIO(b"img1"), "photo1.jpeg"),
                (io.BytesIO(b"img2"), "photo2.png"),
            ],
        }
        response = client.post(
            f"/api/v1/projects/{project_id}/upload",
            data=data,
            content_type="multipart/form-data",
        )
        result = json.loads(response.data)

        assert response.status_code == 201
        assert len(result["data"]["files"]) == 2
