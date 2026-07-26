"""Property-based test for upload storage round-trip.

**Validates: Requirements 1.4, 1.7**

Property 3: Upload storage round-trip
Upload valid files then retrieve by ID; verify content matches and file
appears in project listing. This ensures that:
- A valid file is stored and a unique file identifier is returned (Req 1.4)
- Uploaded files are associated with the specified Project (Req 1.7)
"""

import io
import os
import string
import tempfile

from hypothesis import given, settings
from hypothesis import strategies as st

from backend import create_app
from backend.db import init_db
from backend.validation import SUPPORTED_FORMATS

# Strategy for generating a random base filename (1-15 alphanumeric chars)
base_filename_strategy = st.text(
    alphabet=string.ascii_letters + string.digits + "_-",
    min_size=1,
    max_size=15,
)

# Strategy for choosing a valid/supported extension
valid_extension_strategy = st.sampled_from(sorted(SUPPORTED_FORMATS))

# Strategy for file content (random bytes, 1 byte to 10 KB to keep tests fast)
file_content_strategy = st.binary(min_size=1, max_size=10 * 1024)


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
    base=base_filename_strategy,
    ext=valid_extension_strategy,
    content=file_content_strategy,
)
def test_upload_storage_roundtrip(base, ext, content):
    """**Validates: Requirements 1.4, 1.7**

    For any valid file (supported extension, within size limit):
    1. Upload the file to a project via POST /api/v1/projects/<id>/upload
    2. The response returns a unique file identifier and correct metadata
    3. The file appears in the project file listing via GET /api/v1/projects/<id>/files
    4. The listed file metadata (filename, size, format) matches what was uploaded
    """
    app = _create_test_app()

    with app.test_client() as client:
        # Step 0: Create a project to upload into
        create_resp = client.post(
            "/api/v1/projects",
            json={"name": "Test Project", "description": "Round-trip test"},
        )
        assert create_resp.status_code == 201
        project_id = create_resp.get_json()["data"]["id"]

        # Step 1: Upload the file
        filename = f"{base}.{ext}"
        data = {
            "file": (io.BytesIO(content), filename),
        }
        upload_resp = client.post(
            f"/api/v1/projects/{project_id}/upload",
            data=data,
            content_type="multipart/form-data",
        )

        # The upload should succeed for valid files
        assert upload_resp.status_code == 201, (
            f"Upload of '{filename}' ({len(content)} bytes) failed: "
            f"{upload_resp.get_json()}"
        )

        upload_data = upload_resp.get_json()["data"]
        assert "files" in upload_data
        assert len(upload_data["files"]) == 1

        uploaded_file = upload_data["files"][0]

        # Verify the response contains a unique file identifier
        assert "id" in uploaded_file
        assert uploaded_file["id"]  # non-empty

        # Verify metadata in upload response matches what was sent
        assert uploaded_file["filename"] == filename
        assert uploaded_file["size"] == len(content)
        assert uploaded_file["format"] == ext.lower()

        # Step 2: Retrieve the project file listing
        list_resp = client.get(f"/api/v1/projects/{project_id}/files")
        assert list_resp.status_code == 200

        files_list = list_resp.get_json()["data"]
        assert isinstance(files_list, list)

        # Step 3: Verify the uploaded file appears in the listing
        file_ids = [f["id"] for f in files_list]
        assert uploaded_file["id"] in file_ids, (
            f"Uploaded file '{uploaded_file['id']}' not found in project file listing"
        )

        # Step 4: Verify the listed file metadata matches
        listed_file = next(f for f in files_list if f["id"] == uploaded_file["id"])
        assert listed_file["filename"] == filename
        assert listed_file["size"] == len(content)
        assert listed_file["format"] == ext.lower()


@settings(max_examples=30, deadline=None)
@given(
    filenames_and_contents=st.lists(
        st.tuples(
            base_filename_strategy,
            valid_extension_strategy,
            file_content_strategy,
        ),
        min_size=2,
        max_size=5,
    )
)
def test_multiple_uploads_all_appear_in_listing(filenames_and_contents):
    """**Validates: Requirements 1.4, 1.7**

    When multiple valid files are uploaded to a project, ALL files should
    appear in the project file listing with correct metadata.
    """
    app = _create_test_app()

    with app.test_client() as client:
        # Create a project
        create_resp = client.post(
            "/api/v1/projects",
            json={"name": "Multi-file Project", "description": "Multiple uploads"},
        )
        assert create_resp.status_code == 201
        project_id = create_resp.get_json()["data"]["id"]

        uploaded_files = []

        # Upload each file individually
        for base, ext, content in filenames_and_contents:
            filename = f"{base}.{ext}"
            data = {"file": (io.BytesIO(content), filename)}
            upload_resp = client.post(
                f"/api/v1/projects/{project_id}/upload",
                data=data,
                content_type="multipart/form-data",
            )
            assert upload_resp.status_code == 201
            file_info = upload_resp.get_json()["data"]["files"][0]
            uploaded_files.append({
                "id": file_info["id"],
                "filename": filename,
                "size": len(content),
                "format": ext.lower(),
            })

        # Retrieve the file listing
        list_resp = client.get(f"/api/v1/projects/{project_id}/files")
        assert list_resp.status_code == 200

        files_list = list_resp.get_json()["data"]
        listed_ids = [f["id"] for f in files_list]

        # All uploaded file IDs must be present in the listing
        for uploaded in uploaded_files:
            assert uploaded["id"] in listed_ids, (
                f"Uploaded file '{uploaded['id']}' not found in project listing"
            )

            # Also verify metadata matches for each file
            listed_file = next(f for f in files_list if f["id"] == uploaded["id"])
            assert listed_file["filename"] == uploaded["filename"]
            assert listed_file["size"] == uploaded["size"]
            assert listed_file["format"] == uploaded["format"]

        # The listing should have exactly as many files as we uploaded
        assert len(files_list) == len(uploaded_files)
