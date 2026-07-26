"""Unit tests for the projects API endpoints.

Tests cover:
- POST /api/v1/projects — create project
- GET /api/v1/projects — list projects
- GET /api/v1/projects/<id> — get project detail
- DELETE /api/v1/projects/<id> — delete project + cascade files

Requirements: 2.1, 2.2, 2.3, 2.4
"""

import os
import tempfile
import uuid

from backend.db import get_db


class TestCreateProject:
    """Tests for POST /api/v1/projects."""

    def test_create_project_with_name_and_description(self, client):
        """Creating a project with valid name and description returns 201."""
        response = client.post(
            "/api/v1/projects",
            json={"name": "My Project", "description": "A test project"},
        )
        assert response.status_code == 201

        data = response.get_json()
        assert data["status"] == "success"
        assert data["data"]["name"] == "My Project"
        assert data["data"]["description"] == "A test project"
        assert "id" in data["data"]
        assert "created_at" in data["data"]

    def test_create_project_without_description(self, client):
        """Creating a project without description defaults to empty string."""
        response = client.post(
            "/api/v1/projects",
            json={"name": "No Description"},
        )
        assert response.status_code == 201

        data = response.get_json()
        assert data["data"]["name"] == "No Description"
        assert data["data"]["description"] == ""

    def test_create_project_missing_name_returns_400(self, client):
        """Missing name field returns 400 validation error."""
        response = client.post(
            "/api/v1/projects",
            json={"description": "No name provided"},
        )
        assert response.status_code == 400

        data = response.get_json()
        assert data["status"] == "error"
        assert "name" in data["error"]["message"].lower()

    def test_create_project_empty_name_returns_400(self, client):
        """Empty string name returns 400 validation error."""
        response = client.post(
            "/api/v1/projects",
            json={"name": ""},
        )
        assert response.status_code == 400

        data = response.get_json()
        assert data["status"] == "error"

    def test_create_project_whitespace_name_returns_400(self, client):
        """Whitespace-only name returns 400 validation error."""
        response = client.post(
            "/api/v1/projects",
            json={"name": "   "},
        )
        assert response.status_code == 400

    def test_create_project_no_body_returns_400(self, client):
        """Request with no JSON body returns 400."""
        response = client.post(
            "/api/v1/projects",
            content_type="application/json",
            data="",
        )
        assert response.status_code == 400


class TestListProjects:
    """Tests for GET /api/v1/projects."""

    def test_list_projects_empty(self, client):
        """Listing projects when none exist returns empty array."""
        response = client.get("/api/v1/projects")
        assert response.status_code == 200

        data = response.get_json()
        assert data["status"] == "success"
        assert data["data"] == []

    def test_list_projects_returns_created_projects(self, client):
        """Listing projects returns all previously created projects."""
        client.post("/api/v1/projects", json={"name": "Project A"})
        client.post("/api/v1/projects", json={"name": "Project B"})

        response = client.get("/api/v1/projects")
        assert response.status_code == 200

        data = response.get_json()
        assert len(data["data"]) == 2
        names = [p["name"] for p in data["data"]]
        assert "Project A" in names
        assert "Project B" in names

    def test_list_projects_ordered_by_created_at_desc(self, client, app):
        """Projects are returned in descending creation order (newest first)."""
        # Insert projects with explicit timestamps to guarantee ordering
        with app.app_context():
            db = get_db()
            db.execute(
                "INSERT INTO projects (id, name, description, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
                ("p-first", "First", "", "2024-01-01 00:00:00", "2024-01-01 00:00:00"),
            )
            db.execute(
                "INSERT INTO projects (id, name, description, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
                ("p-second", "Second", "", "2024-06-01 00:00:00", "2024-06-01 00:00:00"),
            )
            db.commit()

        response = client.get("/api/v1/projects")
        data = response.get_json()

        # Most recently created should come first
        assert data["data"][0]["name"] == "Second"
        assert data["data"][1]["name"] == "First"


class TestGetProject:
    """Tests for GET /api/v1/projects/<id>."""

    def test_get_project_returns_detail(self, client):
        """Getting an existing project returns its detail with files and status."""
        create_resp = client.post(
            "/api/v1/projects",
            json={"name": "Detail Test", "description": "Testing detail"},
        )
        project_id = create_resp.get_json()["data"]["id"]

        response = client.get(f"/api/v1/projects/{project_id}")
        assert response.status_code == 200

        data = response.get_json()
        assert data["status"] == "success"
        assert data["data"]["id"] == project_id
        assert data["data"]["name"] == "Detail Test"
        assert data["data"]["description"] == "Testing detail"
        assert data["data"]["files"] == []
        assert data["data"]["reconstruction_status"] is None

    def test_get_nonexistent_project_returns_404(self, client):
        """Getting a non-existent project returns 404 NOT_FOUND."""
        fake_id = str(uuid.uuid4())
        response = client.get(f"/api/v1/projects/{fake_id}")
        assert response.status_code == 404

        data = response.get_json()
        assert data["status"] == "error"
        assert data["error"]["code"] == "NOT_FOUND"
        assert "not found" in data["error"]["message"].lower()

    def test_get_project_includes_associated_files(self, client, app):
        """Project detail includes files associated with that project."""
        create_resp = client.post(
            "/api/v1/projects",
            json={"name": "With Files"},
        )
        project_id = create_resp.get_json()["data"]["id"]

        # Insert a file record directly into the database
        with app.app_context():
            db = get_db()
            db.execute(
                "INSERT INTO files (id, project_id, filename, original_filename, file_path, file_size, file_format, uploaded_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                ("file-1", project_id, "abc123.jpeg", "photo.jpeg", "/tmp/abc123.jpeg", 1024, "jpeg", "2024-01-01 00:00:00"),
            )
            db.commit()

        response = client.get(f"/api/v1/projects/{project_id}")
        data = response.get_json()

        assert len(data["data"]["files"]) == 1
        assert data["data"]["files"][0]["id"] == "file-1"
        assert data["data"]["files"][0]["original_filename"] == "photo.jpeg"


class TestDeleteProject:
    """Tests for DELETE /api/v1/projects/<id>."""

    def test_delete_project_returns_success(self, client):
        """Deleting an existing project returns 200 with null data."""
        create_resp = client.post(
            "/api/v1/projects",
            json={"name": "To Delete"},
        )
        project_id = create_resp.get_json()["data"]["id"]

        response = client.delete(f"/api/v1/projects/{project_id}")
        assert response.status_code == 200

        data = response.get_json()
        assert data["status"] == "success"
        assert data["data"] is None

    def test_delete_project_removes_from_listing(self, client):
        """Deleted project no longer appears in the project list."""
        create_resp = client.post(
            "/api/v1/projects",
            json={"name": "Disappearing"},
        )
        project_id = create_resp.get_json()["data"]["id"]

        client.delete(f"/api/v1/projects/{project_id}")

        list_resp = client.get("/api/v1/projects")
        projects = list_resp.get_json()["data"]
        assert all(p["id"] != project_id for p in projects)

    def test_delete_project_makes_get_return_404(self, client):
        """Getting a deleted project returns 404."""
        create_resp = client.post(
            "/api/v1/projects",
            json={"name": "Gone"},
        )
        project_id = create_resp.get_json()["data"]["id"]

        client.delete(f"/api/v1/projects/{project_id}")

        response = client.get(f"/api/v1/projects/{project_id}")
        assert response.status_code == 404

    def test_delete_nonexistent_project_returns_404(self, client):
        """Deleting a non-existent project returns 404 NOT_FOUND."""
        fake_id = str(uuid.uuid4())
        response = client.delete(f"/api/v1/projects/{fake_id}")
        assert response.status_code == 404

        data = response.get_json()
        assert data["status"] == "error"
        assert data["error"]["code"] == "NOT_FOUND"

    def test_delete_project_cascades_file_records(self, client, app):
        """Deleting a project removes associated file records from the database."""
        create_resp = client.post(
            "/api/v1/projects",
            json={"name": "Cascade Test"},
        )
        project_id = create_resp.get_json()["data"]["id"]

        # Create a temporary file to simulate an uploaded file
        tmp_file = tempfile.NamedTemporaryFile(delete=False, suffix=".jpeg")
        tmp_file.write(b"fake image data")
        tmp_file.close()

        # Insert file record pointing to the temp file
        with app.app_context():
            db = get_db()
            db.execute(
                "INSERT INTO files (id, project_id, filename, original_filename, file_path, file_size, file_format, uploaded_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                ("file-cascade", project_id, "test.jpeg", "original.jpeg", tmp_file.name, 1024, "jpeg", "2024-01-01 00:00:00"),
            )
            db.commit()

        # Delete the project
        client.delete(f"/api/v1/projects/{project_id}")

        # Verify file records are removed from the database
        with app.app_context():
            db = get_db()
            file_row = db.execute(
                "SELECT id FROM files WHERE project_id = ?", (project_id,)
            ).fetchone()
            assert file_row is None

        # Clean up temp file if it still exists (it shouldn't after cascade)
        if os.path.exists(tmp_file.name):
            os.unlink(tmp_file.name)

    def test_delete_project_removes_files_from_disk(self, client, app):
        """Deleting a project removes the actual files from the filesystem."""
        create_resp = client.post(
            "/api/v1/projects",
            json={"name": "Disk Cleanup"},
        )
        project_id = create_resp.get_json()["data"]["id"]

        # Create a temporary file to simulate an uploaded file
        tmp_file = tempfile.NamedTemporaryFile(delete=False, suffix=".png")
        tmp_file.write(b"fake png data")
        tmp_file.close()

        assert os.path.exists(tmp_file.name)

        # Insert file record pointing to the temp file
        with app.app_context():
            db = get_db()
            db.execute(
                "INSERT INTO files (id, project_id, filename, original_filename, file_path, file_size, file_format, uploaded_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                ("file-disk", project_id, "disk.png", "photo.png", tmp_file.name, 2048, "png", "2024-01-01 00:00:00"),
            )
            db.commit()

        # Delete the project
        client.delete(f"/api/v1/projects/{project_id}")

        # Verify the file has been removed from disk
        assert not os.path.exists(tmp_file.name)

    def test_delete_project_cascades_reconstruction_jobs(self, client, app):
        """Deleting a project removes associated reconstruction job records."""
        create_resp = client.post(
            "/api/v1/projects",
            json={"name": "Job Cascade"},
        )
        project_id = create_resp.get_json()["data"]["id"]

        # Insert a reconstruction job record
        with app.app_context():
            db = get_db()
            db.execute(
                "INSERT INTO reconstruction_jobs (id, project_id, status, output_format, created_at) "
                "VALUES (?, ?, ?, ?, ?)",
                ("job-1", project_id, "completed", "gltf", "2024-01-01 00:00:00"),
            )
            db.commit()

        # Delete the project
        client.delete(f"/api/v1/projects/{project_id}")

        # Verify job records are removed
        with app.app_context():
            db = get_db()
            job_row = db.execute(
                "SELECT id FROM reconstruction_jobs WHERE project_id = ?", (project_id,)
            ).fetchone()
            assert job_row is None
