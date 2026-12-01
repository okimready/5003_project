import secrets

from flask import Flask, abort, redirect, render_template, request, session, url_for

from config import Config
from .db import close_db
from .i18n import language, translate


def create_app(test_config=None):
    app = Flask(__name__, template_folder="../templates", static_folder="../static")
    app.config.from_object(Config)
    if test_config:
        app.config.update(test_config)
    app.teardown_appcontext(close_db)

    @app.context_processor
    def inject_csrf():
        if "csrf_token" not in session:
            session["csrf_token"] = secrets.token_urlsafe(32)
        return {"csrf_token": session["csrf_token"], "lang": language(), "t": translate}

    @app.post("/language")
    def change_language():
        selected = request.form.get("lang")
        if selected in {"en", "zh"}:
            session["lang"] = selected
        destination = request.form.get("next", "")
        if not destination.startswith("/") or destination.startswith("//") or "\r" in destination or "\n" in destination:
            destination = url_for("dashboard.home")
        return redirect(destination)

    @app.before_request
    def check_csrf():
        if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
            token = session.get("csrf_token")
            if not token or not secrets.compare_digest(token, request.form.get("csrf_token", "")):
                abort(400, "Invalid form token. Refresh the page and try again.")

    @app.errorhandler(400)
    @app.errorhandler(403)
    @app.errorhandler(404)
    @app.errorhandler(409)
    @app.errorhandler(413)
    @app.errorhandler(500)
    def show_error(error):
        messages = {
            400: ("Invalid request", "Please check the form and try again."),
            403: ("Access denied", "You cannot access this page."),
            404: ("Page not found", "The page may have moved or the address may be incorrect."),
            409: ("Conflict", "This item changed while you were viewing it."),
            413: ("Upload too large", "Choose smaller photos and try again."),
            500: ("Server error", "Please try again later."),
        }
        title, detail = messages[error.code]
        if error.code == 400 and error.description == "Invalid form token. Refresh the page and try again.":
            detail = error.description
        return render_template("error.html", code=error.code, title=title, detail=detail), error.code

    from .auth import bp as auth_bp
    from .marketplace import bp as market_bp
    from .rides import bp as rides_bp
    from .dashboard import bp as dashboard_bp
    from .messages import bp as messages_bp
    from .orders import bp as orders_bp
    from .admin import bp as admin_bp
    from .wallet import bp as wallet_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(market_bp)
    app.register_blueprint(rides_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(messages_bp)
    app.register_blueprint(orders_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(wallet_bp)
    return app
