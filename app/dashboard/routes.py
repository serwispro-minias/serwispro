from __future__ import annotations

from flask import render_template
from flask_login import current_user, login_required

from app.core.security import current_company_id

from . import bp
from .service import DashboardService

dashboard_service = DashboardService()


@bp.route("/")
@login_required
def index():
    """Render a company-scoped dashboard using DashboardService."""

    dashboard_data = dashboard_service.get_dashboard_data(
        company_id=current_company_id(current_user)
    )
    return render_template(
        "dashboard/index.html",
        stats=dashboard_data.stats,
        recent_customers=dashboard_data.recent_customers,
        recent_repairs=dashboard_data.recent_repairs,
        repairs_module_available=dashboard_data.repairs_module_available,
    )
