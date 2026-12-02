"""Quick check that Gemma-3-1B loads and answers (run this first, before the full pipeline).

    python scripts/smoke_gemma.py data/docker-cis-v0.pdf
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from src import extractor  # noqa: E402

pdf = sys.argv[1] if len(sys.argv) > 1 else "data/docker-cis-v0.pdf"
recs = extractor.read_recommendations(pdf)
print(f"{len(recs)} recommendations found; {len(extractor.chunk_recommendations(recs))} chunks per prompt type")
chunk = extractor.chunk_recommendations(recs)[0]
start = time.time()
generate = extractor.load_gemma()
print(f"model loaded in {time.time() - start:.0f}s")
for ptype in extractor.PROMPT_TYPES:
    prompt = extractor.PROMPT_BUILDERS[ptype]("\n".join(r.as_line() for r in chunk))
    start = time.time()
    out = generate(prompt)
    parsed = extractor.parse_kde_output(out, chunk)
    print(f"\n=== {ptype}: {time.time() - start:.0f}s, parsed {len(parsed)} KDEs ===\n{out[:600]}")
