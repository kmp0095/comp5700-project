"""Create a small sample dockerfiles.zip (used when the course dataset is not available).

    python scripts/make_sample_dockerfiles.py            # writes ./dockerfiles.zip
"""
import sys
import zipfile
from pathlib import Path

SAMPLES = {
    "app1/Dockerfile": "FROM ubuntu\nRUN apt-get update && apt-get install -y curl\nADD run.sh /run.sh\nUSER root\nCMD python app.py\n",
    "app2/Dockerfile": "FROM python:latest\nRUN pip install flask\nCOPY . /app\nWORKDIR /app\nCMD [\"python\", \"app.py\"]\n",
    "app3/Dockerfile": "FROM alpine:3.19\nRUN apk add --no-cache curl=8.5.0-r0\nCOPY . /app\nHEALTHCHECK CMD curl -f http://localhost || exit 1\nUSER app\n",
    "app4/Dockerfile": "FROM node:20\nRUN sudo apt-get install -y git\nADD package.json /app/\nEXPOSE 80\nUSER root\n",
    "app5/Dockerfile": "FROM debian:12\nRUN apt-get update\nRUN apt-get install -y --no-install-recommends python3 && rm -rf /var/lib/apt/lists/*\nCOPY . /srv\nUSER nobody\n",
}

out = Path(sys.argv[1] if len(sys.argv) > 1 else "dockerfiles.zip")
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
    for name, body in SAMPLES.items():
        zf.writestr(name, body)
print(f"wrote {out} with {len(SAMPLES)} sample Dockerfiles")
