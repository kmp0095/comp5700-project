import zipfile
from pathlib import Path

import pytest
import yaml

from src.executor import find_hadolint


def _hadolint_available() -> bool:
    try:
        find_hadolint()
        return True
    except FileNotFoundError:
        return False


requires_hadolint = pytest.mark.skipif(not _hadolint_available(), reason="hadolint executable not available")

KDES_A = {
    "element1": {"name": "Container user", "requirements": [
        "4.1 Ensure that a user for the container has been created"]},
    "element2": {"name": "Base image", "requirements": [
        "4.2 Ensure that containers use only trusted base images"]},
    "element3": {"name": "Docker daemon", "requirements": ["2.1 Run the Docker daemon as a non-root user"]},
}
KDES_B = {
    "element1": {"name": "Container user", "requirements": [
        "4.1 Ensure that a user for the container has been created"]},
    "element2": {"name": "Base image", "requirements": [
        "4.2 Ensure that containers use only trusted base images",
        "4.2.1 Ensure base images are pinned by digest"]},
    "element3": {"name": "Image health", "requirements": [
        "4.6 Ensure that HEALTHCHECK instructions have been added to container images"]},
}


def write_yaml(path: Path, data) -> Path:
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    return path


@pytest.fixture
def yaml_pair(tmp_path):
    return write_yaml(tmp_path / "doc-a-kdes.yaml", KDES_A), write_yaml(tmp_path / "doc-b-kdes.yaml", KDES_B)


@pytest.fixture
def dockerfiles_zip(tmp_path):
    root = tmp_path / "df"
    (root / "proj1").mkdir(parents=True)
    (root / "proj2").mkdir(parents=True)
    (root / "proj1" / "Dockerfile").write_text(
        "FROM ubuntu\nRUN apt-get update && apt-get install -y curl\nADD run.sh /run.sh\nUSER root\n")
    (root / "proj2" / "Dockerfile").write_text("FROM alpine:3.19\nCOPY . /app\nUSER app\n")
    zpath = tmp_path / "dockerfiles.zip"
    with zipfile.ZipFile(zpath, "w") as zf:
        for f in root.rglob("Dockerfile"):
            zf.write(f, f.relative_to(root))
    return zpath


@pytest.fixture(autouse=True)
def _isolated_cache(tmp_path, monkeypatch):
    """Keep the LLM result cache of the tests away from the working directory."""
    monkeypatch.setenv("KDE_CACHE_DIR", str(tmp_path / "kde-cache"))
