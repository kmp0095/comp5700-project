"""Task-1: Extractor. Identifies key data elements (KDEs) in a CIS benchmark PDF with Gemma-3-1B.

Six required functions:
    1. validate_input_documents       - input validation
    2. build_zero_shot_prompt         - zero-shot prompt (returns str)
    3. build_few_shot_prompt          - few-shot prompt (returns str)
    4. build_chain_of_thought_prompt  - chain-of-thought prompt (returns str)
    5. identify_kdes                  - runs every prompt with Gemma-3-1B -> nested dict of KDEs
    6. collect_llm_outputs            - dumps all LLM runs into one TEXT file

The PDFs are ~300 pages, far more than a 1B model can read at once, so each document is split into
CIS recommendations (id + title + description) which are fed to the model in small chunks. The KDEs
found by the three prompts in all chunks are merged into one nested dictionary per document.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

import yaml

MODEL_ID = "google/gemma-3-1b-it"
LLM_NAME = "Gemma-3-1B"
PROMPT_TYPES = ("zero-shot", "few-shot", "chain-of-thought")
CHUNK_SIZE = 12            # recommendations per LLM call
MAX_DESCRIPTION_CHARS = 220
MAX_NEW_TOKENS = 450

Generator = Callable[[str], str]

OUTPUT_FORMAT = (
    "Answer with one line per key data element, exactly in this format and nothing else:\n"
    "KDE: <element name> | REQUIREMENTS: <requirement id and title>; <requirement id and title>"
)

ZERO_SHOT_TEMPLATE = (
    "You are a security analyst reading a CIS Docker Benchmark.\n"
    "A key data element (KDE) is a configuration object or component that security requirements talk "
    "about, for example \"Docker daemon\", \"container user\" or \"Dockerfile HEALTHCHECK\". One KDE can "
    "map to several requirements.\n"
    "Identify the key data elements in the requirements below and list the requirements that belong to each.\n\n"
    "{output_format}\n\n"
    "REQUIREMENTS:\n{document_text}\n"
)

FEW_SHOT_EXAMPLE_INPUT = (
    "4.1 Ensure that a user for the container has been created: Containers should run as a non-root user.\n"
    "4.6 Ensure that HEALTHCHECK instructions have been added to container images: Add HEALTHCHECK to images.\n"
    "4.9 Ensure that COPY is used instead of ADD in Dockerfiles: Use COPY, not ADD.\n"
    "4.2 Ensure that containers use only trusted base images: Use verified base images only."
)
FEW_SHOT_EXAMPLE_OUTPUT = (
    "KDE: Container user | REQUIREMENTS: 4.1 Ensure that a user for the container has been created\n"
    "KDE: Image health check | REQUIREMENTS: 4.6 Ensure that HEALTHCHECK instructions have been added to container images\n"
    "KDE: Dockerfile instructions | REQUIREMENTS: 4.9 Ensure that COPY is used instead of ADD in Dockerfiles\n"
    "KDE: Base image | REQUIREMENTS: 4.2 Ensure that containers use only trusted base images"
)

FEW_SHOT_TEMPLATE = (
    "You are a security analyst reading a CIS Docker Benchmark.\n"
    "A key data element (KDE) is a configuration object or component that security requirements talk about. "
    "One KDE can map to several requirements.\n\n"
    "{output_format}\n\n"
    "Example requirements:\n" + FEW_SHOT_EXAMPLE_INPUT + "\n"
    "Example answer:\n" + FEW_SHOT_EXAMPLE_OUTPUT + "\n\n"
    "Now do the same for these requirements.\n"
    "REQUIREMENTS:\n{document_text}\n"
    "Answer:\n"
)

COT_TEMPLATE = (
    "You are a security analyst reading a CIS Docker Benchmark.\n"
    "A key data element (KDE) is a configuration object or component that security requirements talk about. "
    "One KDE can map to several requirements.\n"
    "Think step by step:\n"
    "Step 1: For each requirement, decide which object or component it is about.\n"
    "Step 2: Give that object a short name.\n"
    "Step 3: Group requirements that are about the same object under one KDE.\n"
    "Step 4: Write the final answer after the words FINAL ANSWER:, one line per KDE.\n\n"
    "{output_format}\n\n"
    "REQUIREMENTS:\n{document_text}\n"
    "Let's think step by step.\n"
)


# --------------------------------------------------------------------------- function 1
def validate_input_documents(pdf_a: str | Path, pdf_b: str | Path) -> Tuple[Path, Path]:
    """Function 1: validate the two input documents (exist, are files, .pdf, PDF header, have pages)."""
    from pypdf import PdfReader  # local import keeps module import light

    validated = []
    for raw in (pdf_a, pdf_b):
        if raw is None or str(raw).strip() == "":
            raise ValueError("Input document path is empty")
        path = Path(raw)
        if not path.exists():
            raise FileNotFoundError(f"Input document not found: {path}")
        if not path.is_file():
            raise ValueError(f"Input document is not a file: {path}")
        if path.suffix.lower() != ".pdf":
            raise ValueError(f"Input document must be a .pdf file: {path}")
        if path.stat().st_size == 0:
            raise ValueError(f"Input document is empty: {path}")
        with open(path, "rb") as fh:
            if not fh.read(5).startswith(b"%PDF-"):
                raise ValueError(f"Input document is not a valid PDF (bad header): {path}")
        try:
            pages = len(PdfReader(str(path)).pages)
        except Exception as exc:  # pypdf raises several error types
            raise ValueError(f"Input document cannot be read as a PDF: {path} ({exc})") from exc
        if pages == 0:
            raise ValueError(f"Input document has no pages: {path}")
        validated.append(path)
    return validated[0], validated[1]


# --------------------------------------------------------------------------- functions 2-4
def _fill(template: str, document_text: str) -> str:
    if not isinstance(document_text, str) or not document_text.strip():
        raise ValueError("document_text must be a non-empty string")
    return template.format(output_format=OUTPUT_FORMAT, document_text=document_text.strip())


def build_zero_shot_prompt(document_text: str) -> str:
    """Function 2: zero-shot prompt (no examples)."""
    return _fill(ZERO_SHOT_TEMPLATE, document_text)


def build_few_shot_prompt(document_text: str) -> str:
    """Function 3: few-shot prompt (worked example before the task)."""
    return _fill(FEW_SHOT_TEMPLATE, document_text)


def build_chain_of_thought_prompt(document_text: str) -> str:
    """Function 4: chain-of-thought prompt (step-by-step reasoning, then FINAL ANSWER)."""
    return _fill(COT_TEMPLATE, document_text)


PROMPT_BUILDERS: Dict[str, Callable[[str], str]] = {
    "zero-shot": build_zero_shot_prompt,
    "few-shot": build_few_shot_prompt,
    "chain-of-thought": build_chain_of_thought_prompt,
}


# --------------------------------------------------------------------------- PDF reading
@dataclass(frozen=True)
class Recommendation:
    rec_id: str
    title: str
    description: str

    def as_line(self) -> str:
        desc = f": {self.description}" if self.description else ""
        return f"{self.rec_id} {self.title}{desc}"


_REC_RE = re.compile(
    r"(?m)^(\d+(?:\.\d+)+)[ \t]+([^\n]+(?:\n(?!\d+(?:\.\d+)+[ \t]|Profile)[^\n]+){0,2}?)[ \t]*\n[ \t]*Profile Applicability"
)
_STATUS_RE = re.compile(r"\s*\((?:Automated|Manual|Scored|Not Scored)\)\s*$", re.I)


def read_recommendations(pdf_path: str | Path) -> List[Recommendation]:
    """Pull every recommendation (id, title, short description) out of a CIS benchmark PDF."""
    from pypdf import PdfReader

    reader = PdfReader(str(pdf_path))
    text = "\n".join((page.extract_text() or "") for page in reader.pages)
    recs: Dict[str, Recommendation] = {}
    matches = list(_REC_RE.finditer(text))
    for i, m in enumerate(matches):
        rec_id = m.group(1)
        if rec_id in recs:
            continue
        title = _STATUS_RE.sub("", re.sub(r"\s+", " ", m.group(2))).strip()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        body = text[m.end():end]
        d = re.search(r"Description:\s*(.+?)\s*(?:Rationale:|Impact:|Audit:|$)", body, re.S)
        desc = re.sub(r"\s+", " ", d.group(1)).strip()[:MAX_DESCRIPTION_CHARS] if d else ""
        recs[rec_id] = Recommendation(rec_id, title, desc)
    return list(recs.values())


def chunk_recommendations(recs: List[Recommendation], size: int = CHUNK_SIZE) -> List[List[Recommendation]]:
    return [recs[i:i + size] for i in range(0, len(recs), size)]


# --------------------------------------------------------------------------- LLM
def load_gemma(model_id: str = MODEL_ID) -> Generator:
    """Load Gemma-3-1B with Hugging Face transformers and return generate(prompt) -> str.

    Needs: pip install transformers torch accelerate, plus a Hugging Face login with access to the
    gated model (accept the Gemma license on huggingface.co, then run `huggingface-cli login`).
    """
    import torch
    from transformers import pipeline

    device = 0 if torch.cuda.is_available() else -1
    dtype = torch.bfloat16 if device == 0 else torch.float32
    try:                      # newer transformers use `dtype`, older ones `torch_dtype`
        pipe = pipeline("text-generation", model=model_id, device=device, dtype=dtype)
    except TypeError:
        pipe = pipeline("text-generation", model=model_id, device=device, torch_dtype=dtype)

    def generate(prompt: str) -> str:
        messages = [{"role": "user", "content": prompt}]
        out = pipe(messages, max_new_tokens=MAX_NEW_TOKENS, do_sample=False)
        return out[0]["generated_text"][-1]["content"].strip()

    return generate


# --------------------------------------------------------------------------- parsing / merging
_KDE_LINE = re.compile(r"(?i)^[\s\-\*\d\.\)]*KDE\s*[:\-]\s*(.+?)\s*\|\s*REQUIREMENTS?\s*[:\-]\s*(.+)$")


def _clean_name(name: str) -> str:
    return re.sub(r"\s+", " ", name.strip().strip("*`\"'<> ")).strip()


def parse_kde_output(output: str, chunk: List[Recommendation]) -> Dict[str, List[str]]:
    """Parse "KDE: name | REQUIREMENTS: a; b" lines into {name: [requirements]}."""
    by_id = {r.rec_id: r for r in chunk}
    text = output.split("FINAL ANSWER:", 1)[1] if "FINAL ANSWER:" in output else output
    kdes: Dict[str, List[str]] = {}
    for line in text.splitlines():
        m = _KDE_LINE.match(line.strip())
        if not m:
            continue
        name = _clean_name(m.group(1))
        if not name:
            continue
        for raw in re.split(r"\s*;\s*", m.group(2)):
            raw = raw.strip().strip("*`\"'")
            if not raw:
                continue
            idm = re.match(r"(\d+(?:\.\d+)+)\b", raw)
            if idm and idm.group(1) in by_id:
                rec = by_id[idm.group(1)]
                raw = f"{rec.rec_id} {rec.title}"
            bucket = kdes.setdefault(name, [])
            if raw not in bucket:
                bucket.append(raw)
    return kdes


def fallback_kdes(chunk: List[Recommendation]) -> Dict[str, List[str]]:
    """Used only when the model output cannot be parsed: group the chunk by CIS section."""
    kdes: Dict[str, List[str]] = {}
    for rec in chunk:
        section = ".".join(rec.rec_id.split(".")[:2])
        kdes.setdefault(f"CIS section {section}", []).append(f"{rec.rec_id} {rec.title}")
    return kdes


def merge_kdes(target: Dict[str, List[str]], new: Dict[str, List[str]]) -> None:
    keys = {re.sub(r"\s+", " ", k).casefold(): k for k in target}
    for name, reqs in new.items():
        key = re.sub(r"\s+", " ", name).casefold()
        canonical = keys.setdefault(key, name)
        bucket = target.setdefault(canonical, [])
        for r in reqs:
            if r not in bucket:
                bucket.append(r)


def to_nested_dict(kdes: Dict[str, List[str]]) -> Dict[str, dict]:
    """{"element1": {"name": ..., "requirements": [...]}, ...}"""
    return {f"element{i}": {"name": name, "requirements": list(reqs)}
            for i, (name, reqs) in enumerate(sorted(kdes.items(), key=lambda kv: kv[0].casefold()), start=1)}


# --------------------------------------------------------------------------- function 5
def identify_kdes(pdf_path: str | Path, generate: Optional[Generator] = None,
                  max_chunks: Optional[int] = None,
                  recommendations: Optional[List[Recommendation]] = None) -> Tuple[Dict[str, dict], List[dict]]:
    """Function 5: use every prompt type with Gemma-3-1B to identify KDEs in one document.

    Returns (nested KDE dictionary, list of run records for collect_llm_outputs).
    """
    generate = generate or load_gemma()
    recs = recommendations if recommendations is not None else read_recommendations(pdf_path)
    if not recs:
        raise ValueError(f"No CIS recommendations could be read from {pdf_path}")
    chunks = chunk_recommendations(recs)
    if max_chunks:
        chunks = chunks[:max_chunks]
    merged: Dict[str, List[str]] = {}
    records: List[dict] = []
    for chunk in chunks:
        doc_text = "\n".join(r.as_line() for r in chunk)
        for ptype in PROMPT_TYPES:
            prompt = PROMPT_BUILDERS[ptype](doc_text)
            output = generate(prompt)
            parsed = parse_kde_output(output, chunk)
            used_fallback = not parsed
            if used_fallback:
                parsed = fallback_kdes(chunk)
            merge_kdes(merged, parsed)
            records.append({"document": Path(str(pdf_path)).name, "llm": LLM_NAME, "prompt": prompt,
                            "prompt_type": ptype, "output": output, "fallback_used": used_fallback})
    return to_nested_dict(merged), records


def save_kdes_yaml(kdes: Dict[str, dict], out_path: str | Path) -> Path:
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8") as fh:
        yaml.safe_dump(kdes, fh, sort_keys=False, allow_unicode=True, width=1000)
    return out


# --------------------------------------------------------------------------- function 6
def collect_llm_outputs(records: List[dict], out_path: str | Path) -> Path:
    """Function 6: write every LLM run to a TEXT file in the required format."""
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    blocks = []
    for rec in records:
        blocks.append(
            f"*LLM Name*\n{rec['llm']}\n\n"
            f"*Prompt Used*\n{rec['prompt']}\n\n"
            f"*Prompt Type*\n{rec['prompt_type']}\n\n"
            f"*LLM Output*\n{rec['output']}\n"
        )
    out.write_text(("\n" + "=" * 70 + "\n\n").join(blocks), encoding="utf-8")
    return out


# --------------------------------------------------------------------------- pipeline glue
def run_extractor(pdf_a: str | Path, pdf_b: str | Path, out_dir: str | Path,
                  generate: Optional[Generator] = None, max_chunks: Optional[int] = None) -> Tuple[Path, Path]:
    """Run Task-1 for two documents; returns the two YAML paths (e.g. docker-cis-v0-kdes.yaml)."""
    a, b = validate_input_documents(pdf_a, pdf_b)
    out_dir = Path(out_dir)
    if max_chunks is None and os.environ.get("KDE_MAX_CHUNKS"):
        max_chunks = int(os.environ["KDE_MAX_CHUNKS"])
    yaml_paths: Dict[Path, Path] = {}
    all_records: List[dict] = []
    for doc in (a, b):
        key = doc.resolve()
        if key in yaml_paths:      # same document twice: extract once so the two YAMLs are identical
            continue
        kdes, records = _extract_with_cache(doc, generate, max_chunks)
        yaml_paths[key] = save_kdes_yaml(kdes, out_dir / f"{doc.stem}-kdes.yaml")
        all_records.extend(records)
    collect_llm_outputs(all_records, out_dir / "llm-outputs.txt")
    fallbacks = sum(1 for r in all_records if r.get("fallback_used"))
    if fallbacks:
        print(f"WARNING: {fallbacks} of {len(all_records)} LLM outputs could not be parsed; "
              "KDEs were grouped by CIS section for those chunks (see llm-outputs.txt).", file=sys.stderr)
    return yaml_paths[a.resolve()], yaml_paths[b.resolve()]


def _extract_with_cache(doc: Path, generate: Optional[Generator], max_chunks: Optional[int]):
    """Gemma on CPU is slow, so finished LLM runs are cached per PDF (set KDE_CACHE_DIR, default .kde-cache)."""
    digest = hashlib.sha256(doc.read_bytes()).hexdigest()[:16]
    cache_dir = Path(os.environ.get("KDE_CACHE_DIR", ".kde-cache"))
    cache_file = cache_dir / f"{digest}-{max_chunks or 'all'}.json"
    if cache_file.is_file():
        cached = json.loads(cache_file.read_text(encoding="utf-8"))
        return cached["kdes"], cached["records"]
    kdes, records = identify_kdes(doc, generate or load_gemma(), max_chunks)
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_file.write_text(json.dumps({"kdes": kdes, "records": records}), encoding="utf-8")
    return kdes, records
