import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, waitFor, fireEvent } from '@testing-library/react';
import ProjectList from './ProjectList';

// Mock the api service module
vi.mock('../services/api', () => ({
  createProject: vi.fn(),
  listProjects: vi.fn(),
  deleteProject: vi.fn(),
}));

import { createProject, listProjects, deleteProject } from '../services/api';

beforeEach(() => {
  vi.clearAllMocks();
});

describe('ProjectList', () => {
  it('displays loading state initially', () => {
    listProjects.mockReturnValue(new Promise(() => {})); // never resolves
    render(<ProjectList />);
    expect(screen.getByText('Loading projects...')).toBeInTheDocument();
  });

  it('displays projects from the API', async () => {
    listProjects.mockResolvedValue([
      { id: 'p1', name: 'Site Alpha', status: 'completed', created_at: '2024-06-01T10:00:00Z' },
      { id: 'p2', name: 'Building B', status: 'processing', created_at: '2024-06-02T12:00:00Z' },
    ]);

    render(<ProjectList />);

    await waitFor(() => {
      expect(screen.getByText('Site Alpha')).toBeInTheDocument();
      expect(screen.getByText('Building B')).toBeInTheDocument();
    });

    expect(screen.getByText('completed')).toBeInTheDocument();
    expect(screen.getByText('processing')).toBeInTheDocument();
  });

  it('displays empty state when no projects exist', async () => {
    listProjects.mockResolvedValue([]);
    render(<ProjectList />);

    await waitFor(() => {
      expect(screen.getByText('No projects yet. Create one to get started.')).toBeInTheDocument();
    });
  });

  it('displays error state and retry button on API failure', async () => {
    listProjects.mockRejectedValue(new Error('Network error'));
    render(<ProjectList />);

    await waitFor(() => {
      expect(screen.getByText('Network error')).toBeInTheDocument();
    });

    expect(screen.getByText('Retry')).toBeInTheDocument();
  });

  it('retries loading projects when Retry is clicked', async () => {
    listProjects.mockRejectedValueOnce(new Error('Network error'));
    render(<ProjectList />);

    await waitFor(() => {
      expect(screen.getByText('Network error')).toBeInTheDocument();
    });

    listProjects.mockResolvedValueOnce([
      { id: 'p1', name: 'Test Project', status: 'pending', created_at: '2024-01-01' },
    ]);

    fireEvent.click(screen.getByText('Retry'));

    await waitFor(() => {
      expect(screen.getByText('Test Project')).toBeInTheDocument();
    });
  });

  it('shows create form when "+ New Project" is clicked', async () => {
    listProjects.mockResolvedValue([]);
    render(<ProjectList />);

    await waitFor(() => {
      expect(screen.queryByText('Loading projects...')).not.toBeInTheDocument();
    });

    fireEvent.click(screen.getByText('+ New Project'));
    expect(screen.getByLabelText('Project Name *')).toBeInTheDocument();
    expect(screen.getByLabelText('Description')).toBeInTheDocument();
  });

  it('creates a project via the form', async () => {
    listProjects.mockResolvedValue([]);
    createProject.mockResolvedValue({ id: 'p1', name: 'New Site', description: 'A site', created_at: '2024-01-01' });

    render(<ProjectList />);

    await waitFor(() => {
      expect(screen.queryByText('Loading projects...')).not.toBeInTheDocument();
    });

    fireEvent.click(screen.getByText('+ New Project'));

    fireEvent.change(screen.getByLabelText('Project Name *'), { target: { value: 'New Site' } });
    fireEvent.change(screen.getByLabelText('Description'), { target: { value: 'A site' } });

    // After creation, listProjects is called again
    listProjects.mockResolvedValue([
      { id: 'p1', name: 'New Site', status: null, created_at: '2024-01-01' },
    ]);

    fireEvent.click(screen.getByText('Create Project'));

    await waitFor(() => {
      expect(createProject).toHaveBeenCalledWith('New Site', 'A site');
    });

    await waitFor(() => {
      expect(screen.getByText('New Site')).toBeInTheDocument();
    });
  });

  it('displays create error when API fails', async () => {
    listProjects.mockResolvedValue([]);
    createProject.mockRejectedValue(new Error('Name is required'));

    render(<ProjectList />);

    await waitFor(() => {
      expect(screen.queryByText('Loading projects...')).not.toBeInTheDocument();
    });

    fireEvent.click(screen.getByText('+ New Project'));
    fireEvent.change(screen.getByLabelText('Project Name *'), { target: { value: 'Test' } });
    fireEvent.click(screen.getByText('Create Project'));

    await waitFor(() => {
      expect(screen.getByText('Name is required')).toBeInTheDocument();
    });
  });

  it('deletes a project when Delete is clicked', async () => {
    listProjects.mockResolvedValueOnce([
      { id: 'p1', name: 'Site Alpha', status: 'completed', created_at: '2024-06-01' },
    ]);
    deleteProject.mockResolvedValue(null);

    render(<ProjectList />);

    await waitFor(() => {
      expect(screen.getByText('Site Alpha')).toBeInTheDocument();
    });

    // After deletion, list returns empty
    listProjects.mockResolvedValue([]);

    fireEvent.click(screen.getByLabelText('Delete project Site Alpha'));

    await waitFor(() => {
      expect(deleteProject).toHaveBeenCalledWith('p1');
    });

    await waitFor(() => {
      expect(screen.queryByText('Site Alpha')).not.toBeInTheDocument();
    });
  });

  it('calls onSelectProject when a project is clicked', async () => {
    const onSelectProject = vi.fn();
    listProjects.mockResolvedValue([
      { id: 'p1', name: 'Site Alpha', status: 'completed', created_at: '2024-06-01' },
    ]);

    render(<ProjectList onSelectProject={onSelectProject} />);

    await waitFor(() => {
      expect(screen.getByText('Site Alpha')).toBeInTheDocument();
    });

    fireEvent.click(screen.getByText('Site Alpha'));
    expect(onSelectProject).toHaveBeenCalledWith(
      expect.objectContaining({ id: 'p1', name: 'Site Alpha' })
    );
  });

  it('shows status badge for projects without reconstruction', async () => {
    listProjects.mockResolvedValue([
      { id: 'p1', name: 'New Project', status: null, created_at: '2024-01-01' },
    ]);

    render(<ProjectList />);

    await waitFor(() => {
      expect(screen.getByText('No reconstruction')).toBeInTheDocument();
    });
  });
});
