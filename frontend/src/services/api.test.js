import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import {
  createProject,
  listProjects,
  getProject,
  deleteProject,
  uploadFiles,
  listFiles,
  deleteFile,
  startReconstruction,
  getReconstructionStatus,
  pollReconstructionStatus,
  getModelUrl,
} from './api.js';

// Mock global fetch
const mockFetch = vi.fn();
global.fetch = mockFetch;

function successResponse(data) {
  return {
    ok: true,
    status: 200,
    statusText: 'OK',
    json: () => Promise.resolve({ status: 'success', data, error: null }),
  };
}

function errorResponse(message, code = 'VALIDATION_ERROR', httpStatus = 400) {
  return {
    ok: false,
    status: httpStatus,
    statusText: 'Bad Request',
    json: () =>
      Promise.resolve({
        status: 'error',
        data: null,
        error: { code, message },
      }),
  };
}

beforeEach(() => {
  vi.useFakeTimers();
  mockFetch.mockReset();
});

afterEach(() => {
  vi.useRealTimers();
});

// ─── Response Parsing ────────────────────────────────────────────────────────

describe('Response envelope parsing', () => {
  it('extracts data from a successful response', async () => {
    mockFetch.mockResolvedValueOnce(successResponse({ id: '1', name: 'Test' }));
    const result = await listProjects();
    expect(result).toEqual({ id: '1', name: 'Test' });
  });

  it('throws an error with message from error envelope', async () => {
    mockFetch.mockResolvedValueOnce(errorResponse('Name is required'));
    await expect(createProject('', '')).rejects.toThrow('Name is required');
  });

  it('throws an error with code from error envelope', async () => {
    mockFetch.mockResolvedValueOnce(errorResponse('Not found', 'NOT_FOUND', 404));
    try {
      await getProject('nonexistent');
    } catch (e) {
      expect(e.code).toBe('NOT_FOUND');
      expect(e.httpStatus).toBe(404);
    }
  });

  it('throws on non-JSON responses', async () => {
    mockFetch.mockResolvedValueOnce({
      ok: false,
      status: 500,
      statusText: 'Internal Server Error',
      json: () => Promise.reject(new Error('not json')),
    });
    await expect(listProjects()).rejects.toThrow('non-JSON response');
  });
});

// ─── Projects ────────────────────────────────────────────────────────────────

describe('Project endpoints', () => {
  it('createProject sends POST with name and description', async () => {
    mockFetch.mockResolvedValueOnce(
      successResponse({ id: 'p1', name: 'Site A', description: 'desc', created_at: '2024-01-01' })
    );
    const result = await createProject('Site A', 'desc');
    expect(mockFetch).toHaveBeenCalledWith('/api/v1/projects', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name: 'Site A', description: 'desc' }),
    });
    expect(result.id).toBe('p1');
  });

  it('listProjects sends GET request', async () => {
    mockFetch.mockResolvedValueOnce(successResponse([]));
    await listProjects();
    expect(mockFetch).toHaveBeenCalledWith('/api/v1/projects');
  });

  it('getProject sends GET with project ID', async () => {
    mockFetch.mockResolvedValueOnce(successResponse({ id: 'p1' }));
    await getProject('p1');
    expect(mockFetch).toHaveBeenCalledWith('/api/v1/projects/p1');
  });

  it('deleteProject sends DELETE with project ID', async () => {
    mockFetch.mockResolvedValueOnce(successResponse(null));
    await deleteProject('p1');
    expect(mockFetch).toHaveBeenCalledWith('/api/v1/projects/p1', { method: 'DELETE' });
  });
});

// ─── File Uploads ────────────────────────────────────────────────────────────

describe('File upload endpoints', () => {
  it('uploadFiles sends POST with FormData', async () => {
    mockFetch.mockResolvedValueOnce(successResponse({ files: [{ id: 'f1' }] }));
    const file = new File(['content'], 'photo.jpg', { type: 'image/jpeg' });
    await uploadFiles('p1', [file]);

    expect(mockFetch).toHaveBeenCalledWith('/api/v1/projects/p1/upload', {
      method: 'POST',
      body: expect.any(FormData),
    });
  });

  it('listFiles sends GET with project ID', async () => {
    mockFetch.mockResolvedValueOnce(successResponse([]));
    await listFiles('p1');
    expect(mockFetch).toHaveBeenCalledWith('/api/v1/projects/p1/files');
  });

  it('deleteFile sends DELETE with file ID', async () => {
    mockFetch.mockResolvedValueOnce(successResponse(null));
    await deleteFile('f1');
    expect(mockFetch).toHaveBeenCalledWith('/api/v1/files/f1', { method: 'DELETE' });
  });
});

// ─── Reconstructions ─────────────────────────────────────────────────────────

describe('Reconstruction endpoints', () => {
  it('startReconstruction sends POST with project_id and output_format', async () => {
    mockFetch.mockResolvedValueOnce(successResponse({ job_id: 'j1' }));
    const result = await startReconstruction('p1', 'obj');
    expect(mockFetch).toHaveBeenCalledWith('/api/v1/reconstructions', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ project_id: 'p1', output_format: 'obj' }),
    });
    expect(result.job_id).toBe('j1');
  });

  it('startReconstruction defaults to gltf format', async () => {
    mockFetch.mockResolvedValueOnce(successResponse({ job_id: 'j1' }));
    await startReconstruction('p1');
    expect(mockFetch).toHaveBeenCalledWith('/api/v1/reconstructions', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ project_id: 'p1', output_format: 'gltf' }),
    });
  });

  it('getReconstructionStatus sends GET with job ID', async () => {
    mockFetch.mockResolvedValueOnce(
      successResponse({ job_id: 'j1', status: 'processing', started_at: '2024-01-01', completed_at: null, error: null })
    );
    const result = await getReconstructionStatus('j1');
    expect(mockFetch).toHaveBeenCalledWith('/api/v1/reconstructions/j1/status');
    expect(result.status).toBe('processing');
  });
});

// ─── Status Polling ──────────────────────────────────────────────────────────

describe('pollReconstructionStatus', () => {
  it('polls at the specified interval and stops on completed', async () => {
    const statuses = [
      { job_id: 'j1', status: 'processing' },
      { job_id: 'j1', status: 'processing' },
      { job_id: 'j1', status: 'completed' },
    ];
    let callIndex = 0;
    mockFetch.mockImplementation(() =>
      Promise.resolve(successResponse(statuses[callIndex++]))
    );

    const onStatusChange = vi.fn();
    const stop = pollReconstructionStatus('j1', onStatusChange, 5000);

    // First poll fires immediately
    await vi.advanceTimersByTimeAsync(0);
    expect(onStatusChange).toHaveBeenCalledTimes(1);
    expect(onStatusChange).toHaveBeenLastCalledWith({ job_id: 'j1', status: 'processing' });

    // Second poll after 5 seconds
    await vi.advanceTimersByTimeAsync(5000);
    expect(onStatusChange).toHaveBeenCalledTimes(2);

    // Third poll after another 5 seconds - status is completed, polling should stop
    await vi.advanceTimersByTimeAsync(5000);
    expect(onStatusChange).toHaveBeenCalledTimes(3);
    expect(onStatusChange).toHaveBeenLastCalledWith({ job_id: 'j1', status: 'completed' });

    // No more polls after completion
    await vi.advanceTimersByTimeAsync(10000);
    expect(onStatusChange).toHaveBeenCalledTimes(3);

    stop();
  });

  it('stops polling on failed status', async () => {
    mockFetch.mockResolvedValue(successResponse({ job_id: 'j1', status: 'failed', error: 'Pipeline crashed' }));

    const onStatusChange = vi.fn();
    pollReconstructionStatus('j1', onStatusChange, 5000);

    await vi.advanceTimersByTimeAsync(0);
    expect(onStatusChange).toHaveBeenCalledTimes(1);
    expect(onStatusChange).toHaveBeenLastCalledWith(
      expect.objectContaining({ status: 'failed' })
    );

    // Should not continue polling
    await vi.advanceTimersByTimeAsync(10000);
    expect(onStatusChange).toHaveBeenCalledTimes(1);
  });

  it('returns a cleanup function that stops polling', async () => {
    mockFetch.mockResolvedValue(successResponse({ job_id: 'j1', status: 'processing' }));

    const onStatusChange = vi.fn();
    const stop = pollReconstructionStatus('j1', onStatusChange, 5000);

    await vi.advanceTimersByTimeAsync(0);
    expect(onStatusChange).toHaveBeenCalledTimes(1);

    stop();

    await vi.advanceTimersByTimeAsync(15000);
    expect(onStatusChange).toHaveBeenCalledTimes(1);
  });

  it('passes error to callback on fetch failure', async () => {
    mockFetch.mockRejectedValueOnce(new Error('Network error'));

    const onStatusChange = vi.fn();
    pollReconstructionStatus('j1', onStatusChange, 5000);

    await vi.advanceTimersByTimeAsync(0);
    expect(onStatusChange).toHaveBeenCalledWith({ status: 'error', error: 'Network error' });
  });

  it('uses default 5-second interval', async () => {
    const statuses = [
      { job_id: 'j1', status: 'processing' },
      { job_id: 'j1', status: 'completed' },
    ];
    let callIndex = 0;
    mockFetch.mockImplementation(() =>
      Promise.resolve(successResponse(statuses[callIndex++]))
    );

    const onStatusChange = vi.fn();
    pollReconstructionStatus('j1', onStatusChange);

    await vi.advanceTimersByTimeAsync(0);
    expect(onStatusChange).toHaveBeenCalledTimes(1);

    // Should poll again after exactly 5000ms
    await vi.advanceTimersByTimeAsync(4999);
    expect(onStatusChange).toHaveBeenCalledTimes(1);

    await vi.advanceTimersByTimeAsync(1);
    expect(onStatusChange).toHaveBeenCalledTimes(2);
  });
});

// ─── Models ──────────────────────────────────────────────────────────────────

describe('Model endpoints', () => {
  it('getModelUrl returns the correct URL', () => {
    const url = getModelUrl('m1');
    expect(url).toBe('/api/v1/models/m1');
  });

  it('getModelUrl handles different model IDs', () => {
    expect(getModelUrl('abc-123')).toBe('/api/v1/models/abc-123');
    expect(getModelUrl('model_456')).toBe('/api/v1/models/model_456');
  });
});
