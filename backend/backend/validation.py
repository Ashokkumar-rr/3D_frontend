"""File validation utilities for the 3D Build View Backend.

Validates uploaded file format and size against supported constraints.
"""

SUPPORTED_IMAGE_FORMATS = {"jpeg", "jpg", "png", "tiff", "tif"}
SUPPORTED_VIDEO_FORMATS = {"mp4", "mov"}
SUPPORTED_FORMATS = SUPPORTED_IMAGE_FORMATS | SUPPORTED_VIDEO_FORMATS
MAX_FILE_SIZE_BYTES = 500 * 1024 * 1024  # 500 MB


def validate_file(filename: str, file_size: int) -> tuple[bool, str | None]:
    """Validate file format and size.

    Args:
        filename: The name of the file including extension.
        file_size: The size of the file in bytes.

    Returns:
        A tuple of (is_valid, error_message). If the file is valid,
        error_message is None. Otherwise it contains a description of
        what failed validation.
    """
    extension = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""

    if extension not in SUPPORTED_FORMATS:
        return False, (
            f"Unsupported format '.{extension}'. "
            f"Supported: {', '.join(sorted(SUPPORTED_FORMATS))}"
        )

    if file_size > MAX_FILE_SIZE_BYTES:
        return False, (
            f"File size {file_size} bytes exceeds maximum "
            f"of {MAX_FILE_SIZE_BYTES} bytes (500 MB)"
        )

    return True, None
