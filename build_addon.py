"""Build a deterministic Anki add-on archive from the checked-in files."""
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo
import json

root = Path(__file__).resolve().parent
source = root / "anki_typing_free"
version = json.loads((source / "manifest.json").read_text(encoding="utf-8"))["version"]
output = root / f"anki_typing_free_v{version}.ankiaddon"
with ZipFile(output, "w") as archive:
    for path in sorted(source.rglob("*")):
        rel = path.relative_to(source)
        if not path.is_file() or any(p.startswith(".") or p == "__pycache__" for p in rel.parts):
            continue
        if path.name != "LICENSE" and path.suffix not in {".py", ".md", ".json", ".wav", ".gz"}:
            continue
        info = ZipInfo(rel.as_posix(), (2020, 1, 1, 0, 0, 0))
        info.compress_type = ZIP_DEFLATED
        info.external_attr = 0o100644 << 16
        archive.writestr(info, path.read_bytes())
print(output.name)
