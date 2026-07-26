"""Property-based test for project deletion cascade.

**Validates: Requirements 2.4**

Property 5: Project deletion removes all associated data
WHEN a Structural_Engineer deletes a project, THE Backend_Service SHALL remove
the project record, associated file records, and stored files from the filesystem.
"""

import io
import os
import string
import tempfile
import uuid
from datetime import datetime, timezone

from hypothesis import given, settings
from hypothesis import strategies as st

from backend import create_app
from backend.db import get_db, init_db

# Strategy for generating valid project names (1-50 printable chars, no leading/trailing whitespace)
project_name_strategy = st.text(
    alphabet=string.ascii_letters + string.digits + " _-",
    min_size=1,
    max_size=50,
).map(lambda s: s.strip() or "project")  # Ensure non-empty after strip

# Strategy for generating project descriptions
project_description_strategy = st.text(
    alphabet=string.ascii_letters + string.digits + " _-.,!",
    min_size=0,
    max_size=100,
)

# Strategy for number of files to upload per project (1-5)
num_files_strategy = st.integers(min_value=1, max_value=5)

# Strategy for generating file content (small random bytes)
file_content_strategy = st.binary(min_size=10, max_size=1024)

# Strategy for valid filenames with supported extensions
valid_extension_strategy = st.sampled_from(["jpeg", "jpg", "png", "tiff", "tif"])

valid_filename_strategy = st.builds(
    lambda base, ext: f"{base}.{ext}",
    base=st.text(
        alphabet=string.ascii_lowercase + string.digits,
        min_size=1,
        max_size=10,
    ),
    ext=valid_extension_strategy,
)


def _create_test_app():
    """Create a fresh app instance with a temporary database and upload folder."""
    tmp_dir = tempfile.mkdtemp()
    db_path = os.path.join(tmp_dir, "test.sqlite")
    upload_folder = os.path.join(tmp_dir, "uploads")
    model_folder = os.path.join(tmp_dir, "models")
    os.makedirs(upload_folder, exist_ok=True)
    os.makedirs(model_folder, exist_ok=True)

    app = create_app(
        test_config={
            "TESTING": True,
            "DATABASE": db_path,
            "UPLOAD_FOLDER": upload_folder,
            "MODEL_FOLDER": model_folder,
        }
    )

    with app.app_context():
        init_db()

    return app


@settings(max_examples=50, deadline=None)
@given(
    name=project_name_strategy,
    description=project_description_strategy,
    num_files=num_files_strategy,
    file_contents=st.lists(file_content_strategy, min_size=1, max_size=5),
    filenames=st.lists(valid_filename_strategy, min_size=1, max_size=5),
)
def test_project_deletion_removes_all_associated_data(
    name, description, num_files, file_contents, filenames
):
    """**Validates: Requirements 2.4**

    For any project created with associated files, deleting the project
    SHALL remove the project record, all associated file records from the
    database, and all stored files from the filesystem.
    """
    app = _create_test_app()

    # Ensure we have enough filenames and file_contents for num_files
    actual_num_files = min(num_files, len(file_contents), len(filenames))

    with app.test_client() as client:
        # Step 1: Create a project
        create_resp = client.post(
            "/api/v1/projects",
            json={"name": name, "description": description},
        )
        assert create_resp.status_code == 201, (
            f"Failed to create project: {create_resp.get_json()}"
        )
        project_id = create_resp.get_json()["data"]["id"]

        # Step 2: Upload files to the project
        uploaded_file_ids = []
        for i in range(actual_num_files):
            data = {
                "file": (io.BytesIO(file_contents[i]), filenames[i]),
            }
            upload_resp = client.post(
                f"/api/v1/projects/{project_id}/upload",
                data=data,
                content_type="multipart/form-data",
            )
            assert upload_resp.status_code == 201, (
                f"Failed to upload file: {upload_resp.get_json()}"
            )
            for f in upload_resp.get_json()["data"]["files"]:
                uploaded_file_ids.append(f["id"])

        # Step 3: Verify files exist in the database and filesystem before deletion
        with app.app_context():
            db = get_db()
            file_rows = db.execute(
                "SELECT file_path FROM files WHERE project_id = ?", (project_id,)
            ).fetchall()
            file_paths_on_disk = [row["file_path"] for row in file_rows]

            # Verify files are on disk
            for fp in file_paths_on_disk:
                assert os.path.exists(fp), (
                    f"File should exist on disk before deletion: {fp}"
                )

            # Verify project exists
            project_row = db.execute(
                "SELECT id FROM projects WHERE id = ?", (project_id,)
            ).fetchone()
            assert project_row is not None, "Project should exist before deletion"

            # Verify file records exist
            file_count = db.execute(
                "SELECT COUNT(*) as cnt FROM files WHERE project_id = ?", (project_id,)
            ).fetchone()["cnt"]
            assert file_count == actual_num_files, (
                f"Expected {actual_num_files} file records, got {file_count}"
            )

        # Step 4: Delete the project
        delete_resp = client.delete(f"/api/v1/projects/{project_id}")
        assert delete_resp.status_code == 200, (
            f"Failed to delete project: {delete_resp.get_json()}"
        )

        # Step 5: Verify project record is removed
        with app.app_context():
            db = get_db()
            project_row = db.execute(
                "SELECT id FROM projects WHERE id = ?", (project_id,)
            ).fetchone()
            assert project_row is None, (
                "Project record should be removed after deletion"
            )

            # Step 6: Verify all associated file records are removed (CASCADE)
            remaining_files = db.execute(
                "SELECT id FROM files WHERE project_id = ?", (project_id,)
            ).fetchall()
            assert len(remaining_files) == 0, (
                f"Expected 0 file records after deletion, found {len(remaining_files)}"
            )

            # Step 7: Verify all associated reconstruction_jobs are removed (CASCADE)
            remaining_jobs = db.execute(
                "SELECT id FROM reconstruction_jobs WHERE project_id = ?", (project_id,)
            ).fetchall()
            assert len(remaining_jobs) == 0, (
                f"Expected 0 job records after deletion, found {len(remaining_jobs)}"
            )

        # Step 8: Verify files are removed from the filesystem
        for fp in file_paths_on_disk:
            assert not os.path.exists(fp), (
                f"File should be removed from disk after project deletion: {fp}"
            )


@settings(max_examples=30, deadline=None)
@given(
    name=project_name_strategy,
    description=project_description_strategy,
)
def test_project_deletion_with_reconstruction_jobs_removes_jobs(
    name, description
):
    """**Validates: Requirements 2.4**

    For any project that has associated reconstruction_jobs, deleting the
    project SHALL also remove all reconstruction_job records via CASCADE.
    """
    app = _create_test_app()

    with app.test_client() as client:
        # Step 1: Create a project
        create_resp = client.post(
            "/api/v1/projects",
            json={"name": name, "description": description},
        )
        assert create_resp.status_code == 201
        project_id = create_resp.get_json()["data"]["id"]

        # Step 2: Manually insert reconstruction_jobs into the DB
        with app.app_context():
            db = get_db()
            now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
            job_ids = []
            for _ in range(3):
                job_id = str(uuid.uuid4())
                db.execute(
                    "INSERT INTO reconstruction_jobs (id, project_id, status, output_format, created_at) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (job_id, project_id, "pending", "gltf", now),
                )
                job_ids.append(job_id)
            db.commit()

            # Verify jobs exist
            job_count = db.execute(
                "SELECT COUNT(*) as cnt FROM reconstruction_jobs WHERE project_id = ?",
                (project_id,),
            ).fetchone()["cnt"]
            assert job_count == 3

        # Step 3: Delete the project
        delete_resp = client.delete(f"/api/v1/projects/{project_id}")
        assert delete_resp.status_code == 200

        # Step 4: Verify all jobs are cascade-deleted
        with app.app_context():
            db = get_db()
            remaining_jobs = db.execute(
                "SELECT id FROM reconstruction_jobs WHERE project_id = ?",
                (project_id,),
            ).fetchall()
            assert len(remaining_jobs) == 0, (
                f"Expected 0 jobs after project deletion, found {len(remaining_jobs)}"
            )

            # Also verify individual job IDs are gone
            for job_id in job_ids:
                row = db.execute(
                    "SELECT id FROM reconstruction_jobs WHERE id = ?", (job_id,)
                ).fetchone()
                assert row is None, (
                    f"Job {job_id} should be removed after project deletion"
                )
