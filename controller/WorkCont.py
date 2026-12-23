
from flask import Blueprint, request, session, redirect, url_for, flash

from models.Workspace import Workspace
from repositories.repository_factory import RepositoryFactory


workspace_bp = Blueprint("workspace", __name__)


@workspace_bp.route("/workspace/create", methods=["POST"])
def create_workspace():
    if "user_id" not in session:
        return redirect("/")

    workspace_name = request.form.get("workspace_name")

    if not workspace_name:
        flash("Workspace name is required.")
        return redirect("/dashboard")

    workspace = Workspace(
        workspace_name=workspace_name,
        created_by=session["user_id"]
    )

    repo = RepositoryFactory.get_repository("workspace")
    success, message = repo.create(workspace)

    flash(message)
    return redirect("/dashboard")


@workspace_bp.route("/workspace/update", methods=["POST"])
def update_workspace():
    if "user_id" not in session:
        return redirect("/")

    workspace_id = request.form.get("workspace_id")
    workspace_name = request.form.get("workspace_name")

    if not workspace_id or not workspace_name:
        flash("Invalid workspace data.")
        return redirect("/dashboard")

    repo = RepositoryFactory.get_repository("workspace")

    success = repo.update(
        workspace_id,
        session["user_id"],
        workspace_name
    )

    flash("Workspace updated successfully." if success
          else "Failed to update Workspace.")

    return redirect("/dashboard")


@workspace_bp.route("/workspace/delete", methods=["POST"])
def delete_workspace():
    if "user_id" not in session:
        return redirect("/")

    workspace_id = request.form.get("workspace_id")

    if not workspace_id:
        flash("Invalid workspace.")
        return redirect("/dashboard")

    repo = RepositoryFactory.get_repository("workspace")

    success = repo.delete(workspace_id, session["user_id"])

    flash("Workspace deleted successfully." if success
          else "Failed to delete Workspace.")

    return redirect("/dashboard")


@workspace_bp.route("/workspace/add-member", methods=["POST"])
def add_member():
    if "user_id" not in session:
        return redirect("/")

    workspace_id = request.form.get("workspace_id")
    member_email = request.form.get("member_email", "").strip()

    if not workspace_id or not member_email:
        flash("Please enter a valid email.")
        return redirect("/dashboard")

    repo = RepositoryFactory.get_repository("workspace")

    success, message = repo.add_member(
        workspace_id,
        session["user_id"],
        member_email,
        request.form.get("role", "Contributor")
    )

    flash(message)
    return redirect("/dashboard")


@workspace_bp.route("/workspace/remove-member", methods=["POST"])
def remove_member():
    if "user_id" not in session:
        return redirect("/")

    workspace_id = request.form.get("workspace_id")
    member_id = request.form.get("member_id")

    if not workspace_id or not member_id:
        flash("Invalid member data.")
        return redirect("/dashboard")

    repo = RepositoryFactory.get_repository("workspace")

    success, message = repo.remove_member(
        workspace_id,
        session["user_id"],
        member_id
    )

    flash(message)
    return redirect("/dashboard")


@workspace_bp.route("/workspace/change-role", methods=["POST"])
def change_role():
    if "user_id" not in session:
        return redirect("/")

    workspace_id = request.form.get("workspace_id")
    member_id = request.form.get("member_id")
    role = request.form.get("role")

    if not workspace_id or not member_id or not role:
        flash("Invalid member data.")
        return redirect("/dashboard")

    repo = RepositoryFactory.get_repository("workspace")

    success, message = repo.change_role(
        workspace_id, session["user_id"], member_id, role
    )

    flash(message)
    return redirect("/dashboard")
