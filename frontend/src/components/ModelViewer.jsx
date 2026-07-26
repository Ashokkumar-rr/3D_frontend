import React, { useState, useCallback, Suspense } from 'react';
import { Canvas, useLoader } from '@react-three/fiber';
import { OrbitControls, useProgress, Html } from '@react-three/drei';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { OBJLoader } from 'three/examples/jsm/loaders/OBJLoader.js';
import { PLYLoader } from 'three/examples/jsm/loaders/PLYLoader.js';
import * as THREE from 'three';
import './ModelViewer.css';

/**
 * Returns the appropriate Three.js loader class for the given model format.
 * @param {'gltf' | 'obj' | 'ply'} format
 * @returns {typeof GLTFLoader | typeof OBJLoader | typeof PLYLoader}
 */
function getLoaderForFormat(format) {
  switch (format) {
    case 'gltf':
      return GLTFLoader;
    case 'obj':
      return OBJLoader;
    case 'ply':
      return PLYLoader;
    default:
      return GLTFLoader;
  }
}

/**
 * Loading progress indicator displayed while the model is being fetched.
 */
function LoadingIndicator() {
  const { progress } = useProgress();

  return (
    <Html center>
      <div className="model-viewer__loading" role="progressbar" aria-valuenow={Math.round(progress)} aria-valuemin={0} aria-valuemax={100}>
        <div className="model-viewer__loading-bar">
          <div
            className="model-viewer__loading-fill"
            style={{ width: `${progress}%` }}
          />
        </div>
        <span className="model-viewer__loading-text">
          Loading model... {Math.round(progress)}%
        </span>
      </div>
    </Html>
  );
}

/**
 * Internal component that loads and renders a glTF model.
 */
function GltfModel({ url }) {
  const gltf = useLoader(GLTFLoader, url);
  return <primitive object={gltf.scene} dispose={null} />;
}

/**
 * Internal component that loads and renders an OBJ model.
 */
function ObjModel({ url }) {
  const obj = useLoader(OBJLoader, url);
  return <primitive object={obj} dispose={null} />;
}

/**
 * Internal component that loads and renders a PLY model.
 * PLY files load as BufferGeometry, so we wrap them in a mesh.
 */
function PlyModel({ url }) {
  const geometry = useLoader(PLYLoader, url);
  geometry.computeVertexNormals();

  return (
    <mesh geometry={geometry}>
      <meshStandardMaterial
        vertexColors={geometry.attributes.color ? true : false}
        side={THREE.DoubleSide}
      />
    </mesh>
  );
}

/**
 * Selects and renders the correct model component based on format.
 */
function ModelScene({ url, format }) {
  switch (format) {
    case 'gltf':
      return <GltfModel url={url} />;
    case 'obj':
      return <ObjModel url={url} />;
    case 'ply':
      return <PlyModel url={url} />;
    default:
      return <GltfModel url={url} />;
  }
}

/**
 * ModelViewer component for rendering 3D models with orbit controls.
 *
 * Props:
 * - modelUrl (string): URL to fetch the 3D model file from.
 * - modelFormat ('gltf' | 'obj' | 'ply'): The format of the model to determine loader.
 *
 * Features:
 * - Loads and renders glTF, OBJ, and PLY models using Three.js loaders
 * - Provides orbit controls for rotation, pan, and zoom
 * - Shows a loading progress bar while the model loads
 * - Shows an error state with retry button if loading fails
 *
 * Requirements: 5.1, 5.2, 5.3, 5.4, 5.5
 */
export default function ModelViewer({ modelUrl, modelFormat = 'gltf' }) {
  const [error, setError] = useState(null);
  const [key, setKey] = useState(0);

  const handleRetry = useCallback(() => {
    setError(null);
    setKey((prev) => prev + 1);
  }, []);

  if (!modelUrl) {
    return (
      <div className="model-viewer model-viewer--empty" role="status">
        <p>No model to display. Complete a reconstruction to view the 3D model.</p>
      </div>
    );
  }

  if (error) {
    return (
      <div className="model-viewer model-viewer--error" role="alert">
        <div className="model-viewer__error-content">
          <span className="model-viewer__error-icon" aria-hidden="true">⚠️</span>
          <p className="model-viewer__error-message">
            Failed to load the 3D model.
          </p>
          <p className="model-viewer__error-detail">{error}</p>
          <button
            className="model-viewer__retry-btn"
            onClick={handleRetry}
            aria-label="Retry loading the model"
          >
            Retry
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="model-viewer" data-testid="model-viewer">
      <ErrorBoundary onError={(err) => setError(err.message)} key={key}>
        <Canvas
          camera={{ position: [0, 2, 5], fov: 60 }}
          style={{ width: '100%', height: '100%', minHeight: '400px' }}
        >
          <ambientLight intensity={0.5} />
          <directionalLight position={[5, 5, 5]} intensity={1} />
          <Suspense fallback={<LoadingIndicator />}>
            <ModelScene url={modelUrl} format={modelFormat} />
          </Suspense>
          <OrbitControls
            enableRotate={true}
            enablePan={true}
            enableZoom={true}
            minDistance={0.5}
            maxDistance={100}
          />
        </Canvas>
      </ErrorBoundary>
    </div>
  );
}

/**
 * Error boundary component to catch errors in the Three.js canvas.
 * React error boundaries must be class components.
 */
class ErrorBoundary extends React.Component {
  constructor(props) {
    super(props);
    this.state = { hasError: false };
  }

  static getDerivedStateFromError() {
    return { hasError: true };
  }

  componentDidCatch(error) {
    if (this.props.onError) {
      this.props.onError(error);
    }
  }

  render() {
    if (this.state.hasError) {
      return null;
    }
    return this.props.children;
  }
}
