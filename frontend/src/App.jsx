import { useState, useEffect, useCallback, useRef } from 'react';
import ProjectList from './components/ProjectList';
import UploadPanel from './components/UploadPanel';
import ModelViewer from './components/ModelViewer';
import MeasurementTools from './components/MeasurementTools';
import {
  getProject,
  getReconstructionStatus,
  getModelUrl,
  startReconstruction,
} from './services/api';
import './App.css';

/**
 * Main application component that integrates all sub-components.
 * Manages project selection state, reconstruction polling, and
 * coordinates the viewer/measurement tools.
 *
 * Requirements: 8.3, 8.4, 9.1, 9.3
 */
function App() {
  // Project selection state
  const [selectedProject, setSelectedProject] = useState(null);

  // Reconstruction job state
  const [activeJobId, setActiveJobId] = useState(null);
  const [jobStatus, setJobStatus] = useState(null);

  // Model state
  const [modelUrl, setModelUrl] = useState(null);
  const [modelFormat, setModelFormat] = useState('gltf');

  // Three.js references for measurement tools
  const [threeRefs, setThreeRefs] = useState({
    camera: null,
    scene: null,
    overlayScene: null,
    canvasElement: null,
  });

  // Polling interval ref for cleanup
  const pollingRef = useRef(null);

  /**
   * Handle project selection from ProjectList.
   * Loads project details and checks for existing reconstruction.
   */
  const handleSelectProject = useCallback(async (project) => {
    // Stop any existing polling
    stopPolling();

    setSelectedProject(project);
    setModelUrl(null);
    setActiveJobId(null);
    setJobStatus(null);

    // Fetch full project details to check reconstruction status
    try {
      const projectDetail = await getProject(project.id);

      // If there's a completed reconstruction, load the model
      if (projectDetail.reconstruction_job) {
        const job = projectDetail.reconstruction_job;
        setActiveJobId(job.job_id || job.id);
        setJobStatus(job.status);

        if (job.status === 'completed' && (job.model_id || job.job_id || job.id)) {
          const modelId = job.model_id || job.job_id || job.id;
          setModelUrl(getModelUrl(modelId));
          setModelFormat(job.output_format || 'gltf');
        } else if (job.status === 'pending' || job.status === 'processing') {
          // Start polling for in-progress jobs
          startPolling(job.job_id || job.id);
        }
      }
    } catch (err) {
      // If project detail fetch fails, we still show the project
      console.error('Failed to load project details:', err);
    }
  }, []);

  /**
   * Handle upload completion - start reconstruction automatically
   * or refresh project state.
   */
  const handleUploadComplete = useCallback(async (data) => {
    if (!selectedProject) return;

    // Optionally auto-start reconstruction after upload
    // For now, refresh project details to update the UI
    try {
      const projectDetail = await getProject(selectedProject.id);
      if (projectDetail.reconstruction_job) {
        const job = projectDetail.reconstruction_job;
        setActiveJobId(job.job_id || job.id);
        setJobStatus(job.status);

        if (job.status === 'pending' || job.status === 'processing') {
          startPolling(job.job_id || job.id);
        }
      }
    } catch (err) {
      console.error('Failed to refresh project after upload:', err);
    }
  }, [selectedProject]);

  /**
   * Start reconstruction for the current project.
   */
  const handleStartReconstruction = useCallback(async () => {
    if (!selectedProject) return;

    try {
      const result = await startReconstruction(selectedProject.id, 'gltf');
      setActiveJobId(result.job_id);
      setJobStatus('pending');
      startPolling(result.job_id);
    } catch (err) {
      console.error('Failed to start reconstruction:', err);
    }
  }, [selectedProject]);

  /**
   * Start polling reconstruction status every 5 seconds.
   * Requirement 8.3: Poll at 5-second intervals.
   */
  const startPolling = useCallback((jobId) => {
    // Clear any existing polling
    stopPolling();

    const poll = async () => {
      try {
        const statusData = await getReconstructionStatus(jobId);
        setJobStatus(statusData.status);

        if (statusData.status === 'completed') {
          // Requirement 8.4: Auto-load model on completion
          const modelId = statusData.model_id || jobId;
          setModelUrl(getModelUrl(modelId));
          setModelFormat(statusData.output_format || 'gltf');
          stopPolling();
        } else if (statusData.status === 'failed') {
          stopPolling();
        }
      } catch (err) {
        console.error('Polling error:', err);
      }
    };

    // Poll immediately, then every 5 seconds
    poll();
    pollingRef.current = setInterval(poll, 5000);
  }, []);

  /**
   * Stop the active polling interval.
   */
  const stopPolling = useCallback(() => {
    if (pollingRef.current) {
      clearInterval(pollingRef.current);
      pollingRef.current = null;
    }
  }, []);

  // Cleanup polling on unmount
  useEffect(() => {
    return () => stopPolling();
  }, [stopPolling]);

  /**
   * Callback for ModelViewer to pass Three.js scene references
   * needed by MeasurementTools.
   */
  const handleViewerReady = useCallback((refs) => {
    setThreeRefs(refs);
  }, []);

  return (
    <div className="app">
      <header className="app__header">
        <h1 className="app__title">3D Build View</h1>
        <p className="app__subtitle">Construction site 3D reconstruction and measurement tool</p>
      </header>

      <div className="app__layout">
        {/* Sidebar — Project list */}
        <aside className="app__sidebar">
          <ProjectList onSelectProject={handleSelectProject} />
        </aside>

        {/* Main content area */}
        <main className="app__main">
          {!selectedProject && (
            <div className="app__placeholder">
              <p>Select a project from the sidebar to get started.</p>
            </div>
          )}

          {selectedProject && (
            <div className="app__content">
              {/* Upload Panel */}
              <section className="app__upload-section">
                <UploadPanel
                  projectId={selectedProject.id}
                  onUploadComplete={handleUploadComplete}
                />
              </section>

              {/* Reconstruction status and controls */}
              <section className="app__reconstruction-section">
                {!activeJobId && (
                  <button
                    className="app__reconstruct-btn"
                    onClick={handleStartReconstruction}
                    aria-label="Start 3D reconstruction"
                  >
                    🔨 Start Reconstruction
                  </button>
                )}

                {activeJobId && jobStatus && jobStatus !== 'completed' && (
                  <div className="app__job-status" role="status" aria-live="polite">
                    <span className="app__job-status-indicator" data-status={jobStatus} />
                    <span>
                      Reconstruction: <strong>{jobStatus}</strong>
                      {(jobStatus === 'pending' || jobStatus === 'processing') && (
                        <span className="app__polling-indicator"> (polling...)</span>
                      )}
                    </span>
                  </div>
                )}
              </section>

              {/* 3D Viewer with Measurement Tools overlay */}
              {modelUrl && (
                <section className="app__viewer-section">
                  <div className="app__viewer-container">
                    <ModelViewer
                      modelUrl={modelUrl}
                      modelFormat={modelFormat}
                      onReady={handleViewerReady}
                    />
                    {/* Measurement tools overlay */}
                    <div className="app__measurement-overlay">
                      <MeasurementTools
                        camera={threeRefs.camera}
                        scene={threeRefs.scene}
                        overlayScene={threeRefs.overlayScene}
                        canvasElement={threeRefs.canvasElement}
                      />
                    </div>
                  </div>
                </section>
              )}
            </div>
          )}
        </main>
      </div>
    </div>
  );
}

export default App;
