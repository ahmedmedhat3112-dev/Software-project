
from flask import Flask, render_template
from controller.AuthController import auth

app = Flask(__name__)

# Register Controller
app.register_blueprint(auth)


@app.route("/")
def home():
    return render_template("Register.html")


if __name__ == "__main__":
    app.run(debug=True)
