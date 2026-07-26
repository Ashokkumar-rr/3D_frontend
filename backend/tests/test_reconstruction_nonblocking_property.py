"""Property-based test for non-blocking job submission.

**Validates: Requirements 8.2**

Property 15: Job submission is non-blocking
When a job is submitted to the Task_Queue, the Backend_Service SHALL return
immediately with a job identifier for status polling. The response must arrive
within 1 second with HTTP 202 and a valid job_id.
"""

import time
import uuid
from unittest.mock import patch

import pytest
from hypothesis import given, settings, HealthCheck
from hypothesis import strategies as st

from backend.data_models import ModelFormat

# Strategy for generating random project names (1-50 printable chars)
project_name_strategy = st.text(
    alphabet=st.characters(
        whitelist_categories=("L", "N", "Zs"),
        min_codepoint=32,
        max_codepoint=126,
    ),
    min_size=1,
    max_size=50,
)

# Strategy for generating optional project descriptions
project_description_strategy = st.one_of(
    st.none(),
    st.text(
        alphabet=st.characters(
            whitelist_categories=("L", "N", "Zs", "P"),
            min_codepoint=32,
            max_codepoint=126,
        ),
        min_size=0,
        max_size=200,
    ),
)

# Strategy for output format selection
output_format_strategy = st.sampled_from([fmt.value for fmt in ModelFormat])

# Maximum acceptable response time in seconds
MAX_RESPONSE_TIME_SECONDS = 1.0


@settings(
    max_examples=50,
    suppress_health_check=[HealthCheck.function_scoped_fixture],
)
@given(
    project_name=project_name_strategy,
    project_description=project_description_strategy,
    output_format=output_format_strategy,
)
def test_job_submission_is_nonblocking(
    client, app, project_name, project_description, output_format
):
    """**Validates: Requirements 8.2**

    For any valid project, submitting a reconstruction job returns within
    1 second with HTTP 202 and a job_id, confirming non-blocking behavior.

    The Celery task queue submission is patched to a no-op so the test
    isolates the API response timing from external infrastructure (Redis).
    The property under test is that the endpoint itself returns immediately.
    """
    # Create a project to submit a reconstruction job against
    with app.app_context():
        from backend.db import get_db

        project_id = str(uuid.uuid4())
        db = get_db()
        db.execute(
            "INSERT INTO projects (id, name, description, created_at, updated_at) "
            "VALUES (?, ?, ?, datetime('now'), datetime('now'))",
            (project_id, project_name, project_description),
        )
        db.commit()

    # Patch out Celery task submission so it doesn't block on Redis
    with patch("backend.reconstructions._submit_to_task_queue"):
        # Submit a reconstruction job and measure response time
        start_time = time.perf_counter()
        response = client.post(
            "/api/v1/reconstructions",
            json={"project_id": project_id, "output_format": output_format},
        )
        elapsed_time = time.perf_counter() - start_time

    # Verify non-blocking: response arrives within 1 second
    assert elapsed_time < MAX_RESPONSE_TIME_SECONDS, (
        f"Job submission took {elapsed_time:.3f}s, exceeding the "
        f"{MAX_RESPONSE_TIME_SECONDS}s non-blocking threshold"
    )

    # Verify HTTP 202 Accepted status
    assert response.status_code == 202, (
        f"Expected HTTP 202 Accepted, got {response.status_code}. "
        f"Response: {response.get_json()}"
    )

    # Verify response contains a valid job_id
    data = response.get_json()
    assert data is not None, "Response body should be valid JSON"
    assert data.get("status") == "success", (
        f"Expected status 'success', got '{data.get('status')}'"
    )
    assert data.get("data") is not None, "Response data field should not be None"
    assert "job_id" in data["data"], (
        f"Response data should contain 'job_id'. Got: {data['data']}"
    )

    job_id = data["data"]["job_id"]
    assert job_id is not None and len(job_id) > 0, (
        "job_id should be a non-empty string"
    )

    # Verify job_id is a valid UUID format
    try:
        uuid.UUID(job_id)
    except ValueError:
        raise AssertionError(
            f"job_id '{job_id}' is not a valid UUID format"
        )
