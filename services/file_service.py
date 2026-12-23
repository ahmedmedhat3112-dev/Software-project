"""FR-12: validation, malware-signature scan, AES-256-GCM storage, signed URLs."""
import base64
import hashlib
import os
import re
import uuid

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

MAX_FILE_BYTES = 10 * 1024 * 1024
URL_TTL_SECONDS = int(os.getenv("SIGNED_URL_TTL_SECONDS", "300"))

ALLOWED_TYPES = {
    "png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg",
    "gif": "image/gif", "webp": "image/webp", "pdf": "application/pdf",
    "txt": "text/plain", "log": "text/plain", "md": "text/plain",
    "csv": "text/csv", "json": "application/json",
}
MAGIC = {
    "png": [b"\x89PNG\r\n\x1a\n"], "jpg": [b"\xff\xd8\xff"], "jpeg": [b"\xff\xd8\xff"],
    "gif": [b"GIF87a", b"GIF89a"], "pdf": [b"%PDF-"],
}
TEXT_TYPES = {"txt", "log", "md", "csv", "json"}
# Content that must never be stored. HEADER_SIGNATURES are checked at the
# start of the file (executables, scripts); CONTAINS_SIGNATURES anywhere.
HEADER_SIGNATURES = [
    (b"MZ", "Windows executable", False),
    (b"\x7fELF", "Linux executable", False),
    (b"\xcf\xfa\xed\xfe", "macOS executable", False),
    (b"#!", "script with shebang", True),
]
CONTAINS_SIGNATURES = [
    (b"X5O!P%@AP[4\\PZX54(P^)7CC)7}$EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*", "EICAR test virus"),
    (b"<script", "embedded HTML script"),
    (b"<?php", "PHP code"),
]
PDF_RISKY = (b"/JavaScript", b"/Launch", b"/OpenAction")


def safe_filename(name):
    name = os.path.basename((name or "").replace("\\", "/"))
    name = re.sub(r"[^\w.\- ]", "_", name).strip(" .") or "file"
    return name[:120]


def scan_file(file_name, data):
    """Return (ok, reason). Checks size, extension, magic bytes, signatures."""
    if not data:
        return False, "The file is empty."
    if len(data) > MAX_FILE_BYTES:
        return False, "The file is larger than 10 MB."
    ext = file_name.rsplit(".", 1)[-1].lower() if "." in file_name else ""
    if ext not in ALLOWED_TYPES:
        return False, f"File type .{ext or '?'} is not allowed."
    lowered = data.lower()
    for signature, label in CONTAINS_SIGNATURES:
        if signature.lower() in lowered:
            return False, f"Rejected: {label} detected."
    for signature, label, applies_to_text in HEADER_SIGNATURES:
        if data.startswith(signature) and (applies_to_text or ext not in TEXT_TYPES):
            return False, f"Rejected: {label} detected."
    if ext in MAGIC and not any(data.startswith(m) for m in MAGIC[ext]):
        return False, "File content does not match its extension."
    if ext == "webp" and not (data[:4] == b"RIFF" and data[8:12] == b"WEBP"):
        return False, "File content does not match its extension."
    if ext in TEXT_TYPES:
        if b"\x00" in data:
            return False, "Binary data is not allowed in text files."
        try:
            data.decode("utf-8")
        except UnicodeDecodeError:
            return False, "Text files must be UTF-8."
    if ext == "pdf" and any(token in data for token in PDF_RISKY):
        return False, "Rejected: PDF contains active content."
    return True, ""


def content_type_for(file_name):
    ext = file_name.rsplit(".", 1)[-1].lower() if "." in file_name else ""
    return ALLOWED_TYPES.get(ext, "application/octet-stream")


def _load_key():
    raw = os.getenv("FILE_ENCRYPTION_KEY")
    if raw:
        key = base64.urlsafe_b64decode(raw.encode())
        if len(key) != 32:
            raise ValueError("FILE_ENCRYPTION_KEY must decode to 32 bytes (AES-256).")
        return key
    # Development fallback: derive a stable key from SECRET_KEY.
    return hashlib.sha256((os.getenv("SECRET_KEY", "dev-only-change-me")
                           + "|files").encode()).digest()


class EncryptedStorage:
    """Stores each file as nonce(12) + AES-256-GCM ciphertext on disk."""

    def __init__(self, base_dir=None, key=None):
        self.base_dir = base_dir or os.getenv("UPLOAD_DIR", "uploads")
        key = key or _load_key()
        if len(key) != 32:
            raise ValueError("Encryption key must be 32 bytes (AES-256).")
        self._aes = AESGCM(key)
        os.makedirs(self.base_dir, exist_ok=True)

    def _path(self, stored_name):
        if not re.fullmatch(r"[0-9a-f]{32}", stored_name):
            raise ValueError("Invalid stored file name.")
        return os.path.join(self.base_dir, stored_name)

    def save(self, data):
        stored_name = uuid.uuid4().hex
        nonce = os.urandom(12)
        with open(self._path(stored_name), "wb") as handle:
            handle.write(nonce + self._aes.encrypt(nonce, data, None))
        return stored_name

    def load(self, stored_name):
        with open(self._path(stored_name), "rb") as handle:
            blob = handle.read()
        return self._aes.decrypt(blob[:12], blob[12:], None)

    def delete(self, stored_name):
        try:
            os.remove(self._path(stored_name))
        except FileNotFoundError:
            pass


def _serializer(secret):
    return URLSafeTimedSerializer(secret, salt="file-download")


def make_download_token(secret, attachment_id, user_id):
    return _serializer(secret).dumps({"a": attachment_id, "u": user_id})


def read_download_token(secret, token, max_age=None):
    """Returns the payload dict, or None if invalid / expired."""
    try:
        return _serializer(secret).loads(token, max_age=max_age or URL_TTL_SECONDS)
    except (BadSignature, SignatureExpired):
        return None


def sha256_hex(data):
    return hashlib.sha256(data).hexdigest()
