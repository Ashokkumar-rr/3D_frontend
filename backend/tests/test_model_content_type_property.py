"""Property-based test for model content-type correctness.

**Validates: Requirements 4.1**

Property 8: Model content-type correctness
For any model format served by the models endpoint, the Content-Type header
SHALL match the expected MIME type for that format:
- .glb  → "model/gltf-binary"
- .gltf → "model/gltf+json"
- .obj  → "text/plain"
- .ply  → "application/octet-stream"
"""

import os
import uuid
from datetime import datetime, timezone

from hypothesis import given, settings, HealthCheck
from hypothesis import strategies as st

from backend.data_models import JobStatus


# Content-type mapping that must be enforced by the models endpoint
EXPECTED_CONTENT_TYPES = {
    ".glb": "model/gltf-binary",
    ".gltf": "model/gltf+json",
    ".obj": "text/plain",
    ".ply": "application/octet-stream",
}

# Strategy: pick a model format extension from the supported set
model_format_strategy = st.sampled_from(list(EXPECTED_CONTENT_TYPES.keys()))


@settings(
    max_examples=30,
    suppress_health_check=[HealthCheck.function_scoped_fixture],
    deadline=30000,
)
@given(extension=model_format_strategy)
def test_model_content_type_matches_format(app, client, extension: str) -> None:
    """**Validates: Requirements 4.1**

    When a completed model is served, the Content-Type header must match
    the file extension according to the CONTENT_TYPE_MAP:
    - .glb  → model/gltf-binary
    - .gltf → model/gltf+json
    - .obj  → text/plain
    - .ply  → application/octet-stream
    """
    from backend.db import get_db

    with app.app_context():
        db = get_db()

        # Create a project
        project_id = uuid.uuid4().hex
        db.execute(
            "INSERT INTO projects (id, name) VALUES (?, ?)",
            (project_id, f"Content-Type Test {project_id[:8]}"),
        )

        # Create a mock model file with the given extension in the MODEL_FOLDER
        model_folder = app.config["MODEL_FOLDER"]
        model_filename = f"model_{uuid.uuid4().hex[:8]}{extension}"
        model_path = os.path.join(model_folder, model_filename)

        # Write minimal content to the model file
        with open(model_path, "wb") as f:
            f.write(b"MOCK_MODEL_DATA_FOR_TESTING")

        # Create a completed reconstruction job with model_path
        job_id = uuid.uuid4().hex
        now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        db.execute(
            """INSERT INTO reconstruction_jobs
               (id, project_id, status, output_format, model_path, started_at, completed_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                job_id,
                project_id,
                JobStatus.COMPLETED.value,
                extension.lstrip("."),
                model_path,
                now,
                now,
            ),
        )
        db.commit()

    # Request the model via the API
    response = client.get(f"/api/v1/models/{job_id}")

    # Property: successful response with correct content-type
    assert response.status_code == 200, (
        f"Expected 200 for completed model with extension '{extension}', "
        f"got {response.status_code}: {response.get_data(as_text=True)}"
    )

    expected_content_type = EXPECTED_CONTENT_TYPES[extension]
    actual_content_type = response.content_type

    # Content-Type may include charset or other params; check the base type
    assert actual_content_type.startswith(expected_content_type), (
        f"For extension '{extension}', expected Content-Type to start with "
        f"'{expected_content_type}', but got '{actual_content_type}'"
    )

    # Clean up the temp model file
    if os.path.exists(model_path):
        os.unlink(model_path)
