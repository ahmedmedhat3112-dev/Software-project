from flask import request

from services import audit_service, realtime_service


def json_body():
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


def client_id():
    return request.headers.get("X-Client-Id")


def announce(board_id, event="card_updated", **payload):
    """FR-18: push a committed change to every client on the board."""
    realtime_service.broadcast_board(board_id, event, payload, origin=client_id())


def audit(board_id, actor_id, event_type, entity_type=None, entity_id=None,
          old=None, new=None):
    return audit_service.record_event(board_id, actor_id, event_type, entity_type,
                                      entity_id, old, new)
