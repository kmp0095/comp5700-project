from src import comparator

from .conftest import write_yaml


def test_load_yaml_inputs(yaml_pair):
    a, b = comparator.load_yaml_inputs(*yaml_pair)
    assert set(a) == {"Container user", "Base image", "Docker daemon"}
    assert b["Base image"][1].startswith("4.2.1")


def test_load_yaml_inputs_rejects_bad_input(tmp_path):
    bad = write_yaml(tmp_path / "bad.yaml", {"element1": "not a mapping"})
    good = write_yaml(tmp_path / "good.yaml", {})
    import pytest
    with pytest.raises(ValueError):
        comparator.load_yaml_inputs(bad, good)
    with pytest.raises(FileNotFoundError):
        comparator.load_yaml_inputs(tmp_path / "missing.yaml", good)


def test_compare_element_names(yaml_pair, tmp_path):
    a, b = comparator.load_yaml_inputs(*yaml_pair)
    out = comparator.compare_element_names(a, b, tmp_path / "names.txt")
    assert out.read_text().splitlines() == ["Docker daemon", "Image health"]


def test_compare_element_names_no_difference(yaml_pair, tmp_path):
    a, _ = comparator.load_yaml_inputs(*yaml_pair)
    out = comparator.compare_element_names(a, a, tmp_path / "names.txt")
    assert out.read_text().strip() == "NO DIFFERENCES IN REGARDS TO ELEMENT NAMES"


def test_compare_element_requirements(yaml_pair, tmp_path):
    a, b = comparator.load_yaml_inputs(*yaml_pair)
    out = comparator.compare_element_requirements(a, b, tmp_path / "reqs.txt")
    lines = out.read_text().splitlines()
    assert "Base image,4.2.1 Ensure base images are pinned by digest" in lines
    assert "Docker daemon,2.1 Run the Docker daemon as a non-root user" in lines
    assert any(line.startswith("Image health,4.6") for line in lines)
    assert len(lines) == 3


def test_compare_element_requirements_no_difference(yaml_pair, tmp_path):
    a, _ = comparator.load_yaml_inputs(*yaml_pair)
    out = comparator.compare_element_requirements(a, a, tmp_path / "reqs.txt")
    assert out.read_text().strip() == "NO DIFFERENCES IN REGARDS TO ELEMENT REQUIREMENTS"
