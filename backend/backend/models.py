"""Models blueprint — serve reconstructed 3D model files."""

import os
import re

from flask import Blueprint, current_app, jsonify, request, Response

from .db import get_db
from .data_models import JobStatus

bp = Blueprint("models", __name__, url_prefix="/api/v1")


# Content-type mapping by file extension
CONTENT_TYPE_MAP = {
    ".glb": "model/gltf-binary",
    ".gltf": "model/gltf+json",
    ".obj": "text/plain",
    ".ply": "application/octet-stream",
}


def _success(data=None):
    """Return a standard success response envelope."""
    return jsonify({"status": "success", "data": data, "error": None})


def _error(message, code="VALIDATION_ERROR", http_status=400):
    """Return a standard error response envelope."""
    return (
        jsonify({"status": "error", "data": None, "error": {"code": code, "message": message}}),
        http_status,
    )


@bp.route("/models/<job_id>", methods=["GET"])
def get_model(job_id):
    """Serve a reconstructed 3D model file.

    Looks up the reconstruction job by ID. If the job is completed and has
    a model_path, serves the file with the appropriate content-type header.
    Supports HTTP range requests for progressive loading.

    Args:
        job_id: UUID of the reconstruction job whose model to serve.

    Returns:
        200: Model file binary with content-type and content-length headers.
        206: Partial content if Range header is provided.
        404: If job not found or model file not found on disk.
        409: If reconstruction is not yet completed.
    """
    db = get_db()
    job = db.execute(
        "SELECT id, status, model_path, output_format FROM reconstruction_jobs WHERE id = ?",
        (job_id,),
    ).fetchone()

    if job is None:
        return _error("Reconstruction job not found.", code="NOT_FOUND", http_status=404)

    # Check job completion status before serving
    if job["status"] != JobStatus.COMPLETED.value:
        return _error(
            "Model is not available. Reconstruction is not yet completed.",
            code="MODEL_NOT_READY",
            http_status=409,
        )

    model_path = job["model_path"]
    if not model_path:
        return _error(
            "Model file path not set for this job.",
            code="NOT_FOUND",
            http_status=404,
        )

    # Resolve absolute path — model_path may be relative to instance folder
    if not os.path.isabs(model_path):
        model_path = os.path.join(current_app.instance_path, model_path)

    if not os.path.isfile(model_path):
        return _error(
            "Model file not found on disk.",
            code="NOT_FOUND",
            http_status=404,
        )

    # Determine content type from file extension
    _, ext = os.path.splitext(model_path)
    content_type = CONTENT_TYPE_MAP.get(ext.lower(), "application/octet-stream")

    file_size = os.path.getsize(model_path)

    # Handle range requests for progressive loading
    range_header = request.headers.get("Range")
    if range_header:
        return _serve_range_request(model_path, file_size, content_type, range_header)

    # Full file response
    with open(model_path, "rb") as f:
        data = f.read()

    response = Response(data, status=200, content_type=content_type)
    response.headers["Content-Length"] = str(file_size)
    response.headers["Accept-Ranges"] = "bytes"
    return response


def _serve_range_request(file_path, file_size, content_type, range_header):
    """Serve a partial file response for HTTP range requests.

    Parses the Range header (e.g., "bytes=0-1023") and returns
    the requested byte range with a 206 Partial Content response.

    Args:
        file_path: Absolute path to the model file.
        file_size: Total size of the file in bytes.
        content_type: MIME type for the response.
        range_header: The raw Range header value from the request.

    Returns:
        206 Response with the requested byte range.
        416 if the range is not satisfiable.
    """
    # Parse Range header: "bytes=start-end"
    match = re.match(r"bytes=(\d*)-(\d*)", range_header)
    if not match:
        return _error(
            "Invalid Range header format.",
            code="VALIDATION_ERROR",
            http_status=416,
        )

    start_str, end_str = match.group(1), match.group(2)

    if start_str == "" and end_str == "":
        return _error(
            "Invalid Range header: both start and end are empty.",
            code="VALIDATION_ERROR",
            http_status=416,
        )

    if start_str == "":
        # Suffix range: "bytes=-500" means last 500 bytes
        suffix_length = int(end_str)
        start = max(0, file_size - suffix_length)
        end = file_size - 1
    elif end_str == "":
        # Open-ended range: "bytes=500-" means from byte 500 to end
        start = int(start_str)
        end = file_size - 1
    else:
        start = int(start_str)
        end = int(end_str)

    # Validate range bounds
    if start > end or start >= file_size:
        response = Response(status=416, content_type=content_type)
        response.headers["Content-Range"] = f"bytes */{file_size}"
        return response

    # Clamp end to file size
    end = min(end, file_size - 1)
    content_length = end - start + 1

    with open(file_path, "rb") as f:
        f.seek(start)
        data = f.read(content_length)

    response = Response(data, status=206, content_type=content_type)
    response.headers["Content-Range"] = f"bytes {start}-{end}/{file_size}"
    response.headers["Content-Length"] = str(content_length)
    response.headers["Accept-Ranges"] = "bytes"
    return response
