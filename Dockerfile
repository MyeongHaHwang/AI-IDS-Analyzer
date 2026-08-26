# Reference CPU-only environment for the verification paths (smoke
# profile, artefact verification, invariant tests). Deep-learning
# extras (tensorflow/torch) are intentionally not installed; see
# requirements.txt for when they are needed.
#
# NOTE: this Dockerfile has not been build-tested by the release
# validation on the reference host (Docker unavailable there); the
# same commands are exercised directly on the host instead. See
# REPRODUCIBILITY_REPORT.md.
#
# Build:  docker build -t ai-ids-analyzer .
# Smoke:  docker run --rm ai-ids-analyzer
# Verify: docker run --rm ai-ids-analyzer python3 scripts/verify_artefacts.py

FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# No datasets, credentials, or private artefacts are included: the
# image contains exactly the public repository content.
CMD ["python3", "scripts/reproduce_smoke.py"]
