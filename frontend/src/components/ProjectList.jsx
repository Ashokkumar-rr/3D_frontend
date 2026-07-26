import { useState, useEffect, useCallback } from 'react';
import { createProject, listProjects, deleteProject } from '../services/api';

/**
 * Status indicator badge for project reconstruction state.
 */
function StatusBadge({ status }) {
  const statusStyles = {
    pending: { backgroundColor: '#f0ad4e', color: '#fff' },
    processing: { backgroundColor: '#5bc0de', color: '#fff' },
    completed: { backgroundColor: '#5cb85c', color: '#fff' },
    failed: { backgroundColor: '#d9534f', color: '#fff' },
    none: { backgroundColor: '#777', color: '#fff' },
  };

  const style = statusStyles[status] || statusStyles.none;
  const label = status || 'No reconstruction';

  return (
    <span
      className="status-badge"
      style={{
        ...style,
        padding: '2px 8px',
        borderRadius: '4px',
        fontSize: '0.75rem',
        fontWeight: 600,
        textTransform: 'capitalize',
      }}
      aria-label={`Status: ${label}`}
    >
      {label}
    </span>
  );
}

/**
 * ProjectList component displays all projects with status indicators
 * and supports create and delete project actions.
 *
 * Validates: Requirements 2.1, 2.2, 2.3, 2.4, 9.3
 */
export default function ProjectList({ onSelectProject }) {
  const [projects, setProjects] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  // Create project form state
  const [showCreateForm, setShowCreateForm] = useState(false);
  const [newName, setNewName] = useState('');
  const [newDescription, setNewDescription] = useState('');
  const [creating, setCreating] = useState(false);
  const [createError, setCreateError] = useState(null);

  // Delete confirmation state
  const [deletingId, setDeletingId] = useState(null);

  const fetchProjects = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await listProjects();
      setProjects(data);
    } catch (err) {
      setError(err.message || 'Failed to load projects');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchProjects();
  }, [fetchProjects]);

  async function handleCreate(e) {
    e.preventDefault();
    if (!newName.trim()) return;

    setCreating(true);
    setCreateError(null);
    try {
      await createProject(newName.trim(), newDescription.trim() || undefined);
      setNewName('');
      setNewDescription('');
      setShowCreateForm(false);
      await fetchProjects();
    } catch (err) {
      setCreateError(err.message || 'Failed to create project');
    } finally {
      setCreating(false);
    }
  }

  async function handleDelete(projectId) {
    setDeletingId(projectId);
    try {
      await deleteProject(projectId);
      await fetchProjects();
    } catch (err) {
      setError(err.message || 'Failed to delete project');
    } finally {
      setDeletingId(null);
    }
  }

  return (
    <section className="project-list" aria-label="Project list">
      <header style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '1rem' }}>
        <h2 style={{ margin: 0 }}>Projects</h2>
        <button
          onClick={() => setShowCreateForm(!showCreateForm)}
          aria-expanded={showCreateForm}
          style={{
            padding: '0.5rem 1rem',
            backgroundColor: '#4a90d9',
            color: '#fff',
            border: 'none',
            borderRadius: '4px',
            cursor: 'pointer',
            fontSize: '0.875rem',
          }}
        >
          {showCreateForm ? 'Cancel' : '+ New Project'}
        </button>
      </header>

      {/* Create Project Form */}
      {showCreateForm && (
        <form
          onSubmit={handleCreate}
          style={{
            marginBottom: '1rem',
            padding: '1rem',
            border: '1px solid #444',
            borderRadius: '6px',
            backgroundColor: '#2a2a2a',
          }}
          aria-label="Create new project"
        >
          <div style={{ marginBottom: '0.75rem' }}>
            <label htmlFor="project-name" style={{ display: 'block', marginBottom: '0.25rem', fontSize: '0.875rem' }}>
              Project Name *
            </label>
            <input
              id="project-name"
              type="text"
              value={newName}
              onChange={(e) => setNewName(e.target.value)}
              placeholder="Enter project name"
              required
              style={{
                width: '100%',
                padding: '0.5rem',
                borderRadius: '4px',
                border: '1px solid #555',
                backgroundColor: '#333',
                color: '#fff',
                boxSizing: 'border-box',
              }}
            />
          </div>
          <div style={{ marginBottom: '0.75rem' }}>
            <label htmlFor="project-description" style={{ display: 'block', marginBottom: '0.25rem', fontSize: '0.875rem' }}>
              Description
            </label>
            <textarea
              id="project-description"
              value={newDescription}
              onChange={(e) => setNewDescription(e.target.value)}
              placeholder="Optional project description"
              rows={3}
              style={{
                width: '100%',
                padding: '0.5rem',
                borderRadius: '4px',
                border: '1px solid #555',
                backgroundColor: '#333',
                color: '#fff',
                resize: 'vertical',
                boxSizing: 'border-box',
              }}
            />
          </div>
          {createError && (
            <p role="alert" style={{ color: '#d9534f', margin: '0.5rem 0', fontSize: '0.875rem' }}>
              {createError}
            </p>
          )}
          <button
            type="submit"
            disabled={creating || !newName.trim()}
            style={{
              padding: '0.5rem 1rem',
              backgroundColor: creating ? '#666' : '#5cb85c',
              color: '#fff',
              border: 'none',
              borderRadius: '4px',
              cursor: creating ? 'not-allowed' : 'pointer',
              fontSize: '0.875rem',
            }}
          >
            {creating ? 'Creating...' : 'Create Project'}
          </button>
        </form>
      )}

      {/* Error display */}
      {error && (
        <div role="alert" style={{ color: '#d9534f', marginBottom: '1rem', fontSize: '0.875rem' }}>
          <p style={{ margin: 0 }}>{error}</p>
          <button
            onClick={fetchProjects}
            style={{
              marginTop: '0.5rem',
              padding: '0.25rem 0.75rem',
              backgroundColor: 'transparent',
              color: '#4a90d9',
              border: '1px solid #4a90d9',
              borderRadius: '4px',
              cursor: 'pointer',
              fontSize: '0.875rem',
            }}
          >
            Retry
          </button>
        </div>
      )}

      {/* Loading state */}
      {loading && (
        <p aria-live="polite" style={{ color: '#aaa' }}>Loading projects...</p>
      )}

      {/* Project list */}
      {!loading && projects.length === 0 && !error && (
        <p style={{ color: '#aaa' }}>No projects yet. Create one to get started.</p>
      )}

      {!loading && projects.length > 0 && (
        <ul style={{ listStyle: 'none', padding: 0, margin: 0 }} role="list">
          {projects.map((project) => (
            <li
              key={project.id}
              style={{
                padding: '0.75rem 1rem',
                marginBottom: '0.5rem',
                border: '1px solid #444',
                borderRadius: '6px',
                backgroundColor: '#2a2a2a',
                display: 'flex',
                justifyContent: 'space-between',
                alignItems: 'center',
              }}
            >
              <div
                style={{ cursor: onSelectProject ? 'pointer' : 'default', flex: 1 }}
                onClick={() => onSelectProject && onSelectProject(project)}
                role={onSelectProject ? 'button' : undefined}
                tabIndex={onSelectProject ? 0 : undefined}
                onKeyDown={(e) => {
                  if (onSelectProject && (e.key === 'Enter' || e.key === ' ')) {
                    e.preventDefault();
                    onSelectProject(project);
                  }
                }}
              >
                <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem' }}>
                  <span style={{ fontWeight: 500 }}>{project.name}</span>
                  <StatusBadge status={project.status} />
                </div>
                {project.created_at && (
                  <div style={{ fontSize: '0.75rem', color: '#888', marginTop: '0.25rem' }}>
                    Created: {new Date(project.created_at).toLocaleDateString()}
                  </div>
                )}
              </div>
              <button
                onClick={(e) => {
                  e.stopPropagation();
                  handleDelete(project.id);
                }}
                disabled={deletingId === project.id}
                aria-label={`Delete project ${project.name}`}
                style={{
                  padding: '0.25rem 0.75rem',
                  backgroundColor: deletingId === project.id ? '#666' : 'transparent',
                  color: '#d9534f',
                  border: '1px solid #d9534f',
                  borderRadius: '4px',
                  cursor: deletingId === project.id ? 'not-allowed' : 'pointer',
                  fontSize: '0.875rem',
                  marginLeft: '1rem',
                }}
              >
                {deletingId === project.id ? 'Deleting...' : 'Delete'}
              </button>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
