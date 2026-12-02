"""Select an installed Tesseract language for local study photo transcription."""
import re
import shutil
import subprocess


def available_language(requested=None):
    command = shutil.which("tesseract")
    if not command:
        return None
    if requested is not None and (not isinstance(requested, str) or len(requested) > 40
                                 or not re.fullmatch(r"[A-Za-z0-9_]+(?:\+[A-Za-z0-9_]+)*", requested)):
        return None
    try:
        result = subprocess.run([command, "--list-langs"], capture_output=True, text=True,
                                errors="replace", timeout=3, check=True)
    except (OSError, subprocess.SubprocessError):
        return None
    installed = set(result.stdout.splitlines())
    if requested is not None:
        return requested if installed.issuperset(requested.split("+")) else None
    return "+".join(lang for lang in ("kor", "eng") if lang in installed) or None
