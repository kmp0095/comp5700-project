from src import main

from .conftest import requires_hadolint


@requires_hadolint
def test_pipeline_end_to_end_with_yaml(yaml_pair, dockerfiles_zip, tmp_path):
    out = tmp_path / "out"
    code = main.main(["a.pdf", "b.pdf", str(dockerfiles_zip), "--out-dir", str(out),
                      "--yaml-a", str(yaml_pair[0]), "--yaml-b", str(yaml_pair[1])])
    assert code == 0
    for name in ("element-name-differences.txt", "element-requirement-differences.txt",
                 "hadolint-rules.txt", "hadolint-results.csv"):
        assert (out / name).is_file()


def test_main_reports_missing_zip(yaml_pair, tmp_path, capsys):
    code = main.main(["a.pdf", "b.pdf", str(tmp_path / "nope.zip"), "--out-dir", str(tmp_path / "o"),
                      "--yaml-a", str(yaml_pair[0]), "--yaml-b", str(yaml_pair[1])])
    assert code == 1
    assert "ERROR" in capsys.readouterr().err
