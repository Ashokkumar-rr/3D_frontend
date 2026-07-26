# Requirements Document

## Introduction

The 3D Build View application enables Structural Engineers to upload construction site photos and videos, reconstruct 3D models via photogrammetry, and interact with those models using measurement tools. The system uses a microservices architecture with a React frontend for 3D visualization and a Flask backend for API services, file management, and reconstruction job orchestration.

## Glossary

- **Backend_Service**: The Python Flask microservice responsible for REST API endpoints, file storage, reconstruction job management, and serving 3D model data.
- **Frontend_App**: The React application providing the user interface for photo/video upload, 3D model viewing via Three.js, and measurement tool interaction.
- **Reconstruction_Pipeline**: The photogrammetry processing pipeline using COLMAP or OpenSfM to generate 3D models from uploaded imagery.
- **Task_Queue**: The Celery worker system backed by Redis that processes reconstruction jobs asynchronously.
- **Upload_Manager**: The component within Backend_Service responsible for receiving, validating, and storing uploaded photo and video files.
- **Model_Viewer**: The Three.js-based component within Frontend_App that renders and allows interaction with reconstructed 3D models.
- **Measurement_Tool**: The overlay tools within Model_Viewer that allow distance, angle, and area measurements on the 3D model surface.
- **Project**: A logical grouping of uploaded media files and their associated reconstruction job and output 3D model.
- **Structural_Engineer**: The primary user role interacting with the system to upload imagery, trigger reconstructions, and perform measurements.

## Requirements

### Requirement 1: Photo and Video Upload

**User Story:** As a Structural_Engineer, I want to upload construction site photos and videos, so that the system can reconstruct a 3D model from them.

#### Acceptance Criteria

1. WHEN a Structural_Engineer submits one or more image files, THE Upload_Manager SHALL accept files in JPEG, PNG, and TIFF formats.
2. WHEN a Structural_Engineer submits one or more video files, THE Upload_Manager SHALL accept files in MP4 and MOV formats.
3. WHEN files are uploaded, THE Upload_Manager SHALL validate that each file does not exceed 500 MB in size.
4. WHEN a valid file is received, THE Upload_Manager SHALL store the file on the local filesystem and return a unique file identifier.
5. WHEN an upload contains an unsupported file format, THE Upload_Manager SHALL reject the file and return an error message specifying the supported formats.
6. WHEN an upload exceeds the maximum file size, THE Upload_Manager SHALL reject the file and return an error message specifying the size limit.
7. WHEN files are uploaded successfully, THE Backend_Service SHALL associate the files with the specified Project.

### Requirement 2: Project Management

**User Story:** As a Structural_Engineer, I want to create and manage projects, so that I can organize my uploads and reconstructions by site or structure.

#### Acceptance Criteria

1. WHEN a Structural_Engineer creates a new project, THE Backend_Service SHALL store the project name, description, and creation timestamp in the database.
2. WHEN a Structural_Engineer requests the project list, THE Backend_Service SHALL return all projects belonging to that user with their current status.
3. WHEN a Structural_Engineer requests a specific project, THE Backend_Service SHALL return the project details including associated files and reconstruction status.
4. WHEN a Structural_Engineer deletes a project, THE Backend_Service SHALL remove the project record, associated file records, and stored files from the filesystem.

### Requirement 3: 3D Reconstruction Job Management

**User Story:** As a Structural_Engineer, I want to trigger 3D reconstruction from my uploaded photos, so that I can obtain a 3D model of the construction site.

#### Acceptance Criteria

1. WHEN a Structural_Engineer initiates a reconstruction for a Project, THE Backend_Service SHALL create a reconstruction job and submit the job to the Task_Queue.
2. WHEN the Task_Queue receives a reconstruction job, THE Reconstruction_Pipeline SHALL invoke COLMAP or OpenSfM as a subprocess to perform Structure-from-Motion on the uploaded images.
3. WHILE a reconstruction job is processing, THE Backend_Service SHALL report the job status as "processing" when queried.
4. WHEN the Reconstruction_Pipeline completes successfully, THE Backend_Service SHALL store the output 3D model in glTF format and update the job status to "completed".
5. IF the Reconstruction_Pipeline fails during processing, THEN THE Backend_Service SHALL update the job status to "failed" and store the error details.
6. WHEN a Structural_Engineer queries reconstruction status, THE Backend_Service SHALL return the current status, start time, and completion time if available.
7. THE Reconstruction_Pipeline SHALL output models in at least one of the following formats: OBJ, PLY, or glTF.

### Requirement 4: 3D Model Serving

**User Story:** As a Structural_Engineer, I want to retrieve my reconstructed 3D models via API, so that the frontend can load and display them.

#### Acceptance Criteria

1. WHEN a Structural_Engineer requests a completed 3D model, THE Backend_Service SHALL serve the model file via a REST endpoint with appropriate content-type headers.
2. WHEN a model file is requested for an incomplete or failed reconstruction, THE Backend_Service SHALL return an error response indicating the model is not available.
3. THE Backend_Service SHALL serve model files with support for range requests to enable progressive loading in the Frontend_App.

### Requirement 5: Interactive 3D Viewer

**User Story:** As a Structural_Engineer, I want to view the reconstructed 3D model in an interactive viewer, so that I can inspect the structure from different angles.

#### Acceptance Criteria

1. WHEN a completed model is loaded, THE Model_Viewer SHALL render the 3D model using Three.js with orbit controls for rotation, pan, and zoom.
2. WHILE a model is displayed, THE Model_Viewer SHALL maintain a minimum frame rate of 30 frames per second for models under 5 million polygons.
3. WHEN a model is loading, THE Frontend_App SHALL display a progress indicator showing the percentage of data loaded.
4. WHEN the model fails to load, THE Frontend_App SHALL display an error message with a retry option.
5. THE Model_Viewer SHALL support rendering of glTF, OBJ, and PLY model formats.

### Requirement 6: Measurement Tools

**User Story:** As a Structural_Engineer, I want to measure distances, angles, and areas on the 3D model, so that I can assess structural dimensions without visiting the site.

#### Acceptance Criteria

1. WHEN a Structural_Engineer activates the distance Measurement_Tool and selects two points on the model surface, THE Measurement_Tool SHALL display the Euclidean distance between those points in meters.
2. WHEN a Structural_Engineer activates the angle Measurement_Tool and selects three points on the model surface, THE Measurement_Tool SHALL display the angle formed at the middle point in degrees.
3. WHEN a Structural_Engineer activates the area Measurement_Tool and selects three or more points on the model surface, THE Measurement_Tool SHALL calculate and display the area of the polygon formed by those points in square meters.
4. WHILE a measurement is active, THE Measurement_Tool SHALL display visual indicators (lines, arcs, or shaded regions) on the model overlay.
5. WHEN a Structural_Engineer clears measurements, THE Measurement_Tool SHALL remove all visual indicators and measurement labels from the model overlay.
6. THE Measurement_Tool SHALL display measurement values with precision to two decimal places.

### Requirement 7: REST API Communication

**User Story:** As a Structural_Engineer, I want the frontend and backend to communicate via a well-defined REST API, so that the services remain decoupled and independently deployable.

#### Acceptance Criteria

1. THE Backend_Service SHALL expose all endpoints under a versioned API path prefix (e.g., /api/v1/).
2. THE Backend_Service SHALL return responses in JSON format with consistent structure including status, data, and error fields.
3. WHEN the Frontend_App makes a cross-origin request, THE Backend_Service SHALL include appropriate CORS headers to allow requests from the Frontend_App origin.
4. IF the Backend_Service receives a request with invalid or missing required parameters, THEN THE Backend_Service SHALL return a 400 status code with a descriptive error message.
5. IF the Backend_Service encounters an internal error, THEN THE Backend_Service SHALL return a 500 status code with a generic error message and log the detailed error internally.

### Requirement 8: Asynchronous Job Processing

**User Story:** As a Structural_Engineer, I want reconstruction jobs to run in the background, so that I can continue using the application while processing completes.

#### Acceptance Criteria

1. THE Task_Queue SHALL process reconstruction jobs asynchronously using Celery workers backed by Redis as the message broker.
2. WHEN a job is submitted to the Task_Queue, THE Backend_Service SHALL return immediately with a job identifier for status polling.
3. WHILE the Task_Queue is processing a job, THE Frontend_App SHALL poll the Backend_Service for status updates at an interval of 5 seconds.
4. WHEN the Frontend_App detects a completed job via polling, THE Frontend_App SHALL notify the Structural_Engineer and enable the model viewer.

### Requirement 9: Frontend Project Structure

**User Story:** As a developer, I want the frontend to be a standalone React project, so that it can be developed, tested, and deployed independently from the backend.

#### Acceptance Criteria

1. THE Frontend_App SHALL be structured as a standalone React project with its own package.json, build scripts, and development server.
2. THE Frontend_App SHALL use Three.js as the 3D rendering library.
3. THE Frontend_App SHALL communicate with the Backend_Service exclusively through REST API calls.
4. THE Frontend_App SHALL support configuration of the Backend_Service URL via environment variables.

### Requirement 10: Backend Project Structure

**User Story:** As a developer, I want the backend to follow Flask application conventions, so that the codebase remains maintainable and testable.

#### Acceptance Criteria

1. THE Backend_Service SHALL use the Flask application factory pattern with a create_app() function in the package __init__.py.
2. THE Backend_Service SHALL organize endpoints into Flask Blueprints grouped by domain (uploads, projects, reconstructions, models).
3. THE Backend_Service SHALL store database schema in .sql files within the application package.
4. THE Backend_Service SHALL use SQLite as the database for local development.
5. THE Backend_Service SHALL place all tests in a top-level tests/ directory with a conftest.py for shared fixtures.
6. THE Backend_Service SHALL declare dependencies in setup.py using install_requires.

### Requirement 11: Local Development and Containerization

**User Story:** As a developer, I want to run the system locally for development and package it in Docker containers for deployment, so that the environment is reproducible.

#### Acceptance Criteria

1. THE Backend_Service SHALL provide a Docker configuration file that builds the Flask application with all dependencies.
2. THE Frontend_App SHALL provide a Docker configuration file that builds and serves the React application.
3. THE system SHALL provide a Docker Compose configuration that starts the Backend_Service, Frontend_App, Redis, and Celery worker as connected services.
4. WHILE running in local development mode, THE Backend_Service SHALL serve on a configurable port defaulting to 5000.
5. WHILE running in local development mode, THE Frontend_App SHALL serve on a configurable port defaulting to 3000.
