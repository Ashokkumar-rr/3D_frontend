"""Property-based test for model availability depends on job completion.

**Validates: Requirements 4.2**

Property 7: Model availability depends on job completion
For any reconstruction job NOT in "completed" status, requesting the model
SHALL return HTTP 409 with error code "MODEL_NOT_READY".
"""

import uuid
from datetime import datetime, timezone
from unittest.mock import patch

from hypothesis import given, settings, HealthCheck
from hypothesis import strategies as st

from backend.data_models import JobStatus

# Non-completed statuses — requesting models for these should fail with 409
NON_COMPLETED_STATUSES = [s.value for s in JobStatus if s != JobStatus.COMPLETED]

# Strategy: generate a random non-completed status
non_completed_status_strategy = st.sampled_from(NON_COMPLETED_STATUSES)


@patch("backend.reconstructions._submit_to_task_queue")
@settings(max_examples=50, suppress_health_check=[HealthCheck.function_scoped_fixture], deadline=30000)
@given(status=non_completed_status_strategy)
def test_model_not_available_for_non_completed_jobs(
    mock_submit, app, client, status: str
) -> None:
    """**Validates: Requirements 4.2**

    When a model is requested for a job whose status is NOT "completed"
    (i.e., pending, processing, or failed), the endpoint SHALL return
    HTTP 409 with error code "MODEL_NOT_READY".
    """
    from backend.db import get_db

    # Create a project
    project_resp = client.post(
        "/api/v1/projects",
        json={"name": f"Test Project {uuid.uuid4().hex[:8]}"},
    )
    assert project_resp.status_code == 201
    project_id = project_resp.get_json()["data"]["id"]

    # Create a reconstruction job
    create_resp = client.post(
        "/api/v1/reconstructions",
        json={"project_id": project_id, "output_format": "gltf"},
    )
    assert create_resp.status_code == 202
    job_id = create_resp.get_json()["data"]["job_id"]

    # Simulate the job being in the generated non-completed status
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")

    with app.app_context():
        db = get_db()

        if status == "processing":
            db.execute(
                "UPDATE reconstruction_jobs SET status = ?, started_at = ? WHERE id = ?",
                (status, now, job_id),
            )
        elif status == "failed":
            db.execute(
                "UPDATE reconstruction_jobs SET status = ?, started_at = ?, completed_at = ?, error_message = ? WHERE id = ?",
                (status, now, now, "Simulated failure", job_id),
            )
        # "pending" — no update needed, already in that state
        db.commit()

    # Request the model for this non-completed job
    model_resp = client.get(f"/api/v1/models/{job_id}")

    # Property: must return 409 Conflict
    assert model_resp.status_code == 409, (
        f"Expected HTTP 409 for job with status '{status}', "
        f"got {model_resp.status_code}"
    )

    # Property: response must contain error code "MODEL_NOT_READY"
    response_json = model_resp.get_json()
    assert response_json["status"] == "error", (
        f"Expected response status 'error', got '{response_json['status']}'"
    )
    assert response_json["error"]["code"] == "MODEL_NOT_READY", (
        f"Expected error code 'MODEL_NOT_READY', "
        f"got '{response_json['error']['code']}'"
    )
