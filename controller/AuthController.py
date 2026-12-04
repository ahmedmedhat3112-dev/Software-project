
from flask import Blueprint, request, render_template

auth = Blueprint("auth", __name__)


@auth.route("/register", methods=["POST"])
def register():

    # 1. Get data from the form
    full_name = request.form.get("full_name", "").strip()
    email = request.form.get("email", "").strip()
    password = request.form.get("password", "")
    confirm_password = request.form.get("confirm_password", "")

    # 2. Check empty fields
    if not full_name or not email or not password or not confirm_password:
        return render_template(
            "Register.html",
            register_error="All fields are required."
        )

    # 3. Check password length
    if len(password) < 8:
        return render_template(
            "Register.html",
            register_error="Password must be at least 8 characters."
        )

    # 4. Check password confirmation
    if password != confirm_password:
        return render_template(
            "Register.html",
            register_error="Passwords do not match."
        )

    # 5. Registration successful for now
    return render_template(
        "Register.html",
        register_success="Validation completed successfully!"
    )
