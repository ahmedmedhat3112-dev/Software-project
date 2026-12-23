"""FR-12 / NFR-03: scanning, AES-256-GCM storage and signed URLs."""
import time

import pytest

from conftest import eicar, load_fixture
from services import file_service


def test_valid_files_pass_the_scan():
    assert file_service.scan_file("a.png", load_fixture("sample.png"))[0]
    assert file_service.scan_file("n.txt", load_fixture("notes.txt"))[0]
    assert file_service.scan_file("r.pdf", load_fixture("report.pdf"))[0]


def test_eicar_is_rejected():
    ok, reason = file_service.scan_file("virus.txt", eicar())
    assert not ok and "EICAR" in reason


def test_executable_disguised_as_png_is_rejected():
    ok, reason = file_service.scan_file("fake.png", load_fixture("fake.png"))
    assert not ok and "executable" in reason


def test_pdf_with_javascript_is_rejected():
    assert not file_service.scan_file("a.pdf", load_fixture("active.pdf"))[0]


@pytest.mark.parametrize("name,data", [
    ("a.exe", b"abc"), ("a.png", b""), ("a.txt", b"\x00\x01"), ("a.txt", b"\xff\xfe\xfd")])
def test_disallowed_types_and_bad_content(name, data):
    assert not file_service.scan_file(name, data)[0]


def test_size_limit_is_10_mb():
    big = b"a" * (file_service.MAX_FILE_BYTES + 1)
    ok, reason = file_service.scan_file("big.txt", big)
    assert not ok and "10 MB" in reason


def test_safe_filename_strips_paths_and_symbols():
    assert file_service.safe_filename("../../etc/pass wd?.txt") == "pass wd_.txt"
    assert file_service.safe_filename("") == "file"


def test_encrypted_storage_roundtrip_and_ciphertext_differs(tmp_path):
    storage = file_service.EncryptedStorage(str(tmp_path), key=b"k" * 32)
    data = b"top secret bytes " * 20
    name = storage.save(data)
    assert storage.load(name) == data
    assert data[:17] not in (tmp_path / name).read_bytes()  # AES-256-GCM at rest
    storage.delete(name)
    storage.delete(name)  # idempotent
    assert not (tmp_path / name).exists()


def test_tampered_ciphertext_is_detected(tmp_path):
    from cryptography.exceptions import InvalidTag
    storage = file_service.EncryptedStorage(str(tmp_path), key=b"k" * 32)
    name = storage.save(b"hello world")
    path = tmp_path / name
    blob = bytearray(path.read_bytes())
    blob[-1] ^= 1
    path.write_bytes(bytes(blob))
    with pytest.raises(InvalidTag):
        storage.load(name)


def test_storage_rejects_path_traversal(tmp_path):
    storage = file_service.EncryptedStorage(str(tmp_path), key=b"k" * 32)
    with pytest.raises(ValueError):
        storage.load("../../etc/passwd")


def test_signed_token_roundtrip_expiry_and_tampering():
    token = file_service.make_download_token("secret", 5, 9)
    assert file_service.read_download_token("secret", token) == {"a": 5, "u": 9}
    assert file_service.read_download_token("other-secret", token) is None
    assert file_service.read_download_token("secret", token + "x") is None
    time.sleep(2.2)
    assert file_service.read_download_token("secret", token, max_age=1) is None


def test_key_must_be_32_bytes(monkeypatch):
    import base64
    monkeypatch.setenv("FILE_ENCRYPTION_KEY", base64.urlsafe_b64encode(b"short").decode())
    with pytest.raises(ValueError):
        file_service._load_key()
    monkeypatch.setenv("FILE_ENCRYPTION_KEY", base64.urlsafe_b64encode(b"k" * 32).decode())
    assert file_service._load_key() == b"k" * 32
