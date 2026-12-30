from flask_login import login_required

from . import bp


@bp.route("/")
@login_required
def index():
    return "<h1>Utils module</h1>" "<p>TODO: implement utils routes and views.</p>"
