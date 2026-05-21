"""
AUTH SERVICE — Puerto 8001
Microservicio responsable de: registro, login y validación de sesiones.
Patrón: Singleton para la base de datos (db = SQLAlchemy())
"""

from flask import Flask, request, jsonify
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
import jwt, datetime, os

app = Flask(__name__)
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///auth.db"
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev-secret-consumo-2026")

# ─── PATRÓN SINGLETON ───────────────────────────────────────────────────────
# Una única instancia de SQLAlchemy compartida en todo el servicio.
db = SQLAlchemy(app)
# ─────────────────────────────────────────────────────────────────────────────


# ─── MODELO ──────────────────────────────────────────────────────────────────
class Usuario(db.Model):
    id         = db.Column(db.Integer, primary_key=True)
    nombre     = db.Column(db.String(100), nullable=False)
    email      = db.Column(db.String(150), unique=True, nullable=False)
    password   = db.Column(db.String(255), nullable=False)
    creado_en  = db.Column(db.DateTime, default=datetime.datetime.utcnow)
# ─────────────────────────────────────────────────────────────────────────────


def generar_token(usuario_id: int) -> str:
    """Genera JWT con expiración de 24 horas."""
    payload = {
        "sub": usuario_id,
        "exp": datetime.datetime.utcnow() + datetime.timedelta(hours=24),
        "iat": datetime.datetime.utcnow(),
    }
    return jwt.encode(payload, app.config["SECRET_KEY"], algorithm="HS256")


def verificar_token(token: str):
    """Decodifica y valida un JWT. Retorna payload o None."""
    try:
        return jwt.decode(token, app.config["SECRET_KEY"], algorithms=["HS256"])
    except (jwt.ExpiredSignatureError, jwt.InvalidTokenError):
        return None


# ─── RUTAS ───────────────────────────────────────────────────────────────────

@app.route("/health")
def health():
    return jsonify({"servicio": "auth", "estado": "ok"})


@app.route("/registro", methods=["POST"])
def registro():
    """Registra un nuevo usuario."""
    datos = request.get_json()
    if not datos or not all(k in datos for k in ("nombre", "email", "password")):
        return jsonify({"error": "Campos requeridos: nombre, email, password"}), 400

    if Usuario.query.filter_by(email=datos["email"]).first():
        return jsonify({"error": "El correo ya está registrado"}), 409

    usuario = Usuario(
        nombre   = datos["nombre"].strip(),
        email    = datos["email"].strip().lower(),
        password = generate_password_hash(datos["password"]),
    )
    db.session.add(usuario)
    db.session.commit()
    return jsonify({"mensaje": "Usuario registrado", "id": usuario.id}), 201


@app.route("/login", methods=["POST"])
def login():
    """Autentica usuario y devuelve JWT."""
    datos = request.get_json()
    if not datos or not all(k in datos for k in ("email", "password")):
        return jsonify({"error": "email y password requeridos"}), 400

    usuario = Usuario.query.filter_by(email=datos["email"].lower()).first()
    if not usuario or not check_password_hash(usuario.password, datos["password"]):
        return jsonify({"error": "Credenciales incorrectas"}), 401

    token = generar_token(usuario.id)
    return jsonify({
        "token":  token,
        "nombre": usuario.nombre,
        "id":     usuario.id,
    })


@app.route("/validar", methods=["POST"])
def validar():
    """Valida un JWT; usado por el API Gateway para autorizar peticiones."""
    datos = request.get_json()
    token = datos.get("token") if datos else None
    if not token:
        return jsonify({"valido": False, "error": "Token requerido"}), 400

    payload = verificar_token(token)
    if payload:
        usuario = Usuario.query.get(payload["sub"])
        if usuario:
            return jsonify({"valido": True, "usuario_id": usuario.id, "nombre": usuario.nombre})
    return jsonify({"valido": False, "error": "Token inválido o expirado"}), 401


# ─────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    with app.app_context():
        db.create_all()
        print("Auth Service corriendo en http://localhost:8001")
    app.run(port=8001, debug=True)
