"""Upload blueprint for file management in the 3D Build View Backend.

Provides endpoints for uploading files to projects, listing project files,
and deleting individual files.
"""

import os
import uuid

from flask import Blueprint, current_app, jsonify, request

from .db import get_db
from .validation import validate_file

bp = Blueprint("uploads", __name__, url_prefix="/api/v1")


def _success_response(data, status_code=200):
    """Return a standard success response envelope."""
    return jsonify({"status": "success", "data": data, "error": None}), status_code


def _error_response(code, message, status_code=400):
    """Return a standard error response envelope."""
    return (
        jsonify(
            {"status": "error", "data": None, "error": {"code": code, "message": message}}
        ),
        status_code,
    )


@bp.route("/projects/<project_id>/upload", methods=["POST"])
def upload_files(project_id):
    """Upload one or more files to a project.

    Validates file format and size, stores on the local filesystem
    with a UUID-based filename, and records metadata in the database.

    Args:
        project_id: The ID of the project to associate files with.

    Returns:
        JSON response with uploaded file metadata or error details.
    """
    db = get_db()

    # Check project exists
    project = db.execute(
        "SELECT id FROM projects WHERE id = ?", (project_id,)
    ).fetchone()
    if project is None:
        return _error_response("NOT_FOUND", f"Project '{project_id}' not found", 404)

    # Check that files were provided
    if "file" not in request.files:
        return _error_response(
            "VALIDATION_ERROR", "No file provided. Use 'file' field in multipart form data."
        )

    files = request.files.getlist("file")
    if not files or (len(files) == 1 and files[0].filename == ""):
        return _error_response("VALIDATION_ERROR", "No file selected for upload.")

    uploaded_files = []

    for file in files:
        original_filename = file.filename or ""

        # Read file content to determine size
        file_content = file.read()
        file_size = len(file_content)

        # Validate format and size
        is_valid, error_message = validate_file(original_filename, file_size)
        if not is_valid:
            # Determine error code based on the error message
            if "Unsupported format" in (error_message or ""):
                error_code = "UNSUPPORTED_FORMAT"
            elif "exceeds maximum" in (error_message or ""):
                error_code = "FILE_TOO_LARGE"
            else:
                error_code = "VALIDATION_ERROR"
            return _error_response(error_code, error_message)

        # Generate UUID-based filename to avoid collisions
        extension = original_filename.rsplit(".", 1)[-1].lower() if "." in original_filename else ""
        file_id = str(uuid.uuid4())
        stored_filename = f"{file_id}.{extension}"
        file_path = os.path.join(current_app.config["UPLOAD_FOLDER"], stored_filename)

        # Write file to disk
        with open(file_path, "wb") as f:
            f.write(file_content)

        # Insert record into database
        db.execute(
            "INSERT INTO files (id, project_id, filename, original_filename, file_path, file_size, file_format) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (file_id, project_id, stored_filename, original_filename, file_path, file_size, extension),
        )

        uploaded_files.append(
            {
                "id": file_id,
                "filename": original_filename,
                "size": file_size,
                "format": extension,
            }
        )

    db.commit()

    return _success_response({"files": uploaded_files}, 201)


@bp.route("/projects/<project_id>/files", methods=["GET"])
def list_project_files(project_id):
    """List all files associated with a project.

    Args:
        project_id: The ID of the project to list files for.

    Returns:
        JSON response with list of file metadata or error if project not found.
    """
    db = get_db()

    # Check project exists
    project = db.execute(
        "SELECT id FROM projects WHERE id = ?", (project_id,)
    ).fetchone()
    if project is None:
        return _error_response("NOT_FOUND", f"Project '{project_id}' not found", 404)

    rows = db.execute(
        "SELECT id, original_filename, file_size, file_format, uploaded_at "
        "FROM files WHERE project_id = ? ORDER BY uploaded_at DESC",
        (project_id,),
    ).fetchall()

    files = [
        {
            "id": row["id"],
            "filename": row["original_filename"],
            "size": row["file_size"],
            "format": row["file_format"],
            "uploaded_at": row["uploaded_at"],
        }
        for row in rows
    ]

    return _success_response(files)


@bp.route("/files/<file_id>", methods=["DELETE"])
def delete_file(file_id):
    """Delete a file by its ID.

    Removes the file record from the database and deletes the file
    from the local filesystem.

    Args:
        file_id: The ID of the file to delete.

    Returns:
        JSON response confirming deletion or error if file not found.
    """
    db = get_db()

    row = db.execute(
        "SELECT id, file_path FROM files WHERE id = ?", (file_id,)
    ).fetchone()
    if row is None:
        return _error_response("NOT_FOUND", f"File '{file_id}' not found", 404)

    # Remove file from filesystem
    file_path = row["file_path"]
    if os.path.exists(file_path):
        os.remove(file_path)

    # Remove record from database
    db.execute("DELETE FROM files WHERE id = ?", (file_id,))
    db.commit()

    return _success_response(None)
