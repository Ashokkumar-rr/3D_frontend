"""3D Build View Backend - Flask Application Factory."""

import os
from flask import Flask, jsonify
from flask_cors import CORS
from werkzeug.exceptions import HTTPException


def create_app(test_config=None):
    """Create and configure the Flask application.

    Args:
        test_config: Optional dictionary of configuration overrides for testing.

    Returns:
        Configured Flask application instance.
    """
    app = Flask(__name__, instance_relative_config=True)

    app.config.from_mapping(
        SECRET_KEY="dev",
        DATABASE=os.path.join(app.instance_path, "backend.sqlite"),
        UPLOAD_FOLDER=os.path.join(app.instance_path, "uploads"),
        MODEL_FOLDER=os.path.join(app.instance_path, "models"),
        CELERY_BROKER_URL="redis://localhost:6379/0",
        CELERY_RESULT_BACKEND="redis://localhost:6379/0",
    )

    if test_config is None:
        app.config.from_pyfile("config.py", silent=True)
    else:
        app.config.from_mapping(test_config)

    os.makedirs(app.instance_path, exist_ok=True)
    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
    os.makedirs(app.config["MODEL_FOLDER"], exist_ok=True)

    CORS(app)

    # Register global error handlers
    _register_error_handlers(app)

    from . import db
    db.init_app(app)

    from . import projects
    app.register_blueprint(projects.bp)

    from . import uploads
    app.register_blueprint(uploads.bp)

    from . import reconstructions
    app.register_blueprint(reconstructions.bp)

    from . import models
    app.register_blueprint(models.bp)

    return app


def _register_error_handlers(app):
    """Register global error handlers that return the standard JSON envelope.

    All error responses follow the format:
        { "status": "error", "data": null, "error": { "code": "...", "message": "..." } }
    """

    @app.errorhandler(400)
    def bad_request(e):
        return jsonify({
            "status": "error",
            "data": None,
            "error": {
                "code": "VALIDATION_ERROR",
                "message": e.description if isinstance(e, HTTPException) else "Bad request",
            },
        }), 400

    @app.errorhandler(404)
    def not_found(e):
        return jsonify({
            "status": "error",
            "data": None,
            "error": {
                "code": "NOT_FOUND",
                "message": e.description if isinstance(e, HTTPException) else "Resource not found",
            },
        }), 404

    @app.errorhandler(409)
    def conflict(e):
        return jsonify({
            "status": "error",
            "data": None,
            "error": {
                "code": "MODEL_NOT_READY",
                "message": e.description if isinstance(e, HTTPException) else "Resource conflict",
            },
        }), 409

    @app.errorhandler(500)
    def internal_error(e):
        # Do not expose internal error details to the client
        app.logger.error(f"Internal server error: {e}")
        return jsonify({
            "status": "error",
            "data": None,
            "error": {
                "code": "INTERNAL_ERROR",
                "message": "An internal server error occurred.",
            },
        }), 500
