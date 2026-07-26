# Design Document: 3D Build View

## Overview

The 3D Build View application is a microservices system enabling Structural Engineers to upload construction site imagery, trigger photogrammetry-based 3D reconstruction, and interact with the resulting models via measurement tools. The system consists of a React frontend for visualization and interaction, a Flask backend for API services and job orchestration, and an async processing layer using Celery/Redis for reconstruction pipeline execution.

The reconstruction pipeline uses a **hybrid approach**: a pure Python pipeline (OpenCV + Open3D + trimesh) for development/MVP with zero external binary dependencies, and COLMAP inside a Docker container for production-grade accuracy. A `RECONSTRUCTION_ENGINE` environment variable switches between the two engines.

## Architecture

```mermaid
graph TB
    subgraph Frontend["Frontend (React + Three.js)"]
        UI[React UI Components]
        Viewer[Three.js Model Viewer]
        MeasureTool[Measurement Tools]
        APIClient[REST API Client]
    end

    subgraph Backend["Backend (Flask Microservice)"]
        API[Flask REST API /api/v1/]
        Blueprints[Blueprints: uploads, projects, reconstructions, models]
        DB[(SQLite / PostgreSQL)]
        FileStore[Local Filesystem Storage]
    end

    subgraph AsyncWorkers["Async Processing"]
        Redis[(Redis Broker)]
        Celery[Celery Workers]
        EngineDispatch{RECONSTRUCTION_ENGINE}
        PythonPipeline[Python Pipeline\nOpenCV + Open3D + trimesh]
        ColmapPipeline[COLMAP Pipeline\nSubprocess calls]
    end

    UI --> APIClient
    Viewer --> MeasureTool
    APIClient -->|REST JSON| API
    API --> Blueprints
    Blueprints --> DB
    Blueprints --> FileStore
    Blueprints -->|Submit Job| Redis
    Redis --> Celery
    Celery --> EngineDispatch
    EngineDispatch -->|"python"| PythonPipeline
    EngineDispatch -->|"colmap"| ColmapPipeline
    PythonPipeline -->|Output Models| FileStore
    ColmapPipeline -->|Output Models| FileStore
    PythonPipeline -->|Update Status| DB
    ColmapPipeline -->|Update Status| DB
```

## Components and Interfaces

### Component Overview

| Component | Technology | Responsibility |
|-----------|-----------|---------------|
| Frontend_App | React, Three.js, Vite | 3D visualization, upload UI, measurement tools |
| Backend_Service | Flask | REST API, file management, job orchestration |
| Task_Queue | Celery + Redis | Async reconstruction job processing |
| Reconstruction_Pipeline | Strategy pattern dispatcher | Routes to Python or COLMAP engine |
| PythonPipeline | opencv-python, numpy, open3d, trimesh | Dev/MVP reconstruction (no external binaries) |
| ColmapPipeline | COLMAP subprocess | Production-grade photogrammetry |
| Database | SQLite (dev) / PostgreSQL (prod) | Project, file, and job metadata |
| File Storage | Local filesystem | Uploaded media and output 3D models |

### Reconstruction Engine Abstraction

The system uses a **strategy pattern** to dispatch reconstruction work to the appropriate engine based on the `RECONSTRUCTION_ENGINE` environment variable:

- **`python`** (default for development): Uses OpenCV for feature extraction/matching, numpy for camera pose estimation, Open3D for point cloud processing and Poisson surface reconstruction, and trimesh for mesh format conversion.
- **`colmap`** (production): Uses COLMAP binary called as subprocess for full SfM and dense reconstruction pipeline.

```python
# backend/backend/reconstruction_engine.py

from abc import ABC, abstractmethod
import os


class ReconstructionEngine(ABC):
    """Abstract base for reconstruction engines."""

    @abstractmethod
    def reconstruct(self, input_dir: str, output_dir: str, output_format: str) -> str:
        """
        Run reconstruction pipeline.
        Returns path to the output model file.
        Raises ReconstructionError on failure.
        """
        ...


def get_engine() -> ReconstructionEngine:
    """Factory: returns the engine based on RECONSTRUCTION_ENGINE env var."""
    engine_type = os.environ.get("RECONSTRUCTION_ENGINE", "python")
    if engine_type == "colmap":
        from .colmap_pipeline import ColmapPipeline
        return ColmapPipeline()
    else:
        from .python_pipeline import PythonPipeline
        return PythonPipeline()
```

### Data Flow

```mermaid
sequenceDiagram
    participant SE as Structural Engineer
    participant FE as Frontend App
    participant BE as Backend Service
    participant RD as Redis
    participant CW as Celery Worker
    participant FS as File Storage

    SE->>FE: Upload photos
    FE->>BE: POST /api/v1/projects/{id}/upload
    BE->>BE: Validate format & size
    BE->>FS: Store files
    BE->>FE: 200 OK (file IDs)

    SE->>FE: Trigger reconstruction
    FE->>BE: POST /api/v1/reconstructions
    BE->>RD: Submit Celery task
    BE->>FE: 202 Accepted (job ID)

    loop Polling every 5s
        FE->>BE: GET /api/v1/reconstructions/{id}/status
        BE->>FE: { status: "processing" }
    end

    CW->>RD: Pick up job
    CW->>FS: Read uploaded images
    CW->>CW: get_engine() → dispatch to Python or COLMAP
    CW->>FS: Write output model (glTF/OBJ/PLY)
    CW->>BE: Update job status → completed

    FE->>BE: GET /api/v1/reconstructions/{id}/status
    BE->>FE: { status: "completed" }
    FE->>BE: GET /api/v1/models/{id}
    BE->>FS: Read model file
    BE->>FE: Model file (glTF binary)
    FE->>SE: Render 3D model in viewer
```

---

### Project Structure

```
3D_Build_View/
├── backend/
│   ├── backend/
│   │   ├── __init__.py              # Application factory (create_app)
│   │   ├── config.py               # Configuration classes
│   │   ├── db.py                   # Database initialization
│   │   ├── schema.sql              # Database schema
│   │   ├── uploads.py              # Upload blueprint
│   │   ├── projects.py             # Project blueprint
│   │   ├── reconstructions.py      # Reconstruction blueprint
│   │   ├── models.py               # Model serving blueprint
│   │   ├── tasks.py                # Celery task definitions
│   │   ├── reconstruction_engine.py # Engine abstraction (strategy pattern)
│   │   ├── python_pipeline.py      # Pure Python reconstruction engine
│   │   ├── colmap_pipeline.py      # COLMAP subprocess engine
│   │   ├── validation.py           # File validation utilities
│   │   └── data_models.py          # Dataclasses and enums
│   ├── tests/
│   │   ├── conftest.py
│   │   ├── test_uploads.py
│   │   ├── test_projects.py
│   │   ├── test_reconstructions.py
│   │   └── test_models.py
│   ├── setup.py
│   ├── Dockerfile
│   ├── Dockerfile.prod             # Production: FROM colmap/colmap:latest
│   └── .gitignore
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   │   ├── ModelViewer.jsx
│   │   │   ├── MeasurementTools.jsx
│   │   │   ├── UploadPanel.jsx
│   │   │   └── ProjectList.jsx
│   │   ├── services/
│   │   │   └── api.js
│   │   ├── utils/
│   │   │   ├── measurements.js
│   │   │   └── loaders.js
│   │   ├── App.jsx
│   │   └── main.jsx
│   ├── package.json
│   ├── vite.config.js
│   ├── Dockerfile
│   └── .env.example
├── docker-compose.yml
├── docker-compose.prod.yml
└── README.md
```

### API Endpoint Specifications

All endpoints are prefixed with `/api/v1/`.

#### Projects

| Method | Endpoint | Description | Request Body | Response |
|--------|----------|-------------|--------------|----------|
| POST | /projects | Create project | `{ name, description }` | `{ status, data: { id, name, description, created_at } }` |
| GET | /projects | List all projects | — | `{ status, data: [ { id, name, status, created_at } ] }` |
| GET | /projects/:id | Get project detail | — | `{ status, data: { id, name, description, files, reconstruction_status } }` |
| DELETE | /projects/:id | Delete project | — | `{ status, data: null }` |

#### Uploads

| Method | Endpoint | Description | Request Body | Response |
|--------|----------|-------------|--------------|----------|
| POST | /projects/:id/upload | Upload files | multipart/form-data | `{ status, data: { files: [{ id, filename, size, format }] } }` |
| GET | /projects/:id/files | List project files | — | `{ status, data: [ { id, filename, size, format, uploaded_at } ] }` |
| DELETE | /files/:id | Delete a file | — | `{ status, data: null }` |

#### Reconstructions

| Method | Endpoint | Description | Request Body | Response |
|--------|----------|-------------|--------------|----------|
| POST | /reconstructions | Start reconstruction | `{ project_id, output_format }` | `{ status, data: { job_id } }` |
| GET | /reconstructions/:id/status | Get job status | — | `{ status, data: { job_id, status, started_at, completed_at, error } }` |

#### Models

| Method | Endpoint | Description | Request Body | Response |
|--------|----------|-------------|--------------|----------|
| GET | /models/:id | Download model file | — | Binary file (glTF/OBJ/PLY) with content-type headers |

#### Standard Response Envelope

```json
{
  "status": "success" | "error",
  "data": { ... } | null,
  "error": null | { "code": "VALIDATION_ERROR", "message": "..." }
}
```

#### Error Codes

| HTTP Status | Code | Description |
|-------------|------|-------------|
| 400 | VALIDATION_ERROR | Invalid or missing parameters |
| 400 | UNSUPPORTED_FORMAT | File format not supported |
| 400 | FILE_TOO_LARGE | File exceeds 500 MB limit |
| 404 | NOT_FOUND | Resource not found |
| 409 | MODEL_NOT_READY | Reconstruction incomplete or failed |
| 500 | INTERNAL_ERROR | Server error (details logged internally) |

---

## Data Models

### Database Schema

```sql
CREATE TABLE projects (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    description TEXT,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE files (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    filename TEXT NOT NULL,
    original_filename TEXT NOT NULL,
    file_path TEXT NOT NULL,
    file_size INTEGER NOT NULL,
    file_format TEXT NOT NULL,
    uploaded_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
);

CREATE TABLE reconstruction_jobs (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    output_format TEXT NOT NULL DEFAULT 'gltf',
    model_path TEXT,
    started_at TIMESTAMP,
    completed_at TIMESTAMP,
    error_message TEXT,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
);

-- Status values: 'pending', 'processing', 'completed', 'failed'
CREATE INDEX idx_files_project ON files(project_id);
CREATE INDEX idx_jobs_project ON reconstruction_jobs(project_id);
CREATE INDEX idx_jobs_status ON reconstruction_jobs(status);
```

---

### Python Data Models

```python
# backend/backend/data_models.py

from dataclasses import dataclass
from datetime import datetime
from typing import Optional
from enum import Enum


class JobStatus(Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


class FileFormat(Enum):
    JPEG = "jpeg"
    PNG = "png"
    TIFF = "tiff"
    MP4 = "mp4"
    MOV = "mov"


class ModelFormat(Enum):
    GLTF = "gltf"
    OBJ = "obj"
    PLY = "ply"


@dataclass
class Project:
    id: str
    name: str
    description: Optional[str]
    created_at: datetime
    updated_at: datetime


@dataclass
class FileRecord:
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
    id: str
    project_id: str
    status: JobStatus
    output_format: ModelFormat
    model_path: Optional[str]
    started_at: Optional[datetime]
    completed_at: Optional[datetime]
    error_message: Optional[str]
    created_at: datetime
```

---

## Key Algorithms

### File Validation

```python
# backend/backend/validation.py

SUPPORTED_IMAGE_FORMATS = {"jpeg", "jpg", "png", "tiff", "tif"}
SUPPORTED_VIDEO_FORMATS = {"mp4", "mov"}
SUPPORTED_FORMATS = SUPPORTED_IMAGE_FORMATS | SUPPORTED_VIDEO_FORMATS
MAX_FILE_SIZE_BYTES = 500 * 1024 * 1024  # 500 MB


def validate_file(filename: str, file_size: int) -> tuple[bool, str | None]:
    """
    Validate file format and size.
    Returns (is_valid, error_message).
    """
    extension = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""

    if extension not in SUPPORTED_FORMATS:
        return False, (
            f"Unsupported format '.{extension}'. "
            f"Supported: {', '.join(sorted(SUPPORTED_FORMATS))}"
        )

    if file_size > MAX_FILE_SIZE_BYTES:
        return False, (
            f"File size {file_size} bytes exceeds maximum of {MAX_FILE_SIZE_BYTES} bytes (500 MB)"
        )

    return True, None
```

### Reconstruction Pipeline — Python Engine (Development/MVP)

```python
# backend/backend/python_pipeline.py

import cv2
import numpy as np
import open3d as o3d
import trimesh
import os
from .reconstruction_engine import ReconstructionEngine


class PythonPipeline(ReconstructionEngine):
    """
    Pure Python reconstruction pipeline for development/MVP.
    No external binaries required.

    Dependencies: opencv-python, numpy, open3d, trimesh
    """

    def reconstruct(self, input_dir: str, output_dir: str, output_format: str) -> str:
        """
        Pipeline steps:
        1. Feature extraction (SIFT via OpenCV)
        2. Feature matching (BFMatcher or FLANN)
        3. Camera pose estimation (Essential matrix → decompose)
        4. Triangulation → sparse point cloud
        5. Point cloud densification (optional)
        6. Poisson surface reconstruction (Open3D)
        7. Mesh export in requested format (trimesh)
        """
        os.makedirs(output_dir, exist_ok=True)

        # Step 1-2: Extract and match features across image pairs
        images = self._load_images(input_dir)
        keypoints, descriptors = self._extract_features(images)
        matches = self._match_features(descriptors)

        # Step 3: Estimate camera poses
        camera_poses = self._estimate_poses(keypoints, matches, images[0].shape)

        # Step 4: Triangulate points into sparse point cloud
        point_cloud = self._triangulate(keypoints, matches, camera_poses)

        # Step 5: Poisson surface reconstruction
        mesh = self._reconstruct_surface(point_cloud)

        # Step 6: Export in requested format
        model_path = self._export_mesh(mesh, output_dir, output_format)
        return model_path

    def _load_images(self, input_dir: str) -> list[np.ndarray]:
        """Load all images from input directory."""
        supported = {".jpg", ".jpeg", ".png", ".tiff", ".tif"}
        image_files = sorted([
            f for f in os.listdir(input_dir)
            if os.path.splitext(f)[1].lower() in supported
        ])
        return [cv2.imread(os.path.join(input_dir, f)) for f in image_files]

    def _extract_features(self, images: list[np.ndarray]):
        """Extract SIFT features from all images."""
        sift = cv2.SIFT_create()
        keypoints = []
        descriptors = []
        for img in images:
            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            kp, desc = sift.detectAndCompute(gray, None)
            keypoints.append(kp)
            descriptors.append(desc)
        return keypoints, descriptors

    def _match_features(self, descriptors: list[np.ndarray]):
        """Match features between consecutive image pairs using FLANN."""
        flann = cv2.FlannBasedMatcher(
            dict(algorithm=1, trees=5),
            dict(checks=50)
        )
        matches = []
        for i in range(len(descriptors) - 1):
            if descriptors[i] is not None and descriptors[i + 1] is not None:
                raw_matches = flann.knnMatch(descriptors[i], descriptors[i + 1], k=2)
                # Lowe's ratio test
                good = [m for m, n in raw_matches if m.distance < 0.7 * n.distance]
                matches.append(good)
            else:
                matches.append([])
        return matches

    def _estimate_poses(self, keypoints, matches, image_shape):
        """Estimate camera poses from matched features using Essential matrix."""
        h, w = image_shape[:2]
        # Approximate camera intrinsics
        focal_length = max(h, w)
        K = np.array([
            [focal_length, 0, w / 2],
            [0, focal_length, h / 2],
            [0, 0, 1]
        ], dtype=np.float64)

        poses = [np.eye(4)]  # First camera at origin
        for i, match_set in enumerate(matches):
            if len(match_set) < 8:
                poses.append(poses[-1].copy())
                continue
            pts1 = np.float32([keypoints[i][m.queryIdx].pt for m in match_set])
            pts2 = np.float32([keypoints[i + 1][m.trainIdx].pt for m in match_set])
            E, mask = cv2.findEssentialMat(pts1, pts2, K, method=cv2.RANSAC)
            _, R, t, _ = cv2.recoverPose(E, pts1, pts2, K)
            pose = np.eye(4)
            pose[:3, :3] = R
            pose[:3, 3] = t.flatten()
            poses.append(poses[-1] @ pose)
        return poses, K

    def _triangulate(self, keypoints, matches, camera_data):
        """Triangulate 3D points from matched features and camera poses."""
        poses, K = camera_data
        all_points = []
        all_colors = []

        for i, match_set in enumerate(matches):
            if len(match_set) < 8:
                continue
            P1 = K @ np.linalg.inv(poses[i])[:3, :]
            P2 = K @ np.linalg.inv(poses[i + 1])[:3, :]
            pts1 = np.float32([keypoints[i][m.queryIdx].pt for m in match_set])
            pts2 = np.float32([keypoints[i + 1][m.trainIdx].pt for m in match_set])
            points_4d = cv2.triangulatePoints(P1, P2, pts1.T, pts2.T)
            points_3d = (points_4d[:3] / points_4d[3]).T
            all_points.extend(points_3d.tolist())

        return np.array(all_points) if all_points else np.zeros((0, 3))

    def _reconstruct_surface(self, points: np.ndarray):
        """Poisson surface reconstruction from point cloud using Open3D."""
        if len(points) < 10:
            raise ValueError("Insufficient points for surface reconstruction")

        pcd = o3d.geometry.PointCloud()
        pcd.points = o3d.utility.Vector3dVector(points)

        # Estimate normals for Poisson reconstruction
        pcd.estimate_normals(
            search_param=o3d.geometry.KDTreeSearchParamHybrid(radius=0.1, max_nn=30)
        )
        pcd.orient_normals_consistent_tangent_plane(k=15)

        # Poisson surface reconstruction
        mesh, densities = o3d.geometry.TriangleMesh.create_from_point_cloud_poisson(
            pcd, depth=9
        )

        # Remove low-density vertices (clean up artifacts)
        densities = np.asarray(densities)
        threshold = np.quantile(densities, 0.01)
        vertices_to_remove = densities < threshold
        mesh.remove_vertices_by_mask(vertices_to_remove)

        return mesh

    def _export_mesh(self, mesh, output_dir: str, output_format: str) -> str:
        """Export mesh in requested format using trimesh."""
        # Convert Open3D mesh to trimesh
        vertices = np.asarray(mesh.vertices)
        faces = np.asarray(mesh.triangles)
        tri_mesh = trimesh.Trimesh(vertices=vertices, faces=faces)

        ext_map = {"gltf": ".glb", "obj": ".obj", "ply": ".ply"}
        ext = ext_map.get(output_format, ".glb")
        model_path = os.path.join(output_dir, f"model{ext}")

        tri_mesh.export(model_path)
        return model_path
```

### Reconstruction Pipeline — COLMAP Engine (Production)

```python
# backend/backend/colmap_pipeline.py

import subprocess
import os
from .reconstruction_engine import ReconstructionEngine


class ColmapPipeline(ReconstructionEngine):
    """
    COLMAP-based reconstruction pipeline for production.
    Requires COLMAP binary available in PATH (provided by colmap/colmap:latest Docker image).
    """

    def reconstruct(self, input_dir: str, output_dir: str, output_format: str) -> str:
        """
        Pipeline steps:
        1. Feature extraction
        2. Exhaustive feature matching
        3. Sparse reconstruction (mapper)
        4. Image undistortion
        5. Dense reconstruction (patch_match_stereo)
        6. Stereo fusion → point cloud
        7. Mesh generation and format conversion
        """
        os.makedirs(output_dir, exist_ok=True)
        db_path = os.path.join(output_dir, "database.db")
        sparse_dir = os.path.join(output_dir, "sparse")
        dense_dir = os.path.join(output_dir, "dense")

        # Step 1: Feature extraction
        self._run_colmap("feature_extractor",
            "--database_path", db_path,
            "--image_path", input_dir)

        # Step 2: Feature matching
        self._run_colmap("exhaustive_matcher",
            "--database_path", db_path)

        # Step 3: Sparse reconstruction
        os.makedirs(sparse_dir, exist_ok=True)
        self._run_colmap("mapper",
            "--database_path", db_path,
            "--image_path", input_dir,
            "--output_path", sparse_dir)

        # Step 4: Image undistortion
        self._run_colmap("image_undistorter",
            "--image_path", input_dir,
            "--input_path", os.path.join(sparse_dir, "0"),
            "--output_path", dense_dir)

        # Step 5: Dense reconstruction
        self._run_colmap("patch_match_stereo",
            "--workspace_path", dense_dir)

        # Step 6: Stereo fusion
        fused_path = os.path.join(dense_dir, "fused.ply")
        self._run_colmap("stereo_fusion",
            "--workspace_path", dense_dir,
            "--output_path", fused_path)

        # Step 7: Convert to requested format
        model_path = self._convert_format(fused_path, output_dir, output_format)
        return model_path

    def _run_colmap(self, command: str, *args: str):
        """Execute a COLMAP subprocess command."""
        result = subprocess.run(
            ["colmap", command, *args],
            check=True, capture_output=True, text=True
        )
        return result

    def _convert_format(self, ply_path: str, output_dir: str, output_format: str) -> str:
        """Convert PLY to requested output format using trimesh."""
        import trimesh
        mesh = trimesh.load(ply_path)
        ext_map = {"gltf": ".glb", "obj": ".obj", "ply": ".ply"}
        ext = ext_map.get(output_format, ".glb")
        model_path = os.path.join(output_dir, f"model{ext}")
        mesh.export(model_path)
        return model_path
```

### Celery Task — Dispatches to Active Engine

```python
# backend/backend/tasks.py

from celery import Celery
from .reconstruction_engine import get_engine

celery_app = Celery("backend")


@celery_app.task(bind=True)
def run_reconstruction(self, job_id: str, project_id: str, input_dir: str, output_dir: str, output_format: str):
    """
    Execute the reconstruction pipeline using the configured engine.
    Engine selection controlled by RECONSTRUCTION_ENGINE env var:
      - "python" (default): Pure Python pipeline (OpenCV + Open3D + trimesh)
      - "colmap": COLMAP subprocess pipeline
    """
    update_job_status(job_id, "processing")

    try:
        engine = get_engine()
        model_path = engine.reconstruct(input_dir, output_dir, output_format)
        update_job_status(job_id, "completed", model_path=model_path)
    except Exception as e:
        update_job_status(job_id, "failed", error_message=str(e))


def update_job_status(job_id: str, status: str, model_path: str = None, error_message: str = None):
    """Update reconstruction job status in the database."""
    from flask import current_app
    from .db import get_db
    import datetime

    db = get_db()
    updates = {"status": status}
    if status == "processing":
        updates["started_at"] = datetime.datetime.utcnow().isoformat()
    if status == "completed":
        updates["completed_at"] = datetime.datetime.utcnow().isoformat()
        updates["model_path"] = model_path
    if status == "failed":
        updates["completed_at"] = datetime.datetime.utcnow().isoformat()
        updates["error_message"] = error_message

    set_clause = ", ".join(f"{k} = ?" for k in updates)
    values = list(updates.values()) + [job_id]
    db.execute(f"UPDATE reconstruction_jobs SET {set_clause} WHERE id = ?", values)
    db.commit()
```

### Measurement Tool Algorithms

```javascript
// frontend/src/utils/measurements.js

import * as THREE from 'three';

/**
 * Raycast from screen coordinates to find the intersection point on the model.
 * @param {THREE.Vector2} screenPos - Normalized device coordinates (-1 to 1)
 * @param {THREE.Camera} camera - The scene camera
 * @param {THREE.Scene} scene - The scene containing the model
 * @returns {THREE.Vector3 | null} - The intersection point or null
 */
export function raycastToModel(screenPos, camera, scene) {
    const raycaster = new THREE.Raycaster();
    raycaster.setFromCamera(screenPos, camera);

    const intersects = raycaster.intersectObjects(scene.children, true);
    if (intersects.length > 0) {
        return intersects[0].point.clone();
    }
    return null;
}

/**
 * Calculate Euclidean distance between two 3D points.
 * @param {THREE.Vector3} pointA
 * @param {THREE.Vector3} pointB
 * @returns {number} Distance in model units (meters)
 */
export function calculateDistance(pointA, pointB) {
    const dx = pointB.x - pointA.x;
    const dy = pointB.y - pointA.y;
    const dz = pointB.z - pointA.z;
    return Math.sqrt(dx * dx + dy * dy + dz * dz);
}

/**
 * Calculate the angle at point B formed by points A-B-C.
 * Uses the dot product formula: cos(θ) = (BA · BC) / (|BA| * |BC|)
 * @param {THREE.Vector3} pointA
 * @param {THREE.Vector3} pointB - The vertex of the angle
 * @param {THREE.Vector3} pointC
 * @returns {number} Angle in degrees
 */
export function calculateAngle(pointA, pointB, pointC) {
    const vectorBA = new THREE.Vector3().subVectors(pointA, pointB);
    const vectorBC = new THREE.Vector3().subVectors(pointC, pointB);

    const dot = vectorBA.dot(vectorBC);
    const magnitudeProduct = vectorBA.length() * vectorBC.length();

    if (magnitudeProduct === 0) return 0;

    const cosAngle = Math.max(-1, Math.min(1, dot / magnitudeProduct));
    const radians = Math.acos(cosAngle);
    return radians * (180 / Math.PI);
}

/**
 * Calculate the area of a polygon defined by 3 or more coplanar 3D points.
 * Uses the cross-product method (Newell's method for 3D polygons).
 * @param {THREE.Vector3[]} points - Array of 3+ points defining the polygon
 * @returns {number} Area in square model units (square meters)
 */
export function calculatePolygonArea(points) {
    if (points.length < 3) return 0;

    // Use cross-product summation (Newell's method)
    const normal = new THREE.Vector3(0, 0, 0);

    for (let i = 0; i < points.length; i++) {
        const current = points[i];
        const next = points[(i + 1) % points.length];

        normal.x += (current.y - next.y) * (current.z + next.z);
        normal.y += (current.z - next.z) * (current.x + next.x);
        normal.z += (current.x - next.x) * (current.y + next.y);
    }

    return normal.length() / 2;
}

/**
 * Format a measurement value to exactly two decimal places.
 * @param {number} value - The measurement value
 * @param {string} unit - The unit label (e.g., "m", "°", "m²")
 * @returns {string} Formatted measurement string
 */
export function formatMeasurement(value, unit) {
    return `${value.toFixed(2)} ${unit}`;
}
```

---

### Application Factory

```python
# backend/backend/__init__.py

import os
from flask import Flask
from flask_cors import CORS


def create_app(test_config=None):
    app = Flask(__name__, instance_relative_config=True)

    app.config.from_mapping(
        SECRET_KEY="dev",
        DATABASE=os.path.join(app.instance_path, "backend.sqlite"),
        UPLOAD_FOLDER=os.path.join(app.instance_path, "uploads"),
        MODEL_FOLDER=os.path.join(app.instance_path, "models"),
        CELERY_BROKER_URL="redis://localhost:6379/0",
        CELERY_RESULT_BACKEND="redis://localhost:6379/0",
        RECONSTRUCTION_ENGINE=os.environ.get("RECONSTRUCTION_ENGINE", "python"),
    )

    if test_config is None:
        app.config.from_pyfile("config.py", silent=True)
    else:
        app.config.from_mapping(test_config)

    os.makedirs(app.instance_path, exist_ok=True)
    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
    os.makedirs(app.config["MODEL_FOLDER"], exist_ok=True)

    CORS(app)

    from . import db
    db.init_app(app)

    from . import projects
    app.register_blueprint(projects.bp)

    from . import uploads
    app.register_blueprint(uploads.bp)

    from . import reconstructions
    app.register_blueprint(reconstructions.bp)

    from . import models
    app.register_blueprint(models.bp)

    return app
```

---

### Dependencies

#### Backend (setup.py install_requires)

```python
install_requires=[
    "Flask>=3.0",
    "Flask-CORS>=4.0",
    "celery[redis]>=5.3",
    "redis>=5.0",
    # Reconstruction - Python pipeline
    "opencv-python>=4.9",
    "numpy>=1.26",
    "open3d>=0.18",
    "trimesh>=4.0",
]
```

#### Frontend (package.json)

```json
{
  "dependencies": {
    "three": "^0.160.0",
    "@react-three/fiber": "^8.15.0",
    "@react-three/drei": "^9.88.0",
    "react": "^18.2.0",
    "react-dom": "^18.2.0"
  },
  "devDependencies": {
    "vite": "^5.0.0",
    "@vitejs/plugin-react": "^4.2.0"
  }
}
```

---

### Docker Compose Configuration

#### Development (docker-compose.yml)

Uses the Python pipeline — no COLMAP binary needed.

```yaml
# docker-compose.yml
version: "3.8"

services:
  backend:
    build: ./backend
    ports:
      - "${BACKEND_PORT:-5000}:5000"
    environment:
      - FLASK_ENV=development
      - CELERY_BROKER_URL=redis://redis:6379/0
      - DATABASE_URL=sqlite:///instance/backend.sqlite
      - RECONSTRUCTION_ENGINE=python
    volumes:
      - uploads:/app/instance/uploads
      - models:/app/instance/models
    depends_on:
      - redis

  frontend:
    build: ./frontend
    ports:
      - "${FRONTEND_PORT:-3000}:3000"
    environment:
      - VITE_API_URL=http://localhost:${BACKEND_PORT:-5000}/api/v1

  redis:
    image: redis:7-alpine
    ports:
      - "6379:6379"

  celery_worker:
    build: ./backend
    command: celery -A backend.tasks worker --loglevel=info
    environment:
      - CELERY_BROKER_URL=redis://redis:6379/0
      - RECONSTRUCTION_ENGINE=python
    volumes:
      - uploads:/app/instance/uploads
      - models:/app/instance/models
    depends_on:
      - redis
      - backend

volumes:
  uploads:
  models:
```

#### Production (docker-compose.prod.yml)

Uses COLMAP inside the worker container for higher accuracy.

```yaml
# docker-compose.prod.yml
version: "3.8"

services:
  backend:
    build: ./backend
    ports:
      - "${BACKEND_PORT:-5000}:5000"
    environment:
      - FLASK_ENV=production
      - CELERY_BROKER_URL=redis://redis:6379/0
      - DATABASE_URL=sqlite:///instance/backend.sqlite
      - RECONSTRUCTION_ENGINE=colmap
    volumes:
      - uploads:/app/instance/uploads
      - models:/app/instance/models
    depends_on:
      - redis

  frontend:
    build: ./frontend
    ports:
      - "${FRONTEND_PORT:-3000}:3000"
    environment:
      - VITE_API_URL=http://localhost:${BACKEND_PORT:-5000}/api/v1

  redis:
    image: redis:7-alpine
    ports:
      - "6379:6379"

  celery_worker:
    build:
      context: ./backend
      dockerfile: Dockerfile.prod
    command: celery -A backend.tasks worker --loglevel=info
    environment:
      - CELERY_BROKER_URL=redis://redis:6379/0
      - RECONSTRUCTION_ENGINE=colmap
    volumes:
      - uploads:/app/instance/uploads
      - models:/app/instance/models
    depends_on:
      - redis
      - backend

volumes:
  uploads:
  models:
```

#### Production Celery Worker Dockerfile

```dockerfile
# backend/Dockerfile.prod
FROM colmap/colmap:latest

# Install Python dependencies on top of COLMAP image
RUN apt-get update && apt-get install -y python3-pip && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY . .
RUN pip3 install --no-cache-dir -e .

CMD ["celery", "-A", "backend.tasks", "worker", "--loglevel=info"]
```

---

## Error Handling

| Layer | Strategy |
|-------|----------|
| API Input | Validate request params; return 400 with descriptive error |
| File Upload | Validate format and size before storage; reject early |
| Reconstruction (Python) | Catch OpenCV/Open3D exceptions; record in DB; return via status endpoint |
| Reconstruction (COLMAP) | Catch subprocess errors; record stderr in DB; return via status endpoint |
| Engine Dispatch | Invalid RECONSTRUCTION_ENGINE value falls back to "python" |
| Model Serving | Check job status before serving; return 409 if not ready |
| Internal | Catch unhandled exceptions; return 500 with generic message; log details |

---

## Testing Strategy

- **Unit Tests**: Example-based tests for specific behaviors (model loading, UI interactions, error handling paths)
- **Property-Based Tests**: Universal property tests for file validation, measurement calculations, CRUD round-trips, and API response consistency (minimum 100 iterations per property)
- **Integration Tests**: Tests verifying reconstruction pipeline execution (Python pipeline with sample images), Celery task execution, and Docker Compose service connectivity
- **Smoke Tests**: Verify CORS headers, Redis connection, default port configuration, engine dispatch

---

## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system—essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.*

### Property 1: Upload format validation

*For any* file submitted to the Upload_Manager, the file SHALL be accepted if and only if its extension is one of {jpeg, jpg, png, tiff, tif, mp4, mov}, and rejected with an error message otherwise.

**Validates: Requirements 1.1, 1.2, 1.5**

### Property 2: Upload size validation

*For any* file submitted to the Upload_Manager, the file SHALL be accepted if and only if its size is less than or equal to 500 MB, and rejected with an error specifying the size limit otherwise.

**Validates: Requirements 1.3, 1.6**

### Property 3: Upload storage round-trip

*For any* valid file uploaded to a Project, storing the file and then retrieving it by the returned file identifier SHALL yield the same file content, and the file SHALL appear in the Project's file listing.

**Validates: Requirements 1.4, 1.7**

### Property 4: Project CRUD round-trip

*For any* project created with a given name and description, retrieving that project by its ID SHALL return the same name and description, and the project SHALL appear in the project listing.

**Validates: Requirements 2.1, 2.2, 2.3**

### Property 5: Project deletion removes all associated data

*For any* project that is deleted, the project record, all associated file records, and all stored files SHALL no longer be retrievable after deletion.

**Validates: Requirements 2.4**

### Property 6: Reconstruction job status consistency

*For any* reconstruction job, querying its status SHALL return the current status along with start_time and completion_time (when the job has reached those stages), and the status SHALL be one of {pending, processing, completed, failed}.

**Validates: Requirements 3.3, 3.6**

### Property 7: Model availability depends on job completion

*For any* reconstruction job that is NOT in "completed" status, requesting the model file SHALL return an error response indicating the model is not available.

**Validates: Requirements 4.2**

### Property 8: Model content-type correctness

*For any* completed model file served by the Backend_Service, the response content-type header SHALL match the model's format (model/gltf-binary for glTF, application/octet-stream for OBJ, application/octet-stream for PLY).

**Validates: Requirements 4.1**

### Property 9: Euclidean distance correctness

*For any* two 3D points (x₁,y₁,z₁) and (x₂,y₂,z₂), the distance Measurement_Tool SHALL return √((x₂-x₁)² + (y₂-y₁)² + (z₂-z₁)²), formatted to two decimal places.

**Validates: Requirements 6.1, 6.6**

### Property 10: Angle calculation correctness

*For any* three non-collinear 3D points A, B, C, the angle Measurement_Tool SHALL return the angle at vertex B computed as arccos((BA·BC) / (|BA|×|BC|)) converted to degrees, formatted to two decimal places.

**Validates: Requirements 6.2, 6.6**

### Property 11: Polygon area correctness

*For any* set of 3 or more coplanar 3D points, the area Measurement_Tool SHALL return the polygon area computed via the cross-product summation method (Newell's method), formatted to two decimal places.

**Validates: Requirements 6.3, 6.6**

### Property 12: Measurement clear resets state

*For any* set of active measurements in the Measurement_Tool, invoking the clear operation SHALL result in zero measurements and zero visual indicators remaining.

**Validates: Requirements 6.5**

### Property 13: API response envelope consistency

*For any* request to any Backend_Service endpoint, the response SHALL be valid JSON containing exactly the fields: status, data, and error.

**Validates: Requirements 7.2**

### Property 14: Invalid request parameters return 400

*For any* Backend_Service endpoint that requires parameters, sending a request with missing or invalid required parameters SHALL return HTTP status 400 with a descriptive error message.

**Validates: Requirements 7.4**

### Property 15: Job submission is non-blocking

*For any* reconstruction job submitted to the Backend_Service, the API SHALL return immediately (within 1 second) with a job identifier, regardless of reconstruction duration.

**Validates: Requirements 8.2**
