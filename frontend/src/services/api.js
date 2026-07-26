/**
 * API service layer for communicating with the 3D Build View backend.
 * All backend communication goes through this module.
 *
 * Base URL is configured via VITE_API_URL environment variable,
 * defaulting to '/api/v1' when proxied through Vite dev server.
 */

const BASE_URL = import.meta.env.VITE_API_URL || '/api/v1';

/**
 * Parse the standard response envelope from the backend.
 * Expected format: { status: "success"|"error", data: ..., error: ... }
 *
 * @param {Response} response - The fetch Response object
 * @returns {Promise<any>} The data field from a successful response
 * @throws {Error} When the response status is "error" or HTTP status indicates failure
 */
async function parseResponse(response) {
  let body;
  try {
    body = await response.json();
  } catch {
    throw new Error(`Server returned non-JSON response (HTTP ${response.status})`);
  }

  if (body.status === 'error') {
    const message = body.error?.message || body.error || 'Unknown server error';
    const error = new Error(message);
    error.code = body.error?.code || 'UNKNOWN_ERROR';
    error.httpStatus = response.status;
    throw error;
  }

  if (!response.ok) {
    throw new Error(`HTTP ${response.status}: ${response.statusText}`);
  }

  return body.data;
}

// ─── Projects ────────────────────────────────────────────────────────────────

/**
 * Create a new project.
 * @param {string} name - Project name
 * @param {string} [description] - Optional project description
 * @returns {Promise<{id: string, name: string, description: string, created_at: string}>}
 */
export async function createProject(name, description) {
  const response = await fetch(`${BASE_URL}/projects`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ name, description }),
  });
  return parseResponse(response);
}

/**
 * List all projects.
 * @returns {Promise<Array<{id: string, name: string, status: string, created_at: string}>>}
 */
export async function listProjects() {
  const response = await fetch(`${BASE_URL}/projects`);
  return parseResponse(response);
}

/**
 * Get a single project by ID.
 * @param {string} id - Project ID
 * @returns {Promise<{id: string, name: string, description: string, files: Array, reconstruction_status: string}>}
 */
export async function getProject(id) {
  const response = await fetch(`${BASE_URL}/projects/${id}`);
  return parseResponse(response);
}

/**
 * Delete a project by ID.
 * @param {string} id - Project ID
 * @returns {Promise<null>}
 */
export async function deleteProject(id) {
  const response = await fetch(`${BASE_URL}/projects/${id}`, {
    method: 'DELETE',
  });
  return parseResponse(response);
}

// ─── File Uploads ────────────────────────────────────────────────────────────

/**
 * Upload files to a project.
 * @param {string} projectId - The project to upload to
 * @param {FileList|File[]} files - Files to upload (multipart/form-data)
 * @returns {Promise<{files: Array<{id: string, filename: string, size: number, format: string}>}>}
 */
export async function uploadFiles(projectId, files) {
  const formData = new FormData();
  for (const file of files) {
    formData.append('files', file);
  }

  const response = await fetch(`${BASE_URL}/projects/${projectId}/upload`, {
    method: 'POST',
    body: formData,
  });
  return parseResponse(response);
}

/**
 * List all files for a project.
 * @param {string} projectId - The project ID
 * @returns {Promise<Array<{id: string, filename: string, size: number, format: string, uploaded_at: string}>>}
 */
export async function listFiles(projectId) {
  const response = await fetch(`${BASE_URL}/projects/${projectId}/files`);
  return parseResponse(response);
}

/**
 * Delete a file by ID.
 * @param {string} fileId - The file ID to delete
 * @returns {Promise<null>}
 */
export async function deleteFile(fileId) {
  const response = await fetch(`${BASE_URL}/files/${fileId}`, {
    method: 'DELETE',
  });
  return parseResponse(response);
}

// ─── Reconstructions ─────────────────────────────────────────────────────────

/**
 * Start a reconstruction job for a project.
 * @param {string} projectId - The project to reconstruct
 * @param {string} [outputFormat='gltf'] - Output model format (gltf, obj, ply)
 * @returns {Promise<{job_id: string}>}
 */
export async function startReconstruction(projectId, outputFormat = 'gltf') {
  const response = await fetch(`${BASE_URL}/reconstructions`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ project_id: projectId, output_format: outputFormat }),
  });
  return parseResponse(response);
}

/**
 * Get reconstruction job status.
 * @param {string} jobId - The reconstruction job ID
 * @returns {Promise<{job_id: string, status: string, started_at: string|null, completed_at: string|null, error: string|null}>}
 */
export async function getReconstructionStatus(jobId) {
  const response = await fetch(`${BASE_URL}/reconstructions/${jobId}/status`);
  return parseResponse(response);
}

/**
 * Poll reconstruction status at a fixed interval.
 * Calls onStatusChange whenever the status is retrieved.
 * Automatically stops when job reaches "completed" or "failed" status.
 *
 * @param {string} jobId - The reconstruction job ID to poll
 * @param {function} onStatusChange - Callback invoked with status data on each poll
 * @param {number} [intervalMs=5000] - Polling interval in milliseconds (default: 5 seconds)
 * @returns {function} Cleanup function to stop polling
 */
export function pollReconstructionStatus(jobId, onStatusChange, intervalMs = 5000) {
  let timeoutId = null;
  let stopped = false;

  async function poll() {
    if (stopped) return;

    try {
      const statusData = await getReconstructionStatus(jobId);
      onStatusChange(statusData);

      // Stop polling when job reaches a terminal state
      if (statusData.status === 'completed' || statusData.status === 'failed') {
        stopped = true;
        return;
      }
    } catch (error) {
      // Pass error to callback so consumer can handle it
      onStatusChange({ status: 'error', error: error.message });
    }

    if (!stopped) {
      timeoutId = setTimeout(poll, intervalMs);
    }
  }

  // Start first poll immediately
  poll();

  // Return cleanup function
  return function stopPolling() {
    stopped = true;
    if (timeoutId !== null) {
      clearTimeout(timeoutId);
      timeoutId = null;
    }
  };
}

// ─── Models ──────────────────────────────────────────────────────────────────

/**
 * Get the URL for downloading a model file.
 * Does not make a fetch request - returns the URL for use with model loaders.
 * @param {string} modelId - The model ID
 * @returns {string} The full URL to the model endpoint
 */
export function getModelUrl(modelId) {
  return `${BASE_URL}/models/${modelId}`;
}
