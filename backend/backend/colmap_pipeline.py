"""COLMAP-based reconstruction pipeline for production.

Requires COLMAP binary available in PATH (provided by colmap/colmap:latest Docker image).
"""

import os
import subprocess

from .reconstruction_engine import ReconstructionEngine, ReconstructionError


class ColmapPipeline(ReconstructionEngine):
    """
    Production reconstruction engine using COLMAP as a subprocess.

    Pipeline steps:
    1. Feature extraction
    2. Exhaustive feature matching
    3. Sparse reconstruction (mapper)
    4. Image undistortion
    5. Dense reconstruction (patch_match_stereo)
    6. Stereo fusion → point cloud
    7. Format conversion (PLY to requested format via trimesh)
    """

    def reconstruct(self, input_dir: str, output_dir: str, output_format: str) -> str:
        """
        Run the full COLMAP reconstruction pipeline.

        Args:
            input_dir: Directory containing input images.
            output_dir: Directory to write output model files.
            output_format: Desired output format ('gltf', 'obj', or 'ply').

        Returns:
            Path to the output model file.

        Raises:
            ReconstructionError: If any COLMAP step or conversion fails.
        """
        os.makedirs(output_dir, exist_ok=True)
        db_path = os.path.join(output_dir, "database.db")
        sparse_dir = os.path.join(output_dir, "sparse")
        dense_dir = os.path.join(output_dir, "dense")

        try:
            # Step 1: Feature extraction
            self._run_colmap(
                "feature_extractor",
                "--database_path", db_path,
                "--image_path", input_dir,
            )

            # Step 2: Exhaustive feature matching
            self._run_colmap(
                "exhaustive_matcher",
                "--database_path", db_path,
            )

            # Step 3: Sparse reconstruction (mapper)
            os.makedirs(sparse_dir, exist_ok=True)
            self._run_colmap(
                "mapper",
                "--database_path", db_path,
                "--image_path", input_dir,
                "--output_path", sparse_dir,
            )

            # Step 4: Image undistortion
            self._run_colmap(
                "image_undistorter",
                "--image_path", input_dir,
                "--input_path", os.path.join(sparse_dir, "0"),
                "--output_path", dense_dir,
            )

            # Step 5: Dense reconstruction (patch_match_stereo)
            self._run_colmap(
                "patch_match_stereo",
                "--workspace_path", dense_dir,
            )

            # Step 6: Stereo fusion → point cloud
            fused_path = os.path.join(dense_dir, "fused.ply")
            self._run_colmap(
                "stereo_fusion",
                "--workspace_path", dense_dir,
                "--output_path", fused_path,
            )

            # Step 7: Convert PLY to requested format
            model_path = self._convert_format(fused_path, output_dir, output_format)
            return model_path

        except subprocess.CalledProcessError as e:
            raise ReconstructionError(
                f"COLMAP command failed: {e.cmd}\nstderr: {e.stderr}"
            ) from e
        except Exception as e:
            raise ReconstructionError(
                f"COLMAP pipeline error: {str(e)}"
            ) from e

    def _run_colmap(self, command: str, *args: str) -> subprocess.CompletedProcess:
        """
        Execute a COLMAP subprocess command.

        Args:
            command: The COLMAP subcommand (e.g., 'feature_extractor').
            *args: Additional CLI arguments for the command.

        Returns:
            The completed subprocess result.

        Raises:
            subprocess.CalledProcessError: If the command exits with non-zero status.
        """
        result = subprocess.run(
            ["colmap", command, *args],
            check=True,
            capture_output=True,
            text=True,
        )
        return result

    def _convert_format(self, ply_path: str, output_dir: str, output_format: str) -> str:
        """
        Convert PLY point cloud to the requested output format using trimesh.

        Args:
            ply_path: Path to the fused PLY file from COLMAP.
            output_dir: Directory to write the converted model.
            output_format: Target format ('gltf', 'obj', or 'ply').

        Returns:
            Path to the converted model file.

        Raises:
            ReconstructionError: If format conversion fails.
        """
        import trimesh

        try:
            mesh = trimesh.load(ply_path)
        except Exception as e:
            raise ReconstructionError(
                f"Failed to load PLY file for conversion: {str(e)}"
            ) from e

        ext_map = {"gltf": ".glb", "obj": ".obj", "ply": ".ply"}
        ext = ext_map.get(output_format, ".glb")
        model_path = os.path.join(output_dir, f"model{ext}")

        try:
            mesh.export(model_path)
        except Exception as e:
            raise ReconstructionError(
                f"Failed to export model to {output_format}: {str(e)}"
            ) from e

        return model_path
