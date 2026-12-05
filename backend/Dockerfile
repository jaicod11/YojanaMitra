# syntax=docker/dockerfile:1
#
# The YojanaMitra API (backend/app) with bge-m3 inside the image.
# Built from the repo root (the context needs backend/ and scripts/):
#
#     docker build -f backend/Dockerfile -t yojanamitra-backend .
#     docker compose build backend          # the same, through docker-compose.yml
#
# Made for linux/arm64 (Oracle Cloud A1); builds for amd64 too. What it holds:
# - python:3.13-slim, CPU-only torch from PyTorch's CPU index, then the pinned
#   backend/requirements.txt (pip finds torch 2.14.0 already there);
# - bge-m3 at a pinned revision, only the files retrieval.py loads
#   (pytorch_model.bin: it loads with use_safetensors=False), in HF_HOME
#   inside the image, checked to load offline as the app's user. At run time
#   HF_HUB_OFFLINE=1: nothing is downloaded;
# - backend/app and scripts/ (understand.py imports scripts/label_categories,
#   and the entrypoint uses build_chunks, purge_cache and data_archive).
#   No data/, no .env, no frontend: see /.dockerignore.
#
# Data comes in at run time: the data archive mounted read-only at /archive,
# unpacked by scripts/container_entrypoint.py into /app/data, with
# /app/data/cache on a volume. The container runs as uid 1000, one uvicorn
# worker on port 8000 (PORT).

FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    HF_HOME=/opt/hf

# CPU-only torch first, so the requirements never pull a CUDA build.
RUN pip install --index-url https://download.pytorch.org/whl/cpu torch==2.14.0
COPY backend/requirements.txt /tmp/requirements.txt
RUN pip install -r /tmp/requirements.txt \
 && python -c "import torch, sys; print('torch', torch.__version__); sys.exit(0 if '+cpu' in torch.__version__ else 1)"

# bge-m3, pinned to the revision the index was built with.
ARG BGE_M3_REVISION=5617a9f61b028005a4858fdac845db406aefb181
RUN python - <<'PY'
import os
from pathlib import Path

from huggingface_hub import snapshot_download

revision = os.environ["BGE_M3_REVISION"]
files = ["config.json", "config_sentence_transformers.json", "modules.json", "sentence_bert_config.json",
         "special_tokens_map.json", "tokenizer.json", "tokenizer_config.json", "sentencepiece.bpe.model",
         "pytorch_model.bin", "1_Pooling/config.json"]
path = Path(snapshot_download("BAAI/bge-m3", revision=revision, allow_patterns=files))
missing = [f for f in files if not (path / f).is_file()]
assert not missing, f"bge-m3 files missing: {missing}"
# A download by commit writes no branch ref; offline, "BAAI/bge-m3" resolves through refs/main.
refs = Path(os.environ["HF_HOME"]) / "hub" / "models--BAAI--bge-m3" / "refs"
refs.mkdir(parents=True, exist_ok=True)
(refs / "main").write_text(revision)
# huggingface_hub writes some cache files (trees/) readable by root only; the
# app's user must read them all, or the hub logs a warning at every start.
# Done here, in the download's own layer, so no file is copied into another.
for root, dirs, names in os.walk(os.environ["HF_HOME"]):
    for name in dirs + names:
        p = Path(root, name)
        if not p.is_symlink():
            p.chmod(p.stat().st_mode | (0o555 if p.is_dir() else 0o444))
print("bge-m3", revision, "->", path)
PY

RUN useradd --uid 1000 --create-home --shell /usr/sbin/nologin app \
 && mkdir -p /app/data/cache /archive \
 && chown -R app:app /app/data

WORKDIR /app
COPY backend/app /app/backend/app
COPY scripts /app/scripts

USER app
ENV HF_HUB_OFFLINE=1 \
    TRANSFORMERS_OFFLINE=1 \
    PORT=8000

# bge-m3 loads offline, as the app's user, the way retrieval.py loads it, and
# the user can read every file of the model's cache.
RUN python - <<'PY'
import os

from sentence_transformers import SentenceTransformer

unreadable = [os.path.join(root, name) for root, _dirs, names in os.walk(os.environ["HF_HOME"])
              for name in names if not os.access(os.path.join(root, name), os.R_OK)]
assert not unreadable, f"not readable by the app's user: {unreadable}"
m = SentenceTransformer("BAAI/bge-m3", device="cpu", model_kwargs={"use_safetensors": False})
print("bge-m3 loads offline; dimension", m.encode(["ok"]).shape[1])
PY

VOLUME ["/app/data/cache"]
EXPOSE 8000

# The first start unpacks the data and rebuilds chunks.jsonl, and every
# start loads bge-m3 and the index: give it five minutes before failures count.
HEALTHCHECK --interval=30s --timeout=10s --start-period=300s --retries=3 \
  CMD python -c "import os, urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ.get(\"PORT\", \"8000\")}/health', timeout=8)" || exit 1

ENTRYPOINT ["python", "/app/scripts/container_entrypoint.py"]
