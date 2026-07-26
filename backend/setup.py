"""Setup configuration for the 3D Build View Backend package."""

from setuptools import find_packages, setup

setup(
    name="backend",
    version="0.1.0",
    description="3D Build View - Flask Backend Service",
    packages=find_packages(),
    include_package_data=True,
    install_requires=[
        "Flask>=3.0.0",
        "Flask-CORS>=4.0.0",
        "Celery>=5.3.0",
        "redis>=5.0.0",
    ],
    extras_require={
        "dev": [
            "pytest",
            "pytest-cov",
            "hypothesis",
        ],
    },
)
