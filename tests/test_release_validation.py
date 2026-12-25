"""Regression tests for release artifacts and publication workflow gates."""

from __future__ import annotations

import importlib.util
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
RELEASE_CHECKS = ROOT / "scripts" / "release_checks.py"
RELEASE_WORKFLOW = ROOT / ".github" / "workflows" / "release.yml"
MOCK_SERVICES_WORKFLOW = ROOT / ".github" / "workflows" / "mock-services-demo.yml"
CI_WORKFLOW = ROOT / ".github" / "workflows" / "ci.yml"
VERIFY_SCRIPT = ROOT / "scripts" / "verify.py"


def _release_checks():
    spec = importlib.util.spec_from_file_location("release_checks", RELEASE_CHECKS)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _current_package_version() -> str:
    return _release_checks()._package_version()


def test_archive_member_policy_rejects_local_environment_and_internal_paths() -> None:
    checks = _release_checks()
    forbidden = (
        ".mock-services-demo-venv/Lib/site-packages/httpx/__init__.py",
        ".venv/bin/python",
        "nested/env/lib/python3.12/site-packages/pydantic/__init__.py",
        "nested/dist-packages/httpx/__init__.py",
        "pyvenv.cfg",
        "nested/pyvenv.cfg",
        ".codex/task-logs/run.md",
        "AGENTS.md",
        "docs/python-agent-drafts/notes.md",
        "examples/mock-services-demo/verification-report.json",
        "build/output.whl",
        "dist/output.whl",
    )
    for member in forbidden:
        assert checks.is_forbidden_archive_member(member), member

    allowed = (
        f"dpp_sdk-{_current_package_version()}/README.md",
        f"dpp_sdk-{_current_package_version()}/docs/model-guide.md",
        f"dpp_sdk-{_current_package_version()}/docs/clients-guide.md",
        f"dpp_sdk-{_current_package_version()}/LICENSE",
        f"dpp_sdk-{_current_package_version()}/src/dpp_sdk/py.typed",
        f"dpp_sdk-{_current_package_version()}/tests/test_clients.py",
    )
    for member in allowed:
        assert not checks.is_forbidden_archive_member(member), member


def test_root_sdist_excludes_local_environment_and_generated_output(tmp_path: Path) -> None:
    output = tmp_path / "dist"
    result = subprocess.run(
        [sys.executable, "-m", "build", "--sdist", "--outdir", str(output)],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    archive = next(output.glob("dpp_sdk-*.tar.gz"))
    checks = _release_checks()
    with tarfile.open(archive) as source_distribution:
        names = {member.name for member in source_distribution.getmembers()}
        forbidden = [
            member.name
            for member in source_distribution.getmembers()
            if checks.is_forbidden_archive_member(member.name)
        ]
    assert forbidden == []
    root = f"dpp_sdk-{_current_package_version()}/docs/"
    assert root + "model-guide.md" in names
    assert root + "clients-guide.md" in names


def _build_sdist(checkout: Path, output: Path) -> Path:
    result = subprocess.run(
        [sys.executable, "-m", "build", "--sdist", "--outdir", str(output)],
        cwd=checkout,
        text=True,
        capture_output=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    return next(output.glob("dpp_sdk-*.tar.gz"))


def _archive_member_names(archive: Path) -> list[str]:
    with tarfile.open(archive) as source_distribution:
        return [member.name for member in source_distribution.getmembers()]


def test_root_sdist_excludes_fake_environment_from_copied_checkout(tmp_path: Path) -> None:
    checkout = tmp_path / "checkout"

    def ignore_workspace_site(directory: str, names: list[str]) -> set[str]:
        return set(
            shutil.ignore_patterns(
                ".git",
                ".codex",
                ".venv",
                "*-venv",
                "__pycache__",
                ".pytest-qa-*",
                ".pytest_cache",
                ".mypy_cache",
                ".ruff_cache",
                "build",
                "dist",
                "artifacts",
            )(directory, names)
        )

    shutil.copytree(
        ROOT,
        checkout,
        ignore=ignore_workspace_site,
    )
    environment = checkout / "src" / "dpp_sdk" / "archive-test-venv"
    metadata = environment / "Lib" / "site-packages" / "foreign_package-1.0.dist-info" / "METADATA"
    metadata.parent.mkdir(parents=True)
    (environment / "pyvenv.cfg").write_text("home = fake\n", encoding="utf-8")
    (environment / "bin").mkdir()
    (environment / "bin" / "python").write_text("fake executable\n", encoding="utf-8")
    metadata.write_text("Name: foreign-package\n", encoding="utf-8")
    (environment / "leak-marker.txt").write_text("must not be packaged\n", encoding="utf-8")

    checks = _release_checks()
    clean_members = _archive_member_names(_build_sdist(checkout, tmp_path / "clean"))
    assert not any(checks.is_forbidden_archive_member(member) for member in clean_members)

    pyproject = checkout / "pyproject.toml"
    compromised = pyproject.read_text(encoding="utf-8").replace('    "**/*-venv/**",\n', "")
    pyproject.write_text(compromised, encoding="utf-8")
    compromised_members = _archive_member_names(_build_sdist(checkout, tmp_path / "compromised"))
    leaked_members = [member for member in compromised_members if "archive-test-venv" in member]
    assert set(leaked_members) == {
        f"dpp_sdk-{_current_package_version()}/src/dpp_sdk/archive-test-venv/bin/python",
        f"dpp_sdk-{_current_package_version()}/src/dpp_sdk/archive-test-venv/leak-marker.txt",
    }
    assert all(checks.is_forbidden_archive_member(member) for member in leaked_members)


@pytest.mark.parametrize(
    ("tag", "package_version", "expected"),
    (
        ("v0.2.1", "0.2.1", True),
        ("v0.2.2", "0.2.1", False),
        ("v1.2.1", "0.2.1", False),
        ("v0.2.1-rc1", "0.2.1", False),
        ("release-0.2.1", "0.2.1", False),
        ("", "0.2.1", False),
        ("v0.2.1", "", False),
    ),
)
def test_tag_version_match_is_exact(tag: str, package_version: str, expected: bool) -> None:
    assert _release_checks().tag_matches_package_version(tag, package_version) is expected


def test_tag_version_cli_accepts_only_the_current_exact_tag() -> None:
    checks = _release_checks()
    package_version = _current_package_version()
    assert checks.main(["tag-version", f"v{package_version}"]) == 0
    assert checks.main(["tag-version", "v999.999.999"]) == 1


def test_package_version_cli_reports_the_current_package_version(
    capsys: pytest.CaptureFixture[str],
) -> None:
    checks = _release_checks()
    assert checks.main(["package-version"]) == 0
    assert capsys.readouterr().out.strip() == _current_package_version()


def test_0_6_0_release_surface_keeps_exact_sdk_consumers_in_sync() -> None:
    package_version = _current_package_version()
    package = (ROOT / "src" / "dpp_sdk" / "__init__.py").read_text(encoding="utf-8")
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    project = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    root_readme = (ROOT / "README.md").read_text(encoding="utf-8")
    demo_pyproject = (ROOT / "examples" / "mock-services-demo" / "pyproject.toml").read_text(
        encoding="utf-8"
    )
    demo_compose = (ROOT / "examples" / "mock-services-demo" / "compose.yaml").read_text(
        encoding="utf-8"
    )
    demo_readme = (ROOT / "examples" / "mock-services-demo" / "README.md").read_text(
        encoding="utf-8"
    )
    workflow = MOCK_SERVICES_WORKFLOW.read_text(encoding="utf-8")

    assert package_version == "0.6.0"
    assert f'__version__ = "{package_version}"' in package
    assert "## [0.4.0]" in changelog
    assert "## [0.5.0]" in changelog
    assert "## [0.6.0] - " in changelog
    assert "Breaking changes and migration" in changelog
    assert "DppRepoClient(base_url, codec, validate_dpp4fun)" in changelog
    assert "if not validation.is_valid" in changelog
    assert "passport.dpp_header.unique_product_identifier" in changelog
    assert "pip install dpp-sdk" in root_readme
    assert package_version not in root_readme
    assert "release candidate" not in root_readme.lower()
    assert "PyPI currently lists" not in root_readme
    assert "unpublished" not in changelog.lower()
    assert "release candidate" not in changelog.lower()
    assert f'dependencies = ["dpp-sdk=={package_version}", "httpx>=0.27"]' in demo_pyproject
    # The demo tracks the newest images the Java SDK publishes; integration runs pull them.
    assert "dpp-repo-api:latest" in demo_compose
    assert "dpp-registry-api:latest" in demo_compose
    assert "dpp-sdk==0.4.0" not in demo_readme
    assert "manifest unknown" not in demo_readme.lower()
    assert "remains unverified" not in demo_readme.lower()
    assert f"dpp_sdk-{package_version}-py3-none-any.whl" in workflow
    assert "default: 0.5.1" in workflow
    assert "          - 0.5.1" in workflow
    assert "env/0.5.1.env" in workflow
    assert 'Homepage = "https://github.com/CIR4FUN-EU/python-dpp-sdk"' in project
    assert 'Issues = "https://github.com/CIR4FUN-EU/python-dpp-sdk/issues"' in project


def test_ci_gates_on_the_single_verify_command() -> None:
    """CI must run scripts/verify.py, not its own drifting subset of the checks."""
    errors = _release_checks().validate_ci_workflow(CI_WORKFLOW.read_text(encoding="utf-8"))
    assert errors == []


def test_ci_workflow_validator_rejects_a_check_that_bypasses_verify() -> None:
    bypassing = CI_WORKFLOW.read_text(encoding="utf-8") + "\n      - run: mypy\n"
    errors = _release_checks().validate_ci_workflow(bypassing)
    assert "check outside scripts/verify.py: mypy" in errors


def test_verify_runs_every_documented_tier() -> None:
    """The tiers CONTRIBUTING promises are the tiers the command runs."""
    listing = subprocess.run(
        [sys.executable, str(VERIFY_SCRIPT), "--list"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert listing.returncode == 0, listing.stderr
    tiers = [line.split(":", 1)[0] for line in listing.stdout.splitlines()]
    assert tiers == ["format", "lint", "types", "unit tests", "demo tests", "secret scan"]
    assert "ruff format --check ." in listing.stdout
    assert "gitleaks" in listing.stdout


def test_release_workflow_requires_all_quality_gates_before_publish() -> None:
    workflow = RELEASE_WORKFLOW.read_text(encoding="utf-8")
    checks = _release_checks()
    errors = checks.validate_release_workflow(workflow)
    assert errors == []


def test_release_workflow_uses_dynamic_package_version_for_installed_import_proof() -> None:
    workflow = RELEASE_WORKFLOW.read_text(encoding="utf-8")
    assert "release_checks.py package-version" in workflow
    assert "EXPECTED_PACKAGE_VERSION" in workflow
    assert 'dpp_sdk.__version__ == "0.2.1"' not in workflow


def test_release_workflow_validator_rejects_literal_installed_version_assertion() -> None:
    workflow = RELEASE_WORKFLOW.read_text(encoding="utf-8")
    literal_workflow = workflow.replace(
        'dpp_sdk.__version__ == os.environ["EXPECTED_PACKAGE_VERSION"]',
        'dpp_sdk.__version__ == "0.2.1"',
    )
    assert (
        "dynamic installed package-version assertion"
        in _release_checks().validate_release_workflow(literal_workflow)
    )
