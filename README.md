# COMP 5700/6700 Project: Security Requirements Change Detector

Detects changes between two CIS Docker Benchmark documents with an LLM (Gemma-3-1B), then runs the
matching [Hadolint](https://github.com/hadolint/hadolint) rules on a set of Dockerfiles.

## Team

| Name | Banner ID | University email |
|------|-----------|------------------|
<<<<<<< HEAD
| William Henry  | 904119626| wlh0025@auburn.edu |
| Kaitlyn Porterfield | 904173087 | kmp0095@auburn.edu |
=======
| Kaitlyn Porterfield | 904183087 | kmp0095@auburn.edu |
| William Henry | 904119626 | wlh0025@auburn.edu |
>>>>>>> c3fbe7f4f09f069c3517b4a12873d68880c11d3a

**LLM used for Task-1:** Gemma-3-1B (`google/gemma-3-1b-it`, via Hugging Face `transformers`).

## Pipeline

| Task | Module | What it does |
|------|--------|--------------|
| 1 Extractor | `src/extractor.py` | Validates the PDFs, builds zero-shot / few-shot / chain-of-thought prompts (`PROMPT.md`), runs Gemma-3-1B to find key data elements (KDEs), writes `<doc>-kdes.yaml` per document and `llm-outputs.txt` |
| 2 Comparator | `src/comparator.py` | Compares the two YAML files: `element-name-differences.txt`, `element-requirement-differences.txt` (`NAME,REQU` lines) |
| 3 Executor | `src/executor.py`, `src/rule_map.py` | Maps the differences to Hadolint rules (CIS section 4 / Dockerfile rules only), runs Hadolint on `dockerfiles.zip`, writes `hadolint-rules.txt` and `hadolint-results.csv` (`FilePath,DefaultSeverity,RULEID,COUNT`) |
| 4 Repo | `requirements.txt`, `.github/workflows/tests.yml`, `build_binary.py`, `run.py` | Dependencies, CI, standalone binary |

Notes on design choices

* The PDFs have ~300 pages, so Task-1 splits each into CIS recommendations (id, title, short description) and sends
  12 at a time to the model. KDEs from all prompt types and chunks are merged into one YAML per document.
  If the model output cannot be parsed for a chunk, KDEs are grouped by CIS section instead (a warning is printed; the raw model output is in `llm-outputs.txt`).
* Hadolint has no "run only these rules" switch, so it runs with all rules and results are filtered to the rules in
  `hadolint-rules.txt`. When that file says `NO DIFFERENCES FOUND` or `NO MAPPING FOUND`, all rules are kept.
  `DL3057` (missing HEALTHCHECK) is off by default in Hadolint and is switched on explicitly (level `info`).
* Same document twice (e.g. v1 vs v1): extracted once, so both YAMLs are identical and the result is `NO DIFFERENCES FOUND`.
* Finished LLM runs are cached in `.kde-cache/` (override with `KDE_CACHE_DIR`), because Gemma on a CPU is slow.
  Set `KDE_MAX_CHUNKS=1` to try the pipeline quickly on the first chunk only.

## Setup

```bash
python3 -m venv comp5700-venv
source comp5700-venv/bin/activate          # Windows: comp5700-venv\Scripts\activate
pip install -r requirements.txt
```

Gemma is a gated model: accept the license at https://huggingface.co/google/gemma-3-1b-it and log in with
`huggingface-cli login`. Hadolint: download from the releases page into `bin/` (`bin/hadolint` or
`bin/hadolint.exe`), or install it on your PATH, or set `HADOLINT_PATH`.

## Run

```bash
python -m src.main docker-cis-v0.pdf docker-cis-v1.pdf dockerfiles.zip
# outputs are written to outputs/docker-cis-v0__docker-cis-v1/   (change with --out-dir)
```

`dockerfiles.zip` is the Dockerfile dataset (not stored in this repo). If you do not have it, create a small sample set with
`python scripts/make_sample_dockerfiles.py`.

Skip Task-1 with existing YAML files: `--yaml-a a.yaml --yaml-b b.yaml`.

## Tests

```bash
python -m pytest -v tests
```

One or more test per function: Task-1 (6 functions), Task-2 (3), Task-3 (4). The model is mocked in tests; the
Hadolint tests run the real tool (skipped if Hadolint is not installed; always installed in CI).
GitHub Actions (`.github/workflows/tests.yml`) runs all tests on every push and pull request and uploads `logs/test-log.txt`.

## Binary (PyInstaller)

```bash
python build_binary.py
./dist/comp5700-project docker-cis-v0.pdf docker-cis-v1.pdf dockerfiles.zip      # dist\comp5700-project.exe on Windows
```

If `bin/hadolint` exists it is bundled into the binary. The binary must be built on the OS it will run on.
<<<<<<< HEAD

## Generative AI disclosure

The author(s) would like to acknowledge the use of Claude, a language model developed by Anthropic, in the
preparation of this assignment. Claude was used to help write and test the Task-2, Task-3 and Task-4 code and a draft of
the Task-1 code, and to write this README.
=======
>>>>>>> c3fbe7f4f09f069c3517b4a12873d68880c11d3a
