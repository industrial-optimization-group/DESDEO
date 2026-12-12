# This justfile defines several recipes to run tests and other useful scripts.
#
# To execute a recipe, issue the command "just <recipe>". Requires `just`,
# which is installed automatically as a dev dependency via `uv sync`
# (PyPI package: rust-just).
#
# Run "just --list" to see all available recipes.
#
# Recipes are single commands that run both in sh (Linux, macOS) and in
# PowerShell (Windows), so keep sh-only syntax (`&&`, `VAR=value cmd`) out of
# them: use the [working-directory] and [env] attributes instead.

set windows-shell := ["powershell.exe", "-NoLogo", "-NoProfile", "-Command"]

# Default recipe: list available recipes
default:
    @just --list

# Pytest configuration (can be overridden, e.g., `just PYTEST_SKIP="" test`)
#
# Tests run in parallel with at most TEST_WORKERS processes. Each worker takes
# roughly 0.6-1.5 GB of memory, so the default of 4 keeps a run within about
# 4-6 GB. Set the DESDEO_TEST_WORKERS environment variable to use more (or
# fewer) workers, e.g., `DESDEO_TEST_WORKERS=8 just test`.

TEST_WORKERS := env("DESDEO_TEST_WORKERS", "4")
PYTEST := "pytest -n auto --maxprocesses " + TEST_WORKERS
PYTEST_SKIP := '-m "not slow and not fixme"'
PYTEST_OPTS := "--disable-warnings"
TEST_API_PATH := "./desdeo/api/tests"

# Optionally, give test files or directories, e.g., `just test tests/test_ea.py`.
# Run the typical tests, skipping slow tests and tests marked to be skipped.
test *ARGS:
    {{ PYTEST }} {{ PYTEST_SKIP }} {{ PYTEST_OPTS }} {{ ARGS }}

# Run only the slow tests (heavy solver and benchmark tests).
test-slow *ARGS:
    {{ PYTEST }} -m "slow and not fixme" {{ PYTEST_OPTS }} {{ ARGS }}

# Run the typical and the slow tests, as the CI does.
test-full *ARGS:
    {{ PYTEST }} -m "not fixme" {{ PYTEST_OPTS }} {{ ARGS }}

# Run only the API tests.
test-api:
    {{ PYTEST }} {{ PYTEST_SKIP }} {{ PYTEST_OPTS }} {{ TEST_API_PATH }}

# Run all tests regardless of marks. This can be very slow.
test-all:
    {{ PYTEST }}

# Run only necessary tests given the changes in the code (pytest-testmon).
# NOTE: testmon must be run WITHOUT xdist (`-n auto`) and WITHOUT a `-m` mark
# expression. Either one stops testmon from saving a stable baseline, so it
# silently reruns the whole suite every time. Hence no PYTEST/PYTEST_SKIP here.
# Instead, TESTMON_SKIP_FIXME makes the root conftest skip `fixme` tests (the
# testmon-friendly equivalent of `-m "not fixme"`).
[doc("Run only the tests affected by changes in the code (pytest-testmon).")]
[env("TESTMON_SKIP_FIXME", "1")]
test-changes:
    pytest --testmon {{ PYTEST_OPTS }}

# Rerun the last failures only.
test-failures:
    {{ PYTEST }} --lf {{ PYTEST_SKIP }} {{ PYTEST_OPTS }}

# Run the web UI unit tests (vitest).
[working-directory("webui")]
test-webui:
    npx vitest run --config vitest.config.ts

# Run all tests (Python + WebUI).
test-everything: test test-webui

# Run the web-API and web-GUI for local development.
fullstack:
    python run_fullstack.py

# Serve docs locally (fast rebuild).
docs-fast:
    mkdocs serve -f mkdocs.yml

# Serve docs locally (ReadTheDocs config).
docs-rtd:
    mkdocs serve -f mkdocs.rtd.yml

# Run pre-commit hooks on staged files.
lint:
    pre-commit run

# run pre-commit hooks on all files.
lint-all:
    pre-commit run --all-files

# Generate the OpenAPI specification used by the documentation.
docs-openapi:
    python -m scripts.generate_openapi

# Generate the database ER diagram used by the documentation.
docs-erd:
    python -m scripts.generate_erd

# Generate both documentation artifacts.
docs-gen:
    just docs-openapi
    just docs-erd