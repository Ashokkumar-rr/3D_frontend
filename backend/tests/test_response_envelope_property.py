"""Property-based test for API response envelope consistency.

**Validates: Requirements 7.2**

Property 13: API response envelope consistency
For any request to any API endpoint, every JSON response SHALL contain
the fields: status, data, and error. The status field SHALL be either
"success" or "error". When status is "success", error SHALL be null.
When status is "error", data SHALL be null.

Note: GET /api/v1/models/<id> returns binary data for completed models,
so only error responses from that endpoint are tested for envelope structure.
"""

import io
import uuid
from unittest.mock import patch

from hypothesis import given, settings, HealthCheck, assume
from hypothesis import strategies as st


# Strategy: generate random project names
project_name_strategy = st.text(
    alphabet=st.characters(whitelist_categories=("L", "N", "P", "Z")),
    min_size=1,
    max_size=50,
).filter(lambda s: s.strip())

# Strategy: random UUIDs for non-existent resource lookups
random_uuid_strategy = st.uuids().map(str)

# Strategy: request scenarios covering multiple endpoints and methods
# Each scenario is a tuple: (method, url_template, needs_project, needs_body, body_factory)

VALID_STATUSES = {"success", "error"}


def _verify_envelope(response_json):
    """Verify the standard response envelope structure.

    Asserts:
    - Response has 'status', 'data', and 'error' keys
    - status is either "success" or "error"
    - If status == "success", error is None
    - If status == "error", data is None
    """
    assert "status" in response_json, (
        f"Response missing 'status' field. Keys: {list(response_json.keys())}"
    )
    assert "data" in response_json, (
        f"Response missing 'data' field. Keys: {list(response_json.keys())}"
    )
    assert "error" in response_json, (
        f"Response missing 'error' field. Keys: {list(response_json.keys())}"
    )

    status = response_json["status"]
    assert status in VALID_STATUSES, (
        f"status must be 'success' or 'error', got '{status}'"
    )

    if status == "success":
        assert response_json["error"] is None, (
            f"When status='success', error must be None, got {response_json['error']}"
        )
    else:
        assert response_json["data"] is None, (
            f"When status='error', data must be None, got {response_json['data']}"
        )


@patch("backend.reconstructions._submit_to_task_queue")
@settings(
    max_examples=30,
    suppress_health_check=[HealthCheck.function_scoped_fixture],
    deadline=30000,
)
@given(project_name=project_name_strategy)
def test_project_create_envelope(mock_submit, client, project_name: str) -> None:
    """**Validates: Requirements 7.2**

    POST /api/v1/projects — create project responses follow envelope format.
    """
    resp = client.post("/api/v1/projects", json={"name": project_name})
    data = resp.get_json()
    assert data is not None, "Response is not JSON"
    _verify_envelope(data)


@settings(
    max_examples=20,
    suppress_health_check=[HealthCheck.function_scoped_fixture],
    deadline=30000,
)
@given(data=st.data())
def test_project_list_envelope(client, data) -> None:
    """**Validates: Requirements 7.2**

    GET /api/v1/projects — list projects response follows envelope format.
    """
    resp = client.get("/api/v1/projects")
    json_data = resp.get_json()
    assert json_data is not None, "Response is not JSON"
    _verify_envelope(json_data)


@settings(
    max_examples=20,
    suppress_health_check=[HealthCheck.function_scoped_fixture],
    deadline=30000,
)
@given(random_id=random_uuid_strategy)
def test_project_get_nonexistent_envelope(client, random_id: str) -> None:
    """**Validates: Requirements 7.2**

    GET /api/v1/projects/<id> — 404 error for non-existent project follows envelope.
    """
    resp = client.get(f"/api/v1/projects/{random_id}")
    json_data = resp.get_json()
    assert json_data is not None, "Response is not JSON"
    _verify_envelope(json_data)


@patch("backend.reconstructions._submit_to_task_queue")
@settings(
    max_examples=20,
    suppress_health_check=[HealthCheck.function_scoped_fixture],
    deadline=30000,
)
@given(project_name=project_name_strategy)
def test_project_get_existing_envelope(mock_submit, client, project_name: str) -> None:
    """**Validates: Requirements 7.2**

    GET /api/v1/projects/<id> — success response for existing project follows envelope.
    """
    # Create a project first
    create_resp = client.post("/api/v1/projects", json={"name": project_name})
    project_id = create_resp.get_json()["data"]["id"]

    resp = client.get(f"/api/v1/projects/{project_id}")
    json_data = resp.get_json()
    assert json_data is not None, "Response is not JSON"
    _verify_envelope(json_data)


@settings(
    max_examples=20,
    suppress_health_check=[HealthCheck.function_scoped_fixture],
    deadline=30000,
)
@given(random_id=random_uuid_strategy)
def test_project_delete_nonexistent_envelope(client, random_id: str) -> None:
    """**Validates: Requirements 7.2**

    DELETE /api/v1/projects/<id> — 404 for non-existent project follows envelope.
    """
    resp = client.delete(f"/api/v1/projects/{random_id}")
    json_data = resp.get_json()
    assert json_data is not None, "Response is not JSON"
    _verify_envelope(json_data)


@patch("backend.reconstructions._submit_to_task_queue")
@settings(
    max_examples=20,
    suppress_health_check=[HealthCheck.function_scoped_fixture],
    deadline=30000,
)
@given(project_name=project_name_strategy)
def test_project_delete_existing_envelope(mock_submit, client, project_name: str) -> None:
    """**Validates: Requirements 7.2**

    DELETE /api/v1/projects/<id> — success response for deleting project follows envelope.
    """
    create_resp = client.post("/api/v1/projects", json={"name": project_name})
    project_id = create_resp.get_json()["data"]["id"]

    resp = client.delete(f"/api/v1/projects/{project_id}")
    json_data = resp.get_json()
    assert json_data is not None, "Response is not JSON"
    _verify_envelope(json_data)


@settings(
    max_examples=20,
    suppress_health_check=[HealthCheck.function_scoped_fixture],
    deadline=30000,
)
@given(random_id=random_uuid_strategy)
def test_upload_to_nonexistent_project_envelope(client, random_id: str) -> None:
    """**Validates: Requirements 7.2**

    POST /api/v1/projects/<id>/upload — 404 for non-existent project follows envelope.
    """
    data = {"file": (io.BytesIO(b"fake content"), "test.jpg")}
    resp = client.post(
        f"/api/v1/projects/{random_id}/upload",
        data=data,
        content_type="multipart/form-data",
    )
    json_data = resp.get_json()
    assert json_data is not None, "Response is not JSON"
    _verify_envelope(json_data)


@patch("backend.reconstructions._submit_to_task_queue")
@settings(
    max_examples=20,
    suppress_health_check=[HealthCheck.function_scoped_fixture],
    deadline=30000,
)
@given(project_name=project_name_strategy)
def test_upload_valid_file_envelope(mock_submit, client, project_name: str) -> None:
    """**Validates: Requirements 7.2**

    POST /api/v1/projects/<id>/upload — success upload response follows envelope.
    """
    create_resp = client.post("/api/v1/projects", json={"name": project_name})
    project_id = create_resp.get_json()["data"]["id"]

    data = {"file": (io.BytesIO(b"fake image content"), "photo.png")}
    resp = client.post(
        f"/api/v1/projects/{project_id}/upload",
        data=data,
        content_type="multipart/form-data",
    )
    json_data = resp.get_json()
    assert json_data is not None, "Response is not JSON"
    _verify_envelope(json_data)


@patch("backend.reconstructions._submit_to_task_queue")
@settings(
    max_examples=20,
    suppress_health_check=[HealthCheck.function_scoped_fixture],
    deadline=30000,
)
@given(
    project_name=project_name_strategy,
    bad_ext=st.text(
        alphabet=st.characters(whitelist_categories=("L",)),
        min_size=1,
        max_size=5,
    ).filter(lambda x: x.lower() not in {"jpeg", "jpg", "png", "tiff", "tif", "mp4", "mov"}),
)
def test_upload_unsupported_format_envelope(mock_submit, client, project_name: str, bad_ext: str) -> None:
    """**Validates: Requirements 7.2**

    POST /api/v1/projects/<id>/upload — rejection for unsupported format follows envelope.
    """
    create_resp = client.post("/api/v1/projects", json={"name": project_name})
    project_id = create_resp.get_json()["data"]["id"]

    data = {"file": (io.BytesIO(b"fake content"), f"file.{bad_ext}")}
    resp = client.post(
        f"/api/v1/projects/{project_id}/upload",
        data=data,
        content_type="multipart/form-data",
    )
    json_data = resp.get_json()
    assert json_data is not None, "Response is not JSON"
    _verify_envelope(json_data)


@settings(
    max_examples=20,
    suppress_health_check=[HealthCheck.function_scoped_fixture],
    deadline=30000,
)
@given(random_id=random_uuid_strategy)
def test_list_files_nonexistent_project_envelope(client, random_id: str) -> None:
    """**Validates: Requirements 7.2**

    GET /api/v1/projects/<id>/files — 404 for non-existent project follows envelope.
    """
    resp = client.get(f"/api/v1/projects/{random_id}/files")
    json_data = resp.get_json()
    assert json_data is not None, "Response is not JSON"
    _verify_envelope(json_data)


@patch("backend.reconstructions._submit_to_task_queue")
@settings(
    max_examples=20,
    suppress_health_check=[HealthCheck.function_scoped_fixture],
    deadline=30000,
)
@given(project_name=project_name_strategy)
def test_list_files_existing_project_envelope(mock_submit, client, project_name: str) -> None:
    """**Validates: Requirements 7.2**

    GET /api/v1/projects/<id>/files — success response follows envelope.
    """
    create_resp = client.post("/api/v1/projects", json={"name": project_name})
    project_id = create_resp.get_json()["data"]["id"]

    resp = client.get(f"/api/v1/projects/{project_id}/files")
    json_data = resp.get_json()
    assert json_data is not None, "Response is not JSON"
    _verify_envelope(json_data)


@settings(
    max_examples=20,
    suppress_health_check=[HealthCheck.function_scoped_fixture],
    deadline=30000,
)
@given(random_id=random_uuid_strategy)
def test_delete_file_nonexistent_envelope(client, random_id: str) -> None:
    """**Validates: Requirements 7.2**

    DELETE /api/v1/files/<id> — 404 for non-existent file follows envelope.
    """
    resp = client.delete(f"/api/v1/files/{random_id}")
    json_data = resp.get_json()
    assert json_data is not None, "Response is not JSON"
    _verify_envelope(json_data)


@settings(
    max_examples=20,
    suppress_health_check=[HealthCheck.function_scoped_fixture],
    deadline=30000,
)
@given(random_id=random_uuid_strategy)
def test_reconstruction_create_missing_project_envelope(client, random_id: str) -> None:
    """**Validates: Requirements 7.2**

    POST /api/v1/reconstructions — error for non-existent project follows envelope.
    """
    resp = client.post(
        "/api/v1/reconstructions",
        json={"project_id": random_id, "output_format": "gltf"},
    )
    json_data = resp.get_json()
    assert json_data is not None, "Response is not JSON"
    _verify_envelope(json_data)


@patch("backend.reconstructions._submit_to_task_queue")
@settings(
    max_examples=20,
    suppress_health_check=[HealthCheck.function_scoped_fixture],
    deadline=30000,
)
@given(project_name=project_name_strategy)
def test_reconstruction_create_success_envelope(mock_submit, client, project_name: str) -> None:
    """**Validates: Requirements 7.2**

    POST /api/v1/reconstructions — success response follows envelope.
    """
    create_resp = client.post("/api/v1/projects", json={"name": project_name})
    project_id = create_resp.get_json()["data"]["id"]

    resp = client.post(
        "/api/v1/reconstructions",
        json={"project_id": project_id, "output_format": "gltf"},
    )
    json_data = resp.get_json()
    assert json_data is not None, "Response is not JSON"
    _verify_envelope(json_data)


@settings(
    max_examples=20,
    suppress_health_check=[HealthCheck.function_scoped_fixture],
    deadline=30000,
)
@given(random_id=random_uuid_strategy)
def test_reconstruction_status_nonexistent_envelope(client, random_id: str) -> None:
    """**Validates: Requirements 7.2**

    GET /api/v1/reconstructions/<id>/status — 404 for non-existent job follows envelope.
    """
    resp = client.get(f"/api/v1/reconstructions/{random_id}/status")
    json_data = resp.get_json()
    assert json_data is not None, "Response is not JSON"
    _verify_envelope(json_data)


@patch("backend.reconstructions._submit_to_task_queue")
@settings(
    max_examples=20,
    suppress_health_check=[HealthCheck.function_scoped_fixture],
    deadline=30000,
)
@given(project_name=project_name_strategy)
def test_reconstruction_status_success_envelope(mock_submit, client, project_name: str) -> None:
    """**Validates: Requirements 7.2**

    GET /api/v1/reconstructions/<id>/status — success response follows envelope.
    """
    create_resp = client.post("/api/v1/projects", json={"name": project_name})
    project_id = create_resp.get_json()["data"]["id"]

    job_resp = client.post(
        "/api/v1/reconstructions",
        json={"project_id": project_id, "output_format": "gltf"},
    )
    job_id = job_resp.get_json()["data"]["job_id"]

    resp = client.get(f"/api/v1/reconstructions/{job_id}/status")
    json_data = resp.get_json()
    assert json_data is not None, "Response is not JSON"
    _verify_envelope(json_data)


@settings(
    max_examples=20,
    suppress_health_check=[HealthCheck.function_scoped_fixture],
    deadline=30000,
)
@given(random_id=random_uuid_strategy)
def test_model_nonexistent_job_envelope(client, random_id: str) -> None:
    """**Validates: Requirements 7.2**

    GET /api/v1/models/<id> — 404 for non-existent job follows envelope.
    """
    resp = client.get(f"/api/v1/models/{random_id}")
    json_data = resp.get_json()
    assert json_data is not None, "Response is not JSON"
    _verify_envelope(json_data)


@patch("backend.reconstructions._submit_to_task_queue")
@settings(
    max_examples=20,
    suppress_health_check=[HealthCheck.function_scoped_fixture],
    deadline=30000,
)
@given(project_name=project_name_strategy)
def test_model_incomplete_job_envelope(mock_submit, client, project_name: str) -> None:
    """**Validates: Requirements 7.2**

    GET /api/v1/models/<id> — 409 for incomplete job follows envelope.
    """
    create_resp = client.post("/api/v1/projects", json={"name": project_name})
    project_id = create_resp.get_json()["data"]["id"]

    job_resp = client.post(
        "/api/v1/reconstructions",
        json={"project_id": project_id, "output_format": "gltf"},
    )
    job_id = job_resp.get_json()["data"]["job_id"]

    # Job is in 'pending' state — model should not be available
    resp = client.get(f"/api/v1/models/{job_id}")
    json_data = resp.get_json()
    assert json_data is not None, "Response is not JSON"
    _verify_envelope(json_data)


def test_reconstruction_create_missing_body_envelope(client) -> None:
    """**Validates: Requirements 7.2**

    POST /api/v1/reconstructions — error for missing body follows envelope.
    """
    resp = client.post("/api/v1/reconstructions", json={})
    json_data = resp.get_json()
    assert json_data is not None, "Response is not JSON"
    _verify_envelope(json_data)


def test_project_create_missing_name_envelope(client) -> None:
    """**Validates: Requirements 7.2**

    POST /api/v1/projects — error for missing name follows envelope.
    """
    resp = client.post("/api/v1/projects", json={})
    json_data = resp.get_json()
    assert json_data is not None, "Response is not JSON"
    _verify_envelope(json_data)


def test_upload_no_file_field_envelope(client) -> None:
    """**Validates: Requirements 7.2**

    POST /api/v1/projects/<id>/upload — error when no file field follows envelope.
    """
    # Create a project first
    create_resp = client.post("/api/v1/projects", json={"name": "test"})
    project_id = create_resp.get_json()["data"]["id"]

    resp = client.post(
        f"/api/v1/projects/{project_id}/upload",
        data={},
        content_type="multipart/form-data",
    )
    json_data = resp.get_json()
    assert json_data is not None, "Response is not JSON"
    _verify_envelope(json_data)
