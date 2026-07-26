"""Celery task definitions for asynchronous reconstruction processing.

This module defines the Celery application and the main reconstruction task
that dispatches work to the configured engine (Python or COLMAP) based on
the RECONSTRUCTION_ENGINE environment variable.

Requirements: 3.2, 3.4, 3.5, 8.1
"""

import logging
import os
import sqlite3
from datetime import datetime, timezone

from celery import Celery

from .reconstruction_engine import ReconstructionError, get_engine

logger = logging.getLogger(__name__)

# Initialize Celery app with broker/backend from environment or defaults
celery_app = Celery(
    "backend",
    broker=os.environ.get("CELERY_BROKER_URL", "redis://localhost:6379/0"),
    backend=os.environ.get("CELERY_RESULT_BACKEND", "redis://localhost:6379/0"),
)

# Celery configuration
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
)


def _get_database_path() -> str:
    """Resolve the database path for use outside Flask request context.

    In a Celery worker, there is no Flask app context available. This function
    determines the database path using the same logic as the Flask app factory:
    it defaults to 'instance/backend.sqlite' relative to the backend package.

    Returns:
        Absolute path to the SQLite database file.
    """
    # Try the DATABASE_URL environment variable first
    db_path = os.environ.get("DATABASE_PATH")
    if db_path:
        return db_path

    # Fall back to the default instance path used by the Flask app factory
    backend_package_dir = os.path.dirname(os.path.abspath(__file__))
    instance_path = os.path.join(os.path.dirname(backend_package_dir), "instance")
    return os.path.join(instance_path, "backend.sqlite")


def update_job_status(
    job_id: str,
    status: str,
    model_path: str = None,
    error_message: str = None,
) -> None:
    """Update reconstruction job status in the database.

    This function creates its own database connection since it runs within
    a Celery worker context (outside Flask request context).

    Args:
        job_id: UUID of the reconstruction job to update.
        status: New status value ('processing', 'completed', or 'failed').
        model_path: Path to the output model file (set on completion).
        error_message: Error description (set on failure).
    """
    db_path = _get_database_path()
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")

    try:
        conn = sqlite3.connect(db_path)
        conn.execute("PRAGMA foreign_keys = ON")
        cursor = conn.cursor()

        if status == "processing":
            cursor.execute(
                "UPDATE reconstruction_jobs SET status = ?, started_at = ? WHERE id = ?",
                (status, now, job_id),
            )
        elif status == "completed":
            cursor.execute(
                "UPDATE reconstruction_jobs SET status = ?, model_path = ?, completed_at = ? WHERE id = ?",
                (status, model_path, now, job_id),
            )
        elif status == "failed":
            cursor.execute(
                "UPDATE reconstruction_jobs SET status = ?, error_message = ?, completed_at = ? WHERE id = ?",
                (status, error_message, now, job_id),
            )
        else:
            cursor.execute(
                "UPDATE reconstruction_jobs SET status = ? WHERE id = ?",
                (status, job_id),
            )

        conn.commit()
        logger.info("Job %s status updated to '%s'", job_id, status)
    except sqlite3.Error as e:
        logger.error("Failed to update job %s status: %s", job_id, e)
        raise
    finally:
        conn.close()


@celery_app.task(bind=True, name="backend.tasks.run_reconstruction")
def run_reconstruction(self, job_id: str, project_id: str, output_format: str) -> dict:
    """Execute the reconstruction pipeline using the configured engine.

    Engine selection is controlled by the RECONSTRUCTION_ENGINE env var:
        - "python" (default): Pure Python pipeline (OpenCV + Open3D + trimesh)
        - "colmap": COLMAP subprocess pipeline

    This task:
        1. Updates job status to 'processing'
        2. Resolves input/output directories from project files
        3. Dispatches to the appropriate reconstruction engine
        4. Updates job status to 'completed' or 'failed'

    Args:
        job_id: UUID of the reconstruction job.
        project_id: UUID of the project whose files to reconstruct.
        output_format: Desired output model format ('gltf', 'obj', or 'ply').

    Returns:
        Dict with job_id, status, and model_path (on success) or error (on failure).
    """
    logger.info(
        "Starting reconstruction job %s for project %s (format: %s)",
        job_id,
        project_id,
        output_format,
    )

    # Mark job as processing
    update_job_status(job_id, "processing")

    # Resolve input and output directories
    backend_package_dir = os.path.dirname(os.path.abspath(__file__))
    instance_path = os.path.join(os.path.dirname(backend_package_dir), "instance")
    input_dir = os.path.join(instance_path, "uploads", project_id)
    output_dir = os.path.join(instance_path, "models", job_id)

    os.makedirs(output_dir, exist_ok=True)

    try:
        # Get the configured reconstruction engine and run the pipeline
        engine = get_engine()
        model_path = engine.reconstruct(input_dir, output_dir, output_format)

        # Mark job as completed with the output model path
        update_job_status(job_id, "completed", model_path=model_path)

        logger.info("Job %s completed successfully. Model at: %s", job_id, model_path)
        return {"job_id": job_id, "status": "completed", "model_path": model_path}

    except ReconstructionError as e:
        # Known pipeline error — store the error details
        error_msg = str(e)
        logger.error("Job %s failed (ReconstructionError): %s", job_id, error_msg)
        update_job_status(job_id, "failed", error_message=error_msg)
        return {"job_id": job_id, "status": "failed", "error": error_msg}

    except Exception as e:
        # Unexpected error — capture and store
        error_msg = f"Unexpected error: {str(e)}"
        logger.error("Job %s failed (unexpected): %s", job_id, error_msg, exc_info=True)
        update_job_status(job_id, "failed", error_message=error_msg)
        return {"job_id": job_id, "status": "failed", "error": error_msg}
