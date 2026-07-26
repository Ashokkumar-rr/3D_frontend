"""Property-based test for upload size validation.

**Validates: Requirements 1.3, 1.6**

Property 2: Upload size validation
For any file submitted to the Upload_Manager, the file SHALL be accepted
if and only if its size is less than or equal to 500 MB, and rejected with
an error specifying the size limit otherwise.
"""

from hypothesis import given, settings
from hypothesis.strategies import integers

from backend.validation import MAX_FILE_SIZE_BYTES, validate_file

# Use a fixed valid filename to isolate size validation from format validation
VALID_FILENAME = "photo.jpeg"


@settings(max_examples=200)
@given(file_size=integers(min_value=0, max_value=MAX_FILE_SIZE_BYTES * 3))
def test_file_accepted_iff_size_within_limit(file_size: int) -> None:
    """Property: file is accepted if and only if size ≤ 500 MB.

    **Validates: Requirements 1.3, 1.6**

    Generates random file sizes from 0 to well above the 500 MB limit
    and verifies the validation function accepts exactly those files
    whose size does not exceed MAX_FILE_SIZE_BYTES (500 MB).
    """
    is_valid, error_message = validate_file(VALID_FILENAME, file_size)

    if file_size <= MAX_FILE_SIZE_BYTES:
        # Files at or below the limit must be accepted
        assert is_valid is True, (
            f"File of size {file_size} bytes should be accepted "
            f"(limit is {MAX_FILE_SIZE_BYTES} bytes) but was rejected: {error_message}"
        )
        assert error_message is None
    else:
        # Files above the limit must be rejected with size error
        assert is_valid is False, (
            f"File of size {file_size} bytes should be rejected "
            f"(limit is {MAX_FILE_SIZE_BYTES} bytes) but was accepted"
        )
        assert error_message is not None
        assert "500 MB" in error_message or str(MAX_FILE_SIZE_BYTES) in error_message
