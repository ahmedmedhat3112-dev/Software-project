"""FR-15: hash-chained, tamper-evident audit ledger."""
import json
from datetime import datetime

from models.Phase5Models import ActivityEntry
from repositories.audit_repository import GENESIS_HASH
from services import audit_service
from services.audit_service import compute_hash, record_event, verify_chain

T0 = datetime(2026, 12, 5, 10, 0, 0, 123456)


def make_chain(n=3):
    entries, prev = [], GENESIS_HASH
    for i in range(1, n + 1):
        h = compute_hash(prev, 5, 1, "CARD_MOVED", "task", i, "old", "new", T0)
        entries.append(ActivityEntry(i, 5, 1, "Ahmed", "CARD_MOVED", "task", i,
                                     "old", "new", T0, prev, h))
        prev = h
    return entries


def test_valid_chain_verifies():
    assert verify_chain(make_chain()) == (True, None)


def test_modified_value_breaks_the_chain_at_that_entry():
    entries = make_chain()
    entries[1].new_value = "tampered"
    assert verify_chain(entries) == (False, 2)


def test_deleted_entry_is_detected():
    entries = make_chain()
    del entries[1]
    valid, broken = verify_chain(entries)
    assert not valid and broken == 3


def test_hash_is_deterministic_and_depends_on_previous():
    a = compute_hash("0" * 64, 1, 1, "X", "t", 1, None, None, T0)
    assert a == compute_hash("0" * 64, 1, 1, "X", "t", 1, None, None, T0)
    assert a != compute_hash("1" * 64, 1, 1, "X", "t", 1, None, None, T0)
    assert len(a) == 64


def test_record_event_serialises_dicts_and_chains_through_repository(audit_log):
    record_event(5, 1, "CARD_MOVED", "task", 11, {"column_id": 1}, {"column_id": 2})
    args = audit_log.append.call_args[0]
    assert args[2] == "CARD_MOVED" and json.loads(args[5]) == {"column_id": 1}
    hash_fn = args[-1]
    assert hash_fn("0" * 64) == compute_hash("0" * 64, 5, 1, "CARD_MOVED", "task", 11,
                                             args[5], args[6], args[7])


def test_record_event_never_raises_when_database_fails(audit_log, capsys):
    audit_log.append.side_effect = RuntimeError("db down")
    assert record_event(5, 1, "X") is None
    assert "Audit write failed" in capsys.readouterr().out


def test_every_event_type_has_a_label():
    for key in ("CARD_MOVED", "CARD_CREATED", "WIP_LIMIT_CHANGED", "COMMENT_ADDED"):
        assert key in audit_service.EVENT_LABELS
