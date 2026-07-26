---
inclusion: auto
---

# Python Flask Project Structure Rules

Follow the Flask application layout based on the [Real Python Application Layouts guide](https://realpython.com/python-application-layouts/).

## Required Project Structure

```
project_name/
│
├── project_name/
│   ├── __init__.py
│   ├── db.py
│   ├── schema.sql
│   ├── auth.py
│   ├── blog.py
│   ├── templates/
│   │   ├── base.html
│   │   ├── auth/
│   │   │   ├── login.html
│   │   │   └── register.html
│   │   └── blog/
│   │       ├── create.html
│   │       ├── index.html
│   │       └── update.html
│   └── static/
│       └── style.css
│
├── tests/
│   ├── conftest.py
│   ├── data.sql
│   ├── test_factory.py
│   ├── test_db.py
│   ├── test_auth.py
│   └── test_blog.py
│
├── venv/
│
├── .gitignore
├── setup.py
└── MANIFEST.in
```

## Rules

1. **Package-based structure**: The Flask application must be structured as a Python package (directory with `__init__.py`), not a single script file.

2. **Application factory pattern**: Use `__init__.py` as the application factory. Create the Flask app instance using a `create_app()` function inside `__init__.py`.

3. **Templates inside the package**: All HTML templates must reside inside the application package directory under a `templates/` subdirectory. Organize templates into subdirectories matching their blueprint/module (e.g., `templates/auth/`, `templates/blog/`).

4. **Static files inside the package**: All static assets (CSS, JS, images) must reside inside the application package directory under a `static/` subdirectory.

5. **Tests outside the package**: Tests must be in a separate top-level `tests/` directory, not inside the application package. Test file names should mirror the modules they test (e.g., `test_auth.py` tests `auth.py`).

6. **Use `conftest.py` for test fixtures**: Shared test fixtures and configuration go in `tests/conftest.py`.

7. **Virtual environment**: Use a `venv/` directory for the virtual environment. Always add `venv/` to `.gitignore`.

8. **Database schema**: Keep SQL schema definitions in `.sql` files within the application package (e.g., `schema.sql`).

9. **Blueprints for modularity**: Organize related views into Flask Blueprints. Each blueprint should be its own module file (e.g., `auth.py`, `blog.py`).

10. **Top-level files**:
    - `.gitignore` — Must exclude `venv/`, `__pycache__/`, `*.pyc`, `instance/`, `.env`
    - `setup.py` — Package installation and dependency declaration
    - `MANIFEST.in` — Include non-Python files (templates, static, SQL) in distributions
    - `README.md` — Project documentation

11. **No application logic in top-level directory**: All Python application code must live inside the application package. The top-level directory should only contain configuration, documentation, and tooling files.

12. **Instance folder for secrets**: Use Flask's `instance/` folder for configuration files containing secrets. Never commit `instance/` to version control.

## Naming Conventions

- Project directory and package directory share the same name (lowercase, underscores for multi-word)
- Blueprint modules: lowercase, descriptive names (`auth.py`, `blog.py`, `api.py`)
- Template subdirectories: match their blueprint name
- Test files: prefix with `test_` followed by the module name they test

## Dependencies

- Declare dependencies in `setup.py` using `install_requires`
- Use `extras_require` for development/test dependencies
- Pin versions for reproducible builds

## Source

Content was rephrased for compliance with licensing restrictions. Based on the Flask project layout from [Real Python's Python Application Layouts guide](https://realpython.com/python-application-layouts/).
