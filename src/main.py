"""Command line entry point: Task-1 (extract) -> Task-2 (compare) -> Task-3 (execute).

Usage:
    python -m src.main <requirements_doc_1.pdf> <requirements_doc_2.pdf> [dockerfiles.zip] [--out-dir DIR]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Optional, Tuple

from . import comparator, executor


def run_pipeline(pdf_a: str, pdf_b: str, dockerfiles_zip: str, out_dir: str,
                 yaml_a: Optional[str] = None, yaml_b: Optional[str] = None,
                 hadolint_path: Optional[str] = None) -> Tuple[Path, Path, Path, Path]:
    """Run all three tasks. Pass yaml_a/yaml_b to skip Task-1 (used for tests)."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)

    if yaml_a and yaml_b:
        ya, yb = Path(yaml_a), Path(yaml_b)
    else:
        from . import extractor  # imported lazily: needs torch/transformers
        ya, yb = extractor.run_extractor(pdf_a, pdf_b, out)

    kdes_a, kdes_b = comparator.load_yaml_inputs(ya, yb)
    names_txt = comparator.compare_element_names(kdes_a, kdes_b, out / "element-name-differences.txt")
    reqs_txt = comparator.compare_element_requirements(kdes_a, kdes_b, out / "element-requirement-differences.txt")

    diffs = executor.load_difference_files(names_txt, reqs_txt)
    rules_txt = executor.determine_rules(diffs, out / "hadolint-rules.txt")
    df = executor.run_hadolint(rules_txt, dockerfiles_zip, hadolint_path)
    csv_path = executor.write_results_csv(df, out / "hadolint-results.csv")
    return names_txt, reqs_txt, rules_txt, csv_path


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="COMP 5700 project: CIS requirement change detector + Hadolint runner")
    p.add_argument("pdf_a", help="first requirements document (PDF)")
    p.add_argument("pdf_b", help="second requirements document (PDF)")
    p.add_argument("dockerfiles", nargs="?", default="dockerfiles.zip", help="zip with Dockerfiles (default: dockerfiles.zip)")
    p.add_argument("--out-dir", default=None, help="output directory (default: outputs/<docA>__<docB>)")
    p.add_argument("--yaml-a", help="skip Task-1 and use this KDE YAML for document A")
    p.add_argument("--yaml-b", help="skip Task-1 and use this KDE YAML for document B")
    p.add_argument("--hadolint", help="path to the hadolint executable")
    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    out_dir = args.out_dir or str(Path("outputs") / f"{Path(args.pdf_a).stem}__{Path(args.pdf_b).stem}")
    try:
        paths = run_pipeline(args.pdf_a, args.pdf_b, args.dockerfiles, out_dir, args.yaml_a, args.yaml_b, args.hadolint)
    except (FileNotFoundError, ValueError, RuntimeError, ImportError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print("Done. Outputs:")
    for p in paths:
        print(f"  {p}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
