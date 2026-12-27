"""Checks for the documentation this repository still keeps.

The model, the standards and the services are documented in the Java SDK, so the only
prose here is the README (also the PyPI landing page) and the two maintainer guides.
What the removed guides demonstrated is covered by tests/test_worked_examples.py.
"""

from __future__ import annotations

import ast
import importlib.util
import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
MARKDOWN_FILES = (
    "README.md",
    "CONTRIBUTING.md",
    "RELEASING.md",
    "SECURITY.md",
    "CHANGELOG.md",
)
FAMILIES = {
    "README.md": (
        "## Install",
        "## Inspect the SDK without reading its source",
        "## Start the services",
        "## Create, validate, save and read a passport",
        "## What this package contains",
        "## Versioning",
        "## Contributing and license",
    ),
    "CONTRIBUTING.md": (
        "## Set up the development environment",
        "## Checks",
        "## Live verification",
    ),
}
RAW_PREFIX = "https://raw.githubusercontent.com/CIR4FUN-EU/python-dpp-sdk/main/"
BLOB_PREFIX = "https://github.com/CIR4FUN-EU/python-dpp-sdk/blob/main/"


def _read(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


def _fences(text: str, language: str) -> list[str]:
    return re.findall(rf"```{language}\n(.*?)```", text, re.DOTALL)


def _validate_python_blocks(text: str) -> None:
    for block in _fences(text, "python"):
        tree = ast.parse(block)
        for node in ast.walk(tree):
            module = None
            if isinstance(node, ast.Import):
                module = node.names[0].name.split(".")[0]
            elif isinstance(node, ast.ImportFrom) and node.module:
                module = node.module.split(".")[0]
            if module:
                assert importlib.util.find_spec(module) is not None, module


def test_every_kept_document_parses_and_has_its_sections() -> None:
    for relative in MARKDOWN_FILES:
        text = _read(relative)
        assert not re.search(r"[A-Za-z]:\\\\", text), f"absolute Windows path in {relative}"
        for block in _fences(text, "json"):
            json.loads(block)
        _validate_python_blocks(text)
        for heading in FAMILIES.get(relative, ()):
            assert heading in text, f"{relative} is missing {heading}"


def test_relative_links_in_the_maintainer_guides_resolve() -> None:
    for relative in ("CONTRIBUTING.md", "RELEASING.md", "SECURITY.md"):
        for target in re.findall(r"\]\(([^)]+)\)", _read(relative)):
            if "://" in target or target.startswith("#"):
                continue
            path, _, _anchor = target.partition("#")
            assert (ROOT / path).exists(), f"{relative} links to a missing path: {target}"


def test_the_readme_renders_on_pypi_and_points_at_the_java_sdk() -> None:
    readme = _read("README.md")

    # PyPI cannot resolve repository-relative paths, so every link must be absolute.
    for target in re.findall(r"\]\(([^)]+)\)", readme) + re.findall(r'src="([^"]+)"', readme):
        assert "://" in target, f"relative link breaks on PyPI: {target}"
    for target in re.findall(rf"\]\({re.escape(BLOB_PREFIX)}([^)#]+)\)", readme):
        assert (ROOT / target).exists(), f"README links to a missing path: {target}"

    assert "https://github.com/CIR4FUN-EU/java-dpp-sdk" in readme
    assert "pip install dpp-sdk" in readme
    assert "deploy/compose.yaml" in readme
    assert "--pull always" in readme


def test_the_readme_documents_the_inspection_commands_the_package_provides() -> None:
    readme = _read("README.md")

    for command in ("clients", "errors", "aspects", "fields nameplate"):
        assert f"python -m dpp_sdk {command}" in readme


def test_the_readme_does_not_restate_what_the_java_sdk_documents() -> None:
    """Keeping this repository's prose small is the point; these are the old duplicates."""
    readme = _read("README.md")

    for duplicated in (
        "## Standards and limitations",
        "## Terms used here",
        "Clauses 4.2",
        "Annex B",
    ):
        assert duplicated not in readme, f"{duplicated} belongs to the Java SDK's documentation"


def test_consumer_documentation_does_not_repeat_version_numbers() -> None:
    version = re.search(r'__version__\s*=\s*"([^"]+)"', _read("src/dpp_sdk/__init__.py"))
    assert version is not None
    assert version.group(1) not in _read("README.md")


def test_the_corruption_checks_themselves_fail_on_a_bad_input(tmp_path: Path) -> None:
    temporary = tmp_path / "guide.md"
    temporary.write_text("```python\nfrom definitely_missing_sdk import value\n```\n", "utf-8")

    with pytest.raises(AssertionError):
        _validate_python_blocks(temporary.read_text(encoding="utf-8"))
