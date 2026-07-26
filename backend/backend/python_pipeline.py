"""Pure Python reconstruction pipeline for development/MVP.

Uses OpenCV for feature extraction/matching, numpy for camera pose estimation,
Open3D for point cloud processing and Poisson surface reconstruction, and
trimesh for mesh format conversion.

No external binaries required — all processing is done via Python libraries.

Dependencies: opencv-python, numpy, open3d, trimesh
"""

import os
from typing import List, Tuple

import cv2
import numpy as np
import open3d as o3d
import trimesh

from .reconstruction_engine import ReconstructionEngine, ReconstructionError


class PythonPipeline(ReconstructionEngine):
    """Pure Python reconstruction pipeline for development/MVP.

    Implements the full photogrammetry pipeline:
      1. Load images from input directory
      2. SIFT feature extraction via OpenCV
      3. FLANN-based feature matching with Lowe's ratio test
      4. Essential matrix decomposition for camera poses
      5. 3D point triangulation from matched features
      6. Poisson surface reconstruction via Open3D
      7. Mesh export in glTF/OBJ/PLY via trimesh
    """

    #: Minimum number of images required for reconstruction
    MIN_IMAGES = 2

    #: Supported image file extensions
    SUPPORTED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".tiff", ".tif"}

    #: Lowe's ratio test threshold
    LOWE_RATIO = 0.7

    #: Minimum matches required for pose estimation
    MIN_MATCHES = 8

    def reconstruct(self, input_dir: str, output_dir: str, output_format: str) -> str:
        """Run the full reconstruction pipeline.

        Args:
            input_dir: Directory containing input images.
            output_dir: Directory where the output model will be written.
            output_format: Desired output format ('gltf', 'obj', or 'ply').

        Returns:
            Path to the exported model file.

        Raises:
            ReconstructionError: If the pipeline fails (e.g., insufficient images,
                insufficient feature matches, or surface reconstruction failure).
        """
        os.makedirs(output_dir, exist_ok=True)

        # Step 1: Load images
        images = self._load_images(input_dir)

        # Step 2: Extract features
        keypoints, descriptors = self._extract_features(images)

        # Step 3: Match features across image pairs
        matches = self._match_features(descriptors)

        # Step 4: Estimate camera poses
        camera_poses = self._estimate_poses(keypoints, matches, images[0].shape)

        # Step 5: Triangulate points into sparse point cloud
        point_cloud = self._triangulate(keypoints, matches, camera_poses)

        # Step 6: Poisson surface reconstruction
        mesh = self._reconstruct_surface(point_cloud)

        # Step 7: Export in requested format
        model_path = self._export_mesh(mesh, output_dir, output_format)
        return model_path

    def _load_images(self, input_dir: str) -> List[np.ndarray]:
        """Load all images from the input directory.

        Args:
            input_dir: Path to the directory containing images.

        Returns:
            List of loaded images as numpy arrays (BGR format).

        Raises:
            ReconstructionError: If fewer than MIN_IMAGES valid images are found.
        """
        if not os.path.isdir(input_dir):
            raise ReconstructionError(
                f"Input directory does not exist: {input_dir}"
            )

        image_files = sorted([
            f for f in os.listdir(input_dir)
            if os.path.splitext(f)[1].lower() in self.SUPPORTED_EXTENSIONS
        ])

        if len(image_files) < self.MIN_IMAGES:
            raise ReconstructionError(
                f"Insufficient images for reconstruction. "
                f"Found {len(image_files)}, minimum required is {self.MIN_IMAGES}."
            )

        images = []
        for filename in image_files:
            filepath = os.path.join(input_dir, filename)
            img = cv2.imread(filepath)
            if img is not None:
                images.append(img)

        if len(images) < self.MIN_IMAGES:
            raise ReconstructionError(
                f"Could not load enough valid images. "
                f"Loaded {len(images)}, minimum required is {self.MIN_IMAGES}."
            )

        return images

    def _extract_features(
        self, images: List[np.ndarray]
    ) -> Tuple[List, List[np.ndarray]]:
        """Extract SIFT features from all images.

        Args:
            images: List of loaded images (BGR format).

        Returns:
            Tuple of (keypoints_list, descriptors_list) where each element
            corresponds to one image.

        Raises:
            ReconstructionError: If feature extraction fails on all images.
        """
        sift = cv2.SIFT_create()
        keypoints = []
        descriptors = []

        for img in images:
            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            kp, desc = sift.detectAndCompute(gray, None)
            keypoints.append(kp)
            descriptors.append(desc)

        # Verify at least two images have features
        valid_count = sum(1 for d in descriptors if d is not None and len(d) > 0)
        if valid_count < self.MIN_IMAGES:
            raise ReconstructionError(
                "Feature extraction failed: insufficient features detected "
                f"in images ({valid_count} images with features, "
                f"minimum {self.MIN_IMAGES} required)."
            )

        return keypoints, descriptors

    def _match_features(self, descriptors: List[np.ndarray]) -> List[List]:
        """Match features between consecutive image pairs using FLANN.

        Uses Lowe's ratio test to filter good matches.

        Args:
            descriptors: List of descriptor arrays from feature extraction.

        Returns:
            List of match lists, one per consecutive image pair.
        """
        # FLANN parameters for SIFT descriptors
        index_params = dict(algorithm=1, trees=5)  # FLANN_INDEX_KDTREE
        search_params = dict(checks=50)
        flann = cv2.FlannBasedMatcher(index_params, search_params)

        matches = []
        for i in range(len(descriptors) - 1):
            if descriptors[i] is None or descriptors[i + 1] is None:
                matches.append([])
                continue

            if len(descriptors[i]) < 2 or len(descriptors[i + 1]) < 2:
                matches.append([])
                continue

            raw_matches = flann.knnMatch(descriptors[i], descriptors[i + 1], k=2)

            # Apply Lowe's ratio test
            good = []
            for match_pair in raw_matches:
                if len(match_pair) == 2:
                    m, n = match_pair
                    if m.distance < self.LOWE_RATIO * n.distance:
                        good.append(m)
            matches.append(good)

        return matches

    def _estimate_poses(
        self,
        keypoints: List,
        matches: List[List],
        image_shape: Tuple,
    ) -> Tuple[List[np.ndarray], np.ndarray]:
        """Estimate camera poses from matched features using Essential matrix.

        Uses approximate camera intrinsics based on image dimensions and
        decomposes the Essential matrix to recover rotation and translation.

        Args:
            keypoints: List of keypoint lists per image.
            matches: List of match lists for consecutive image pairs.
            image_shape: Shape of the first image (h, w, channels).

        Returns:
            Tuple of (poses_list, camera_matrix_K) where poses_list contains
            4x4 transformation matrices for each camera.
        """
        h, w = image_shape[:2]

        # Approximate camera intrinsics (focal length ~ max dimension)
        focal_length = float(max(h, w))
        K = np.array([
            [focal_length, 0, w / 2.0],
            [0, focal_length, h / 2.0],
            [0, 0, 1],
        ], dtype=np.float64)

        # First camera at origin
        poses = [np.eye(4)]

        for i, match_set in enumerate(matches):
            if len(match_set) < self.MIN_MATCHES:
                # Not enough matches — copy previous pose
                poses.append(poses[-1].copy())
                continue

            pts1 = np.float32([
                keypoints[i][m.queryIdx].pt for m in match_set
            ])
            pts2 = np.float32([
                keypoints[i + 1][m.trainIdx].pt for m in match_set
            ])

            # Find Essential matrix using RANSAC
            E, mask = cv2.findEssentialMat(
                pts1, pts2, K, method=cv2.RANSAC, prob=0.999, threshold=1.0
            )

            if E is None:
                poses.append(poses[-1].copy())
                continue

            # Recover rotation and translation from Essential matrix
            _, R, t, _ = cv2.recoverPose(E, pts1, pts2, K)

            # Build 4x4 pose matrix and chain with previous pose
            pose = np.eye(4)
            pose[:3, :3] = R
            pose[:3, 3] = t.flatten()
            poses.append(poses[-1] @ pose)

        return poses, K

    def _triangulate(
        self,
        keypoints: List,
        matches: List[List],
        camera_data: Tuple[List[np.ndarray], np.ndarray],
    ) -> np.ndarray:
        """Triangulate 3D points from matched features and camera poses.

        Args:
            keypoints: List of keypoint lists per image.
            matches: List of match lists for consecutive image pairs.
            camera_data: Tuple of (poses_list, camera_matrix_K).

        Returns:
            Nx3 numpy array of triangulated 3D points.

        Raises:
            ReconstructionError: If no valid 3D points could be triangulated.
        """
        poses, K = camera_data
        all_points = []

        for i, match_set in enumerate(matches):
            if len(match_set) < self.MIN_MATCHES:
                continue

            # Compute projection matrices: P = K @ [R|t] from pose inverse
            P1 = K @ np.linalg.inv(poses[i])[:3, :]
            P2 = K @ np.linalg.inv(poses[i + 1])[:3, :]

            pts1 = np.float32([
                keypoints[i][m.queryIdx].pt for m in match_set
            ])
            pts2 = np.float32([
                keypoints[i + 1][m.trainIdx].pt for m in match_set
            ])

            # Triangulate points (returns 4xN homogeneous coordinates)
            points_4d = cv2.triangulatePoints(P1, P2, pts1.T, pts2.T)

            # Convert to 3D Euclidean coordinates
            points_3d = (points_4d[:3] / points_4d[3]).T

            # Filter out points at infinity or with very large coordinates
            finite_mask = np.all(np.isfinite(points_3d), axis=1)
            magnitude_mask = np.all(np.abs(points_3d) < 1e6, axis=1)
            valid_mask = finite_mask & magnitude_mask

            all_points.extend(points_3d[valid_mask].tolist())

        if len(all_points) == 0:
            raise ReconstructionError(
                "Triangulation failed: no valid 3D points could be computed. "
                "This typically means images have insufficient overlap or "
                "feature matching quality is too low."
            )

        return np.array(all_points)

    def _reconstruct_surface(self, points: np.ndarray) -> "o3d.geometry.TriangleMesh":
        """Poisson surface reconstruction from point cloud using Open3D.

        Args:
            points: Nx3 numpy array of 3D points.

        Returns:
            Open3D TriangleMesh representing the reconstructed surface.

        Raises:
            ReconstructionError: If there are insufficient points for reconstruction.
        """
        if len(points) < 10:
            raise ReconstructionError(
                f"Insufficient points for surface reconstruction. "
                f"Got {len(points)} points, minimum 10 required."
            )

        # Create Open3D point cloud
        pcd = o3d.geometry.PointCloud()
        pcd.points = o3d.utility.Vector3dVector(points)

        # Estimate normals (required for Poisson reconstruction)
        pcd.estimate_normals(
            search_param=o3d.geometry.KDTreeSearchParamHybrid(
                radius=0.1, max_nn=30
            )
        )
        pcd.orient_normals_consistent_tangent_plane(k=15)

        # Poisson surface reconstruction
        mesh, densities = o3d.geometry.TriangleMesh.create_from_point_cloud_poisson(
            pcd, depth=9
        )

        # Remove low-density vertices to clean up reconstruction artifacts
        densities_array = np.asarray(densities)
        if len(densities_array) > 0:
            threshold = np.quantile(densities_array, 0.01)
            vertices_to_remove = densities_array < threshold
            mesh.remove_vertices_by_mask(vertices_to_remove)

        return mesh

    def _export_mesh(
        self,
        mesh: "o3d.geometry.TriangleMesh",
        output_dir: str,
        output_format: str,
    ) -> str:
        """Export mesh in the requested format using trimesh.

        Args:
            mesh: Open3D TriangleMesh to export.
            output_dir: Directory to write the output file.
            output_format: Target format ('gltf', 'obj', or 'ply').

        Returns:
            Absolute path to the exported model file.

        Raises:
            ReconstructionError: If the mesh has no geometry to export.
        """
        vertices = np.asarray(mesh.vertices)
        faces = np.asarray(mesh.triangles)

        if len(vertices) == 0 or len(faces) == 0:
            raise ReconstructionError(
                "Surface reconstruction produced an empty mesh. "
                "This may indicate insufficient point density or "
                "poor image overlap."
            )

        # Convert Open3D mesh to trimesh for format export
        tri_mesh = trimesh.Trimesh(vertices=vertices, faces=faces)

        # Map format name to file extension
        ext_map = {"gltf": ".glb", "obj": ".obj", "ply": ".ply"}
        ext = ext_map.get(output_format.lower(), ".glb")
        model_path = os.path.join(output_dir, f"model{ext}")

        tri_mesh.export(model_path)
        return model_path
