"""FR-12: upload / download API with scanning, encryption and signed URLs."""
import io

import pytest

from conftest import ACCESS_MEMBER, eicar, load_fixture, patch_repo
from controller import AttachmentCont
from models.Phase5Models import Attachment
from repositories.attachment_repository import AttachmentRepository
from services import file_service


@pytest.fixture()
def atts(monkeypatch, qrepo, audit_log, login, tmp_path):
    repo = patch_repo(monkeypatch, AttachmentRepository)
    monkeypatch.setitem(AttachmentCont._storage, "instance",
                        file_service.EncryptedStorage(str(tmp_path), key=b"k" * 32))
    repo.add.side_effect = lambda task, name, stored, ctype, size, sha, uid: Attachment(
        1, task, name, stored, ctype, size, sha, uid)
    return repo


def upload(client, *files):
    data = {"files": [(io.BytesIO(content), name) for name, content in files]}
    return client.post("/api/task/11/attachments", data=data, content_type="multipart/form-data")


def test_multiple_files_upload_and_return_signed_urls(client, atts):
    r = upload(client, ("shot.png", load_fixture("sample.png")), ("n.txt", load_fixture("notes.txt")))
    assert r.status_code == 200 and all(x["ok"] for x in r.json["results"])
    assert r.json["results"][0]["attachment"]["url"].startswith("/files/")
    assert atts.add.call_count == 2


def test_infected_file_is_blocked_and_never_stored(client, atts):
    r = upload(client, ("virus.txt", eicar()))
    assert r.status_code == 422 and "EICAR" in r.json["results"][0]["error"]
    atts.add.assert_not_called()


def test_mixed_upload_keeps_good_files(client, atts):
    r = upload(client, ("virus.txt", eicar()), ("n.txt", b"fine"))
    assert r.status_code == 200
    assert [x["ok"] for x in r.json["results"]] == [False, True]


def test_no_files_is_400(client, atts):
    assert client.post("/api/task/11/attachments", data={}).status_code == 400


def test_download_with_valid_token_decrypts_content(client, atts):
    r = upload(client, ("n.txt", b"hello download"))
    stored = atts.add.call_args[0][2]
    atts.get.return_value = Attachment(1, 11, "n.txt", stored, "text/plain", 14, "x", 1)
    url = r.json["results"][0]["attachment"]["url"]
    got = client.get(url)
    assert got.status_code == 200 and got.data == b"hello download"
    assert "attachment" in got.headers["Content-Disposition"]
    assert got.headers["Cache-Control"] == "private, no-store"


def test_image_can_be_shown_inline_but_text_cannot(client, atts):
    r = upload(client, ("a.png", load_fixture("sample.png")))
    stored = atts.add.call_args[0][2]
    atts.get.return_value = Attachment(1, 11, "a.png", stored, "image/png", 70, "x", 1)
    url = r.json["results"][0]["attachment"]["url"]
    assert "inline" in client.get(url + "?inline=1").headers["Content-Disposition"]
    atts.get.return_value = Attachment(1, 11, "a.txt", stored, "text/plain", 70, "x", 1)
    assert "attachment" in client.get(url + "?inline=1").headers["Content-Disposition"]


def test_expired_or_forged_token_is_403(client, atts):
    assert client.get("/files/forged-token").status_code == 403


def test_token_cannot_be_used_by_another_user(client, atts, login):
    r = upload(client, ("n.txt", b"x"))
    url = r.json["results"][0]["attachment"]["url"]
    login(user_id=2, name="Other")
    assert client.get(url).status_code == 401


def test_only_uploader_or_manager_can_delete(client, atts, qrepo):
    atts.get.return_value = Attachment(1, 11, "n.txt", "a" * 32, "text/plain", 3, "x", uploaded_by=99)
    qrepo.get_access.return_value = dict(ACCESS_MEMBER)
    assert client.delete("/api/attachment/1").status_code == 403
    qrepo.get_access.return_value = dict(ACCESS_MEMBER, is_manager=True, role="Owner")
    assert client.delete("/api/attachment/1").status_code == 200


def test_oversized_request_returns_413(client, atts):
    big = b"a" * (11 * 1024 * 1024 + 10)
    r = client.post("/api/task/11/attachments", data={"files": (io.BytesIO(big), "big.txt")},
                    content_type="multipart/form-data")
    assert r.status_code == 413 and "10 MB" in r.json["error"]
