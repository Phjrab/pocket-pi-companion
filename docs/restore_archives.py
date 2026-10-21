"""Restore byte-exact CAD ZIPs split to keep repository transfers reliable."""
from pathlib import Path
import hashlib, json
root = Path(__file__).resolve().parents[1]
for item in json.loads((root / "docs/SPLIT_ARCHIVES.json").read_text()):
    data = b"".join((root / part).read_bytes() for part in item["parts"])
    assert len(data) == item["bytes"]
    assert hashlib.sha256(data).hexdigest() == item["sha256"]
    target = root / item["archive"]
    target.write_bytes(data)
    print(target.relative_to(root))
