
import re

from flask import Blueprint, request, session, redirect, url_for, flash

from models.Workspace import Workspace
from repositories.repository_factory import RepositoryFactory
from services.email_service import send_email_async


workspace_bp = Blueprint("workspace", __name__)

SLUG_PATTERN = re.compile(r"^[a-z0-9](?:[a-z0-9-]{1,98}[a-z0-9])$")


def _login_required():
    return "user_id" not in session


def _read_workspace_form():
    """Returns (name, description, slug, error)."""
    name = request.form.get("workspace_name", "").strip()
    description = request.form.get("description", "").strip() or None
    slug = request.form.get("slug", "").strip().lower() or None

    if not name:
        return None, None, None, "Workspace name is required."

    if len(name) > 100:
        return None, None, None, "Workspace name cannot exceed 100 characters."

    if description and len(description) > 500:
        return None, None, None, "Description cannot exceed 500 characters."

    if slug and not SLUG_PATTERN.match(slug):
        return None, None, None, (
            "Workspace URL name must be 3-100 characters: "
            "lowercase letters, numbers and hyphens only."
        )

    return name, description, slug, None


@workspace_bp.route("/workspace/create", methods=["POST"])
def create_workspace():
    if _login_required():
        return redirect("/")

    name, description, slug, error = _read_workspace_form()

    if error:
        flash(error)
        return redirect("/dashboard")

    workspace = Workspace(
        workspace_name=name,
        description=description,
        slug=slug,
        created_by=session["user_id"]
    )

    repo = RepositoryFactory.get_repository("workspace")
    success, message = repo.create(workspace)

    flash(message)
    return redirect("/dashboard")


@workspace_bp.route("/workspace/update", methods=["POST"])
def update_workspace():
    if _login_required():
        return redirect("/")

    workspace_id = request.form.get("workspace_id", type=int)
    name, description, slug, error = _read_workspace_form()

    if not workspace_id:
        error = "Invalid workspace data."

    if error:
        flash(error)
        return redirect("/dashboard")

    repo = RepositoryFactory.get_repository("workspace")

    success, message = repo.update(
        workspace_id, session["user_id"], name, description, slug
    )

    flash(message)
    return redirect("/dashboard")


@workspace_bp.route("/workspace/archive", methods=["POST"])
def archive_workspace():
    if _login_required():
        return redirect("/")

    workspace_id = request.form.get("workspace_id", type=int)
    archived = request.form.get("archived") == "1"

    if not workspace_id:
        flash("Invalid workspace.")
        return redirect("/dashboard")

    repo = RepositoryFactory.get_repository("workspace")
    success, message = repo.set_archived(
        workspace_id, session["user_id"], archived
    )

    flash(message)
    return redirect("/dashboard")


@workspace_bp.route("/workspace/delete", methods=["POST"])
def delete_workspace():
    if _login_required():
        return redirect("/")

    workspace_id = request.form.get("workspace_id", type=int)

    if not workspace_id:
        flash("Invalid workspace.")
        return redirect("/dashboard")

    repo = RepositoryFactory.get_repository("workspace")
    success, message = repo.delete(workspace_id, session["user_id"])

    flash(message)
    return redirect("/dashboard")


@workspace_bp.route("/workspace/invite", methods=["POST"])
def invite_member():
    if _login_required():
        return redirect("/")

    workspace_id = request.form.get("workspace_id", type=int)
    email = request.form.get("member_email", "").strip()
    role = request.form.get("role", "Contributor")

    if not workspace_id or not email:
        flash("Please enter a valid email.")
        return redirect("/dashboard")

    repo = RepositoryFactory.get_repository("workspace")

    success, message, token = repo.invite_member(
        workspace_id, session["user_id"], email, role
    )

    if not success:
        flash(message)
        return redirect("/dashboard")

    link = url_for("workspace.accept_invite", token=token, _external=True)

    send_email_async(
        email.lower(),
        "You were invited to a TaskHarbor workspace",
        (
            f"Hello,\n\n"
            f"{session.get('user_name', 'A TaskHarbor user')} invited you to "
            f"join a workspace as {role}.\n\n"
            f"Open this link to accept (valid for 7 days):\n{link}\n\n"
            f"Log in with this email address ({email.lower()}). "
            f"If you do not have an account yet, register first."
        )
    )

    flash(
        f"Invitation sent to {email.lower()}. "
        f"If the email does not arrive, share this link with them: {link}"
    )
    return redirect("/dashboard")


@workspace_bp.route("/invite/<token>")
def accept_invite(token):
    if _login_required():
        # remembered until the person logs in (or registers, then logs in)
        session["pending_invite"] = token
        return redirect("/")

    repo = RepositoryFactory.get_repository("workspace")
    success, message, workspace_id = repo.accept_invitation(
        token, session["user_id"]
    )

    flash(message)

    if success and workspace_id:
        return redirect(
            url_for("board.workspace_boards", workspace_id=workspace_id)
        )

    return redirect("/dashboard")


@workspace_bp.route("/workspace/change-role", methods=["POST"])
def change_role():
    if _login_required():
        return redirect("/")

    workspace_id = request.form.get("workspace_id", type=int)
    member_id = request.form.get("member_id", type=int)
    role = request.form.get("role", "")

    if not workspace_id or not member_id:
        flash("Invalid member data.")
        return redirect("/dashboard")

    repo = RepositoryFactory.get_repository("workspace")

    success, message = repo.change_role(
        workspace_id, session["user_id"], member_id, role
    )

    flash(message)
    return redirect("/dashboard")


@workspace_bp.route("/workspace/remove-member", methods=["POST"])
def remove_member():
    if _login_required():
        return redirect("/")

    workspace_id = request.form.get("workspace_id", type=int)
    member_id = request.form.get("member_id", type=int)

    if not workspace_id or not member_id:
        flash("Invalid member data.")
        return redirect("/dashboard")

    repo = RepositoryFactory.get_repository("workspace")

    success, message = repo.remove_member(
        workspace_id, session["user_id"], member_id
    )

    flash(message)
    return redirect("/dashboard")
