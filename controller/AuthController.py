from werkzeug.security import check_password_hash
from flask import session, redirect, url_for
from flask import Blueprint, request, render_template
from repositories.repository_factory import RepositoryFactory
from models.User import User
import re


auth_bp = Blueprint("auth", __name__)


@auth_bp.route("/users/register", methods=["POST"])
def register():

    full_name = request.form.get("full_name", "").strip()
    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")
    confirm_password = request.form.get("confirm_password", "")

    # Validate required fields
    if not full_name or not email or not password or not confirm_password:
        return render_template(
           "users/Register.html",
            register_error="All fields are required."
        )

    # Validate email
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        return render_template(
           "users/Register.html",
            register_error="Invalid email address."
        )

    # Validate password (FR-01: 8+ chars, letters, numbers, special character)
    if (
        len(password) < 8
        or not re.search(r"[A-Za-z]", password)
        or not re.search(r"\d", password)
        or not re.search(r"[^A-Za-z0-9]", password)
    ):
        return render_template(
           "users/Register.html",
            register_error=(
                "Password must be at least 8 characters and contain "
                "letters, numbers and a special character."
            )
        )

    # Confirm password
    if password != confirm_password:
        return render_template(
            "users/Register.html",
            register_error="Passwords do not match."
        )

    try:
        repo = RepositoryFactory.get_repository("user")

        # Check existing email
        existing_user = repo.get_by_email(email)

        if existing_user:
            return render_template(
                "users/Register.html",
                register_error="Email already exists."
            )

        # Create user object
        user = User(
            full_name=full_name,
            email=email,
            password=password
        )

        # Save user
        success, message = repo.create(user)

        if success:
            return render_template(
                "users/Register.html",
                register_success=message
            )

        return render_template(
            "users/Register.html",
            register_error=message
        )

    except Exception as e:

        print("Registration Error:", e)

        return render_template(
            "users/Register.html",
            register_error="Registration failed. Please try again."
        )
@auth_bp.route("/users/login", methods=["POST"])
def login():

    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")

    if not email or not password:
        return render_template(
            "users/Register.html",
            login_error="Please enter email and password."
        )

    try:
        repo = RepositoryFactory.get_repository("user")

        user = repo.get_by_email(email)

        if user and check_password_hash(user.password_hash, password):

            pending_invite = session.get("pending_invite")

            session.clear()
            session["user_id"] = user.user_id
            session["user_name"] = user.full_name

            # an invitation link opened before logging in
            if pending_invite:
                return redirect(
                    url_for("workspace.accept_invite", token=pending_invite)
                )

            return redirect(url_for("auth.dashboard"))

        return render_template(
            "users/Register.html",
            login_error="Invalid email or password."
        )

    except Exception as e:
        print("Login Error:", e)

        return render_template(
            "users/Register.html",
            login_error="Login failed. Please try again."
        )


@auth_bp.route("/dashboard")
def dashboard():

    if "user_id" not in session:
        return redirect("/")

    repo = RepositoryFactory.get_repository("workspace")

    workspaces = repo.get_by_user(session["user_id"])

    for workspace in workspaces:
        workspace["members"] = repo.get_members(
            workspace["workspace_id"], session["user_id"]
        )

    return render_template(
        "users/Dashboard.html",
        user_name=session["user_name"],
        workspaces=workspaces
    )

@auth_bp.route("/users/logout")
def logout():

    session.clear()

    return redirect("/")