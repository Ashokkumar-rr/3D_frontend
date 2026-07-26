"""Reconstructions blueprint — job creation and status polling."""

import uuid
from datetime import datetime, timezone

from flask import Blueprint, jsonify, request

from .db import get_db
from .data_models import JobStatus, ModelFormat

bp = Blueprint("reconstructions", __name__, url_prefix="/api/v1")


def _success(data=None):
    """Return a standard success response envelope."""
    return jsonify({"status": "success", "data": data, "error": None})


def _error(message, code="VALIDATION_ERROR", http_status=400):
    """Return a standard error response envelope."""
    return (
        jsonify({"status": "error", "data": None, "error": {"code": code, "message": message}}),
        http_status,
    )


@bp.route("/reconstructions", methods=["POST"])
def create_reconstruction():
    """Create a reconstruction job and submit to the task queue.

    Expects JSON body with:
        - project_id (str, required): UUID of the project to reconstruct.
        - output_format (str, optional): Output model format (gltf, obj, ply). Defaults to gltf.

    Returns:
        202: Job accepted with job_id.
        400: Validation error if project_id missing or output_format invalid.
        404: If project does not exist.
    """
    body = request.get_json(silent=True)
    if not body or not body.get("project_id"):
        return _error("project_id is required.")

    project_id = body["project_id"]
    output_format = body.get("output_format", "gltf").lower()

    # Validate output_format
    valid_formats = {fmt.value for fmt in ModelFormat}
    if output_format not in valid_formats:
        return _error(
            f"Unsupported output_format '{output_format}'. Supported: {', '.join(sorted(valid_formats))}",
            code="VALIDATION_ERROR",
        )

    db = get_db()

    # Validate project exists
    project = db.execute(
        "SELECT id FROM projects WHERE id = ?", (project_id,)
    ).fetchone()

    if project is None:
        return _error("Project not found.", code="NOT_FOUND", http_status=404)

    # Create reconstruction job record
    job_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")

    db.execute(
        "INSERT INTO reconstruction_jobs (id, project_id, status, output_format, created_at) "
        "VALUES (?, ?, ?, ?, ?)",
        (job_id, project_id, JobStatus.PENDING.value, output_format, now),
    )
    db.commit()

    # Submit to Celery task queue (stubbed for now — Celery setup in later task)
    _submit_to_task_queue(job_id, project_id, output_format)

    return (_success({"job_id": job_id}), 202)


@bp.route("/reconstructions/<job_id>/status", methods=["GET"])
def get_reconstruction_status(job_id):
    """Get the status of a reconstruction job.

    Args:
        job_id: UUID of the reconstruction job.

    Returns:
        200: Job status details including started_at and completed_at.
        404: If job not found.
    """
    db = get_db()
    job = db.execute(
        "SELECT id, project_id, status, output_format, started_at, completed_at, error_message, created_at "
        "FROM reconstruction_jobs WHERE id = ?",
        (job_id,),
    ).fetchone()

    if job is None:
        return _error("Reconstruction job not found.", code="NOT_FOUND", http_status=404)

    return _success({
        "job_id": job["id"],
        "project_id": job["project_id"],
        "status": job["status"],
        "output_format": job["output_format"],
        "started_at": job["started_at"],
        "completed_at": job["completed_at"],
        "error": job["error_message"],
        "created_at": job["created_at"],
    })


def _submit_to_task_queue(job_id, project_id, output_format):
    """Submit reconstruction job to Celery task queue.

    This is stubbed for now. Once Celery is configured (task 5.5),
    this will call celery_app.send_task('backend.tasks.run_reconstruction', ...).
    """
    try:
        from .tasks import celery_app

        celery_app.send_task(
            "backend.tasks.run_reconstruction",
            kwargs={
                "job_id": job_id,
                "project_id": project_id,
                "output_format": output_format,
            },
        )
    except (ImportError, Exception):
        # Celery not configured yet — job stays in 'pending' status.
        # Workers will pick it up once the task queue infrastructure is set up.
        pass
