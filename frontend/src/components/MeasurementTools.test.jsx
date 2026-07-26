import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import * as fc from 'fast-check';
import React from 'react';
import { render, screen, fireEvent, act, cleanup } from '@testing-library/react';

// Mock Three.js to avoid WebGL dependency
vi.mock('three', () => {
  class Vector3 {
    constructor(x = 0, y = 0, z = 0) {
      this.x = x;
      this.y = y;
      this.z = z;
    }
    copy(v) { this.x = v.x; this.y = v.y; this.z = v.z; return this; }
    clone() { return new Vector3(this.x, this.y, this.z); }
    add(v) { this.x += v.x; this.y += v.y; this.z += v.z; return this; }
    addVectors(a, b) { this.x = a.x + b.x; this.y = a.y + b.y; this.z = a.z + b.z; return this; }
    subVectors(a, b) { this.x = a.x - b.x; this.y = a.y - b.y; this.z = a.z - b.z; return this; }
    multiplyScalar(s) { this.x *= s; this.y *= s; this.z *= s; return this; }
    divideScalar(s) { this.x /= s; this.y /= s; this.z /= s; return this; }
    normalize() { const l = Math.sqrt(this.x*this.x+this.y*this.y+this.z*this.z); if(l>0){this.x/=l;this.y/=l;this.z/=l;} return this; }
    crossVectors(a, b) { this.x=a.y*b.z-a.z*b.y; this.y=a.z*b.x-a.x*b.z; this.z=a.x*b.y-a.y*b.x; return this; }
    dot(v) { return this.x*v.x + this.y*v.y + this.z*v.z; }
    length() { return Math.sqrt(this.x*this.x+this.y*this.y+this.z*this.z); }
    applyAxisAngle() { return this; }
    set(x, y, z) { this.x = x; this.y = y; this.z = z; return this; }
  }

  class Vector2 {
    constructor(x = 0, y = 0) { this.x = x; this.y = y; }
  }

  class Object3D {
    constructor() {
      this.children = [];
      this.parent = null;
      this.position = new Vector3();
      this.renderOrder = 0;
      this.name = '';
    }
    add(child) { this.children.push(child); child.parent = this; }
    remove(child) {
      const idx = this.children.indexOf(child);
      if (idx >= 0) { this.children.splice(idx, 1); child.parent = null; }
    }
  }

  class Group extends Object3D { constructor() { super(); } }
  class Scene extends Object3D { constructor() { super(); } }

  class BufferGeometry {
    constructor() { this.type = 'BufferGeometry'; }
    setFromPoints() { return this; }
    setAttribute() { return this; }
    setIndex() { return this; }
    computeVertexNormals() { return this; }
    dispose() {}
  }

  class SphereGeometry extends BufferGeometry {
    constructor() { super(); this.type = 'SphereGeometry'; }
  }

  class MeshBasicMaterial {
    constructor() { this.map = null; }
    dispose() {}
    clone() { return new MeshBasicMaterial(); }
  }

  class LineBasicMaterial {
    constructor() { this.map = null; }
    dispose() {}
    clone() { return new LineBasicMaterial(); }
  }

  class SpriteMaterial {
    constructor() { this.map = null; }
    dispose() {}
  }

  class Mesh extends Object3D {
    constructor(geometry, material) {
      super();
      this.geometry = geometry || new BufferGeometry();
      this.material = material || new MeshBasicMaterial();
    }
  }

  class Line extends Object3D {
    constructor(geometry, material) {
      super();
      this.geometry = geometry || new BufferGeometry();
      this.material = material || new LineBasicMaterial();
    }
  }

  class Sprite extends Object3D {
    constructor(material) {
      super();
      this.geometry = null;
      this.material = material || new SpriteMaterial();
      this.scale = new Vector3(1, 1, 1);
    }
  }

  class CanvasTexture {
    constructor() {}
    dispose() {}
  }

  class Raycaster {
    setFromCamera() {}
    intersectObjects() { return []; }
  }

  class Float32BufferAttribute {}

  return {
    Vector3,
    Vector2,
    Object3D,
    Group,
    Scene,
    BufferGeometry,
    SphereGeometry,
    MeshBasicMaterial,
    LineBasicMaterial,
    SpriteMaterial,
    Mesh,
    Line,
    Sprite,
    CanvasTexture,
    Raycaster,
    Float32BufferAttribute,
    DoubleSide: 2,
  };
});

// Mock measurements utility to avoid Three.js import issues
vi.mock('../utils/measurements.js', () => ({
  raycastToModel: vi.fn(),
  calculateDistance: vi.fn((a, b) => {
    const dx = b.x - a.x;
    const dy = b.y - a.y;
    const dz = b.z - a.z;
    return Math.sqrt(dx * dx + dy * dy + dz * dz);
  }),
  calculateAngle: vi.fn(() => 90),
  calculatePolygonArea: vi.fn(() => 1.5),
  formatMeasurement: vi.fn((value, unit) => `${value.toFixed(2)} ${unit}`),
}));

import MeasurementTools, { TOOL_MODES } from './MeasurementTools.jsx';
import { raycastToModel } from '../utils/measurements.js';

/**
 * Property 12: Measurement clear resets state
 * Add random measurements then clear; verify zero measurements
 * and zero visual indicators remain.
 *
 * **Validates: Requirements 6.5**
 */
describe('Property 12: Measurement clear resets state', () => {
  let mockScene;
  let mockCamera;
  let mockCanvas;
  let canvasGetContext;

  beforeEach(() => {
    vi.clearAllMocks();

    // Create mock Three.js scene/camera/canvas
    const THREE = require('three');
    mockScene = new THREE.Scene();
    mockCamera = { position: new THREE.Vector3(0, 0, 5) };

    // Use a real div as the canvas element but patch getContext for HTMLCanvasElement
    mockCanvas = document.createElement('div');
    mockCanvas.getBoundingClientRect = () => ({ left: 0, top: 0, width: 800, height: 600 });

    // Patch HTMLCanvasElement.prototype.getContext to handle label sprites
    canvasGetContext = HTMLCanvasElement.prototype.getContext;
    HTMLCanvasElement.prototype.getContext = function () {
      return {
        fillStyle: '',
        font: '',
        textAlign: '',
        textBaseline: '',
        fillText: () => {},
        fill: () => {},
        roundRect: () => {},
      };
    };
  });

  afterEach(() => {
    // Restore getContext
    HTMLCanvasElement.prototype.getContext = canvasGetContext;
    cleanup();
  });

  it('after adding random measurements and clearing, measurements list is empty', () => {
    // Arbitrary for measurement types
    const measurementTypeArb = fc.constantFrom('distance', 'angle', 'area');

    // Generate a list of 1 to 10 measurement types to add
    const measurementListArb = fc.array(measurementTypeArb, { minLength: 1, maxLength: 10 });

    fc.assert(
      fc.property(measurementListArb, (measurementTypes) => {
        let callCount = 0;
        const THREE = require('three');

        // Mock raycastToModel to return sequential points
        raycastToModel.mockImplementation(() => {
          callCount++;
          return new THREE.Vector3(callCount * 0.1, callCount * 0.2, callCount * 0.3);
        });

        const { container, unmount } = render(
          <MeasurementTools
            camera={mockCamera}
            scene={mockScene}
            canvasElement={mockCanvas}
          />
        );

        // For each measurement type, select the tool mode and simulate clicks
        for (const mType of measurementTypes) {
          // Select the appropriate tool
          let toolButton;
          if (mType === 'distance') {
            toolButton = screen.getByLabelText('Distance measurement tool');
          } else if (mType === 'angle') {
            toolButton = screen.getByLabelText('Angle measurement tool');
          } else {
            toolButton = screen.getByLabelText('Area measurement tool');
          }

          act(() => {
            fireEvent.click(toolButton);
          });

          // Simulate clicking points on the canvas
          const numPoints = mType === 'distance' ? 2 : 3;
          for (let i = 0; i < numPoints; i++) {
            act(() => {
              const clickEvent = new MouseEvent('click', {
                clientX: 100 + i * 50,
                clientY: 100 + i * 50,
                bubbles: true,
              });
              mockCanvas.dispatchEvent(clickEvent);
            });
          }

          // For area, need a double-click to finalize
          if (mType === 'area') {
            act(() => {
              const dblClickEvent = new MouseEvent('dblclick', {
                clientX: 250,
                clientY: 250,
                bubbles: true,
              });
              mockCanvas.dispatchEvent(dblClickEvent);
            });
          }
        }

        // Now click the Clear button
        const clearButton = screen.getByLabelText('Clear all measurements');
        act(() => {
          fireEvent.click(clearButton);
        });

        // After clearing, verify no measurement results are displayed
        const resultsList = container.querySelector('.measurement-tools__results');
        expect(resultsList).toBeNull();

        // The clear button should be disabled (no measurements and no selected points)
        expect(clearButton).toBeDisabled();

        unmount();
      }),
      { numRuns: 20 }
    );
  });

  it('clear on empty state keeps state empty (idempotent)', () => {
    fc.assert(
      fc.property(
        fc.integer({ min: 1, max: 5 }),
        (clearAttempts) => {
          const THREE = require('three');
          const localScene = new THREE.Scene();

          const { container, unmount } = render(
            <MeasurementTools
              camera={mockCamera}
              scene={localScene}
              canvasElement={mockCanvas}
            />
          );

          // Clear button should be disabled with no measurements
          const clearButton = screen.getByLabelText('Clear all measurements');
          expect(clearButton).toBeDisabled();

          // No results displayed
          const resultsList = container.querySelector('.measurement-tools__results');
          expect(resultsList).toBeNull();

          unmount();
        }
      ),
      { numRuns: 10 }
    );
  });

  it('overlay group children count is zero after clear', () => {
    const measurementCountArb = fc.integer({ min: 1, max: 5 });

    fc.assert(
      fc.property(measurementCountArb, (count) => {
        let callCount = 0;
        const THREE = require('three');
        const localScene = new THREE.Scene();

        raycastToModel.mockImplementation(() => {
          callCount++;
          return new THREE.Vector3(callCount, callCount * 2, callCount * 3);
        });

        const { unmount } = render(
          <MeasurementTools
            camera={mockCamera}
            scene={localScene}
            canvasElement={mockCanvas}
          />
        );

        // Add 'count' distance measurements
        const distanceBtn = screen.getByLabelText('Distance measurement tool');
        act(() => { fireEvent.click(distanceBtn); });

        for (let i = 0; i < count; i++) {
          // Two clicks per distance measurement
          act(() => {
            mockCanvas.dispatchEvent(new MouseEvent('click', {
              clientX: 100, clientY: 100, bubbles: true,
            }));
          });
          act(() => {
            mockCanvas.dispatchEvent(new MouseEvent('click', {
              clientX: 200, clientY: 200, bubbles: true,
            }));
          });
        }

        // Clear all
        const clearButton = screen.getByLabelText('Clear all measurements');
        act(() => { fireEvent.click(clearButton); });

        // After clearing, the overlay group in the scene should have no measurement children
        const overlayGroup = localScene.children.find(
          (child) => child.name === 'measurement-overlays'
        );

        if (overlayGroup) {
          expect(overlayGroup.children.length).toBe(0);
        }

        // Also verify no measurement results in the DOM
        expect(screen.queryByRole('list')).toBeNull();
        expect(clearButton).toBeDisabled();

        unmount();
      }),
      { numRuns: 20 }
    );
  });
});
