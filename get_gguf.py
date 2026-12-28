"""Download llama.cpp (CPU build) and the compressed GGUF models into scanform/."""
import urllib.request
import zipfile
from pathlib import Path

from huggingface_hub import hf_hub_download

HERE = Path(__file__).parent
LLAMA = "https://github.com/ggml-org/llama.cpp/releases/download/b12329/llama-b12329-bin-win-cpu-x64.zip"

bin_dir = HERE / "llama"
if not (bin_dir / "llama-server.exe").exists():
    bin_dir.mkdir(exist_ok=True)
    z = bin_dir / "llama.zip"
    urllib.request.urlretrieve(LLAMA, z)
    zipfile.ZipFile(z).extractall(bin_dir)
    z.unlink()
    print("llama.cpp ready")

models = HERE / "models"
for repo, name in [
    ("Qwen/Qwen3-VL-2B-Instruct-GGUF", "Qwen3VL-2B-Instruct-Q8_0.gguf"),
    ("Qwen/Qwen3-VL-2B-Instruct-GGUF", "Qwen3VL-2B-Instruct-Q4_K_M.gguf"),
    ("Qwen/Qwen3-VL-2B-Instruct-GGUF", "mmproj-Qwen3VL-2B-Instruct-Q8_0.gguf"),
    ("PaddlePaddle/PaddleOCR-VL-1.6-GGUF", "PaddleOCR-VL-1.6-GGUF.gguf"),
    ("PaddlePaddle/PaddleOCR-VL-1.6-GGUF", "PaddleOCR-VL-1.6-GGUF-mmproj.gguf"),
]:
    hf_hub_download(repo, name, local_dir=models)
    print("got", name)
