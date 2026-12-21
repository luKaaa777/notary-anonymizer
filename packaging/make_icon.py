"""Makes the Windows icon from app/static/icon.svg. Run: python packaging/make_icon.py build/icon.ico"""

import io
import sys
from pathlib import Path

import pymupdf
from PIL import Image

svg = (Path(__file__).parent.parent / "app" / "static" / "icon.svg").read_bytes()
page = pymupdf.open("svg", svg)[0]
picture = page.get_pixmap(matrix=pymupdf.Matrix(256 / page.rect.width, 256 / page.rect.height), alpha=True)
image = Image.open(io.BytesIO(picture.tobytes("png")))
target = Path(sys.argv[1])
target.parent.mkdir(parents=True, exist_ok=True)
image.save(target, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print("icon:", target)
