"""Build the standalone binary with PyInstaller:  python build_binary.py

Creates dist/comp5700-project (dist/comp5700-project.exe on Windows). If ./bin/hadolint(.exe) exists it is
bundled so the binary works without a separate Hadolint install.
"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SEP = ";" if sys.platform.startswith("win") else ":"
exe = "hadolint.exe" if sys.platform.startswith("win") else "hadolint"

cmd = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onefile", "--name", "comp5700-project",
       "--collect-all", "transformers", "--collect-all", "torch", "--collect-data", "pypdf",
       "--exclude-module", "pkg_resources", "--hidden-import", "src.extractor", "--hidden-import", "src.comparator", "--hidden-import", "src.executor"]
if "--lite" in sys.argv:  # skip torch/transformers (Task-1 would be unavailable); only for quick packaging checks
    cmd = [c for c in cmd if c not in ("--collect-all", "transformers", "torch")]
    cmd += ["--exclude-module", "torch", "--exclude-module", "transformers"]
if (ROOT / "bin" / exe).is_file():
    cmd += ["--add-binary", f"{ROOT / 'bin' / exe}{SEP}bin"]
cmd.append(str(ROOT / "run.py"))
print(" ".join(cmd))
sys.exit(subprocess.call(cmd, cwd=ROOT))
