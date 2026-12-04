
from flask import Blueprint, request, session, redirect, url_for, flash

from models.Workspace import Workspace
from repositories.repository_factory import RepositoryFactory


workspace_bp = Blueprint("workspace", __name__)


@workspace_bp.route("/workspace/create", methods=["POST"])
def create_workspace():

    # Check if user is logged in
    if "user_id" not in session:
        return redirect("/")

    # Get workspace name from form
    workspace_name = request.form.get("workspace_name", "").strip()

    if not workspace_name:
        flash("Please enter a Workspace name.")
        return redirect(url_for("auth.dashboard"))

    try:
        # Create Workspace object
        workspace = Workspace(
            workspace_name=workspace_name,
            created_by=session["user_id"]
        )

        # Get Workspace Repository
        repo = RepositoryFactory.get_repository("workspace")

        # Save Workspace
        success, message = repo.create(workspace)

        flash(message)

    except Exception as e:
        print("Workspace Controller Error:", e)
        flash("Something went wrong.")

    return redirect(url_for("auth.dashboard"))
@workspace_bp.route("/workspace/update", methods=["POST"])
def update_workspace():
    if "user_id" not in session:
        return redirect("/")

    workspace_id = request.form.get("workspace_id")
    workspace_name = request.form.get("workspace_name", "").strip()

    if not workspace_id or not workspace_name:
        flash("Workspace ID and name are required.")
        return redirect(url_for("auth.dashboard"))

    repo = RepositoryFactory.get_repository("workspace")

    success = repo.update(
        workspace_id,
        session["user_id"],
        workspace_name
    )

    if success:
        flash("Workspace updated successfully!")
    else:
        flash("Update failed. Only the Owner can edit this Workspace.")

    return redirect(url_for("auth.dashboard"))
@workspace_bp.route("/workspace/delete", methods=["POST"])
def delete_workspace():
    if "user_id" not in session:
        return redirect("/")

    workspace_id = request.form.get("workspace_id")

    if not workspace_id:
        flash("Workspace ID is required.")
        return redirect(url_for("auth.dashboard"))

    repo = RepositoryFactory.get_repository("workspace")

    success = repo.delete(
        workspace_id,
        session["user_id"]
    )

    if success:
        flash("Workspace deleted successfully!")
    else:
        flash("Delete failed. Only the Owner can delete this Workspace.")

    return redirect(url_for("auth.dashboard"))