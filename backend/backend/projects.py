"""Projects blueprint — CRUD operations for project management."""

import os
import uuid
from datetime import datetime, timezone

from flask import Blueprint, jsonify, request, current_app

from .db import get_db

bp = Blueprint("projects", __name__, url_prefix="/api/v1")


def _success(data=None):
    """Return a standard success response envelope."""
    return jsonify({"status": "success", "data": data, "error": None})


def _error(message, code="VALIDATION_ERROR", http_status=400):
    """Return a standard error response envelope."""
    return (
        jsonify({"status": "error", "data": None, "error": {"code": code, "message": message}}),
        http_status,
    )


@bp.route("/projects", methods=["POST"])
def create_project():
    """Create a new project.

    Expects JSON body with:
        - name (str, required): Project name.
        - description (str, optional): Project description.

    Returns:
        201: Created project data.
        400: Validation error if name is missing.
    """
    body = request.get_json(silent=True)
    if not body or not body.get("name"):
        return _error("Project name is required.")

    name = body["name"].strip()
    if not name:
        return _error("Project name is required.")

    description = body.get("description", "")
    project_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")

    db = get_db()
    db.execute(
        "INSERT INTO projects (id, name, description, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
        (project_id, name, description, now, now),
    )
    db.commit()

    return (
        _success({"id": project_id, "name": name, "description": description, "created_at": now}),
        201,
    )


@bp.route("/projects", methods=["GET"])
def list_projects():
    """List all projects.

    Returns:
        200: Array of project summary objects.
    """
    db = get_db()
    rows = db.execute(
        "SELECT id, name, description, created_at FROM projects ORDER BY created_at DESC"
    ).fetchall()

    projects = [
        {
            "id": row["id"],
            "name": row["name"],
            "description": row["description"],
            "created_at": str(row["created_at"]),
        }
        for row in rows
    ]

    return _success(projects)


@bp.route("/projects/<project_id>", methods=["GET"])
def get_project(project_id):
    """Get project detail including associated files and reconstruction status.

    Args:
        project_id: UUID of the project.

    Returns:
        200: Project detail with files and reconstruction_status.
        404: If project not found.
    """
    db = get_db()
    project = db.execute(
        "SELECT id, name, description, created_at FROM projects WHERE id = ?",
        (project_id,),
    ).fetchone()

    if project is None:
        return _error("Project not found.", code="NOT_FOUND", http_status=404)

    # Fetch associated files
    files = db.execute(
        "SELECT id, filename, original_filename, file_size, file_format, uploaded_at FROM files WHERE project_id = ?",
        (project_id,),
    ).fetchall()

    file_list = [
        {
            "id": f["id"],
            "filename": f["filename"],
            "original_filename": f["original_filename"],
            "file_size": f["file_size"],
            "file_format": f["file_format"],
            "uploaded_at": str(f["uploaded_at"]),
        }
        for f in files
    ]

    # Fetch latest reconstruction job status
    job = db.execute(
        "SELECT status FROM reconstruction_jobs WHERE project_id = ? ORDER BY created_at DESC LIMIT 1",
        (project_id,),
    ).fetchone()

    reconstruction_status = job["status"] if job else None

    return _success({
        "id": project["id"],
        "name": project["name"],
        "description": project["description"],
        "files": file_list,
        "reconstruction_status": reconstruction_status,
    })


@bp.route("/projects/<project_id>", methods=["DELETE"])
def delete_project(project_id):
    """Delete a project and cascade-delete associated files from disk.

    Args:
        project_id: UUID of the project.

    Returns:
        200: Success with null data.
        404: If project not found.
    """
    db = get_db()
    project = db.execute(
        "SELECT id FROM projects WHERE id = ?", (project_id,)
    ).fetchone()

    if project is None:
        return _error("Project not found.", code="NOT_FOUND", http_status=404)

    # Get file paths before deleting records (to remove from filesystem)
    file_rows = db.execute(
        "SELECT file_path FROM files WHERE project_id = ?", (project_id,)
    ).fetchall()

    # Delete project record (CASCADE will remove files and jobs rows)
    db.execute("DELETE FROM projects WHERE id = ?", (project_id,))
    db.commit()

    # Remove actual files from disk
    for row in file_rows:
        file_path = row["file_path"]
        if file_path and os.path.exists(file_path):
            try:
                os.remove(file_path)
            except OSError:
                # Log but don't fail the request if file removal fails
                current_app.logger.warning("Failed to remove file: %s", file_path)

    return _success(None)
