# Development Dockerfile for 3D Build View Backend
# Uses Python pipeline (no COLMAP dependency)

FROM python:3.11-slim

# Set environment variables
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    FLASK_APP=backend \
    RECONSTRUCTION_ENGINE=python

# Install system dependencies required by opencv-python and open3d
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgl1-mesa-glx \
    libglib2.0-0 \
    libsm6 \
    libxext6 \
    libxrender1 \
    && rm -rf /var/lib/apt/lists/*

# Set working directory
WORKDIR /app

# Copy setup.py first for dependency caching
COPY setup.py .

# Install Python dependencies
RUN pip install --no-cache-dir -e . && \
    pip install --no-cache-dir opencv-python numpy open3d trimesh

# Copy backend source code
COPY . .

# Expose Flask default port
EXPOSE 5000

# Run Flask development server
CMD ["flask", "run", "--host=0.0.0.0", "--port=5000"]
