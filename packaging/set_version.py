"""Writes the release number into app/version.py. Run: python packaging/set_version.py 1.2.3"""

import re
import sys
from pathlib import Path

version = sys.argv[1]
if not re.fullmatch(r"\d+\.\d+\.\d+", version):
    sys.exit(f"not a version: {version}")
Path(__file__).parent.parent.joinpath("app", "version.py").write_text(
    '"""The version of this build. The release workflow writes the tag\'s number here."""\n\n'
    f'VERSION = "{version}"\n', encoding="utf-8")
print("version", version)
