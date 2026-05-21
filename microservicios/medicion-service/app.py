"""
MEDICION SERVICE — Puerto 8002
Microservicio responsable de: registrar, editar y consultar lecturas de medidores.
Llama al Tarifa Service para obtener el costo calculado.
"""

from flask import Flask, request, jsonify
from flask_sqlalchemy import SQLAlchemy
import datetime, requests, os

app = Flask(__name__)
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///mediciones.db"

TARIFA_SERVICE_URL = os.environ.get("TARIFA_SERVICE_URL", "http://localhost:8003")

# ─── SINGLETON ───────────────────────────────────────────────────────────────
db = SQLAlchemy(app)
# ─────────────────────────────────────────────────────────────────────────────


# ─── MODELOS ─────────────────────────────────────────────────────────────────
class Medicion(db.Model):
    id          = db.Column(db.Integer, primary_key=True)
    usuario_id  = db.Column(db.Integer, nullable=False)
    servicio    = db.Column(db.String(20), nullable=False)   # "electricidad" | "agua"
    lectura     = db.Column(db.Float,   nullable=False)      # valor del medidor
    consumo     = db.Column(db.Float,   nullable=True)       # diferencia con lectura anterior
    costo       = db.Column(db.Float,   nullable=True)       # costo calculado (MXN)
    fecha       = db.Column(db.Date,    nullable=False, default=datetime.date.today)
    creado_en   = db.Column(db.DateTime, default=datetime.datetime.utcnow)
    notas       = db.Column(db.String(200), nullable=True)
# ─────────────────────────────────────────────────────────────────────────────


def _calcular_consumo_y_costo(usuario_id: int, servicio: str, lectura_actual: float):
    """
    Obtiene la última lectura del usuario, calcula consumo delta
    y llama al Tarifa Service para obtener el costo.
    """
    ultima = (
        Medicion.query
        .filter_by(usuario_id=usuario_id, servicio=servicio)
        .order_by(Medicion.fecha.desc(), Medicion.creado_en.desc())
        .first()
    )

    consumo = 0.0
    if ultima and lectura_actual >= ultima.lectura:
        consumo = round(lectura_actual - ultima.lectura, 4)
    elif not ultima:
        consumo = 0.0  # Primera lectura: sin consumo previo
    else:
        consumo = 0.0  # Lectura regresiva (puede ser reinicio del medidor)

    costo = 0.0
    if consumo > 0:
        try:
            resp = requests.post(
                f"{TARIFA_SERVICE_URL}/calcular",
                json={"servicio": servicio, "consumo": consumo},
                timeout=3,
            )
            if resp.status_code == 200:
                costo = resp.json().get("costo_total", 0.0)
        except requests.RequestException:
            costo = None  # Tarifa Service no disponible

    return consumo, costo


# ─── RUTAS ───────────────────────────────────────────────────────────────────

@app.route("/health")
def health():
    return jsonify({"servicio": "mediciones", "estado": "ok"})


@app.route("/mediciones", methods=["POST"])
def registrar():
    """Registra una nueva lectura de medidor."""
    datos = request.get_json()
    required = ("usuario_id", "servicio", "lectura", "fecha")
    if not datos or not all(k in datos for k in required):
        return jsonify({"error": f"Campos requeridos: {', '.join(required)}"}), 400

    servicio = datos["servicio"].lower()
    if servicio not in ("electricidad", "agua"):
        return jsonify({"error": "servicio debe ser 'electricidad' o 'agua'"}), 422

    try:
        lectura = float(datos["lectura"])
        fecha   = datetime.date.fromisoformat(datos["fecha"])
    except (ValueError, TypeError):
        return jsonify({"error": "lectura debe ser número y fecha formato YYYY-MM-DD"}), 422

    if lectura < 0:
        return jsonify({"error": "La lectura no puede ser negativa"}), 422

    consumo, costo = _calcular_consumo_y_costo(datos["usuario_id"], servicio, lectura)

    medicion = Medicion(
        usuario_id = datos["usuario_id"],
        servicio   = servicio,
        lectura    = lectura,
        consumo    = consumo,
        costo      = costo,
        fecha      = fecha,
        notas      = datos.get("notas", ""),
    )
    db.session.add(medicion)
    db.session.commit()

    return jsonify({
        "mensaje":  "Medición registrada",
        "id":       medicion.id,
        "consumo":  consumo,
        "costo":    costo,
    }), 201


@app.route("/mediciones/<int:usuario_id>", methods=["GET"])
def listar(usuario_id):
    """Lista todas las mediciones de un usuario con filtros opcionales."""
    servicio = request.args.get("servicio")
    limite   = int(request.args.get("limite", 50))
    query    = Medicion.query.filter_by(usuario_id=usuario_id)

    if servicio:
        query = query.filter_by(servicio=servicio.lower())

    mediciones = query.order_by(Medicion.fecha.desc()).limit(limite).all()
    return jsonify([{
        "id":       m.id,
        "servicio": m.servicio,
        "lectura":  m.lectura,
        "consumo":  m.consumo,
        "costo":    m.costo,
        "fecha":    m.fecha.isoformat(),
        "notas":    m.notas,
    } for m in mediciones])


@app.route("/mediciones/<int:medicion_id>", methods=["PUT"])
def actualizar(medicion_id):
    """Edita una medición existente."""
    medicion = Medicion.query.get_or_404(medicion_id)
    datos    = request.get_json()

    if "lectura" in datos:
        medicion.lectura = float(datos["lectura"])
    if "fecha" in datos:
        medicion.fecha = datetime.date.fromisoformat(datos["fecha"])
    if "notas" in datos:
        medicion.notas = datos["notas"]

    db.session.commit()
    return jsonify({"mensaje": "Medición actualizada", "id": medicion.id})


@app.route("/mediciones/<int:medicion_id>", methods=["DELETE"])
def eliminar(medicion_id):
    """Elimina una medición."""
    medicion = Medicion.query.get_or_404(medicion_id)
    db.session.delete(medicion)
    db.session.commit()
    return jsonify({"mensaje": "Medición eliminada"})


@app.route("/estadisticas/<int:usuario_id>", methods=["GET"])
def estadisticas(usuario_id):
    """Resumen mensual de consumo y costo por servicio."""
    servicio = request.args.get("servicio", "electricidad")
    mediciones = (
        Medicion.query
        .filter_by(usuario_id=usuario_id, servicio=servicio)
        .order_by(Medicion.fecha)
        .all()
    )
    # Agrupar por mes
    from collections import defaultdict
    por_mes = defaultdict(lambda: {"consumo": 0.0, "costo": 0.0, "registros": 0})
    for m in mediciones:
        clave = m.fecha.strftime("%Y-%m")
        por_mes[clave]["consumo"]   += m.consumo or 0
        por_mes[clave]["costo"]     += m.costo   or 0
        por_mes[clave]["registros"] += 1

    return jsonify([
        {"mes": k, **v} for k, v in sorted(por_mes.items())
    ])


# ─────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    with app.app_context():
        db.create_all()
        print("Medicion Service corriendo en http://localhost:8002")
    app.run(port=8002, debug=True)
