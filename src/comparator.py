"""Task-2: Comparator. Compares the KDE YAML files produced by Task-1."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, List, Tuple

import yaml

NO_NAME_DIFF = "NO DIFFERENCES IN REGARDS TO ELEMENT NAMES"
NO_REQ_DIFF = "NO DIFFERENCES IN REGARDS TO ELEMENT REQUIREMENTS"

# name -> ordered list of requirements
KDEs = Dict[str, List[str]]


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", str(text)).strip().casefold()


def _parse_kdes(data, source: str) -> KDEs:
    """Convert the Task-1 nested dictionary into {name: [requirements]}."""
    if not isinstance(data, dict):
        raise ValueError(f"{source}: expected a mapping of elements, got {type(data).__name__}")
    kdes: KDEs = {}
    for key, element in data.items():
        if not isinstance(element, dict) or "name" not in element:
            raise ValueError(f"{source}: element '{key}' must be a mapping with 'name' and 'requirements'")
        name = re.sub(r"\s+", " ", str(element["name"])).strip()
        reqs = element.get("requirements") or []
        if isinstance(reqs, str):
            reqs = [reqs]
        reqs = [re.sub(r"\s+", " ", str(r)).strip() for r in reqs if str(r).strip()]
        bucket = kdes.setdefault(name, [])
        for r in reqs:
            if _norm(r) not in {_norm(x) for x in bucket}:
                bucket.append(r)
    return kdes


def load_yaml_inputs(yaml_a: str | Path, yaml_b: str | Path) -> Tuple[KDEs, KDEs]:
    """Function 1: read and validate the two YAML files created in Task-1."""
    loaded = []
    for p in (yaml_a, yaml_b):
        path = Path(p)
        if not path.is_file():
            raise FileNotFoundError(f"YAML file not found: {path}")
        if path.suffix.lower() not in (".yaml", ".yml"):
            raise ValueError(f"Not a YAML file: {path}")
        with open(path, "r", encoding="utf-8") as fh:
            data = yaml.safe_load(fh)
        loaded.append(_parse_kdes(data or {}, str(path)))
    return loaded[0], loaded[1]


def compare_element_names(kdes_a: KDEs, kdes_b: KDEs, out_path: str | Path) -> Path:
    """Function 2: write names of elements that exist in only one of the two YAML files."""
    names_a = {_norm(n): n for n in kdes_a}
    names_b = {_norm(n): n for n in kdes_b}
    only = [names_a[k] for k in names_a if k not in names_b] + [names_b[k] for k in names_b if k not in names_a]
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(("\n".join(sorted(only, key=str.casefold)) if only else NO_NAME_DIFF) + "\n", encoding="utf-8")
    return out


def requirement_differences(kdes_a: KDEs, kdes_b: KDEs) -> List[Tuple[str, str]]:
    """(NAME, REQU) tuples for requirements present in only one document."""
    a = {_norm(n): (n, {_norm(r): r for r in rs}) for n, rs in kdes_a.items()}
    b = {_norm(n): (n, {_norm(r): r for r in rs}) for n, rs in kdes_b.items()}
    diffs: List[Tuple[str, str]] = []
    for key in sorted(set(a) | set(b)):
        name = (a.get(key) or b.get(key))[0]
        reqs_a = a[key][1] if key in a else {}
        reqs_b = b[key][1] if key in b else {}
        for rk in reqs_a:
            if rk not in reqs_b:
                diffs.append((name, reqs_a[rk]))
        for rk in reqs_b:
            if rk not in reqs_a:
                diffs.append((name, reqs_b[rk]))
    return diffs


def compare_element_requirements(kdes_a: KDEs, kdes_b: KDEs, out_path: str | Path) -> Path:
    """Function 3: write differing requirements as NAME,REQU lines."""
    diffs = requirement_differences(kdes_a, kdes_b)
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    body = "\n".join(f"{name},{req}" for name, req in diffs) if diffs else NO_REQ_DIFF
    out.write_text(body + "\n", encoding="utf-8")
    return out
