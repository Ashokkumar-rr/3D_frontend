"""Property-based test for project CRUD round-trip.

**Validates: Requirements 2.1, 2.2, 2.3**

Property 4: Project CRUD round-trip
Create projects with random valid names/descriptions; verify retrieve returns
same data and project appears in listing.
"""

import json
import os
import string
import tempfile

import pytest
from hypothesis import given, settings, HealthCheck
from hypothesis import strategies as st

from backend import create_app
from backend.db import init_db

# Strategy for generating valid project names (non-empty after stripping)
# Names must be non-empty strings with at least one non-whitespace character
project_name_strategy = st.text(
    alphabet=string.ascii_letters + string.digits + " _-.",
    min_size=1,
    max_size=100,
).filter(lambda s: s.strip() != "")

# Strategy for generating optional descriptions (can be empty or arbitrary text)
project_description_strategy = st.one_of(
    st.just(""),
    st.text(
        alphabet=string.ascii_letters + string.digits + " _-.!?,\n",
        min_size=0,
        max_size=500,
    ),
)


@pytest.fixture
def pbt_client():
    """Create a dedicated app/client for property-based testing.

    Each test function gets its own fresh database that persists
    across all Hypothesis examples within that function.
    """
    db_fd, db_path = tempfile.mkstemp()

    app = create_app(
        test_config={
            "TESTING": True,
            "DATABASE": db_path,
            "UPLOAD_FOLDER": tempfile.mkdtemp(),
            "MODEL_FOLDER": tempfile.mkdtemp(),
        }
    )

    with app.app_context():
        init_db()

    yield app.test_client()

    os.close(db_fd)
    os.unlink(db_path)


@settings(max_examples=50, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(name=project_name_strategy, description=project_description_strategy)
def test_project_crud_round_trip(pbt_client, name: str, description: str) -> None:
    """**Validates: Requirements 2.1, 2.2, 2.3**

    For any valid project name and description:
    1. Creating a project stores the data correctly (Req 2.1)
    2. The project appears in the project listing (Req 2.2)
    3. Retrieving the project by ID returns the same name and description (Req 2.3)
    """
    client = pbt_client

    # --- Create project ---
    create_resp = client.post(
        "/api/v1/projects",
        data=json.dumps({"name": name, "description": description}),
        content_type="application/json",
    )
    assert create_resp.status_code == 201, (
        f"Expected 201 for project creation, got {create_resp.status_code}: "
        f"{create_resp.get_json()}"
    )

    create_data = create_resp.get_json()
    assert create_data["status"] == "success"
    project = create_data["data"]
    project_id = project["id"]

    # Verify created project echoes back the correct name and description
    assert project["name"] == name.strip(), (
        f"Created project name mismatch: expected '{name.strip()}', got '{project['name']}'"
    )
    assert project["description"] == description, (
        f"Created project description mismatch: expected '{description}', "
        f"got '{project['description']}'"
    )
    assert "created_at" in project, "Missing created_at timestamp in create response"

    # --- Retrieve project by ID ---
    get_resp = client.get(f"/api/v1/projects/{project_id}")
    assert get_resp.status_code == 200, (
        f"Expected 200 for project get, got {get_resp.status_code}"
    )

    get_data = get_resp.get_json()
    assert get_data["status"] == "success"
    retrieved = get_data["data"]

    assert retrieved["id"] == project_id
    assert retrieved["name"] == name.strip(), (
        f"Retrieved project name mismatch: expected '{name.strip()}', got '{retrieved['name']}'"
    )
    assert retrieved["description"] == description, (
        f"Retrieved project description mismatch: expected '{description}', "
        f"got '{retrieved['description']}'"
    )

    # --- Verify project appears in listing ---
    list_resp = client.get("/api/v1/projects")
    assert list_resp.status_code == 200, (
        f"Expected 200 for project list, got {list_resp.status_code}"
    )

    list_data = list_resp.get_json()
    assert list_data["status"] == "success"
    projects_list = list_data["data"]

    project_ids = [p["id"] for p in projects_list]
    assert project_id in project_ids, (
        f"Created project {project_id} not found in project listing"
    )

    # Find the project in the listing and verify data consistency
    listed_project = next(p for p in projects_list if p["id"] == project_id)
    assert listed_project["name"] == name.strip(), (
        f"Listed project name mismatch: expected '{name.strip()}', got '{listed_project['name']}'"
    )

    # --- Cleanup: delete the project so tests remain independent ---
    delete_resp = client.delete(f"/api/v1/projects/{project_id}")
    assert delete_resp.status_code == 200
