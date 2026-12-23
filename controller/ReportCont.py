"""FR-20: Reports tab (cycle time, throughput, CFD) and JSON / CSV export."""
import json
from datetime import datetime, timezone

from flask import Blueprint, Response, render_template

from repositories.audit_repository import AuditRepository
from services import chart_service, export_service, metrics_service
from services.access_service import authorize_board, current_user_id, query_repo
from services.card_service import build_cards
from services.controller_utils import audit

report_bp = Blueprint("report", __name__)


@report_bp.route("/board/<int:board_id>/reports")
def reports(board_id):
    access, error = authorize_board(board_id, manager_only=True)
    if error:
        return error
    query = query_repo()
    columns, tasks = query.get_columns(board_id), query.get_board_tasks(board_id)
    events = AuditRepository().list_all_ascending(board_id)
    report = metrics_service.compute_report(tasks, events, columns, datetime.now(timezone.utc).replace(tzinfo=None))
    cfd = report["cumulative_flow"]
    charts = {
        "lead": chart_service.bar_chart(
            list(report["lead_time_distribution"]),
            list(report["lead_time_distribution"].values()), "Lead time distribution"),
        "throughput": chart_service.bar_chart(
            [d for d, _ in report["throughput"]], [n for _, n in report["throughput"]],
            "Tasks completed per day"),
        "cfd": chart_service.stacked_area_chart(
            [d for d, _ in cfd],
            {c["column_name"]: [counts[c["column_id"]] for _, counts in cfd]
             for c in reversed(columns)}, "Cumulative flow"),
    }
    return render_template("project/reports.html", board=access, report=report, charts=charts)


def _export_data(board_id, access):
    columns = query_repo().get_columns(board_id)
    cards = build_cards(board_id)
    audit(board_id, current_user_id(), "EXPORT", "board", board_id, None, None)
    return columns, cards


@report_bp.route("/board/<int:board_id>/export.json")
def export_json(board_id):
    access, error = authorize_board(board_id, manager_only=True)
    if error:
        return error
    columns, cards = _export_data(board_id, access)
    payload = export_service.build_export(access, columns, cards)
    return Response(json.dumps(payload, indent=2, ensure_ascii=False),
                    mimetype="application/json",
                    headers={"Content-Disposition": f'attachment; filename="board-{board_id}.json"'})


@report_bp.route("/board/<int:board_id>/export.csv")
def export_csv(board_id):
    access, error = authorize_board(board_id, manager_only=True)
    if error:
        return error
    columns, cards = _export_data(board_id, access)
    return Response("\ufeff" + export_service.to_csv(columns, cards),
                    mimetype="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="board-{board_id}.csv"'})
