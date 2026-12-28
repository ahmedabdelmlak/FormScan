"""Download the four new candidate models (GGUF Q8 + vision projector) into scanform/models."""
from pathlib import Path

from huggingface_hub import hf_hub_download

MODELS = Path(__file__).parent / "models"
FILES = [
    ("prithivMLmods/LightOnOCR-3-0.8B-GGUF", "LightOnOCR-3-0.8B.Q8_0.gguf"),
    ("prithivMLmods/LightOnOCR-3-0.8B-GGUF", "LightOnOCR-3-0.8B.mmproj-q8_0.gguf"),
    ("richardyoung/Xiaomi-OCR-0-GGUF", "Xiaomi-OCR-0-Q8_0.gguf"),
    ("richardyoung/Xiaomi-OCR-0-GGUF", "mmproj-Xiaomi-OCR-0-F16.gguf"),
    ("ggml-org/GLM-OCR-GGUF", "GLM-OCR-Q8_0.gguf"),
    ("ggml-org/GLM-OCR-GGUF", "mmproj-GLM-OCR-Q8_0.gguf"),
    ("unsloth/Qwen3.5-2B-GGUF", "Qwen3.5-2B-Q8_0.gguf"),
    ("unsloth/Qwen3.5-2B-GGUF", "mmproj-F16.gguf"),
]
for repo, name in FILES:
    sub = MODELS / repo.split("/")[1]
    hf_hub_download(repo, name, local_dir=sub)
    print("got", repo, name, flush=True)
