import { useState, useRef, useCallback } from 'react';
import { uploadFiles } from '../services/api.js';
import './UploadPanel.css';

const SUPPORTED_IMAGE_FORMATS = ['image/jpeg', 'image/png', 'image/tiff'];
const SUPPORTED_VIDEO_FORMATS = ['video/mp4', 'video/quicktime'];
const SUPPORTED_FORMATS = [...SUPPORTED_IMAGE_FORMATS, ...SUPPORTED_VIDEO_FORMATS];
const SUPPORTED_EXTENSIONS = ['.jpeg', '.jpg', '.png', '.tiff', '.tif', '.mp4', '.mov'];
const MAX_FILE_SIZE_BYTES = 500 * 1024 * 1024; // 500 MB

/**
 * Upload status values: 'idle' | 'uploading' | 'success' | 'error'
 */

/**
 * UploadPanel component for uploading image/video files to a project.
 * Supports drag-and-drop and file picker input.
 *
 * Props:
 * - projectId (string): The project ID to upload files to.
 * - onUploadComplete (function): Optional callback invoked with uploaded file data on success.
 */
export default function UploadPanel({ projectId, onUploadComplete }) {
  const [status, setStatus] = useState('idle'); // idle | uploading | success | error
  const [progress, setProgress] = useState(0);
  const [errorMessage, setErrorMessage] = useState('');
  const [uploadedFiles, setUploadedFiles] = useState([]);
  const [isDragOver, setIsDragOver] = useState(false);
  const fileInputRef = useRef(null);

  /**
   * Validate files before upload.
   * Returns { valid: File[], errors: string[] }
   */
  const validateFiles = useCallback((files) => {
    const valid = [];
    const errors = [];

    for (const file of files) {
      const extension = '.' + file.name.split('.').pop().toLowerCase();
      const isFormatValid =
        SUPPORTED_FORMATS.includes(file.type) ||
        SUPPORTED_EXTENSIONS.includes(extension);

      if (!isFormatValid) {
        errors.push(
          `"${file.name}" has unsupported format. Supported: JPEG, PNG, TIFF, MP4, MOV.`
        );
        continue;
      }

      if (file.size > MAX_FILE_SIZE_BYTES) {
        errors.push(
          `"${file.name}" exceeds the 500 MB size limit.`
        );
        continue;
      }

      valid.push(file);
    }

    return { valid, errors };
  }, []);

  /**
   * Upload files with progress tracking using XMLHttpRequest.
   */
  const uploadWithProgress = useCallback((projectId, files) => {
    return new Promise((resolve, reject) => {
      const formData = new FormData();
      for (const file of files) {
        formData.append('files', file);
      }

      const xhr = new XMLHttpRequest();
      const baseUrl = import.meta.env.VITE_API_URL || '/api/v1';

      xhr.open('POST', `${baseUrl}/projects/${projectId}/upload`);

      xhr.upload.addEventListener('progress', (event) => {
        if (event.lengthComputable) {
          const percent = Math.round((event.loaded / event.total) * 100);
          setProgress(percent);
        }
      });

      xhr.addEventListener('load', () => {
        try {
          const body = JSON.parse(xhr.responseText);
          if (xhr.status >= 200 && xhr.status < 300 && body.status === 'success') {
            resolve(body.data);
          } else {
            const message = body.error?.message || body.error || 'Upload failed';
            reject(new Error(message));
          }
        } catch {
          reject(new Error(`Server returned non-JSON response (HTTP ${xhr.status})`));
        }
      });

      xhr.addEventListener('error', () => {
        reject(new Error('Network error during upload'));
      });

      xhr.addEventListener('abort', () => {
        reject(new Error('Upload cancelled'));
      });

      xhr.send(formData);
    });
  }, []);

  /**
   * Handle the upload process: validate, upload, update state.
   */
  const handleUpload = useCallback(async (fileList) => {
    if (!projectId) {
      setStatus('error');
      setErrorMessage('No project selected. Please select a project first.');
      return;
    }

    const files = Array.from(fileList);
    if (files.length === 0) return;

    const { valid, errors } = validateFiles(files);

    if (valid.length === 0) {
      setStatus('error');
      setErrorMessage(errors.join(' '));
      return;
    }

    setStatus('uploading');
    setProgress(0);
    setErrorMessage('');
    setUploadedFiles([]);

    // Show validation warnings but proceed with valid files
    if (errors.length > 0) {
      setErrorMessage(`Some files skipped: ${errors.join(' ')}`);
    }

    try {
      const data = await uploadWithProgress(projectId, valid);
      setStatus('success');
      setProgress(100);
      setUploadedFiles(data.files || []);
      if (onUploadComplete) {
        onUploadComplete(data);
      }
    } catch (err) {
      setStatus('error');
      setErrorMessage(err.message || 'Upload failed. Please try again.');
    }
  }, [projectId, validateFiles, uploadWithProgress, onUploadComplete]);

  // Drag-and-drop handlers
  const handleDragOver = useCallback((e) => {
    e.preventDefault();
    e.stopPropagation();
    setIsDragOver(true);
  }, []);

  const handleDragLeave = useCallback((e) => {
    e.preventDefault();
    e.stopPropagation();
    setIsDragOver(false);
  }, []);

  const handleDrop = useCallback((e) => {
    e.preventDefault();
    e.stopPropagation();
    setIsDragOver(false);
    handleUpload(e.dataTransfer.files);
  }, [handleUpload]);

  // File input handler
  const handleFileChange = useCallback((e) => {
    handleUpload(e.target.files);
    // Reset input so the same file can be re-selected
    e.target.value = '';
  }, [handleUpload]);

  const handleBrowseClick = useCallback(() => {
    fileInputRef.current?.click();
  }, []);

  const handleReset = useCallback(() => {
    setStatus('idle');
    setProgress(0);
    setErrorMessage('');
    setUploadedFiles([]);
  }, []);

  return (
    <div className="upload-panel">
      <h2>Upload Files</h2>
      <p className="upload-panel__description">
        Upload construction site photos (JPEG, PNG, TIFF) and videos (MP4, MOV). Max 500 MB per file.
      </p>

      {/* Drop zone */}
      <div
        className={`upload-panel__dropzone ${isDragOver ? 'upload-panel__dropzone--active' : ''}`}
        onDragOver={handleDragOver}
        onDragLeave={handleDragLeave}
        onDrop={handleDrop}
        role="button"
        tabIndex={0}
        aria-label="Drop files here or click to browse"
        onClick={handleBrowseClick}
        onKeyDown={(e) => {
          if (e.key === 'Enter' || e.key === ' ') {
            e.preventDefault();
            handleBrowseClick();
          }
        }}
      >
        <div className="upload-panel__dropzone-content">
          <span className="upload-panel__icon" aria-hidden="true">📁</span>
          <p>Drag and drop files here</p>
          <p className="upload-panel__browse-hint">or click to browse</p>
        </div>
      </div>

      {/* Hidden file input */}
      <input
        ref={fileInputRef}
        type="file"
        multiple
        accept={SUPPORTED_EXTENSIONS.join(',')}
        onChange={handleFileChange}
        className="upload-panel__file-input"
        aria-hidden="true"
        tabIndex={-1}
      />

      {/* Upload progress */}
      {status === 'uploading' && (
        <div className="upload-panel__progress" role="progressbar" aria-valuenow={progress} aria-valuemin={0} aria-valuemax={100}>
          <div className="upload-panel__progress-bar">
            <div
              className="upload-panel__progress-fill"
              style={{ width: `${progress}%` }}
            />
          </div>
          <span className="upload-panel__progress-text">{progress}% uploaded</span>
        </div>
      )}

      {/* Success state */}
      {status === 'success' && (
        <div className="upload-panel__success" role="status">
          <p>✓ Upload complete!</p>
          {uploadedFiles.length > 0 && (
            <ul className="upload-panel__file-list">
              {uploadedFiles.map((file) => (
                <li key={file.id}>
                  {file.filename} ({(file.size / 1024 / 1024).toFixed(1)} MB)
                </li>
              ))}
            </ul>
          )}
          <button onClick={handleReset} className="upload-panel__btn">
            Upload More
          </button>
        </div>
      )}

      {/* Error state */}
      {status === 'error' && (
        <div className="upload-panel__error" role="alert">
          <p>✗ {errorMessage}</p>
          <button onClick={handleReset} className="upload-panel__btn">
            Try Again
          </button>
        </div>
      )}
    </div>
  );
}
