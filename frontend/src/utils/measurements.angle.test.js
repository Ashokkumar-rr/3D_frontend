import { describe, it, expect } from 'vitest';
import * as fc from 'fast-check';
import * as THREE from 'three';
import { calculateAngle } from './measurements.js';

/**
 * Property 10: Angle calculation correctness
 *
 * For any three non-collinear 3D points A, B, C, the angle at vertex B
 * equals arccos((BA·BC) / (|BA|×|BC|)) converted to degrees.
 *
 * **Validates: Requirements 6.2, 6.6**
 */

/**
 * Arbitrary for a 3D coordinate component.
 * Using a bounded range to avoid floating point issues with extreme values.
 */
const coordinate = () => fc.double({ min: -1000, max: 1000, noNaN: true, noDefaultInfinity: true });

/**
 * Arbitrary for a THREE.Vector3 point.
 */
const vector3Arb = () =>
  fc.tuple(coordinate(), coordinate(), coordinate()).map(([x, y, z]) => new THREE.Vector3(x, y, z));

/**
 * Generates three non-collinear points A, B, C where B is the vertex.
 * Points are non-collinear if the cross product of BA and BC is non-zero.
 */
const nonCollinearTriple = () =>
  fc
    .tuple(vector3Arb(), vector3Arb(), vector3Arb())
    .filter(([a, b, c]) => {
      const ba = new THREE.Vector3().subVectors(a, b);
      const bc = new THREE.Vector3().subVectors(c, b);

      // Points must not be coincident with B
      const baLength = ba.length();
      const bcLength = bc.length();
      if (baLength < 1e-10 || bcLength < 1e-10) return false;

      // Points must not be collinear (cross product magnitude must be non-zero)
      const cross = new THREE.Vector3().crossVectors(ba, bc);
      return cross.length() > 1e-10;
    });

/**
 * Reference implementation of angle calculation using the dot product formula.
 * Returns the angle at vertex B in degrees.
 */
function referenceAngle(a, b, c) {
  const ba = new THREE.Vector3().subVectors(a, b);
  const bc = new THREE.Vector3().subVectors(c, b);

  const dot = ba.dot(bc);
  const magnitudeProduct = ba.length() * bc.length();

  const cosAngle = Math.max(-1, Math.min(1, dot / magnitudeProduct));
  const radians = Math.acos(cosAngle);
  return radians * (180 / Math.PI);
}

describe('Property 10: Angle calculation correctness', () => {
  it('angle at vertex B equals arccos((BA·BC)/(|BA|×|BC|)) in degrees for non-collinear points', () => {
    fc.assert(
      fc.property(nonCollinearTriple(), ([a, b, c]) => {
        const result = calculateAngle(a, b, c);
        const expected = referenceAngle(a, b, c);

        // Both should produce a valid angle between 0 and 180 degrees
        expect(result).toBeGreaterThanOrEqual(0);
        expect(result).toBeLessThanOrEqual(180);

        // The result should match the reference calculation to 2 decimal places
        expect(Math.abs(result - expected)).toBeLessThan(0.01);
      }),
      { numRuns: 100 }
    );
  });

  it('angle result is always between 0 and 180 degrees for non-collinear points', () => {
    fc.assert(
      fc.property(nonCollinearTriple(), ([a, b, c]) => {
        const result = calculateAngle(a, b, c);
        expect(result).toBeGreaterThanOrEqual(0);
        expect(result).toBeLessThanOrEqual(180);
      }),
      { numRuns: 100 }
    );
  });

  it('angle is symmetric: angle(A,B,C) equals angle(C,B,A)', () => {
    fc.assert(
      fc.property(nonCollinearTriple(), ([a, b, c]) => {
        const angleABC = calculateAngle(a, b, c);
        const angleCBA = calculateAngle(c, b, a);

        // The angle at B should be the same regardless of whether we go A->B->C or C->B->A
        expect(Math.abs(angleABC - angleCBA)).toBeLessThan(0.01);
      }),
      { numRuns: 100 }
    );
  });
});
