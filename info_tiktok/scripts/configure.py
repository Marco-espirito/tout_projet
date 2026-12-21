"""Initialize local secrets without printing or overwriting existing values."""

import base64
import secrets
from pathlib import Path

root = Path(__file__).resolve().parents[1]
env = root / ".env"
text = (
    env.read_text(encoding="utf-8")
    if env.exists()
    else (root / ".env.example").read_text(encoding="utf-8")
)
replacements = {
    "JWT_SECRET": secrets.token_urlsafe(48),
    "ENCRYPTION_KEY": base64.urlsafe_b64encode(secrets.token_bytes(32)).decode(),
}
lines = text.splitlines()
for key, generated in replacements.items():
    existing = next(
        (index for index, line in enumerate(lines) if line.startswith(key + "=")), None
    )
    if existing is None:
        lines.append(key + "=" + generated)
    elif not lines[existing].split("=", 1)[1].strip():
        lines[existing] = key + "=" + generated
env.write_text("\n".join(lines) + "\n", encoding="utf-8")
print("Local .env configured. Existing values preserved; secrets were not printed.")
