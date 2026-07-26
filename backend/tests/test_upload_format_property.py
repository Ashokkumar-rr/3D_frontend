"""Property-based test for upload format validation.

**Validates: Requirements 1.1, 1.2, 1.5**

Property 1: Upload format validation
For any file submitted to the Upload_Manager, the file SHALL be accepted
if and only if its extension is one of {jpeg, jpg, png, tiff, tif, mp4, mov},
and rejected with an error message otherwise.
"""

import string

from hypothesis import given, settings
from hypothesis import strategies as st

from backend.validation import validate_file

# The set of accepted extensions per the requirements
SUPPORTED_EXTENSIONS = {"jpeg", "jpg", "png", "tiff", "tif", "mp4", "mov"}

# Strategy for generating a random base filename (1-20 alphanumeric chars)
base_filename_strategy = st.text(
    alphabet=string.ascii_letters + string.digits + "_-",
    min_size=1,
    max_size=20,
)

# Strategy for generating random extensions (1-5 lowercase alpha chars)
random_extension_strategy = st.text(
    alphabet=string.ascii_lowercase,
    min_size=1,
    max_size=5,
)

# Strategy that mixes supported and unsupported extensions
extension_strategy = st.one_of(
    st.sampled_from(sorted(SUPPORTED_EXTENSIONS)),  # supported
    random_extension_strategy,                       # random (may or may not be supported)
)

# Use a fixed valid file size to isolate format validation
VALID_FILE_SIZE = 1024  # 1 KB, well under the 500 MB limit


@settings(max_examples=200)
@given(base=base_filename_strategy, ext=extension_strategy)
def test_upload_format_validation_property(base: str, ext: str) -> None:
    """**Validates: Requirements 1.1, 1.2, 1.5**

    For any generated filename with any extension, validate_file accepts
    the file if and only if the lowercased extension is in the supported set.
    """
    filename = f"{base}.{ext}"
    is_valid, error_message = validate_file(filename, VALID_FILE_SIZE)

    if ext.lower() in SUPPORTED_EXTENSIONS:
        assert is_valid is True, (
            f"Expected '{filename}' to be accepted (extension '{ext}' is supported), "
            f"but got error: {error_message}"
        )
        assert error_message is None
    else:
        assert is_valid is False, (
            f"Expected '{filename}' to be rejected (extension '{ext}' is unsupported), "
            f"but it was accepted"
        )
        assert error_message is not None
        assert "Unsupported format" in error_message


@settings(max_examples=200)
@given(base=base_filename_strategy)
def test_no_extension_is_rejected(base: str) -> None:
    """**Validates: Requirements 1.5**

    A filename with no extension (no dot) should always be rejected.
    """
    # Ensure no dot in the filename
    filename = base.replace(".", "")
    is_valid, error_message = validate_file(filename, VALID_FILE_SIZE)

    assert is_valid is False, (
        f"Expected '{filename}' (no extension) to be rejected, but it was accepted"
    )
    assert error_message is not None
    assert "Unsupported format" in error_message


@settings(max_examples=200)
@given(
    base=base_filename_strategy,
    ext=st.sampled_from(sorted(SUPPORTED_EXTENSIONS)),
)
def test_case_insensitive_extension_accepted(base: str, ext: str) -> None:
    """**Validates: Requirements 1.1, 1.2**

    Supported extensions should be accepted regardless of case (e.g., JPG, Png, TIFF).
    """
    # Generate mixed-case version of the extension
    mixed_case_ext = "".join(
        c.upper() if i % 2 == 0 else c.lower() for i, c in enumerate(ext)
    )
    filename = f"{base}.{mixed_case_ext}"
    is_valid, error_message = validate_file(filename, VALID_FILE_SIZE)

    assert is_valid is True, (
        f"Expected '{filename}' to be accepted (extension '{mixed_case_ext}' "
        f"normalizes to '{ext}'), but got error: {error_message}"
    )
    assert error_message is None
