import { describe, it, expect } from 'vitest';
import * as fc from 'fast-check';
import * as THREE from 'three';
import { calculatePolygonArea } from './measurements.js';

/**
 * Property 11: Polygon area correctness
 * 
 * For any set of 3 or more coplanar 3D points, the area Measurement_Tool SHALL
 * return the polygon area computed via the cross-product summation method
 * (Newell's method), formatted to two decimal places.
 * 
 * **Validates: Requirements 6.3, 6.6**
 */

/**
 * Reference implementation of Newell's method for verification.
 * Computes polygon area from an array of Vector3 points.
 */
function newellMethodArea(points) {
    if (points.length < 3) return 0;

    let nx = 0, ny = 0, nz = 0;

    for (let i = 0; i < points.length; i++) {
        const current = points[i];
        const next = points[(i + 1) % points.length];

        nx += (current.y - next.y) * (current.z + next.z);
        ny += (current.z - next.z) * (current.x + next.x);
        nz += (current.x - next.x) * (current.y + next.y);
    }

    return Math.sqrt(nx * nx + ny * ny + nz * nz) / 2;
}

/**
 * Compute triangle area using cross product: 0.5 * |AB x AC|
 */
function triangleAreaCrossProduct(a, b, c) {
    const ab = new THREE.Vector3().subVectors(b, a);
    const ac = new THREE.Vector3().subVectors(c, a);
    const cross = new THREE.Vector3().crossVectors(ab, ac);
    return cross.length() / 2;
}

// Arbitrary for finite floats in a reasonable range to avoid overflow
const finiteFloat = fc.double({ min: -1000, max: 1000, noNaN: true, noDefaultInfinity: true });

// Arbitrary for a 3D point (Vector3)
const arbVector3 = fc.tuple(finiteFloat, finiteFloat, finiteFloat)
    .map(([x, y, z]) => new THREE.Vector3(x, y, z));

// Generate a triangle (3 non-degenerate coplanar points - any 3 points are coplanar)
const arbTriangle = fc.tuple(arbVector3, arbVector3, arbVector3)
    .filter(([a, b, c]) => {
        // Filter out degenerate triangles (collinear points)
        const ab = new THREE.Vector3().subVectors(b, a);
        const ac = new THREE.Vector3().subVectors(c, a);
        const cross = new THREE.Vector3().crossVectors(ab, ac);
        return cross.length() > 1e-6;
    });

// Generate a coplanar quadrilateral (rectangle in a random plane)
// Strategy: pick an origin, two orthogonal vectors in a plane, and generate 4 points on that plane
const arbCoplanarQuad = fc.tuple(
    arbVector3, // origin
    finiteFloat, finiteFloat, // width, height (non-zero)
    fc.double({ min: 0, max: Math.PI * 2, noNaN: true, noDefaultInfinity: true }), // rotation angle for the plane
    fc.double({ min: 0, max: Math.PI, noNaN: true, noDefaultInfinity: true }) // tilt angle
).filter(([_origin, w, h, _rot, _tilt]) => {
    return Math.abs(w) > 0.01 && Math.abs(h) > 0.01;
}).map(([origin, w, h, rot, tilt]) => {
    // Create two orthogonal unit vectors to define a plane
    const u = new THREE.Vector3(
        Math.cos(rot) * Math.cos(tilt),
        Math.sin(rot) * Math.cos(tilt),
        Math.sin(tilt)
    ).normalize();

    // Create a perpendicular vector
    const arbitrary = Math.abs(u.x) < 0.9
        ? new THREE.Vector3(1, 0, 0)
        : new THREE.Vector3(0, 1, 0);
    const v = new THREE.Vector3().crossVectors(u, arbitrary).normalize();

    // Generate 4 rectangle corners on this plane
    const p0 = origin.clone();
    const p1 = origin.clone().add(u.clone().multiplyScalar(w));
    const p2 = origin.clone().add(u.clone().multiplyScalar(w)).add(v.clone().multiplyScalar(h));
    const p3 = origin.clone().add(v.clone().multiplyScalar(h));

    const expectedArea = Math.abs(w) * Math.abs(h);

    return { points: [p0, p1, p2, p3], expectedArea };
});

// Generate a coplanar polygon with N vertices on a known plane (convex, on XY plane)
const arbCoplanarNgon = fc.tuple(
    fc.integer({ min: 3, max: 10 }), // number of vertices
    fc.double({ min: 0.1, max: 100, noNaN: true, noDefaultInfinity: true }), // radius
    arbVector3 // center offset
).map(([n, radius, center]) => {
    // Generate a regular polygon on XY plane centered at the given point
    const points = [];
    for (let i = 0; i < n; i++) {
        const angle = (2 * Math.PI * i) / n;
        points.push(new THREE.Vector3(
            center.x + radius * Math.cos(angle),
            center.y + radius * Math.sin(angle),
            center.z // all on same z-plane
        ));
    }
    // Area of a regular n-gon with circumradius r: (n * r^2 * sin(2π/n)) / 2
    const expectedArea = (n * radius * radius * Math.sin((2 * Math.PI) / n)) / 2;
    return { points, expectedArea };
});

describe('Property 11: Polygon area correctness', () => {
    it('triangle area matches Newell\'s method result', () => {
        fc.assert(
            fc.property(arbTriangle, ([a, b, c]) => {
                const points = [a, b, c];
                const computed = calculatePolygonArea(points);
                const expected = newellMethodArea(points);

                // Verify to 2 decimal places
                expect(parseFloat(computed.toFixed(2)))
                    .toBeCloseTo(parseFloat(expected.toFixed(2)), 2);
            }),
            { numRuns: 200 }
        );
    });

    it('triangle area matches cross-product formula', () => {
        fc.assert(
            fc.property(arbTriangle, ([a, b, c]) => {
                const computed = calculatePolygonArea([a, b, c]);
                const expected = triangleAreaCrossProduct(a, b, c);

                // Both methods should agree to 2 decimal places
                expect(parseFloat(computed.toFixed(2)))
                    .toBeCloseTo(parseFloat(expected.toFixed(2)), 2);
            }),
            { numRuns: 200 }
        );
    });

    it('rectangle area matches width * height on arbitrary plane', () => {
        fc.assert(
            fc.property(arbCoplanarQuad, ({ points, expectedArea }) => {
                const computed = calculatePolygonArea(points);

                // Verify to 2 decimal places
                expect(parseFloat(computed.toFixed(2)))
                    .toBeCloseTo(parseFloat(expectedArea.toFixed(2)), 2);
            }),
            { numRuns: 200 }
        );
    });

    it('regular n-gon area matches geometric formula', () => {
        fc.assert(
            fc.property(arbCoplanarNgon, ({ points, expectedArea }) => {
                const computed = calculatePolygonArea(points);

                // Verify to 2 decimal places
                expect(parseFloat(computed.toFixed(2)))
                    .toBeCloseTo(parseFloat(expectedArea.toFixed(2)), 2);
            }),
            { numRuns: 200 }
        );
    });

    it('area is always non-negative for any polygon', () => {
        fc.assert(
            fc.property(
                fc.array(arbVector3, { minLength: 3, maxLength: 8 }),
                (points) => {
                    const area = calculatePolygonArea(points);
                    expect(area).toBeGreaterThanOrEqual(0);
                }
            ),
            { numRuns: 200 }
        );
    });

    it('degenerate polygon (fewer than 3 points) returns 0', () => {
        fc.assert(
            fc.property(
                fc.array(arbVector3, { minLength: 0, maxLength: 2 }),
                (points) => {
                    const area = calculatePolygonArea(points);
                    expect(area).toBe(0);
                }
            ),
            { numRuns: 50 }
        );
    });
});
