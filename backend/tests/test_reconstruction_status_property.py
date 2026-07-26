"""Property-based test for reconstruction job status consistency.

**Validates: Requirements 3.3, 3.6**

Property 6: Reconstruction job status consistency
For any reconstruction job created via the API, the reported status SHALL always
be one of {pending, processing, completed, failed}, and timestamps SHALL be
present when applicable:
- started_at is set when status is "processing", "completed", or "failed"
- completed_at is set when status is "completed" or "failed"
"""

import uuid
from datetime import datetime, timezone
from unittest.mock import patch

from hypothesis import given, settings, HealthCheck
from hypothesis import strategies as st

from backend.data_models import JobStatus, ModelFormat

# Valid statuses as defined by the JobStatus enum
VALID_STATUSES = {s.value for s in JobStatus}

# Valid output formats
VALID_OUTPUT_FORMATS = [fmt.value for fmt in ModelFormat]

# Strategy: generate a valid output format for the reconstruction job
output_format_strategy = st.sampled_from(VALID_OUTPUT_FORMATS)

# Strategy: simulate a job status that could be set after creation
job_status_strategy = st.sampled_from([s.value for s in JobStatus])


@patch("backend.reconstructions._submit_to_task_queue")
@settings(max_examples=50, suppress_health_check=[HealthCheck.function_scoped_fixture], deadline=30000)
@given(output_format=output_format_strategy)
def test_newly_created_job_has_valid_status(mock_submit, client, output_format: str) -> None:
    """**Validates: Requirements 3.3, 3.6**

    When a reconstruction job is created, its status must be one of the
    valid statuses {pending, processing, completed, failed} and the initial
    status should be "pending" with no started_at or completed_at timestamps.
    """
    # First create a project to associate the job with
    project_resp = client.post(
        "/api/v1/projects",
        json={"name": f"Test Project {uuid.uuid4().hex[:8]}"},
    )
    assert project_resp.status_code == 201
    project_id = project_resp.get_json()["data"]["id"]

    # Create a reconstruction job
    create_resp = client.post(
        "/api/v1/reconstructions",
        json={"project_id": project_id, "output_format": output_format},
    )
    assert create_resp.status_code == 202
    job_id = create_resp.get_json()["data"]["job_id"]

    # Poll the status endpoint
    status_resp = client.get(f"/api/v1/reconstructions/{job_id}/status")
    assert status_resp.status_code == 200

    data = status_resp.get_json()["data"]
    status = data["status"]

    # Property: status is always in the valid set
    assert status in VALID_STATUSES, (
        f"Job status '{status}' is not in valid statuses {VALID_STATUSES}"
    )

    # For a newly created job (no worker running), status should be "pending"
    assert status == "pending", (
        f"Newly created job should have status 'pending', got '{status}'"
    )

    # Pending jobs should not have started_at or completed_at
    assert data["started_at"] is None, (
        f"Pending job should not have started_at, got '{data['started_at']}'"
    )
    assert data["completed_at"] is None, (
        f"Pending job should not have completed_at, got '{data['completed_at']}'"
    )


@patch("backend.reconstructions._submit_to_task_queue")
@settings(max_examples=50, suppress_health_check=[HealthCheck.function_scoped_fixture], deadline=30000)
@given(
    output_format=output_format_strategy,
    target_status=job_status_strategy,
)
def test_job_status_transitions_have_correct_timestamps(
    mock_submit, app, client, output_format: str, target_status: str
) -> None:
    """**Validates: Requirements 3.3, 3.6**

    After a job transitions to any valid status, the status returned by the
    API must still be in {pending, processing, completed, failed}, and
    timestamps must be present when applicable:
    - started_at must be set when status is "processing", "completed", or "failed"
    - completed_at must be set when status is "completed" or "failed"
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
        json={"project_id": project_id, "output_format": output_format},
    )
    assert create_resp.status_code == 202
    job_id = create_resp.get_json()["data"]["job_id"]

    # Simulate status transition by directly updating the database
    # (mimicking what the Celery worker would do)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")

    with app.app_context():
        db = get_db()

        if target_status == "processing":
            db.execute(
                "UPDATE reconstruction_jobs SET status = ?, started_at = ? WHERE id = ?",
                (target_status, now, job_id),
            )
        elif target_status == "completed":
            db.execute(
                "UPDATE reconstruction_jobs SET status = ?, started_at = ?, completed_at = ? WHERE id = ?",
                (target_status, now, now, job_id),
            )
        elif target_status == "failed":
            db.execute(
                "UPDATE reconstruction_jobs SET status = ?, started_at = ?, completed_at = ?, error_message = ? WHERE id = ?",
                (target_status, now, now, "Simulated failure", job_id),
            )
        # "pending" — no update needed, already in that state
        db.commit()

    # Poll the status endpoint
    status_resp = client.get(f"/api/v1/reconstructions/{job_id}/status")
    assert status_resp.status_code == 200

    data = status_resp.get_json()["data"]
    status = data["status"]

    # Property 1: status is always in the valid set
    assert status in VALID_STATUSES, (
        f"Job status '{status}' is not in valid statuses {VALID_STATUSES}"
    )

    # Property 2: status matches the target we set
    assert status == target_status, (
        f"Expected status '{target_status}', got '{status}'"
    )

    # Property 3: timestamp consistency based on status
    if status in ("processing", "completed", "failed"):
        assert data["started_at"] is not None, (
            f"Job with status '{status}' must have started_at set, but it was None"
        )

    if status in ("completed", "failed"):
        assert data["completed_at"] is not None, (
            f"Job with status '{status}' must have completed_at set, but it was None"
        )

    if status == "pending":
        assert data["started_at"] is None, (
            f"Pending job should not have started_at, got '{data['started_at']}'"
        )
        assert data["completed_at"] is None, (
            f"Pending job should not have completed_at, got '{data['completed_at']}'"
        )
