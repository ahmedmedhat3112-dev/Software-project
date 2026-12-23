
import os
from flask import Flask, render_template
from dotenv import load_dotenv

from controller.AuthController import auth_bp
from controller.WorkCont import workspace_bp
from controller.BoardCont import board_bp

# --- Phase 5 (FR-11 .. FR-20) ----------------------------------------------
from controller.ActivityCont import activity_bp
from controller.AttachmentCont import attachment_bp
from controller.CommentCont import comment_bp
from controller.CommunityCont import community_bp
from controller.LabelCont import label_bp
from controller.MoveCont import move_bp
from controller.NotificationCont import notification_bp
from controller.ReportCont import report_bp
from controller.SearchCont import search_bp
from controller.SubtaskCont import subtask_bp
from controller.SystemCont import system_bp
from controller.TaskCont import task_bp
from controller.TaskPageCont import task_page_bp
import controller.RealtimeCont  # noqa: F401  (registers Socket.IO handlers)
from services import realtime_service
from services.hooks import register_hooks
from services.permissions import ASSIGNABLE_ROLES, ROLE_LABELS
from services.reminder_service import start_scheduler

load_dotenv()

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY", "dev-only-change-me")

app.register_blueprint(workspace_bp)
app.register_blueprint(auth_bp)
app.register_blueprint(board_bp)

for blueprint in (subtask_bp, attachment_bp, comment_bp, move_bp, activity_bp,
                  search_bp, label_bp, notification_bp, report_bp, system_bp,
                  task_page_bp, task_bp,
                  community_bp):
    app.register_blueprint(blueprint)

# NFR-03: harden the session cookie; 11 MB request cap (10 MB file + form data)
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.getenv("COOKIE_SECURE", "0") == "1",
    MAX_CONTENT_LENGTH=11 * 1024 * 1024,
)
register_hooks(app)               # audit log, live broadcast, notifications
app.jinja_env.globals.update(ROLE_LABELS=ROLE_LABELS,
                             ASSIGNABLE_ROLES=ASSIGNABLE_ROLES)
realtime_service.init_app(app)    # FR-18 WebSockets


@app.errorhandler(413)
def too_large(_error):
    return {"ok": False, "error": "The upload is larger than 10 MB."}, 413


if os.getenv("ENABLE_SCHEDULER", "0") == "1":
    start_scheduler(int(os.getenv("REMINDER_INTERVAL_MINUTES", "60")))


@app.route("/")
def home():
    return render_template("users/Register.html")


if __name__ == "__main__":
    realtime_service.socketio.run(
        app, host=os.getenv("HOST", "127.0.0.1"), port=int(os.getenv("PORT", "5000")),
        debug=os.getenv("FLASK_DEBUG", "1") == "1", allow_unsafe_werkzeug=True)
