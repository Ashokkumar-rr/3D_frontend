import React, { useState, useCallback, useRef, useEffect } from 'react';
import * as THREE from 'three';
import {
  raycastToModel,
  calculateDistance,
  calculateAngle,
  calculatePolygonArea,
  formatMeasurement,
} from '../utils/measurements.js';
import './MeasurementTools.css';

/**
 * Tool mode enumeration for measurement types.
 */
const TOOL_MODES = {
  NONE: 'none',
  DISTANCE: 'distance',
  ANGLE: 'angle',
  AREA: 'area',
};

/**
 * Required number of points per tool mode before a measurement is computed.
 */
const REQUIRED_POINTS = {
  [TOOL_MODES.DISTANCE]: 2,
  [TOOL_MODES.ANGLE]: 3,
  [TOOL_MODES.AREA]: 3, // minimum 3, but can accept more
};

/**
 * MeasurementTools component for measuring distances, angles, and areas
 * on a 3D model surface.
 *
 * Props:
 * - camera (THREE.Camera): The scene camera for raycasting.
 * - scene (THREE.Scene): The scene containing the model.
 * - overlayScene (THREE.Scene): A separate scene for rendering measurement overlays.
 *   If not provided, the component creates its own overlay group.
 * - canvasElement (HTMLCanvasElement): The Three.js canvas for event binding.
 *
 * Requirements: 6.1, 6.2, 6.3, 6.4, 6.5, 6.6
 */
export default function MeasurementTools({ camera, scene, overlayScene, canvasElement }) {
  const [toolMode, setToolMode] = useState(TOOL_MODES.NONE);
  const [selectedPoints, setSelectedPoints] = useState([]);
  const [measurements, setMeasurements] = useState([]);
  const overlayGroupRef = useRef(null);
  const visualIndicatorsRef = useRef([]);
  const activeIndicatorsRef = useRef([]);

  // Initialize overlay group
  useEffect(() => {
    const targetScene = overlayScene || scene;
    if (!targetScene) return;

    const group = new THREE.Group();
    group.name = 'measurement-overlays';
    group.renderOrder = 999;
    targetScene.add(group);
    overlayGroupRef.current = group;

    return () => {
      if (targetScene && group.parent === targetScene) {
        targetScene.remove(group);
      }
      disposeGroup(group);
    };
  }, [overlayScene, scene]);

  /**
   * Handle click on the canvas to select points via raycasting.
   */
  const handleCanvasClick = useCallback(
    (event) => {
      if (toolMode === TOOL_MODES.NONE || !camera || !scene || !canvasElement) return;

      const rect = canvasElement.getBoundingClientRect();
      const screenPos = new THREE.Vector2(
        ((event.clientX - rect.left) / rect.width) * 2 - 1,
        -((event.clientY - rect.top) / rect.height) * 2 + 1
      );

      const point = raycastToModel(screenPos, camera, scene);
      if (!point) return;

      const newPoints = [...selectedPoints, point];
      setSelectedPoints(newPoints);

      // Add point marker
      addPointMarker(point);

      // Check if we have enough points to compute a measurement
      if (toolMode === TOOL_MODES.DISTANCE && newPoints.length === REQUIRED_POINTS[TOOL_MODES.DISTANCE]) {
        completeMeasurement(newPoints, TOOL_MODES.DISTANCE);
      } else if (toolMode === TOOL_MODES.ANGLE && newPoints.length === REQUIRED_POINTS[TOOL_MODES.ANGLE]) {
        completeMeasurement(newPoints, TOOL_MODES.ANGLE);
      } else if (toolMode === TOOL_MODES.AREA && newPoints.length >= REQUIRED_POINTS[TOOL_MODES.AREA]) {
        // For area, update the live preview; finalize on double-click or mode switch
        updateAreaPreview(newPoints);
      }
    },
    [toolMode, camera, scene, canvasElement, selectedPoints]
  );

  /**
   * Handle double-click to finalize area measurement.
   */
  const handleDoubleClick = useCallback(
    (event) => {
      if (toolMode === TOOL_MODES.AREA && selectedPoints.length >= REQUIRED_POINTS[TOOL_MODES.AREA]) {
        completeMeasurement(selectedPoints, TOOL_MODES.AREA);
      }
    },
    [toolMode, selectedPoints]
  );

  // Bind and unbind event listeners on the canvas
  useEffect(() => {
    if (!canvasElement) return;

    canvasElement.addEventListener('click', handleCanvasClick);
    canvasElement.addEventListener('dblclick', handleDoubleClick);

    return () => {
      canvasElement.removeEventListener('click', handleCanvasClick);
      canvasElement.removeEventListener('dblclick', handleDoubleClick);
    };
  }, [canvasElement, handleCanvasClick, handleDoubleClick]);

  /**
   * Add a sphere marker at the selected point.
   */
  const addPointMarker = (point) => {
    if (!overlayGroupRef.current) return;

    const geometry = new THREE.SphereGeometry(0.03, 16, 16);
    const material = new THREE.MeshBasicMaterial({ color: 0xff4444, depthTest: false });
    const sphere = new THREE.Mesh(geometry, material);
    sphere.position.copy(point);
    sphere.renderOrder = 1000;
    overlayGroupRef.current.add(sphere);
    activeIndicatorsRef.current.push(sphere);
  };

  /**
   * Complete a measurement with the given points and mode.
   */
  const completeMeasurement = (points, mode) => {
    let value = 0;
    let unit = '';
    let label = '';

    switch (mode) {
      case TOOL_MODES.DISTANCE: {
        value = calculateDistance(points[0], points[1]);
        unit = 'm';
        label = formatMeasurement(value, unit);
        renderDistanceIndicator(points[0], points[1], label);
        break;
      }
      case TOOL_MODES.ANGLE: {
        value = calculateAngle(points[0], points[1], points[2]);
        unit = '°';
        label = formatMeasurement(value, unit);
        renderAngleIndicator(points[0], points[1], points[2], label);
        break;
      }
      case TOOL_MODES.AREA: {
        value = calculatePolygonArea(points);
        unit = 'm²';
        label = formatMeasurement(value, unit);
        renderAreaIndicator(points, label);
        break;
      }
      default:
        break;
    }

    // Store the completed measurement
    const measurement = { id: Date.now(), mode, points: [...points], value, unit, label };
    setMeasurements((prev) => [...prev, measurement]);

    // Move active indicators to permanent storage
    visualIndicatorsRef.current.push(...activeIndicatorsRef.current);
    activeIndicatorsRef.current = [];

    // Reset selected points for next measurement
    setSelectedPoints([]);
  };

  /**
   * Render a line between two points with a label for distance measurement.
   */
  const renderDistanceIndicator = (pointA, pointB, label) => {
    if (!overlayGroupRef.current) return;

    // Line
    const lineGeometry = new THREE.BufferGeometry().setFromPoints([pointA, pointB]);
    const lineMaterial = new THREE.LineBasicMaterial({ color: 0x00ff88, depthTest: false, linewidth: 2 });
    const line = new THREE.Line(lineGeometry, lineMaterial);
    line.renderOrder = 1000;
    overlayGroupRef.current.add(line);
    activeIndicatorsRef.current.push(line);

    // Label sprite at midpoint
    const midpoint = new THREE.Vector3().addVectors(pointA, pointB).multiplyScalar(0.5);
    const sprite = createLabelSprite(label);
    sprite.position.copy(midpoint);
    sprite.position.y += 0.1;
    overlayGroupRef.current.add(sprite);
    activeIndicatorsRef.current.push(sprite);
  };

  /**
   * Render an arc indicator at the vertex point for angle measurement.
   */
  const renderAngleIndicator = (pointA, pointB, pointC, label) => {
    if (!overlayGroupRef.current) return;

    // Lines from vertex to the other two points
    const lineGeomBA = new THREE.BufferGeometry().setFromPoints([pointB, pointA]);
    const lineGeomBC = new THREE.BufferGeometry().setFromPoints([pointB, pointC]);
    const lineMaterial = new THREE.LineBasicMaterial({ color: 0xffaa00, depthTest: false, linewidth: 2 });

    const lineBA = new THREE.Line(lineGeomBA, lineMaterial);
    const lineBC = new THREE.Line(lineGeomBC, lineMaterial.clone());
    lineBA.renderOrder = 1000;
    lineBC.renderOrder = 1000;
    overlayGroupRef.current.add(lineBA);
    overlayGroupRef.current.add(lineBC);
    activeIndicatorsRef.current.push(lineBA, lineBC);

    // Arc indicator
    const vectorBA = new THREE.Vector3().subVectors(pointA, pointB).normalize();
    const vectorBC = new THREE.Vector3().subVectors(pointC, pointB).normalize();
    const angle = calculateAngle(pointA, pointB, pointC);
    const arcRadius = 0.15;
    const segments = 32;
    const arcPoints = [];

    // Create arc in the plane defined by BA and BC vectors
    const angleRad = angle * (Math.PI / 180);
    const normal = new THREE.Vector3().crossVectors(vectorBA, vectorBC).normalize();

    for (let i = 0; i <= segments; i++) {
      const t = (i / segments) * angleRad;
      const rotatedVec = vectorBA.clone().applyAxisAngle(normal, t).multiplyScalar(arcRadius);
      arcPoints.push(new THREE.Vector3().addVectors(pointB, rotatedVec));
    }

    const arcGeometry = new THREE.BufferGeometry().setFromPoints(arcPoints);
    const arcMaterial = new THREE.LineBasicMaterial({ color: 0xffaa00, depthTest: false });
    const arc = new THREE.Line(arcGeometry, arcMaterial);
    arc.renderOrder = 1000;
    overlayGroupRef.current.add(arc);
    activeIndicatorsRef.current.push(arc);

    // Label sprite at vertex
    const sprite = createLabelSprite(label);
    sprite.position.copy(pointB);
    sprite.position.y += 0.15;
    overlayGroupRef.current.add(sprite);
    activeIndicatorsRef.current.push(sprite);
  };

  /**
   * Render a shaded polygon for area measurement.
   */
  const renderAreaIndicator = (points, label) => {
    if (!overlayGroupRef.current) return;

    // Clear previous area preview indicators
    clearActiveIndicators();

    // Re-add point markers
    points.forEach((pt) => addPointMarker(pt));

    // Outline
    const outlinePoints = [...points, points[0]];
    const outlineGeometry = new THREE.BufferGeometry().setFromPoints(outlinePoints);
    const outlineMaterial = new THREE.LineBasicMaterial({ color: 0x4488ff, depthTest: false, linewidth: 2 });
    const outline = new THREE.Line(outlineGeometry, outlineMaterial);
    outline.renderOrder = 1000;
    overlayGroupRef.current.add(outline);
    activeIndicatorsRef.current.push(outline);

    // Shaded region using a mesh (triangulate the polygon)
    if (points.length >= 3) {
      const shape = createShadedPolygon(points);
      if (shape) {
        overlayGroupRef.current.add(shape);
        activeIndicatorsRef.current.push(shape);
      }
    }

    // Label sprite at centroid
    const centroid = new THREE.Vector3();
    points.forEach((pt) => centroid.add(pt));
    centroid.divideScalar(points.length);

    const sprite = createLabelSprite(label);
    sprite.position.copy(centroid);
    sprite.position.y += 0.1;
    overlayGroupRef.current.add(sprite);
    activeIndicatorsRef.current.push(sprite);
  };

  /**
   * Update area preview while still selecting points.
   */
  const updateAreaPreview = (points) => {
    if (!overlayGroupRef.current) return;

    // Clear previous active indicators but keep point markers
    const markersToKeep = activeIndicatorsRef.current.filter(
      (obj) => obj.geometry && obj.geometry.type === 'SphereGeometry'
    );
    activeIndicatorsRef.current
      .filter((obj) => !markersToKeep.includes(obj))
      .forEach((obj) => {
        overlayGroupRef.current.remove(obj);
        disposeObject(obj);
      });
    activeIndicatorsRef.current = [...markersToKeep];

    // Draw outline connecting current points
    const outlinePoints = [...points, points[0]];
    const outlineGeometry = new THREE.BufferGeometry().setFromPoints(outlinePoints);
    const outlineMaterial = new THREE.LineBasicMaterial({ color: 0x4488ff, depthTest: false, opacity: 0.7, transparent: true });
    const outline = new THREE.Line(outlineGeometry, outlineMaterial);
    outline.renderOrder = 1000;
    overlayGroupRef.current.add(outline);
    activeIndicatorsRef.current.push(outline);
  };

  /**
   * Create a shaded polygon mesh from the given points.
   */
  const createShadedPolygon = (points) => {
    if (points.length < 3) return null;

    // Simple fan triangulation from first point
    const vertices = [];
    const indices = [];

    for (let i = 0; i < points.length; i++) {
      vertices.push(points[i].x, points[i].y, points[i].z);
    }

    for (let i = 1; i < points.length - 1; i++) {
      indices.push(0, i, i + 1);
    }

    const geometry = new THREE.BufferGeometry();
    geometry.setAttribute('position', new THREE.Float32BufferAttribute(vertices, 3));
    geometry.setIndex(indices);
    geometry.computeVertexNormals();

    const material = new THREE.MeshBasicMaterial({
      color: 0x4488ff,
      transparent: true,
      opacity: 0.3,
      side: THREE.DoubleSide,
      depthTest: false,
    });

    const mesh = new THREE.Mesh(geometry, material);
    mesh.renderOrder = 999;
    return mesh;
  };

  /**
   * Create a text label sprite.
   */
  const createLabelSprite = (text) => {
    const canvas = document.createElement('canvas');
    const context = canvas.getContext('2d');
    canvas.width = 256;
    canvas.height = 64;

    context.fillStyle = 'rgba(0, 0, 0, 0.7)';
    context.roundRect(0, 0, canvas.width, canvas.height, 8);
    context.fill();

    context.font = 'bold 24px Arial';
    context.fillStyle = '#ffffff';
    context.textAlign = 'center';
    context.textBaseline = 'middle';
    context.fillText(text, canvas.width / 2, canvas.height / 2);

    const texture = new THREE.CanvasTexture(canvas);
    const material = new THREE.SpriteMaterial({ map: texture, depthTest: false, transparent: true });
    const sprite = new THREE.Sprite(material);
    sprite.scale.set(0.5, 0.125, 1);
    sprite.renderOrder = 1001;
    return sprite;
  };

  /**
   * Clear all active (in-progress) indicators.
   */
  const clearActiveIndicators = () => {
    if (!overlayGroupRef.current) return;
    activeIndicatorsRef.current.forEach((obj) => {
      overlayGroupRef.current.remove(obj);
      disposeObject(obj);
    });
    activeIndicatorsRef.current = [];
  };

  /**
   * Clear all measurements and visual indicators.
   * Requirements: 6.5
   */
  const clearAllMeasurements = useCallback(() => {
    // Remove all permanent indicators
    visualIndicatorsRef.current.forEach((obj) => {
      if (overlayGroupRef.current) {
        overlayGroupRef.current.remove(obj);
      }
      disposeObject(obj);
    });
    visualIndicatorsRef.current = [];

    // Remove all active indicators
    clearActiveIndicators();

    // Reset state
    setMeasurements([]);
    setSelectedPoints([]);
  }, []);

  /**
   * Set the active tool mode.
   */
  const handleModeChange = useCallback(
    (mode) => {
      // If switching modes, finalize area measurement if applicable
      if (toolMode === TOOL_MODES.AREA && selectedPoints.length >= 3 && mode !== TOOL_MODES.AREA) {
        completeMeasurement(selectedPoints, TOOL_MODES.AREA);
      } else {
        // Clear any in-progress selection
        clearActiveIndicators();
        setSelectedPoints([]);
      }
      setToolMode(mode);
    },
    [toolMode, selectedPoints]
  );

  return (
    <div className="measurement-tools" data-testid="measurement-tools">
      <div className="measurement-tools__toolbar" role="toolbar" aria-label="Measurement tools">
        <button
          className={`measurement-tools__btn ${toolMode === TOOL_MODES.DISTANCE ? 'measurement-tools__btn--active' : ''}`}
          onClick={() => handleModeChange(TOOL_MODES.DISTANCE)}
          aria-pressed={toolMode === TOOL_MODES.DISTANCE}
          aria-label="Distance measurement tool"
          title="Measure distance between two points"
        >
          📏 Distance
        </button>
        <button
          className={`measurement-tools__btn ${toolMode === TOOL_MODES.ANGLE ? 'measurement-tools__btn--active' : ''}`}
          onClick={() => handleModeChange(TOOL_MODES.ANGLE)}
          aria-pressed={toolMode === TOOL_MODES.ANGLE}
          aria-label="Angle measurement tool"
          title="Measure angle between three points"
        >
          📐 Angle
        </button>
        <button
          className={`measurement-tools__btn ${toolMode === TOOL_MODES.AREA ? 'measurement-tools__btn--active' : ''}`}
          onClick={() => handleModeChange(TOOL_MODES.AREA)}
          aria-pressed={toolMode === TOOL_MODES.AREA}
          aria-label="Area measurement tool"
          title="Measure area of a polygon (double-click to finish)"
        >
          ⬡ Area
        </button>
        <button
          className="measurement-tools__btn measurement-tools__btn--clear"
          onClick={clearAllMeasurements}
          aria-label="Clear all measurements"
          title="Clear all measurements"
          disabled={measurements.length === 0 && selectedPoints.length === 0}
        >
          ✕ Clear
        </button>
      </div>

      {/* Status indicator */}
      {toolMode !== TOOL_MODES.NONE && (
        <div className="measurement-tools__status" role="status" aria-live="polite">
          {getStatusMessage(toolMode, selectedPoints.length)}
        </div>
      )}

      {/* Measurement results list */}
      {measurements.length > 0 && (
        <div className="measurement-tools__results" aria-label="Measurement results">
          <h3 className="measurement-tools__results-title">Measurements</h3>
          <ul className="measurement-tools__results-list">
            {measurements.map((m) => (
              <li key={m.id} className="measurement-tools__result-item">
                <span className="measurement-tools__result-icon">
                  {getModeIcon(m.mode)}
                </span>
                <span className="measurement-tools__result-label">{m.label}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

/**
 * Get the status message based on current tool mode and selected point count.
 */
function getStatusMessage(mode, pointCount) {
  switch (mode) {
    case TOOL_MODES.DISTANCE:
      return pointCount === 0
        ? 'Click to select first point'
        : 'Click to select second point';
    case TOOL_MODES.ANGLE:
      if (pointCount === 0) return 'Click to select first point';
      if (pointCount === 1) return 'Click to select vertex point';
      return 'Click to select third point';
    case TOOL_MODES.AREA:
      if (pointCount < 3) return `Click to select points (${pointCount}/3 minimum)`;
      return 'Click to add more points, double-click to finish';
    default:
      return '';
  }
}

/**
 * Get the icon for a measurement mode.
 */
function getModeIcon(mode) {
  switch (mode) {
    case TOOL_MODES.DISTANCE:
      return '📏';
    case TOOL_MODES.ANGLE:
      return '📐';
    case TOOL_MODES.AREA:
      return '⬡';
    default:
      return '';
  }
}

/**
 * Dispose of a Three.js object's geometry and material.
 */
function disposeObject(obj) {
  if (obj.geometry) obj.geometry.dispose();
  if (obj.material) {
    if (obj.material.map) obj.material.map.dispose();
    obj.material.dispose();
  }
}

/**
 * Recursively dispose all children of a group.
 */
function disposeGroup(group) {
  while (group.children.length > 0) {
    const child = group.children[0];
    group.remove(child);
    disposeObject(child);
  }
}

// Export for testing
export { TOOL_MODES, REQUIRED_POINTS };
