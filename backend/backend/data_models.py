"""Data models for the 3D Build View Backend.

Provides dataclass definitions and enums for type-safe representation
of projects, files, and reconstruction jobs.
"""

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Optional


class JobStatus(Enum):
    """Status values for reconstruction jobs."""

    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


class FileFormat(Enum):
    """Supported file formats for upload."""

    JPEG = "jpeg"
    PNG = "png"
    TIFF = "tiff"
    MP4 = "mp4"
    MOV = "mov"


class ModelFormat(Enum):
    """Supported 3D model output formats."""

    GLTF = "gltf"
    OBJ = "obj"
    PLY = "ply"


@dataclass
class Project:
    """Represents a project grouping uploaded media and reconstruction jobs."""

    id: str
    name: str
    description: Optional[str]
    created_at: datetime
    updated_at: datetime


@dataclass
class FileRecord:
    """Represents a stored file associated with a project."""

    id: str
    project_id: str
    filename: str
    original_filename: str
    file_path: str
    file_size: int
    file_format: FileFormat
    uploaded_at: datetime


@dataclass
class ReconstructionJob:
    """Represents an async reconstruction job and its lifecycle state."""

    id: str
    project_id: str
    status: JobStatus
    output_format: ModelFormat
    model_path: Optional[str]
    started_at: Optional[datetime]
    completed_at: Optional[datetime]
    error_message: Optional[str]
    created_at: datetime
