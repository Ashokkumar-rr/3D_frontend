# Implementation Plan: 3D Build View

## Overview

This plan implements a full-stack 3D reconstruction and visualization system. The backend is a Flask microservice with Celery async processing and a **hybrid reconstruction approach**: a pure Python pipeline (OpenCV + Open3D + trimesh) for development/MVP, and a COLMAP subprocess pipeline for production-grade accuracy. The frontend is a React + Three.js application. Tasks are ordered so each step builds on the previous, with no orphaned code.

## Tasks

- [x] 1. Backend project scaffolding
  - [x] 1.1 Create backend project structure and Flask application factory
    - Create `backend/backend/__init__.py` with `create_app()` function
    - Create `backend/backend/config.py` with dev/test/prod configuration classes
    - Add `RECONSTRUCTION_ENGINE` config from env var (default: "python")
    - Create `backend/setup.py` with install_requires (Flask, Flask-CORS, Celery, Redis, opencv-python, numpy, open3d, trimesh)
    - Create `backend/.gitignore`
    - _Requirements: 10.1, 10.2, 10.6_

  - [x] 1.2 Set up database schema and initialization
    - Create `backend/backend/schema.sql` with projects, files, and reconstruction_jobs tables
    - Create `backend/backend/db.py` with init_db, get_db, close_db functions and CLI command
    - Register db teardown and CLI with the app factory
    - _Requirements: 10.3, 10.4_

  - [x] 1.3 Create data models and validation utilities
    - Create `backend/backend/data_models.py` with dataclasses (Project, FileRecord, ReconstructionJob) and enums (JobStatus, FileFormat, ModelFormat)
    - Create `backend/backend/validation.py` with `validate_file()` function supporting format and size checks
    - _Requirements: 1.1, 1.2, 1.3, 10.1_

  - [x] 1.4 Set up test infrastructure
    - Create `backend/tests/conftest.py` with app fixture, test client, and temp database
    - Create `backend/tests/__init__.py`
    - _Requirements: 10.5_

- [x] 2. Backend API — File Upload
  - [x] 2.1 Implement upload blueprint
    - Create `backend/backend/uploads.py` blueprint with routes:
      - `POST /api/v1/projects/<id>/upload` — multipart file upload with validation
      - `GET /api/v1/projects/<id>/files` — list project files
      - `DELETE /api/v1/files/<id>` — delete a file
    - Store files on local filesystem under instance/uploads
    - Return standard JSON response envelope
    - _Requirements: 1.1, 1.2, 1.3, 1.4, 1.5, 1.6, 1.7, 7.1, 7.2_

  - [x] 2.2 Write property test for upload format validation
    - **Property 1: Upload format validation**
    - Generate random filenames with random extensions; verify accepted iff extension ∈ {jpeg, jpg, png, tiff, tif, mp4, mov}
    - **Validates: Requirements 1.1, 1.2, 1.5**

  - [x] 2.3 Write property test for upload size validation
    - **Property 2: Upload size validation**
    - Generate random file sizes; verify accepted iff size ≤ 500 MB
    - **Validates: Requirements 1.3, 1.6**

  - [x] 2.4 Write unit tests for upload endpoint
    - Test successful upload of valid image and video files
    - Test rejection of unsupported formats
    - Test rejection of oversized files
    - Test file listing for a project
    - _Requirements: 1.1, 1.2, 1.3, 1.5, 1.6_

- [x] 3. Backend API — Project Management
  - [x] 3.1 Implement projects blueprint
    - Create `backend/backend/projects.py` blueprint with routes:
      - `POST /api/v1/projects` — create project
      - `GET /api/v1/projects` — list projects
      - `GET /api/v1/projects/<id>` — get project detail (includes files, reconstruction status)
      - `DELETE /api/v1/projects/<id>` — delete project + cascade files
    - _Requirements: 2.1, 2.2, 2.3, 2.4, 7.1, 7.2_

  - [x] 3.2 Write property test for project CRUD round-trip
    - **Property 4: Project CRUD round-trip**
    - Create projects with random valid names/descriptions; verify retrieve returns same data and project appears in listing
    - **Validates: Requirements 2.1, 2.2, 2.3**

  - [x] 3.3 Write property test for project deletion cascade
    - **Property 5: Project deletion removes all associated data**
    - Create project with files, delete project, verify all records and files removed
    - **Validates: Requirements 2.4**

  - [x] 3.4 Write unit tests for project endpoints
    - Test create, list, get, and delete operations
    - Test 404 on non-existent project
    - Test cascade deletion of files
    - _Requirements: 2.1, 2.2, 2.3, 2.4_

- [x] 4. Checkpoint — Backend core APIs
  - Ensure all tests pass, ask the user if questions arise.

- [x] 5. Backend — Reconstruction Pipeline (Hybrid Approach)
  - [x] 5.1 Implement reconstructions blueprint
    - Create `backend/backend/reconstructions.py` blueprint with routes:
      - `POST /api/v1/reconstructions` — create job, submit to Celery task queue
      - `GET /api/v1/reconstructions/<id>/status` — return job status, start_time, completion_time
    - _Requirements: 3.1, 3.3, 3.6, 7.1, 7.2, 8.2_

  - [x] 5.2 Create reconstruction engine abstraction
    - Create `backend/backend/reconstruction_engine.py` with:
      - `ReconstructionEngine` ABC defining `reconstruct(input_dir, output_dir, output_format) -> str`
      - `get_engine()` factory function that reads `RECONSTRUCTION_ENGINE` env var
      - Returns `PythonPipeline` for "python" (default), `ColmapPipeline` for "colmap"
    - _Requirements: 3.2_

  - [x] 5.3 Implement Python pipeline (development/MVP engine)
    - Create `backend/backend/python_pipeline.py` implementing `ReconstructionEngine`:
      - `_load_images()` — load all images from input directory
      - `_extract_features()` — SIFT feature extraction via OpenCV
      - `_match_features()` — FLANN-based matching with Lowe's ratio test
      - `_estimate_poses()` — Essential matrix decomposition for camera poses
      - `_triangulate()` — 3D point triangulation from matched features
      - `_reconstruct_surface()` — Poisson surface reconstruction via Open3D
      - `_export_mesh()` — mesh export in glTF/OBJ/PLY via trimesh
    - Dependencies: opencv-python, numpy, open3d, trimesh
    - _Requirements: 3.2, 3.4, 3.7_

  - [x] 5.4 Implement COLMAP pipeline (production engine)
    - Create `backend/backend/colmap_pipeline.py` implementing `ReconstructionEngine`:
      - `_run_colmap()` — subprocess runner for COLMAP commands
      - `reconstruct()` pipeline: feature_extractor → exhaustive_matcher → mapper → image_undistorter → patch_match_stereo → stereo_fusion
      - `_convert_format()` — PLY to requested format via trimesh
    - Requires COLMAP binary in PATH (provided by colmap/colmap:latest Docker image)
    - _Requirements: 3.2, 3.4, 3.7_

  - [x] 5.5 Update Celery task to use engine dispatch
    - Create `backend/backend/tasks.py` with `run_reconstruction` Celery task
    - Call `get_engine().reconstruct()` instead of hardcoding COLMAP
    - Handle engine exceptions, update job status in DB (processing → completed/failed)
    - Implement `update_job_status()` helper for database updates
    - _Requirements: 3.2, 3.4, 3.5, 8.1_

  - [x] 5.6 Write property test for job status consistency
    - **Property 6: Reconstruction job status consistency**
    - Create jobs; verify status is always one of {pending, processing, completed, failed} and timestamps are present when applicable
    - **Validates: Requirements 3.3, 3.6**

  - [x] 5.7 Write property test for non-blocking job submission
    - **Property 15: Job submission is non-blocking**
    - Submit reconstruction jobs; verify API returns within 1 second with job identifier
    - **Validates: Requirements 8.2**

  - [x] 5.8 Write unit tests for reconstruction endpoints and engine dispatch
    - Test job creation returns 202 with job_id
    - Test status polling returns correct status values
    - Test failed reconstruction stores error details
    - Test `get_engine()` returns correct engine based on env var
    - Test Python pipeline raises appropriate errors on insufficient images
    - _Requirements: 3.1, 3.3, 3.5, 3.6_

- [x] 6. Backend API — Model Serving
  - [x] 6.1 Implement models blueprint
    - Create `backend/backend/models.py` blueprint with routes:
      - `GET /api/v1/models/<id>` — serve model file with correct content-type
    - Check job completion status before serving; return 409 if not ready
    - Support range requests for progressive loading
    - _Requirements: 4.1, 4.2, 4.3, 7.1_

  - [x] 6.2 Write property test for model availability depends on job completion
    - **Property 7: Model availability depends on job completion**
    - Request models for jobs not in "completed" status; verify error response
    - **Validates: Requirements 4.2**

  - [x] 6.3 Write property test for model content-type correctness
    - **Property 8: Model content-type correctness**
    - Serve models of each format; verify content-type header matches format
    - **Validates: Requirements 4.1**

  - [x] 6.4 Write unit tests for model serving
    - Test serving a completed model returns binary with correct headers
    - Test requesting model for incomplete job returns 409
    - Test range request support
    - _Requirements: 4.1, 4.2, 4.3_

- [x] 7. Backend API — Response envelope and error handling
  - [x] 7.1 Implement global error handlers and CORS
    - Add error handlers to app factory for 400, 404, 409, 500
    - Ensure all responses follow `{ status, data, error }` envelope
    - Configure CORS for frontend origin
    - _Requirements: 7.2, 7.3, 7.4, 7.5_

  - [x] 7.2 Write property test for API response envelope consistency
    - **Property 13: API response envelope consistency**
    - Make requests to all endpoints; verify every response has status, data, and error fields
    - **Validates: Requirements 7.2**

  - [x] 7.3 Write property test for invalid request parameters
    - **Property 14: Invalid request parameters return 400**
    - Send requests with missing/invalid required params; verify HTTP 400 with descriptive error
    - **Validates: Requirements 7.4**

- [x] 8. Checkpoint — Backend complete
  - Ensure all tests pass, ask the user if questions arise.

- [x] 9. Frontend project scaffolding
  - [x] 9.1 Initialize React project with Vite and install dependencies
    - Run Vite React template setup in `frontend/`
    - Install dependencies: three, @react-three/fiber, @react-three/drei
    - Configure Vite proxy for backend API
    - Create `.env.example` with `VITE_API_URL`
    - _Requirements: 9.1, 9.2, 9.4_

  - [x] 9.2 Create API service layer
    - Create `frontend/src/services/api.js` with functions for all backend endpoints
    - Implement status polling with 5-second interval for reconstruction jobs
    - Handle error responses and parse response envelope
    - _Requirements: 9.3, 8.3, 8.4_

- [x] 10. Frontend — Upload UI component
  - [x] 10.1 Implement UploadPanel component
    - Create `frontend/src/components/UploadPanel.jsx`
    - Support drag-and-drop and file picker for image/video files
    - Show upload progress, success/error states
    - Integrate with `POST /api/v1/projects/<id>/upload`
    - _Requirements: 1.1, 1.2, 1.3, 9.3_

  - [x] 10.2 Implement ProjectList component
    - Create `frontend/src/components/ProjectList.jsx`
    - Display all projects with status indicators
    - Support create and delete project actions
    - _Requirements: 2.1, 2.2, 2.3, 2.4, 9.3_

- [x] 11. Frontend — 3D Model Viewer
  - [x] 11.1 Implement ModelViewer component
    - Create `frontend/src/components/ModelViewer.jsx`
    - Load and render glTF/OBJ/PLY models using Three.js loaders
    - Add orbit controls (rotate, pan, zoom)
    - Show loading progress indicator and error state with retry
    - _Requirements: 5.1, 5.2, 5.3, 5.4, 5.5_

  - [x] 11.2 Create model loader utilities
    - Create `frontend/src/utils/loaders.js`
    - Implement loader selection based on model format
    - Handle progressive loading with range requests
    - _Requirements: 5.5, 4.3_

- [x] 12. Frontend — Measurement Tools
  - [x] 12.1 Implement measurement utility functions
    - Create `frontend/src/utils/measurements.js`
    - Implement `raycastToModel`, `calculateDistance`, `calculateAngle`, `calculatePolygonArea`, `formatMeasurement`
    - _Requirements: 6.1, 6.2, 6.3, 6.6_

  - [x] 12.2 Implement MeasurementTools component
    - Create `frontend/src/components/MeasurementTools.jsx`
    - Add tool mode selection (distance, angle, area)
    - Handle point selection via raycasting on model surface
    - Render visual indicators (lines, arcs, shaded regions) as Three.js overlays
    - Display measurement labels with two decimal precision
    - Implement clear measurements action
    - _Requirements: 6.1, 6.2, 6.3, 6.4, 6.5, 6.6_

  - [x] 12.3 Write property test for Euclidean distance correctness
    - **Property 9: Euclidean distance correctness**
    - Generate random 3D point pairs; verify distance equals √((x₂-x₁)² + (y₂-y₁)² + (z₂-z₁)²) to 2 decimal places
    - **Validates: Requirements 6.1, 6.6**

  - [x] 12.4 Write property test for angle calculation correctness
    - **Property 10: Angle calculation correctness**
    - Generate random non-collinear 3D point triples; verify angle at vertex B equals arccos((BA·BC)/(|BA|×|BC|)) in degrees
    - **Validates: Requirements 6.2, 6.6**

  - [x] 12.5 Write property test for polygon area correctness
    - **Property 11: Polygon area correctness**
    - Generate random coplanar polygon vertices (3+); verify area equals Newell's method result
    - **Validates: Requirements 6.3, 6.6**

  - [x] 12.6 Write property test for measurement clear resets state
    - **Property 12: Measurement clear resets state**
    - Add random measurements then clear; verify zero measurements and zero visual indicators remain
    - **Validates: Requirements 6.5**

- [x] 13. Frontend — App integration and wiring
  - [x] 13.1 Wire App.jsx with routing and state management
    - Create `frontend/src/App.jsx` with main layout
    - Integrate ProjectList, UploadPanel, ModelViewer, and MeasurementTools
    - Implement reconstruction status polling and auto-load model on completion
    - _Requirements: 8.3, 8.4, 9.1, 9.3_

- [x] 14. Checkpoint — Frontend complete
  - Ensure all tests pass, ask the user if questions arise.

- [x] 15. Docker configuration
  - [x] 15.1 Create backend Dockerfile (development)
    - Create `backend/Dockerfile` with Python base image
    - Install all Python dependencies (including opencv-python, numpy, open3d, trimesh)
    - Set `RECONSTRUCTION_ENGINE=python` as default
    - _Requirements: 11.1_

  - [x] 15.2 Create backend Dockerfile.prod (production with COLMAP)
    - Create `backend/Dockerfile.prod` based on `colmap/colmap:latest`
    - Install Python 3 and pip on top of COLMAP image
    - Install all backend dependencies
    - Set `RECONSTRUCTION_ENGINE=colmap` as default
    - _Requirements: 11.1_

  - [x] 15.3 Create frontend Dockerfile
    - Create `frontend/Dockerfile` with Node base image, build step, and static file serving
    - _Requirements: 11.2_

  - [x] 15.4 Create docker-compose.yml (development)
    - Define services: backend, frontend, redis, celery_worker
    - Set `RECONSTRUCTION_ENGINE=python` for backend and celery_worker
    - celery_worker uses `backend/Dockerfile` (Python pipeline, no COLMAP needed)
    - Configure volumes for uploads and models persistence
    - Set port mappings (5000, 3000)
    - Wire service dependencies
    - _Requirements: 11.3, 11.4, 11.5_

  - [x] 15.5 Create docker-compose.prod.yml (production)
    - Define services: backend, frontend, redis, celery_worker
    - Set `RECONSTRUCTION_ENGINE=colmap` for backend and celery_worker
    - celery_worker uses `backend/Dockerfile.prod` (COLMAP-based image)
    - Configure volumes for uploads and models persistence
    - Set port mappings (5000, 3000)
    - Wire service dependencies
    - _Requirements: 11.3, 11.4, 11.5_

- [x] 16. Upload storage round-trip property test
  - [x] 16.1 Write property test for upload storage round-trip
    - **Property 3: Upload storage round-trip**
    - Upload valid files then retrieve by ID; verify content matches and file appears in project listing
    - **Validates: Requirements 1.4, 1.7**

- [x] 17. Final checkpoint
  - Ensure all tests pass, ask the user if questions arise.

## Notes

- Tasks marked with `*` are optional and can be skipped for faster MVP
- Each task references specific requirements for traceability
- Checkpoints ensure incremental validation
- Property tests validate universal correctness properties from the design document
- Unit tests validate specific examples and edge cases
- Backend uses Python (Flask, Celery, SQLite); Frontend uses JavaScript (React, Three.js, Vite)
- **Hybrid reconstruction**: `RECONSTRUCTION_ENGINE` env var switches between "python" (dev) and "colmap" (prod)
- Python pipeline requires: opencv-python, numpy, open3d, trimesh (no external binaries)
- COLMAP pipeline requires: COLMAP binary in PATH (provided by `colmap/colmap:latest` Docker image)
- Two Docker Compose files: `docker-compose.yml` (dev, Python engine) and `docker-compose.prod.yml` (prod, COLMAP engine)

## Task Dependency Graph

```json
{
  "waves": [
    { "id": 0, "tasks": ["1.1"] },
    { "id": 1, "tasks": ["1.2", "1.3"] },
    { "id": 2, "tasks": ["1.4", "9.1"] },
    { "id": 3, "tasks": ["2.1", "3.1", "9.2"] },
    { "id": 4, "tasks": ["2.2", "2.3", "2.4", "3.2", "3.3", "3.4", "5.1", "10.1", "10.2"] },
    { "id": 5, "tasks": ["5.2", "5.3", "5.4"] },
    { "id": 6, "tasks": ["5.5", "5.6", "5.7", "5.8", "6.1", "7.1"] },
    { "id": 7, "tasks": ["6.2", "6.3", "6.4", "7.2", "7.3", "11.1", "11.2", "12.1"] },
    { "id": 8, "tasks": ["12.2", "12.3", "12.4", "12.5"] },
    { "id": 9, "tasks": ["12.6", "13.1", "16.1"] },
    { "id": 10, "tasks": ["15.1", "15.2", "15.3"] },
    { "id": 11, "tasks": ["15.4", "15.5"] }
  ]
}
```
