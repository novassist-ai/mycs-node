# Python

[Documents](../README.md) / [Coding standards](README.md) / Python

Read the [common rules](README.md#common-rules) first. The base for this guide is [PEP 8](https://peps.python.org/pep-0008/) and the [Ruff documentation](https://docs.astral.sh/ruff/).

## Table of contents

- [Virtual environment](#virtual-environment)
- [Projects](#projects)
- [Format and lint](#format-and-lint)
- [Code](#code)
- [Errors and async](#errors-and-async)
- [Tests](#tests)
- [Checks](#checks)

## Virtual environment

The repository uses one Python virtual environment for all its Python projects. It is the `venv/` folder in the repository root.

- Do not make a virtual environment in a project folder.
- Do not use a different name, such as `.venv`.
- Do not install packages into the system Python.
- Do not commit `venv/`. The root `.gitignore` file excludes it.

Run these commands from the repository root:

```bash
python3 -m venv venv            # one time only
source venv/bin/activate        # PowerShell: ./venv/Scripts/Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e "path/to/project[dev]"
```

A script or an AI agent does not have to activate the environment. It can call `venv/bin/python` directly. On Windows, the path is `venv\Scripts\python.exe`.

All projects share one set of installed packages. Thus their dependency versions must be compatible. After you install a project, run `python -m pip check`.

A container image does not need `venv/`, because the image already isolates the packages.

If you use a tool that makes its own environment, set it to use the root `venv/`. For uv, set `UV_PROJECT_ENVIRONMENT` to the full path of `venv/`.

## Projects

- Put a `pyproject.toml` file in each project. Declare `requires-python`, the dependencies, and a `dev` group in `[project.optional-dependencies]`.
- Use the `src/` layout for a package.
- Set limits for dependency versions in a library. Do not set exact versions there.

## Format and lint

Use Ruff for the format, the import sequence, and the lint. Keep its default line length of 88 characters.

```toml
[tool.ruff.lint]
select = ["E4", "E7", "E9", "F", "I", "B", "UP", "SIM", "RUF"]

[tool.mypy]
strict = true
```

## Code

- Use `snake_case` for functions and modules, `PascalCase` for classes, and `UPPER_SNAKE_CASE` for constants.
- Add type hints to all functions. Use `list[str]` and `X | None`.
- Use `typing.Protocol` for a port between the core and an adapter.
- Use a frozen dataclass for internal data. Use Pydantic to validate external data.
- Do not use a mutable default argument.
- Use a context manager for each resource that you must close.
- Use `pathlib` for paths, and `logging` for logs. Do not use `print` in a library or a service.
- Use `Decimal` for money. Use `datetime` values that have a time zone.

## Errors and async

- Catch the specific exception. Do not use a bare `except`.
- Use `raise ... from error` to keep the cause.
- Do not make a blocking call in an async function. Use `asyncio.TaskGroup` for a group of tasks.
- Use `subprocess.run` with an argument list and `check=True`. Do not use `shell=True`.

## Tests

Use pytest. Use fixtures for shared data, and `pytest.mark.parametrize` for a table of cases.

## Checks

Activate `venv/`, and then run these commands from the project folder:

```bash
ruff format --check .
ruff check .
mypy src
pytest
```
