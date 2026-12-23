"""FR-12: attachments (10 MB, scanned, AES-256 at rest, signed expiring URLs)."""
from flask import (Blueprint, Response, current_app, jsonify, request, session)

from repositories.attachment_repository import AttachmentRepository
from services import file_service
from services.access_service import (api_error, authorize_board, authorize_task,
                                     current_user_id)
from services.controller_utils import announce, audit

attachment_bp = Blueprint("attachment", __name__)
_storage = {}


def get_storage():
    if "instance" not in _storage:
        _storage["instance"] = file_service.EncryptedStorage()
    return _storage["instance"]


def signed_url(attachment_id, user_id):
    token = file_service.make_download_token(current_app.secret_key, attachment_id, user_id)
    return f"/files/{token}"


@attachment_bp.route("/api/task/<int:task_id>/attachments", methods=["POST"])
def upload_attachments(task_id):
    task, _access, error = authorize_task(task_id)
    if error:
        return error
    files = request.files.getlist("files")
    if not files:
        return api_error("Choose at least one file.", 400)
    repo, results = AttachmentRepository(), []
    for upload in files:
        name = file_service.safe_filename(upload.filename)
        data = upload.read(file_service.MAX_FILE_BYTES + 1)
        ok, reason = file_service.scan_file(name, data)
        if not ok:
            results.append({"file_name": name, "ok": False, "error": reason})
            continue
        stored = get_storage().save(data)
        attachment = repo.add(task_id, name, stored, file_service.content_type_for(name),
                              len(data), file_service.sha256_hex(data), current_user_id())
        audit(task["board_id"], current_user_id(), "ATTACHMENT_ADDED", "task", task_id,
              None, {"file": name, "size": len(data)})
        results.append({"file_name": name, "ok": True,
                        "attachment": dict(attachment.to_dict(),
                                           url=signed_url(attachment.attachment_id,
                                                          current_user_id()))})
    uploaded = [r for r in results if r["ok"]]
    if uploaded:
        announce(task["board_id"], task_id=task_id)
    return jsonify({"ok": bool(uploaded), "results": results}), (200 if uploaded else 422)


def _load(attachment_id):
    attachment = AttachmentRepository().get(attachment_id)
    if attachment is None:
        return None, None, None, api_error("Attachment not found.", 404)
    task, access, error = authorize_task(attachment.task_id)
    return attachment, task, access, error


@attachment_bp.route("/api/attachment/<int:attachment_id>/url")
def attachment_url(attachment_id):
    attachment, _task, _access, error = _load(attachment_id)
    if error:
        return error
    return jsonify({"ok": True, "url": signed_url(attachment_id, current_user_id()),
                    "expires_in": file_service.URL_TTL_SECONDS})


@attachment_bp.route("/files/<token>")
def download(token):
    payload = file_service.read_download_token(current_app.secret_key, token)
    if payload is None:
        return api_error("This download link is invalid or has expired.", 403)
    if session.get("user_id") != payload["u"]:
        return api_error("Authentication required.", 401)
    attachment, _task, _access, error = _load(payload["a"])
    if error:
        return error
    data = get_storage().load(attachment.stored_name)
    inline = request.args.get("inline") == "1" and attachment.is_image
    safe = attachment.file_name.replace('"', "")
    return Response(data, mimetype=attachment.content_type, headers={
        "Content-Disposition": f'{"inline" if inline else "attachment"}; filename="{safe}"',
        "Cache-Control": "private, no-store"})


@attachment_bp.route("/api/attachment/<int:attachment_id>", methods=["DELETE"])
def delete_attachment(attachment_id):
    attachment, task, access, error = _load(attachment_id)
    if error:
        return error
    if attachment.uploaded_by != current_user_id() and not access["is_manager"]:
        return api_error("Only the uploader or a manager can delete this file.", 403)
    AttachmentRepository().delete(attachment_id)
    get_storage().delete(attachment.stored_name)
    audit(task["board_id"], current_user_id(), "ATTACHMENT_DELETED", "task",
          task["task_id"], {"file": attachment.file_name}, None)
    announce(task["board_id"], task_id=task["task_id"])
    return jsonify({"ok": True})
