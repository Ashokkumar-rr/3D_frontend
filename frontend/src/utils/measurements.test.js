import { describe, it, expect } from 'vitest';
import * as fc from 'fast-check';
import { calculateDistance } from './measurements.js';

/**
 * Property 9: Euclidean distance correctness
 * Generate random 3D point pairs; verify distance equals
 * √((x₂-x₁)² + (y₂-y₁)² + (z₂-z₁)²) to 2 decimal places.
 *
 * **Validates: Requirements 6.1, 6.6**
 */
describe('Property 9: Euclidean distance correctness', () => {
  it('calculateDistance matches manual Euclidean formula for random 3D point pairs', () => {
    fc.assert(
      fc.property(
        fc.float({ min: -1e6, max: 1e6, noNaN: true, noDefaultInfinity: true }),
        fc.float({ min: -1e6, max: 1e6, noNaN: true, noDefaultInfinity: true }),
        fc.float({ min: -1e6, max: 1e6, noNaN: true, noDefaultInfinity: true }),
        fc.float({ min: -1e6, max: 1e6, noNaN: true, noDefaultInfinity: true }),
        fc.float({ min: -1e6, max: 1e6, noNaN: true, noDefaultInfinity: true }),
        fc.float({ min: -1e6, max: 1e6, noNaN: true, noDefaultInfinity: true }),
        (x1, y1, z1, x2, y2, z2) => {
          // Create point objects mimicking THREE.Vector3
          const pointA = { x: x1, y: y1, z: z1 };
          const pointB = { x: x2, y: y2, z: z2 };

          const result = calculateDistance(pointA, pointB);

          // Manually compute Euclidean distance
          const dx = x2 - x1;
          const dy = y2 - y1;
          const dz = z2 - z1;
          const expected = Math.sqrt(dx * dx + dy * dy + dz * dz);

          // Verify to 2 decimal places
          expect(parseFloat(result.toFixed(2))).toBeCloseTo(
            parseFloat(expected.toFixed(2)),
            2
          );
        }
      ),
      { numRuns: 1000 }
    );
  });

  it('distance is always non-negative', () => {
    fc.assert(
      fc.property(
        fc.float({ min: -1e6, max: 1e6, noNaN: true, noDefaultInfinity: true }),
        fc.float({ min: -1e6, max: 1e6, noNaN: true, noDefaultInfinity: true }),
        fc.float({ min: -1e6, max: 1e6, noNaN: true, noDefaultInfinity: true }),
        fc.float({ min: -1e6, max: 1e6, noNaN: true, noDefaultInfinity: true }),
        fc.float({ min: -1e6, max: 1e6, noNaN: true, noDefaultInfinity: true }),
        fc.float({ min: -1e6, max: 1e6, noNaN: true, noDefaultInfinity: true }),
        (x1, y1, z1, x2, y2, z2) => {
          const pointA = { x: x1, y: y1, z: z1 };
          const pointB = { x: x2, y: y2, z: z2 };

          const result = calculateDistance(pointA, pointB);
          expect(result).toBeGreaterThanOrEqual(0);
        }
      ),
      { numRuns: 500 }
    );
  });

  it('distance from a point to itself is zero', () => {
    fc.assert(
      fc.property(
        fc.float({ min: -1e6, max: 1e6, noNaN: true, noDefaultInfinity: true }),
        fc.float({ min: -1e6, max: 1e6, noNaN: true, noDefaultInfinity: true }),
        fc.float({ min: -1e6, max: 1e6, noNaN: true, noDefaultInfinity: true }),
        (x, y, z) => {
          const point = { x, y, z };
          const result = calculateDistance(point, point);
          expect(result).toBe(0);
        }
      ),
      { numRuns: 500 }
    );
  });
});
