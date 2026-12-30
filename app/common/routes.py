from flask_login import login_required

from . import bp


@bp.route("/")
@login_required
def index():
    return "<h1>Common module</h1>"
