/**
 * Model loader utilities for the 3D Build View application.
 *
 * Provides loader selection based on model format and progressive loading
 * with XHR progress tracking and Range request support.
 *
 * Requirements: 5.5, 4.3
 */

import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { OBJLoader } from 'three/examples/jsm/loaders/OBJLoader.js';
import { PLYLoader } from 'three/examples/jsm/loaders/PLYLoader.js';

/**
 * Supported model formats mapped to their Three.js loader classes.
 */
const LOADER_MAP = {
  gltf: GLTFLoader,
  obj: OBJLoader,
  ply: PLYLoader,
};

/**
 * Returns the appropriate Three.js loader class for the given model format.
 *
 * @param {'gltf' | 'obj' | 'ply'} format - The model format identifier.
 * @returns {typeof GLTFLoader | typeof OBJLoader | typeof PLYLoader} The loader class.
 * @throws {Error} If the format is not supported.
 */
export function getLoaderForFormat(format) {
  const normalizedFormat = (format || '').toLowerCase().trim();
  const LoaderClass = LOADER_MAP[normalizedFormat];

  if (!LoaderClass) {
    const supported = Object.keys(LOADER_MAP).join(', ');
    throw new Error(
      `Unsupported model format: "${format}". Supported formats: ${supported}`
    );
  }

  return LoaderClass;
}

/**
 * Creates a progressive loader that fetches a model with XHR progress tracking
 * and supports HTTP Range requests for partial/progressive loading.
 *
 * @param {'gltf' | 'obj' | 'ply'} format - The model format to load.
 * @param {string} url - The URL to fetch the model from.
 * @param {function} [onProgress] - Callback receiving { loaded, total, percent } on progress events.
 * @returns {Promise<object>} Resolves with the loaded model data (format-dependent).
 */
export function createProgressiveLoader(format, url, onProgress) {
  const LoaderClass = getLoaderForFormat(format);
  const loader = new LoaderClass();

  return new Promise((resolve, reject) => {
    // Configure the loading manager to use Range requests
    loader.load(
      url,
      (result) => {
        resolve(result);
      },
      (event) => {
        if (onProgress && event.lengthComputable) {
          onProgress({
            loaded: event.loaded,
            total: event.total,
            percent: Math.round((event.loaded / event.total) * 100),
          });
        } else if (onProgress) {
          // When total is unknown (no Content-Length), report loaded bytes only
          onProgress({
            loaded: event.loaded,
            total: 0,
            percent: 0,
          });
        }
      },
      (error) => {
        reject(
          error instanceof Error
            ? error
            : new Error(`Failed to load model from ${url}: ${error}`)
        );
      }
    );

    // Apply Range request headers via the loader's request header support
    if (loader.setRequestHeader) {
      loader.setRequestHeader({
        'Accept-Ranges': 'bytes',
      });
    }
  });
}

/**
 * Creates a progressive loader that uses explicit Range requests to load
 * a model in chunks, useful for very large model files.
 *
 * @param {string} url - The URL to fetch the model from.
 * @param {number} [chunkSize=1048576] - Size of each chunk in bytes (default 1 MB).
 * @param {function} [onProgress] - Callback receiving { loaded, total, percent } on progress events.
 * @returns {Promise<ArrayBuffer>} The complete model data as an ArrayBuffer.
 */
export async function loadWithRangeRequests(url, chunkSize = 1024 * 1024, onProgress) {
  // First, make a HEAD request to get the total file size
  const headResponse = await fetch(url, { method: 'HEAD' });

  if (!headResponse.ok) {
    throw new Error(`Failed to fetch model metadata: ${headResponse.status} ${headResponse.statusText}`);
  }

  const acceptRanges = headResponse.headers.get('Accept-Ranges');
  const contentLength = parseInt(headResponse.headers.get('Content-Length'), 10);

  // If Range requests are not supported or content-length is unknown, fall back to full fetch
  if (acceptRanges !== 'bytes' || !contentLength) {
    const response = await fetch(url);
    if (!response.ok) {
      throw new Error(`Failed to fetch model: ${response.status} ${response.statusText}`);
    }
    return response.arrayBuffer();
  }

  // Load in chunks using Range requests
  const totalSize = contentLength;
  const chunks = [];
  let loadedBytes = 0;

  while (loadedBytes < totalSize) {
    const start = loadedBytes;
    const end = Math.min(start + chunkSize - 1, totalSize - 1);

    const response = await fetch(url, {
      headers: {
        Range: `bytes=${start}-${end}`,
      },
    });

    if (!response.ok && response.status !== 206) {
      throw new Error(`Range request failed: ${response.status} ${response.statusText}`);
    }

    const chunk = await response.arrayBuffer();
    chunks.push(chunk);
    loadedBytes += chunk.byteLength;

    if (onProgress) {
      onProgress({
        loaded: loadedBytes,
        total: totalSize,
        percent: Math.round((loadedBytes / totalSize) * 100),
      });
    }
  }

  // Combine all chunks into a single ArrayBuffer
  const result = new Uint8Array(totalSize);
  let offset = 0;
  for (const chunk of chunks) {
    result.set(new Uint8Array(chunk), offset);
    offset += chunk.byteLength;
  }

  return result.buffer;
}
