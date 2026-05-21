"""
app.py — PUNTO DE ENTRADA DEL MONOLITO
Configura y arranca la aplicación Flask con arquitectura N-Capas.

Capas:
  Presentación  → routes.py  (MVC Controllers + Templates)
  Lógica        → services.py (Strategy + reglas de negocio)
  Datos         → models.py  (Singleton db + ORM)
"""

from flask import Flask
from flask_login import LoginManager
from models import db, Usuario, seed_datos_iniciales
from routes import bp
import os


def create_app(config: dict | None = None) -> Flask:
    """
    Application Factory Pattern:
    Permite crear múltiples instancias de la app (útil para pruebas unitarias).
    """
    app = Flask(__name__)

    # ── Configuración ────────────────────────────────────────────────────────
    app.config.update({
        "SECRET_KEY":                os.environ.get("SECRET_KEY", "consumo-2026-dev-key"),
        "SQLALCHEMY_DATABASE_URI":   os.environ.get("DATABASE_URL", "sqlite:///consumo.db"),
        "SQLALCHEMY_TRACK_MODIFICATIONS": False,
        "WTF_CSRF_ENABLED":          True,
    })
    if config:
        app.config.update(config)

    # ── Inicializar extensiones (Singleton de BD aplicado aquí) ──────────────
    db.init_app(app)

    # ── Flask-Login ──────────────────────────────────────────────────────────
    login_manager = LoginManager(app)
    login_manager.login_view     = "main.login"
    login_manager.login_message  = "Inicia sesión para continuar."
    login_manager.login_message_category = "info"

    @login_manager.user_loader
    def cargar_usuario(uid: str):
        return Usuario.query.get(int(uid))

    # ── Registrar Blueprint (todas las rutas) ─────────────────────────────
    app.register_blueprint(bp)

    # ── Crear tablas y datos iniciales ───────────────────────────────────────
    with app.app_context():
        db.create_all()
        seed_datos_iniciales(db)

    return app


# ─────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    app = create_app()
    print("=" * 55)
    print("  💧⚡  Sistema de Consumo — Monolito N-Capas")
    print("  URL: http://localhost:5000")
    print("  Capa Datos    → models.py   (Singleton)")
    print("  Capa Negocio  → services.py (Strategy)")
    print("  Capa Vista    → routes.py   (MVC)")
    print("=" * 55)
    app.run(debug=True, port=5000)
