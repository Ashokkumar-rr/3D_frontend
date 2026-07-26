import { describe, it, expect, vi } from 'vitest';
import { getLoaderForFormat, createProgressiveLoader } from './loaders.js';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { OBJLoader } from 'three/examples/jsm/loaders/OBJLoader.js';
import { PLYLoader } from 'three/examples/jsm/loaders/PLYLoader.js';

describe('getLoaderForFormat', () => {
  it('returns GLTFLoader for "gltf" format', () => {
    expect(getLoaderForFormat('gltf')).toBe(GLTFLoader);
  });

  it('returns OBJLoader for "obj" format', () => {
    expect(getLoaderForFormat('obj')).toBe(OBJLoader);
  });

  it('returns PLYLoader for "ply" format', () => {
    expect(getLoaderForFormat('ply')).toBe(PLYLoader);
  });

  it('is case-insensitive', () => {
    expect(getLoaderForFormat('GLTF')).toBe(GLTFLoader);
    expect(getLoaderForFormat('Obj')).toBe(OBJLoader);
    expect(getLoaderForFormat('PLY')).toBe(PLYLoader);
  });

  it('trims whitespace from format', () => {
    expect(getLoaderForFormat(' gltf ')).toBe(GLTFLoader);
  });

  it('throws error for unsupported format', () => {
    expect(() => getLoaderForFormat('stl')).toThrow('Unsupported model format: "stl"');
  });

  it('throws error for empty format', () => {
    expect(() => getLoaderForFormat('')).toThrow('Unsupported model format');
  });

  it('throws error for null format', () => {
    expect(() => getLoaderForFormat(null)).toThrow('Unsupported model format');
  });
});

describe('createProgressiveLoader', () => {
  it('throws error for unsupported format', () => {
    expect(() => createProgressiveLoader('stl', 'http://example.com/model.stl'))
      .toThrow('Unsupported model format');
  });

  it('returns a promise for valid formats', () => {
    // Mock the loader's load method to avoid actual network requests
    const mockLoad = vi.fn();
    vi.spyOn(GLTFLoader.prototype, 'load').mockImplementation(mockLoad);

    const result = createProgressiveLoader('gltf', 'http://example.com/model.glb');
    expect(result).toBeInstanceOf(Promise);

    vi.restoreAllMocks();
  });

  it('resolves with result when load succeeds', async () => {
    const mockResult = { scene: {} };
    vi.spyOn(GLTFLoader.prototype, 'load').mockImplementation(
      (url, onLoad) => {
        onLoad(mockResult);
      }
    );

    const result = await createProgressiveLoader('gltf', 'http://example.com/model.glb');
    expect(result).toBe(mockResult);

    vi.restoreAllMocks();
  });

  it('rejects with error when load fails', async () => {
    vi.spyOn(GLTFLoader.prototype, 'load').mockImplementation(
      (url, onLoad, onProgress, onError) => {
        onError(new Error('Network error'));
      }
    );

    await expect(
      createProgressiveLoader('gltf', 'http://example.com/model.glb')
    ).rejects.toThrow('Network error');

    vi.restoreAllMocks();
  });

  it('calls onProgress with computed percent when event is computable', async () => {
    const progressData = [];
    vi.spyOn(GLTFLoader.prototype, 'load').mockImplementation(
      (url, onLoad, onProgress) => {
        // Simulate progress events
        onProgress({ lengthComputable: true, loaded: 500, total: 1000 });
        onProgress({ lengthComputable: true, loaded: 1000, total: 1000 });
        onLoad({});
      }
    );

    await createProgressiveLoader('gltf', 'http://example.com/model.glb', (progress) => {
      progressData.push(progress);
    });

    expect(progressData).toHaveLength(2);
    expect(progressData[0]).toEqual({ loaded: 500, total: 1000, percent: 50 });
    expect(progressData[1]).toEqual({ loaded: 1000, total: 1000, percent: 100 });

    vi.restoreAllMocks();
  });

  it('calls onProgress with zero percent when length not computable', async () => {
    const progressData = [];
    vi.spyOn(GLTFLoader.prototype, 'load').mockImplementation(
      (url, onLoad, onProgress) => {
        onProgress({ lengthComputable: false, loaded: 500 });
        onLoad({});
      }
    );

    await createProgressiveLoader('gltf', 'http://example.com/model.glb', (progress) => {
      progressData.push(progress);
    });

    expect(progressData).toHaveLength(1);
    expect(progressData[0]).toEqual({ loaded: 500, total: 0, percent: 0 });

    vi.restoreAllMocks();
  });
});
