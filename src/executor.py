"""Task-3: Executor. Maps Task-2 differences to Hadolint rules, runs Hadolint, writes a CSV."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import pandas as pd

from .comparator import NO_NAME_DIFF, NO_REQ_DIFF
from .rule_map import OPT_IN_RULES, RULE_DESCRIPTIONS, map_text_to_rules

NO_DIFFERENCES = "NO DIFFERENCES FOUND"
NO_MAPPING = "NO MAPPING FOUND"
CSV_HEADERS = ["FilePath", "DefaultSeverity", "RULEID", "COUNT"]
RULE_LINE = re.compile(r"^\s*((?:DL|SC)\d{4})\b")
BATCH_SIZE = 100


# --------------------------------------------------------------------------- function 1
def load_difference_files(names_txt: str | Path, reqs_txt: str | Path) -> Dict[str, object]:
    """Function 1: read the two TEXT files from Task-2.

    Returns {"names": [...], "requirements": [(name, requ), ...], "has_name_diff": bool, "has_req_diff": bool}
    """
    parsed = {}
    for key, path in (("names", names_txt), ("requirements", reqs_txt)):
        p = Path(path)
        if not p.is_file():
            raise FileNotFoundError(f"Task-2 output not found: {p}")
        parsed[key] = [ln.strip() for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip()]
    has_name = bool(parsed["names"]) and parsed["names"] != [NO_NAME_DIFF]
    has_req = bool(parsed["requirements"]) and parsed["requirements"] != [NO_REQ_DIFF]
    names = parsed["names"] if has_name else []
    reqs: List[Tuple[str, str]] = []
    if has_req:
        for line in parsed["requirements"]:
            name, _, requ = line.partition(",")
            reqs.append((name.strip(), requ.strip()))
    return {"names": names, "requirements": reqs, "has_name_diff": has_name, "has_req_diff": has_req}


# --------------------------------------------------------------------------- function 2
def determine_rules(differences: Dict[str, object], out_path: str | Path) -> Path:
    """Function 2: decide whether differences exist and which Hadolint rules map to them.

    Output TEXT file contains exactly one of: NO DIFFERENCES FOUND, NO MAPPING FOUND, or
    one Hadolint rule per line ("DL3002 - description (CIS 4.1)").
    """
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    if not differences["has_name_diff"] and not differences["has_req_diff"]:
        out.write_text(NO_DIFFERENCES + "\n", encoding="utf-8")
        return out
    texts = list(differences["names"]) + [f"{n} {r}" for n, r in differences["requirements"]]
    hits = map_text_to_rules(texts)
    if not hits:
        out.write_text(NO_MAPPING + "\n", encoding="utf-8")
        return out
    lines = [f"{rule} - {RULE_DESCRIPTIONS.get(rule, '')} (CIS {', '.join(cis)})" for rule, cis in sorted(hits.items())]
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out


def read_selected_rules(rules_txt: str | Path) -> Optional[List[str]]:
    """Rule ids in the Function-2 file, or None when all rules must be used."""
    lines = [ln.strip() for ln in Path(rules_txt).read_text(encoding="utf-8").splitlines() if ln.strip()]
    if not lines or lines[0] in (NO_DIFFERENCES, NO_MAPPING):
        return None
    rules = [m.group(1) for m in (RULE_LINE.match(ln) for ln in lines) if m]
    return rules or None


# --------------------------------------------------------------------------- hadolint helpers
def find_hadolint(explicit: Optional[str] = None) -> str:
    """Locate the Hadolint executable (argument, $HADOLINT_PATH, bundle, ./bin, PATH)."""
    candidates: List[str] = []
    if explicit:
        candidates.append(explicit)
    if os.environ.get("HADOLINT_PATH"):
        candidates.append(os.environ["HADOLINT_PATH"])
    exe = "hadolint.exe" if sys.platform.startswith("win") else "hadolint"
    bundle = getattr(sys, "_MEIPASS", None)
    if bundle:
        candidates.append(str(Path(bundle) / "bin" / exe))
    here = Path(__file__).resolve().parent.parent
    candidates += [str(here / "bin" / exe), str(Path.cwd() / "bin" / exe)]
    for c in candidates:
        if c and Path(c).is_file():
            return str(Path(c).resolve())     # absolute: Hadolint is run from a temp directory
    found = shutil.which("hadolint")
    if found:
        return str(Path(found).resolve())
    raise FileNotFoundError("Hadolint not found. Install it, put it in ./bin, or set HADOLINT_PATH.")


def _safe_extract(zip_path: Path, dest: Path) -> None:
    dest_resolved = dest.resolve()
    with zipfile.ZipFile(zip_path) as zf:
        for member in zf.infolist():
            target = (dest / member.filename).resolve()
            if dest_resolved != target and dest_resolved not in target.parents:
                raise ValueError(f"Unsafe path in zip: {member.filename}")
        zf.extractall(dest)


def _collect_dockerfiles(root: Path) -> List[Path]:
    files = [p for p in root.rglob("*") if p.is_file() and "__MACOSX" not in p.parts and not p.name.startswith("._")]
    named = [p for p in files if "dockerfile" in p.name.lower() or p.suffix.lower() == ".dockerfile"]
    return sorted(named or files)


# --------------------------------------------------------------------------- function 3
def run_hadolint(rules_txt: str | Path, dockerfiles_zip: str | Path, hadolint_path: Optional[str] = None) -> pd.DataFrame:
    """Function 3: run Hadolint on the Dockerfiles in the zip and return a DataFrame.

    Hadolint has no "only these rules" switch, so it is run with all rules and the findings are
    restricted to the rule ids from the TEXT file. If the file says NO DIFFERENCES FOUND or
    NO MAPPING FOUND every rule is kept.
    """
    zip_path = Path(dockerfiles_zip)
    if not zip_path.is_file() or not zipfile.is_zipfile(zip_path):
        raise FileNotFoundError(f"Dockerfile archive not found or not a zip: {zip_path}")
    selected = read_selected_rules(rules_txt)
    binary = find_hadolint(hadolint_path)
    rows: List[dict] = []
    with tempfile.TemporaryDirectory(prefix="dockerfiles_") as tmp:
        root = Path(tmp)
        _safe_extract(zip_path, root)
        files = _collect_dockerfiles(root)
        for i in range(0, len(files), BATCH_SIZE):
            batch = [str(p.relative_to(root)) for p in files[i:i + BATCH_SIZE]]
            cmd = [binary, "--no-fail", "-f", "json"]
            for rule in OPT_IN_RULES:  # rules that are off by default; keep their default level (info)
                cmd += ["--info", rule]
            proc = subprocess.run(cmd + batch, cwd=root, capture_output=True, text=True)
            if proc.returncode not in (0, 1):
                raise RuntimeError(f"Hadolint failed ({proc.returncode}): {proc.stderr.strip()[:500]}")
            try:
                findings = json.loads(proc.stdout or "[]")
            except json.JSONDecodeError as exc:
                raise RuntimeError(f"Could not parse Hadolint output: {exc}") from exc
            for f in findings:
                code = f.get("code", "")
                if selected is not None and code not in selected:
                    continue
                rows.append({"FilePath": str(f.get("file", "")).replace("\\", "/"),
                             "DefaultSeverity": f.get("level", ""), "RULEID": code})
    if not rows:
        return pd.DataFrame(columns=CSV_HEADERS)
    df = (pd.DataFrame(rows).groupby(["FilePath", "DefaultSeverity", "RULEID"]).size()
          .reset_index(name="COUNT").sort_values(["FilePath", "RULEID"]).reset_index(drop=True))
    return df[CSV_HEADERS]


# --------------------------------------------------------------------------- function 4
def write_results_csv(df: pd.DataFrame, out_path: str | Path) -> Path:
    """Function 4: write the Hadolint results to CSV (FilePath, DefaultSeverity, RULEID, COUNT)."""
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    df = df.reindex(columns=CSV_HEADERS)
    df.to_csv(out, index=False)
    return out
