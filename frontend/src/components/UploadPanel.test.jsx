import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import UploadPanel from './UploadPanel.jsx';

// Create a proper XMLHttpRequest mock class
function setupXhrMock(responseBody, httpStatus = 200) {
  const listeners = {};
  const uploadListeners = {};

  const MockXHR = function () {
    this.open = vi.fn();
    this.send = vi.fn().mockImplementation(() => {
      // Simulate progress
      if (uploadListeners.progress) {
        uploadListeners.progress({ lengthComputable: true, loaded: 100, total: 100 });
      }
      // Simulate load event
      this.status = httpStatus;
      this.responseText = JSON.stringify(responseBody);
      if (listeners.load) {
        listeners.load();
      }
    });
    this.upload = {
      addEventListener: vi.fn((event, handler) => {
        uploadListeners[event] = handler;
      }),
    };
    this.addEventListener = vi.fn((event, handler) => {
      listeners[event] = handler;
    });
    this.status = httpStatus;
    this.responseText = JSON.stringify(responseBody);
  };

  global.XMLHttpRequest = MockXHR;
  return MockXHR;
}

describe('UploadPanel', () => {
  let originalXhr;

  beforeEach(() => {
    originalXhr = global.XMLHttpRequest;
  });

  afterEach(() => {
    global.XMLHttpRequest = originalXhr;
    vi.restoreAllMocks();
  });

  it('renders the upload panel with drop zone', () => {
    render(<UploadPanel projectId="test-project-1" />);

    expect(screen.getByText('Upload Files')).toBeTruthy();
    expect(screen.getByText(/Drag and drop files here/)).toBeTruthy();
    expect(screen.getByText(/JPEG, PNG, TIFF.*MP4, MOV/)).toBeTruthy();
  });

  it('shows error when no project is selected', async () => {
    render(<UploadPanel projectId="" />);

    const dropZone = screen.getByRole('button', { name: /drop files here/i });
    const file = new File(['content'], 'photo.jpg', { type: 'image/jpeg' });

    fireEvent.drop(dropZone, {
      dataTransfer: { files: [file] },
    });

    await waitFor(() => {
      expect(screen.getByRole('alert')).toBeTruthy();
      expect(screen.getByText(/No project selected/)).toBeTruthy();
    });
  });

  it('rejects unsupported file formats', async () => {
    render(<UploadPanel projectId="test-project-1" />);

    const dropZone = screen.getByRole('button', { name: /drop files here/i });
    const file = new File(['content'], 'document.pdf', { type: 'application/pdf' });

    fireEvent.drop(dropZone, {
      dataTransfer: { files: [file] },
    });

    await waitFor(() => {
      expect(screen.getByRole('alert')).toBeTruthy();
      expect(screen.getByText(/unsupported format/i)).toBeTruthy();
    });
  });

  it('rejects files exceeding 500 MB', async () => {
    render(<UploadPanel projectId="test-project-1" />);

    const dropZone = screen.getByRole('button', { name: /drop files here/i });
    const file = new File(['x'], 'large.jpg', { type: 'image/jpeg' });
    Object.defineProperty(file, 'size', { value: 501 * 1024 * 1024 });

    fireEvent.drop(dropZone, {
      dataTransfer: { files: [file] },
    });

    await waitFor(() => {
      expect(screen.getByRole('alert')).toBeTruthy();
      expect(screen.getByText(/exceeds the 500 MB size limit/)).toBeTruthy();
    });
  });

  it('shows success state after successful upload', async () => {
    const mockResponse = {
      status: 'success',
      data: {
        files: [{ id: 'file-1', filename: 'photo.jpg', size: 1024000, format: 'jpeg' }],
      },
    };

    setupXhrMock(mockResponse, 200);

    const onUploadComplete = vi.fn();
    render(<UploadPanel projectId="test-project-1" onUploadComplete={onUploadComplete} />);

    const dropZone = screen.getByRole('button', { name: /drop files here/i });
    const file = new File(['content'], 'photo.jpg', { type: 'image/jpeg' });

    fireEvent.drop(dropZone, {
      dataTransfer: { files: [file] },
    });

    await waitFor(() => {
      expect(screen.getByText(/Upload complete/)).toBeTruthy();
    });

    expect(onUploadComplete).toHaveBeenCalledWith(mockResponse.data);
  });

  it('shows error state when upload fails', async () => {
    const mockResponse = {
      status: 'error',
      error: { message: 'Internal server error' },
    };

    setupXhrMock(mockResponse, 500);

    render(<UploadPanel projectId="test-project-1" />);

    const dropZone = screen.getByRole('button', { name: /drop files here/i });
    const file = new File(['content'], 'photo.jpg', { type: 'image/jpeg' });

    fireEvent.drop(dropZone, {
      dataTransfer: { files: [file] },
    });

    await waitFor(() => {
      expect(screen.getByRole('alert')).toBeTruthy();
      expect(screen.getByText(/Internal server error/)).toBeTruthy();
    });
  });

  it('accepts valid image formats (JPEG, PNG, TIFF)', async () => {
    const mockResponse = {
      status: 'success',
      data: { files: [{ id: 'f1', filename: 'photo.png', size: 2048, format: 'png' }] },
    };
    setupXhrMock(mockResponse, 200);

    render(<UploadPanel projectId="proj-1" />);

    const dropZone = screen.getByRole('button', { name: /drop files here/i });
    const file = new File(['content'], 'photo.png', { type: 'image/png' });

    fireEvent.drop(dropZone, { dataTransfer: { files: [file] } });

    await waitFor(() => {
      expect(screen.getByText(/Upload complete/)).toBeTruthy();
    });
  });

  it('accepts valid video formats (MP4, MOV)', async () => {
    const mockResponse = {
      status: 'success',
      data: { files: [{ id: 'f2', filename: 'clip.mp4', size: 50000, format: 'mp4' }] },
    };
    setupXhrMock(mockResponse, 200);

    render(<UploadPanel projectId="proj-1" />);

    const dropZone = screen.getByRole('button', { name: /drop files here/i });
    const file = new File(['video content'], 'clip.mp4', { type: 'video/mp4' });

    fireEvent.drop(dropZone, { dataTransfer: { files: [file] } });

    await waitFor(() => {
      expect(screen.getByText(/Upload complete/)).toBeTruthy();
    });
  });

  it('allows resetting after success to upload more files', async () => {
    const mockResponse = {
      status: 'success',
      data: { files: [{ id: 'f1', filename: 'photo.jpg', size: 1024, format: 'jpeg' }] },
    };
    setupXhrMock(mockResponse, 200);

    render(<UploadPanel projectId="proj-1" />);

    const dropZone = screen.getByRole('button', { name: /drop files here/i });
    const file = new File(['content'], 'photo.jpg', { type: 'image/jpeg' });

    fireEvent.drop(dropZone, { dataTransfer: { files: [file] } });

    await waitFor(() => {
      expect(screen.getByText(/Upload complete/)).toBeTruthy();
    });

    fireEvent.click(screen.getByText('Upload More'));

    expect(screen.getByText(/Drag and drop files here/)).toBeTruthy();
  });
});
