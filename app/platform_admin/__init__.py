from flask import Blueprint

bp = Blueprint("platform_admin", __name__, url_prefix="/platform-admin")


from . import routes  # noqa: E402,F401
