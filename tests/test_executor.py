import pandas as pd

from src import comparator, executor

from .conftest import requires_hadolint


def _diffs(yaml_pair, tmp_path, same=False):
    a, b = comparator.load_yaml_inputs(*yaml_pair)
    if same:
        b = a
    n = comparator.compare_element_names(a, b, tmp_path / "n.txt")
    r = comparator.compare_element_requirements(a, b, tmp_path / "r.txt")
    return n, r


def test_load_difference_files(yaml_pair, tmp_path):
    d = executor.load_difference_files(*_diffs(yaml_pair, tmp_path))
    assert d["has_name_diff"] and d["has_req_diff"]
    assert ("Image health", "4.6 Ensure that HEALTHCHECK instructions have been added to container images") in d["requirements"]


def test_load_difference_files_no_diff(yaml_pair, tmp_path):
    d = executor.load_difference_files(*_diffs(yaml_pair, tmp_path, same=True))
    assert not d["has_name_diff"] and not d["has_req_diff"]


def test_determine_rules_maps_to_hadolint(yaml_pair, tmp_path):
    d = executor.load_difference_files(*_diffs(yaml_pair, tmp_path))
    out = executor.determine_rules(d, tmp_path / "rules.txt")
    assert executor.read_selected_rules(out) == ["DL3006", "DL3007", "DL3057"]


def test_determine_rules_no_differences(yaml_pair, tmp_path):
    d = executor.load_difference_files(*_diffs(yaml_pair, tmp_path, same=True))
    out = executor.determine_rules(d, tmp_path / "rules.txt")
    assert out.read_text().strip() == "NO DIFFERENCES FOUND"


def test_determine_rules_no_mapping(tmp_path):
    n = tmp_path / "n.txt"; n.write_text("Docker daemon\n")
    r = tmp_path / "r.txt"; r.write_text("Docker daemon,2.1 Run the daemon as non-root\n")
    out = executor.determine_rules(executor.load_difference_files(n, r), tmp_path / "rules.txt")
    assert out.read_text().strip() == "NO MAPPING FOUND"


@requires_hadolint
def test_run_hadolint_all_rules(tmp_path, dockerfiles_zip):
    rules = tmp_path / "rules.txt"; rules.write_text("NO DIFFERENCES FOUND\n")
    df = executor.run_hadolint(rules, dockerfiles_zip)
    assert list(df.columns) == ["FilePath", "DefaultSeverity", "RULEID", "COUNT"]
    assert {"DL3006", "DL3020", "DL3002", "DL3057"} <= set(df["RULEID"])
    assert set(df["FilePath"]) == {"proj1/Dockerfile", "proj2/Dockerfile"}


@requires_hadolint
def test_run_hadolint_selected_rules(tmp_path, dockerfiles_zip):
    rules = tmp_path / "rules.txt"; rules.write_text("DL3020 - Use COPY instead of ADD (CIS 4.9)\n")
    df = executor.run_hadolint(rules, dockerfiles_zip)
    assert set(df["RULEID"]) == {"DL3020"}
    assert df["COUNT"].sum() == 1


def test_write_results_csv(tmp_path):
    df = pd.DataFrame([{"FilePath": "a/Dockerfile", "DefaultSeverity": "warning", "RULEID": "DL3006", "COUNT": 2}])
    out = executor.write_results_csv(df, tmp_path / "out.csv")
    assert out.read_text().splitlines() == ["FilePath,DefaultSeverity,RULEID,COUNT", "a/Dockerfile,warning,DL3006,2"]


def test_write_results_csv_empty_keeps_headers(tmp_path):
    out = executor.write_results_csv(pd.DataFrame(), tmp_path / "out.csv")
    assert out.read_text().strip() == "FilePath,DefaultSeverity,RULEID,COUNT"


@requires_hadolint
def test_find_hadolint_returns_absolute_path():
    from pathlib import Path
    assert Path(executor.find_hadolint()).is_absolute()
