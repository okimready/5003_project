"""List template labels missing a Chinese translation."""
import re
from pathlib import Path

from campusconnect.i18n import ZH

ROOT = Path(__file__).resolve().parents[1]
keys = {key for path in (ROOT / "templates").rglob("*.html")
        for key in re.findall(r"\bt\('([^']+)'\)", path.read_text(encoding="utf-8"))}
print("\n".join(sorted(keys - ZH.keys())))
