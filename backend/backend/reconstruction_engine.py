"""Reconstruction engine abstraction using the strategy pattern.

This module defines the abstract base class for reconstruction engines and
a factory function that selects the appropriate engine implementation based
on the RECONSTRUCTION_ENGINE environment variable.

Engines:
    - "python" (default): Pure Python pipeline using OpenCV + Open3D + trimesh.
    - "colmap": COLMAP subprocess pipeline for production-grade accuracy.
"""

from abc import ABC, abstractmethod
import os


class ReconstructionError(Exception):
    """Raised when the reconstruction pipeline encounters a failure."""

    pass


class ReconstructionEngine(ABC):
    """Abstract base class for reconstruction engines."""

    @abstractmethod
    def reconstruct(self, input_dir: str, output_dir: str, output_format: str) -> str:
        """Run the reconstruction pipeline.

        Args:
            input_dir: Path to directory containing input images.
            output_dir: Path to directory where output model will be written.
            output_format: Desired output format ('gltf', 'obj', or 'ply').

        Returns:
            Path to the output model file.

        Raises:
            ReconstructionError: If the pipeline fails during processing.
        """
        ...


def get_engine() -> ReconstructionEngine:
    """Factory: returns the engine based on RECONSTRUCTION_ENGINE env var.

    Reads the RECONSTRUCTION_ENGINE environment variable to determine which
    reconstruction engine to instantiate:
        - "python" (default): Returns a PythonPipeline instance.
        - "colmap": Returns a ColmapPipeline instance.

    Returns:
        An instance of the appropriate ReconstructionEngine implementation.
    """
    engine_type = os.environ.get("RECONSTRUCTION_ENGINE", "python")
    if engine_type == "colmap":
        from .colmap_pipeline import ColmapPipeline

        return ColmapPipeline()
    else:
        from .python_pipeline import PythonPipeline

        return PythonPipeline()
