"""Gets the Windows parts the installer carries, each checked against a known SHA-256.

    python packaging/fetch_parts.py build

build/llama      the llama.cpp server (Vulkan build; uses the processor when there is
                 no usable graphics card)
build/tesseract  Tesseract OCR with English, script detection and Romanian
"""

import hashlib
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

PARTS = {
    "llama.zip": (
        "https://github.com/ggml-org/llama.cpp/releases/download/b13560/"
        "llama-b13560-bin-win-vulkan-x64.zip",
        "069dce1c951167d32887582c2f0d08078f71518ed7fed906c09eca5c639a8aa0"),
    "tesseract-setup.exe": (
        "https://github.com/UB-Mannheim/tesseract/releases/download/v5.4.0.20240606/"
        "tesseract-ocr-w64-setup-5.4.0.20240606.exe",
        "c885fff6998e0608ba4bb8ab51436e1c6775c2bafc2559a19b423e18678b60c9"),
    "ron.traineddata": (
        "https://github.com/tesseract-ocr/tessdata/raw/4.1.0/ron.traineddata",
        "153c82c80718529883a9e79110908024bef62855d9d5a0b7f2590fcb80dee629"),
}


def fetch(folder: Path, name: str) -> Path:
    url, sha256 = PARTS[name]
    target = folder / "downloads" / name
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.exists():
        with urllib.request.urlopen(url) as response, open(target, "wb") as out:
            shutil.copyfileobj(response, out)
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    if digest != sha256:
        target.unlink()
        sys.exit(f"{name}: SHA-256 {digest} is not the expected {sha256}")
    return target


def main() -> None:
    build = Path(sys.argv[1]).resolve()

    llama = build / "llama"
    shutil.rmtree(llama, ignore_errors=True)
    with zipfile.ZipFile(fetch(build, "llama.zip")) as archive:
        for entry in archive.namelist():
            name = Path(entry).name
            if name == "llama-server.exe" or name.endswith(".dll"):
                (llama / name).parent.mkdir(parents=True, exist_ok=True)
                (llama / name).write_bytes(archive.read(entry))
    if not (llama / "llama-server.exe").exists():
        sys.exit("llama-server.exe is missing from the llama.cpp archive")

    # The Tesseract installer is run silently into a scratch folder, then only the
    # program, its libraries and three language files are kept.
    installed = build / "tesseract-installed"
    shutil.rmtree(installed, ignore_errors=True)
    subprocess.run([str(fetch(build, "tesseract-setup.exe")), "/S", f"/D={installed}"], check=True)
    tesseract = build / "tesseract"
    shutil.rmtree(tesseract, ignore_errors=True)
    (tesseract / "tessdata").mkdir(parents=True)
    for file in installed.iterdir():
        if file.name == "tesseract.exe" or file.suffix == ".dll":
            shutil.copy2(file, tesseract / file.name)
    for language in ("eng", "osd"):
        shutil.copy2(installed / "tessdata" / f"{language}.traineddata", tesseract / "tessdata")
    shutil.copy2(fetch(build, "ron.traineddata"), tesseract / "tessdata" / "ron.traineddata")
    print("parts ready in", build)


if __name__ == "__main__":
    main()
