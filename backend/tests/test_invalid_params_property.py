"""Property-based test for invalid request parameters returning 400.

**Validates: Requirements 7.4**

Property 14: Invalid request parameters return 400
IF the Backend_Service receives a request with invalid or missing required parameters,
THEN the Backend_Service SHALL return a 400 status code with a descriptive error message.

Tests verify that:
- POST /api/v1/projects without name → 400
- POST /api/v1/reconstructions without project_id → 400
- POST /api/v1/reconstructions with invalid output_format → 400
- POST /api/v1/projects/<id>/upload without file field → 400
"""

import io

from hypothesis import given, settings, HealthCheck, assume
from hypothesis import strategies as st
from unittest.mock import patch


# Strategy: generate random strings that are NOT valid output formats
VALID_OUTPUT_FORMATS = {"gltf", "obj", "ply"}

invalid_format_strategy = st.text(
    alphabet=st.characters(whitelist_categories=("L", "N")),
    min_size=1,
    max_size=20,
).filter(lambda s: s.lower() not in VALID_OUTPUT_FORMATS)

# Strategy: generate random invalid JSON bodies for project creation (missing/empty name)
invalid_project_body_strategy = st.one_of(
    # No name key at all
    st.fixed_dictionaries({}),
    # Name is empty string
    st.fixed_dictionaries({"name": st.just("")}),
    # Name is whitespace-only
    st.fixed_dictionaries({"name": st.text(
        alphabet=st.just(" "),
        min_size=1,
        max_size=10,
    )}),
    # Name is None
    st.fixed_dictionaries({"name": st.none()}),
)

# Strategy: generate random invalid bodies for reconstruction creation (missing project_id)
invalid_reconstruction_body_strategy = st.one_of(
    # Empty body
    st.fixed_dictionaries({}),
    # project_id is empty string
    st.fixed_dictionaries({"project_id": st.just("")}),
    # project_id is None
    st.fixed_dictionaries({"project_id": st.none()}),
    # Only output_format, no project_id
    st.fixed_dictionaries({"output_format": st.sampled_from(["gltf", "obj", "ply"])}),
)

# Strategy: generate valid project names (for setup)
project_name_strategy = st.text(
    alphabet=st.characters(whitelist_categories=("L", "N", "P", "Z")),
    min_size=1,
    max_size=50,
).filter(lambda s: s.strip())


def _assert_400_with_error_message(response):
    """Assert response is 400 with a descriptive error message."""
    assert response.status_code == 400, (
        f"Expected 400, got {response.status_code}. Body: {response.get_json()}"
    )
    json_data = response.get_json()
    assert json_data is not None, "Response is not JSON"
    assert json_data["status"] == "error", (
        f"Expected status='error', got '{json_data['status']}'"
    )
    assert json_data["error"] is not None, "Error field should not be None for 400 response"
    assert "message" in json_data["error"], "Error should contain a 'message' field"
    assert len(json_data["error"]["message"]) > 0, (
        "Error message should be descriptive (non-empty)"
    )


@settings(
    max_examples=30,
    suppress_health_check=[HealthCheck.function_scoped_fixture],
    deadline=30000,
)
@given(body=invalid_project_body_strategy)
def test_create_project_without_name_returns_400(client, body: dict) -> None:
    """**Validates: Requirements 7.4**

    POST /api/v1/projects without a valid name returns 400 with descriptive error.
    """
    resp = client.post("/api/v1/projects", json=body)
    _assert_400_with_error_message(resp)


@settings(
    max_examples=30,
    suppress_health_check=[HealthCheck.function_scoped_fixture],
    deadline=30000,
)
@given(body=invalid_reconstruction_body_strategy)
def test_create_reconstruction_without_project_id_returns_400(client, body: dict) -> None:
    """**Validates: Requirements 7.4**

    POST /api/v1/reconstructions without project_id returns 400 with descriptive error.
    """
    resp = client.post("/api/v1/reconstructions", json=body)
    _assert_400_with_error_message(resp)


@patch("backend.reconstructions._submit_to_task_queue")
@settings(
    max_examples=30,
    suppress_health_check=[HealthCheck.function_scoped_fixture],
    deadline=30000,
)
@given(
    project_name=project_name_strategy,
    bad_format=invalid_format_strategy,
)
def test_create_reconstruction_with_invalid_format_returns_400(
    mock_submit, client, project_name: str, bad_format: str
) -> None:
    """**Validates: Requirements 7.4**

    POST /api/v1/reconstructions with invalid output_format returns 400
    with descriptive error.
    """
    # Create a valid project first
    create_resp = client.post("/api/v1/projects", json={"name": project_name})
    project_id = create_resp.get_json()["data"]["id"]

    resp = client.post(
        "/api/v1/reconstructions",
        json={"project_id": project_id, "output_format": bad_format},
    )
    _assert_400_with_error_message(resp)


@patch("backend.reconstructions._submit_to_task_queue")
@settings(
    max_examples=30,
    suppress_health_check=[HealthCheck.function_scoped_fixture],
    deadline=30000,
)
@given(project_name=project_name_strategy)
def test_upload_without_file_field_returns_400(mock_submit, client, project_name: str) -> None:
    """**Validates: Requirements 7.4**

    POST /api/v1/projects/<id>/upload without file field returns 400
    with descriptive error.
    """
    # Create a valid project first
    create_resp = client.post("/api/v1/projects", json={"name": project_name})
    project_id = create_resp.get_json()["data"]["id"]

    # Send multipart request without the 'file' field
    resp = client.post(
        f"/api/v1/projects/{project_id}/upload",
        data={},
        content_type="multipart/form-data",
    )
    _assert_400_with_error_message(resp)
