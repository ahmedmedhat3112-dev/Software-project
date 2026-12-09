
from flask import Flask, render_template
from dotenv import load_dotenv

from controller.AuthController import auth_bp
from controller.WorkCont import workspace_bp
from controller.BoardCont import board_bp
from controller.NotificationCont import notification_bp

load_dotenv()

app = Flask(__name__)
app.secret_key = "taskharbor-secret-key"

app.register_blueprint(workspace_bp)
app.register_blueprint(auth_bp)
app.register_blueprint(board_bp)
app.register_blueprint(notification_bp)


@app.route("/")
def home():
    return render_template("users/Register.html")


if __name__ == "__main__":
    app.run(debug=True)
