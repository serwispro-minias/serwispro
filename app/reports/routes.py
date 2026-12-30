from flask_login import login_required

from . import bp


@bp.route("/")
@login_required
def index():
    return "<h1>Reports module</h1>" "<p>TODO: implement reports routes and views.</p>"
