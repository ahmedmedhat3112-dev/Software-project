"""Non-functional requirement verification (SRS section 3.4).

Latency and scalability numbers are measured at the application layer
(Flask / Socket.IO in-process, database mocked). They prove the app code is not
the bottleneck; the report explains what a full JMeter run against SQL Server adds.
"""
import os
import statistics
import time
from datetime import datetime
from pathlib import Path

import pytest

from conftest import ACCESS_MANAGER, FIXTURES
from core.database_singleton import DatabaseSingleton
from services.file_service import EncryptedStorage
from services.realtime_service import socketio, board_room

pytestmark = pytest.mark.nfr
ROOT = Path(__file__).resolve().parent.parent


# ------------------------------------------------ NFR-01: move latency ---
def test_nfr01_card_move_p95_under_250ms(client, qrepo, audit_log, login):
    qrepo.move_task.return_value = ("ok", {"from_column_id": 2, "new_version": 4, "moved": True})
    samples = []
    for i in range(500):
        start = time.perf_counter()
        response = client.patch("/api/task/11/move", json={"column_id": 3, "version": 3})
        samples.append((time.perf_counter() - start) * 1000)
        assert response.status_code == 200
    p95 = statistics.quantiles(samples, n=100)[94]
    print(f"\nNFR-01 move p50={statistics.median(samples):.2f} ms  p95={p95:.2f} ms  n=500")
    assert p95 <= 250


def test_nfr01_concurrent_moves_stay_correct_and_fast(app, qrepo, audit_log):
    """500 requests from 50 threads: no errors, p95 within budget."""
    from concurrent.futures import ThreadPoolExecutor
    qrepo.move_task.return_value = ("ok", {"from_column_id": 2, "new_version": 4, "moved": True})

    def one(_):
        c = app.test_client()
        with c.session_transaction() as s:
            s["user_id"] = 1
        t = time.perf_counter()
        r = c.patch("/api/task/11/move", json={"column_id": 3, "version": 3})
        return r.status_code, (time.perf_counter() - t) * 1000

    with ThreadPoolExecutor(max_workers=50) as pool:
        results = list(pool.map(one, range(500)))
    assert all(code == 200 for code, _ in results)
    assert statistics.quantiles([ms for _, ms in results], n=100)[94] <= 250


# ------------------------------------- NFR-02: 1000 websocket sessions ---
def test_nfr02_thousand_socket_sessions_receive_broadcast(app, qrepo, login):
    clients = []
    errors = 0
    for _ in range(1000):
        client = app.test_client()
        with client.session_transaction() as s:
            s["user_id"] = 1
        try:
            sio = socketio.test_client(app, flask_test_client=client)
            if not sio.is_connected():
                errors += 1
                continue
            ack = sio.emit("join_board", {"board_id": 5}, callback=True)
            if not (ack and ack.get("ok")):
                errors += 1
            clients.append(sio)
        except Exception:
            errors += 1
    socketio.emit("card_moved", {"task_id": 11}, to=board_room(5))
    received = sum(
        any(m["name"] == "card_moved" for m in c.get_received()) for c in clients)
    for c in clients:
        c.disconnect()
    rate = errors / 1000
    print(f"\nNFR-02 sessions=1000 errors={errors} delivered={received}")
    assert rate < 0.001 and received == len(clients) == 1000


def test_nfr02_anonymous_socket_rejected(app):
    assert socketio.test_client(app).is_connected() is False


# ----------------------------------------------------- NFR-03: security ---
def test_nfr03_attachments_encrypted_at_rest_with_aes256(tmp_path):
    storage = EncryptedStorage(tmp_path, os.urandom(32))
    stored = storage.save(b"top secret payload")
    raw = (tmp_path / stored).read_bytes()
    assert b"top secret payload" not in raw
    assert storage.load(stored) == b"top secret payload"


def test_nfr03_key_must_be_256_bits(tmp_path):
    with pytest.raises(ValueError):
        EncryptedStorage(tmp_path, os.urandom(16))


def test_nfr03_tampered_ciphertext_is_rejected(tmp_path):
    storage = EncryptedStorage(tmp_path, os.urandom(32))
    stored = storage.save(b"payload")
    path = tmp_path / stored
    data = bytearray(path.read_bytes())
    data[-1] ^= 1
    path.write_bytes(bytes(data))
    with pytest.raises(Exception):
        storage.load(stored)


def test_nfr03_security_headers_on_every_response(client):
    headers = client.get("/health").headers
    assert headers["X-Content-Type-Options"] == "nosniff"
    assert "frame-ancestors" in headers.get("Content-Security-Policy", "") or \
        headers.get("X-Frame-Options")


def test_nfr03_session_cookie_hardening(app):
    assert app.config["SESSION_COOKIE_HTTPONLY"] is True
    assert app.config["SESSION_COOKIE_SAMESITE"] == "Lax"


def test_nfr03_tls13_enforced_in_reverse_proxy_config():
    conf = (ROOT / "deploy" / "nginx.conf").read_text()
    assert "ssl_protocols       TLSv1.3;" in conf and "Strict-Transport-Security" in conf


def test_nfr03_all_sql_is_parameterised():
    """No f-string / % / + built SQL in any repository execute() call."""
    import ast
    offenders = []
    for path in (ROOT / "repositories").glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text())):
            if (isinstance(node, ast.Call) and getattr(node.func, "attr", "") == "execute"
                    and node.args):
                first = node.args[0]
                if isinstance(first, ast.JoinedStr) and any(
                        isinstance(v, ast.FormattedValue) for v in first.values):
                    # f-strings are only allowed for constant column lists
                    names = {ast.unparse(v.value) for v in first.values
                             if isinstance(v, ast.FormattedValue)}
                    if names - {"_COLUMNS"}:
                        offenders.append(f"{path.name}:{node.lineno}")
                if isinstance(first, ast.BinOp):
                    leaves = [n for n in ast.walk(first)
                              if isinstance(n, ast.Attribute)
                              or (isinstance(n, ast.Name) and n.id != "self")]
                    # concatenating class-level constant SQL fragments is fine
                    if any(getattr(n, "attr", getattr(n, "id", "")) != "_SELECT" for n in leaves):
                        offenders.append(f"{path.name}:{node.lineno}")
    assert not offenders, offenders


def test_nfr03_passwords_never_stored_in_clear(fake_db):
    from models.User import User
    from repositories.user_repository import UserRepository
    UserRepository().create(User(full_name="A", email="a@x", password="Password123"))
    assert "Password123" not in repr(fake_db.executed)


def test_nfr03_no_secrets_committed():
    assert not (ROOT / ".env").exists() or ".env" in (ROOT / ".gitignore").read_text()
    assert ".env" in (ROOT / ".gitignore").read_text()
    assert "PASSWORD=" in (ROOT / ".env.example").read_text()
    for line in (ROOT / ".env.example").read_text().splitlines():
        if line.startswith(("MAIL_PASSWORD=", "DB_PASSWORD=")):
            assert line.split("=", 1)[1].strip() == ""


# --------------------------------------------------- NFR-04: availability ---
def test_nfr04_health_route_fast_and_ok(client):
    start = time.perf_counter()
    r = client.get("/health")
    assert r.status_code == 200 and r.json == {"status": "ok"}
    assert (time.perf_counter() - start) < 0.1


def test_nfr04_deep_health_reports_database_state(client, monkeypatch):
    class Conn:
        def cursor(self):
            return self

        def execute(self, sql):
            return self

        def close(self):
            pass
    monkeypatch.setattr(DatabaseSingleton, "get_connection", lambda self: Conn())
    assert client.get("/health?deep=1").json["database"] == "up"

    def boom(self):
        raise RuntimeError("down")
    monkeypatch.setattr(DatabaseSingleton, "get_connection", boom)
    r = client.get("/health?deep=1")
    assert r.status_code == 503 and r.json["database"] == "down"


def test_nfr04_container_has_healthcheck_every_30s():
    docker = (ROOT / "Dockerfile").read_text()
    assert "HEALTHCHECK --interval=30s" in docker and "/health" in docker


# ------------------------------------------------------ NFR-05: coverage ---
def test_nfr05_ci_enforces_80_percent_coverage():
    workflow = (ROOT / ".github" / "workflows" / "ci.yml").read_text()
    assert "--cov-fail-under=80" in workflow
    assert "docker build" in workflow and "pull_request" in workflow


def test_nfr05_at_least_twelve_test_scripts():
    assert len(list((ROOT / "tests").glob("test_*.py"))) >= 12
