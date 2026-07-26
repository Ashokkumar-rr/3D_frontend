import * as THREE from 'three';

/**
 * Raycast from screen coordinates to find the intersection point on the model.
 * @param {THREE.Vector2} screenPos - Normalized device coordinates (-1 to 1)
 * @param {THREE.Camera} camera - The scene camera
 * @param {THREE.Scene} scene - The scene containing the model
 * @returns {THREE.Vector3 | null} - The intersection point or null
 */
export function raycastToModel(screenPos, camera, scene) {
    const raycaster = new THREE.Raycaster();
    raycaster.setFromCamera(screenPos, camera);

    const intersects = raycaster.intersectObjects(scene.children, true);
    if (intersects.length > 0) {
        return intersects[0].point.clone();
    }
    return null;
}

/**
 * Calculate Euclidean distance between two 3D points.
 * @param {THREE.Vector3} pointA
 * @param {THREE.Vector3} pointB
 * @returns {number} Distance in model units (meters)
 */
export function calculateDistance(pointA, pointB) {
    const dx = pointB.x - pointA.x;
    const dy = pointB.y - pointA.y;
    const dz = pointB.z - pointA.z;
    return Math.sqrt(dx * dx + dy * dy + dz * dz);
}

/**
 * Calculate the angle at point B formed by points A-B-C.
 * Uses the dot product formula: cos(θ) = (BA · BC) / (|BA| * |BC|)
 * @param {THREE.Vector3} pointA
 * @param {THREE.Vector3} pointB - The vertex of the angle
 * @param {THREE.Vector3} pointC
 * @returns {number} Angle in degrees
 */
export function calculateAngle(pointA, pointB, pointC) {
    const vectorBA = new THREE.Vector3().subVectors(pointA, pointB);
    const vectorBC = new THREE.Vector3().subVectors(pointC, pointB);

    const dot = vectorBA.dot(vectorBC);
    const magnitudeProduct = vectorBA.length() * vectorBC.length();

    if (magnitudeProduct === 0) return 0;

    const cosAngle = Math.max(-1, Math.min(1, dot / magnitudeProduct));
    const radians = Math.acos(cosAngle);
    return radians * (180 / Math.PI);
}

/**
 * Calculate the area of a polygon defined by 3 or more coplanar 3D points.
 * Uses the cross-product method (Newell's method for 3D polygons).
 * @param {THREE.Vector3[]} points - Array of 3+ points defining the polygon
 * @returns {number} Area in square model units (square meters)
 */
export function calculatePolygonArea(points) {
    if (points.length < 3) return 0;

    // Use cross-product summation (Newell's method)
    const normal = new THREE.Vector3(0, 0, 0);

    for (let i = 0; i < points.length; i++) {
        const current = points[i];
        const next = points[(i + 1) % points.length];

        normal.x += (current.y - next.y) * (current.z + next.z);
        normal.y += (current.z - next.z) * (current.x + next.x);
        normal.z += (current.x - next.x) * (current.y + next.y);
    }

    return normal.length() / 2;
}

/**
 * Format a measurement value to exactly two decimal places.
 * @param {number} value - The measurement value
 * @param {string} unit - The unit label (e.g., "m", "°", "m²")
 * @returns {string} Formatted measurement string
 */
export function formatMeasurement(value, unit) {
    return `${value.toFixed(2)} ${unit}`;
}
