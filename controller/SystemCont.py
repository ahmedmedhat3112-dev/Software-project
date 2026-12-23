"""NFR-04: health-check route probed by uptime monitors and Docker."""
from flask import Blueprint, jsonify, request

from core.database_singleton import DatabaseSingleton

system_bp = Blueprint("system", __name__)


@system_bp.route("/health")
def health():
    status = {"status": "ok"}
    code = 200
    if request.args.get("deep") == "1":
        try:
            conn = DatabaseSingleton().get_connection()
            conn.cursor().execute("SELECT 1")
            conn.close()
            status["database"] = "up"
        except Exception:
            status.update(status="degraded", database="down")
            code = 503
    return jsonify(status), code
