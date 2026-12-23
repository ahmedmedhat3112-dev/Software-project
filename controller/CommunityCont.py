"""FR-21..FR-25: community page and friend actions."""
from flask import Blueprint, flash, redirect, render_template, request, session

from repositories.friend_repository import FriendRepository
from repositories.repository_factory import RepositoryFactory
from services.access_service import current_user_id
from services.notification_service import notify
from services.permissions import ADMIN_ROLES

community_bp = Blueprint("community", __name__, url_prefix="/community")


def _tell(user_id, message):
    """A failed notification must not cancel the friend action."""
    try:
        notify(user_id, "community", message, "/community")
    except Exception as error:
        print(f"Community notification failed: {error}")


def _back(message):
    flash(message)
    return redirect("/community")


def _target():
    return request.form.get("user_id", type=int)


@community_bp.before_request
def require_login():
    if current_user_id() is None:
        return redirect("/")


@community_bp.route("")
def page():
    uid, repo = current_user_id(), FriendRepository()
    find = request.args.get("find", "").strip()[:100]
    q = request.args.get("q", "").strip()[:100]
    incoming, outgoing = repo.pending(uid)
    workspaces = [w for w in RepositoryFactory.get_repository("workspace").get_by_user(uid)
                  if w["role"] in ADMIN_ROLES]
    return render_template(
        "project/community.html", board=None, find=find, q=q,
        results=repo.search_users(uid, find) if len(find) >= 2 else [],
        my_handle=repo.my_handle(uid),
        friends=repo.friends(uid, q), incoming=incoming, outgoing=outgoing,
        workspaces=workspaces)


@community_bp.route("/request", methods=["POST"])
def send_request():
    other = _target()
    try:
        sent = other is not None and FriendRepository().send_request(current_user_id(), other)
    except Exception as error:  # two requests at the same moment hit the unique index
        print(f"Friend request failed: {error}")
        sent = False
    if not sent:
        return _back("Could not send the request.")
    _tell(other, f"{session.get('user_name', 'Someone')} sent you a friend request.")
    return _back("Request sent.")


@community_bp.route("/respond", methods=["POST"])
def respond():
    other, action = _target(), request.form.get("action")
    repo, uid = FriendRepository(), current_user_id()
    if action == "accept" and repo.accept(uid, other):
        _tell(other, f"{session.get('user_name', 'Someone')} accepted your friend request.")
        return _back("You are now friends.")
    if action == "decline" and repo.decline(uid, other):
        return _back("Request declined.")
    return _back("That request is no longer pending.")


@community_bp.route("/cancel", methods=["POST"])
def cancel():
    done = FriendRepository().cancel(current_user_id(), _target())
    return _back("Request cancelled." if done else "That request is no longer pending.")


@community_bp.route("/remove", methods=["POST"])
def remove():
    done = FriendRepository().remove(current_user_id(), _target())
    return _back("Friend removed." if done else "That user is not in your community.")


@community_bp.route("/add-to-workspace", methods=["POST"])
def add_to_workspace():
    other, workspace_id = _target(), request.form.get("workspace_id", type=int)
    email = FriendRepository().friend_email(current_user_id(), other)
    if email is None or workspace_id is None:
        return _back("Choose a friend and a workspace.")
    # add_member checks the caller's role, the chosen role and duplicates
    success, message = RepositoryFactory.get_repository("workspace").add_member(
        workspace_id, current_user_id(), email, request.form.get("role", "Contributor"))
    if success:
        _tell(other, f"{session.get('user_name', 'Someone')} added you to a workspace.")
    return _back(message)
