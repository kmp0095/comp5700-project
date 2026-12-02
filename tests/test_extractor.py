from pathlib import Path

import pytest
import yaml

from src import comparator, extractor

LINES = [
    "4.1 Ensure that a user for the container has been created (Manual)",
    "Profile Applicability:",
    "Description:",
    "Containers should run as a non-root user.",
    "Rationale:",
    "Running as root is risky.",
    "4.6 Ensure that HEALTHCHECK instructions have been added to container images (Manual)",
    "Profile Applicability:",
    "Description:",
    "Add the HEALTHCHECK instruction to images.",
    "Rationale:",
    "Availability matters.",
]


def make_pdf(path: Path, lines=LINES) -> Path:
    """Write a tiny single-page PDF with the given text lines (no external libraries)."""
    esc = lambda s: s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    stream = "BT /F1 9 Tf 10 780 Td 11 TL " + "".join(f"({esc(l)}) Tj T* " for l in lines) + "ET"
    objs = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out, offsets = b"%PDF-1.4\n", []
    for i, body in enumerate(objs, 1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n{body}\nendobj\n".encode()
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    out += "".join(f"{o:010d} 00000 n \n" for o in offsets).encode()
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    path.write_bytes(out)
    return path


def fake_generate(prompt: str) -> str:
    if "FINAL ANSWER" in prompt:  # chain-of-thought prompt
        return "Step 1 ... Step 4\nFINAL ANSWER:\nKDE: Container user | REQUIREMENTS: 4.1"
    return ("KDE: Container user | REQUIREMENTS: 4.1\n"
            "KDE: Image health check | REQUIREMENTS: 4.6 Ensure that HEALTHCHECK instructions have been added to container images")


@pytest.fixture
def pdf(tmp_path):
    return make_pdf(tmp_path / "doc.pdf")


# 1 -------------------------------------------------------------------------
def test_validate_input_documents(pdf, tmp_path):
    a, b = extractor.validate_input_documents(pdf, pdf)
    assert a == b == pdf
    with pytest.raises(FileNotFoundError):
        extractor.validate_input_documents(tmp_path / "missing.pdf", pdf)
    txt = tmp_path / "x.txt"; txt.write_text("hello")
    with pytest.raises(ValueError):
        extractor.validate_input_documents(txt, pdf)
    fake = tmp_path / "fake.pdf"; fake.write_text("not a pdf")
    with pytest.raises(ValueError):
        extractor.validate_input_documents(fake, pdf)


# 2 -------------------------------------------------------------------------
def test_build_zero_shot_prompt():
    p = extractor.build_zero_shot_prompt("4.1 Ensure user")
    assert isinstance(p, str) and "4.1 Ensure user" in p and "Example answer" not in p
    with pytest.raises(ValueError):
        extractor.build_zero_shot_prompt("  ")


# 3 -------------------------------------------------------------------------
def test_build_few_shot_prompt():
    p = extractor.build_few_shot_prompt("4.1 Ensure user")
    assert isinstance(p, str) and "4.1 Ensure user" in p and "Example answer" in p


# 4 -------------------------------------------------------------------------
def test_build_chain_of_thought_prompt():
    p = extractor.build_chain_of_thought_prompt("4.1 Ensure user")
    assert isinstance(p, str) and "4.1 Ensure user" in p and "step by step" in p and "FINAL ANSWER" in p


# 5 -------------------------------------------------------------------------
def test_identify_kdes_uses_each_prompt(pdf):
    kdes, records = extractor.identify_kdes(pdf, generate=fake_generate)
    assert [r["prompt_type"] for r in records] == list(extractor.PROMPT_TYPES)
    names = {e["name"] for e in kdes.values()}
    assert names == {"Container user", "Image health check"}
    user = next(e for e in kdes.values() if e["name"] == "Container user")
    assert user["requirements"] == ["4.1 Ensure that a user for the container has been created"]


def test_read_recommendations(pdf):
    recs = extractor.read_recommendations(pdf)
    assert [r.rec_id for r in recs] == ["4.1", "4.6"]
    assert recs[0].title == "Ensure that a user for the container has been created"
    assert "non-root" in recs[0].description


def test_identify_kdes_falls_back_when_output_unparseable(pdf):
    kdes, records = extractor.identify_kdes(pdf, generate=lambda p: "I cannot help")
    assert all(r["fallback_used"] for r in records)
    assert kdes["element1"]["name"].startswith("CIS section")


# 6 -------------------------------------------------------------------------
def test_collect_llm_outputs(pdf, tmp_path):
    _, records = extractor.identify_kdes(pdf, generate=fake_generate)
    out = extractor.collect_llm_outputs(records, tmp_path / "llm.txt")
    text = out.read_text()
    for header in ("*LLM Name*", "*Prompt Used*", "*Prompt Type*", "*LLM Output*"):
        assert text.count(header) == len(records)
    assert "Gemma-3-1B" in text and "chain-of-thought" in text


def test_run_extractor_end_to_end(pdf, tmp_path):
    ya, yb = extractor.run_extractor(pdf, pdf, tmp_path / "out", generate=fake_generate)
    assert ya == yb and ya.name == "doc-kdes.yaml"
    assert (tmp_path / "out" / "llm-outputs.txt").is_file()
    a, b = comparator.load_yaml_inputs(ya, yb)       # Task-2 can read what Task-1 wrote
    assert a == b and set(a) == {"Container user", "Image health check"}
    assert yaml.safe_load(ya.read_text())["element1"]["requirements"]


def test_prompt_md_matches_code():
    md = (Path(__file__).resolve().parent.parent / "PROMPT.md").read_text()
    for template in (extractor.ZERO_SHOT_TEMPLATE, extractor.FEW_SHOT_TEMPLATE, extractor.COT_TEMPLATE):
        rendered = template.format(output_format=extractor.OUTPUT_FORMAT, document_text="{DOCUMENT_TEXT}")
        assert rendered.strip() in md


def test_run_extractor_reuses_cache(pdf, tmp_path, monkeypatch):
    monkeypatch.setenv("KDE_CACHE_DIR", str(tmp_path / "cache"))
    calls = []

    def counting(prompt):
        calls.append(1)
        return fake_generate(prompt)

    extractor.run_extractor(pdf, pdf, tmp_path / "o1", generate=counting)
    first = len(calls)
    extractor.run_extractor(pdf, pdf, tmp_path / "o2", generate=counting)
    assert first == 3 and len(calls) == first          # second run served from the cache
    assert (tmp_path / "o2" / "doc-kdes.yaml").is_file()
