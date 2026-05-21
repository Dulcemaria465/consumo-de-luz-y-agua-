"""
CONSEJO SERVICE — Puerto 8004
Microservicio responsable de: gestionar y entregar consejos de ahorro personalizados
según el nivel de consumo detectado.
"""

from flask import Flask, request, jsonify
from flask_sqlalchemy import SQLAlchemy

app = Flask(__name__)
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///consejos.db"

# ─── SINGLETON ───────────────────────────────────────────────────────────────
db = SQLAlchemy(app)
# ─────────────────────────────────────────────────────────────────────────────


# ─── MODELO ──────────────────────────────────────────────────────────────────
class Consejo(db.Model):
    id            = db.Column(db.Integer, primary_key=True)
    servicio      = db.Column(db.String(20), nullable=False)   # "electricidad" | "agua" | "general"
    nivel         = db.Column(db.String(10), nullable=False)   # "bajo" | "medio" | "alto"
    titulo        = db.Column(db.String(100), nullable=False)
    descripcion   = db.Column(db.String(400), nullable=False)
    ahorro_est    = db.Column(db.String(40), nullable=True)    # "hasta 15%"
# ─────────────────────────────────────────────────────────────────────────────


# Umbrales para clasificar el nivel de consumo
UMBRALES = {
    "electricidad": {"bajo": 75, "medio": 140},   # kWh/mes
    "agua":         {"bajo": 8,  "medio": 15},     # m³/mes
}


def _clasificar_nivel(servicio: str, consumo: float) -> str:
    limites = UMBRALES.get(servicio.lower(), {"bajo": 50, "medio": 100})
    if consumo <= limites["bajo"]:
        return "bajo"
    elif consumo <= limites["medio"]:
        return "medio"
    return "alto"


def _seed_consejos():
    if Consejo.query.count() == 0:
        defaults = [
            # ── Electricidad ──────────────────────────────────────────────
            Consejo(servicio="electricidad", nivel="bajo",
                    titulo="¡Excelente consumo!",
                    descripcion="Tu consumo está dentro del rango básico de CFE. Mantén el hábito de apagar luces en habitaciones desocupadas.",
                    ahorro_est="hasta 5%"),
            Consejo(servicio="electricidad", nivel="medio",
                    titulo="Revisa tus electrodomésticos",
                    descripcion="Estás en el rango intermedio. Desconecta cargadores y aparatos en modo standby; pueden representar hasta el 10% del consumo.",
                    ahorro_est="hasta 10%"),
            Consejo(servicio="electricidad", nivel="alto",
                    titulo="Consumo excedente detectado",
                    descripcion="Tu consumo supera el límite básico. Considera cambiar focos por LEDs, ajustar el termostato del A/C a 24°C y revisar si tienes fugas eléctricas.",
                    ahorro_est="hasta 25%"),
            Consejo(servicio="electricidad", nivel="alto",
                    titulo="Usa el A/C de forma inteligente",
                    descripcion="Cada grado menos en el termostato aumenta el consumo un 8%. Mantén el filtro limpio y cierra ventanas mientras está encendido.",
                    ahorro_est="hasta 15%"),
            # ── Agua ──────────────────────────────────────────────────────
            Consejo(servicio="agua", nivel="bajo",
                    titulo="Consumo responsable",
                    descripcion="Tu consumo de agua es eficiente. Recuerda cerrar bien las llaves y revisar periódicamente que no haya goteos.",
                    ahorro_est="hasta 3%"),
            Consejo(servicio="agua", nivel="medio",
                    titulo="Atención a pequeñas fugas",
                    descripcion="Una llave goteando puede desperdiciar hasta 30 litros por día. Revisa empaques y válvulas de inodoros.",
                    ahorro_est="hasta 15%"),
            Consejo(servicio="agua", nivel="alto",
                    titulo="Consumo elevado de agua",
                    descripcion="Tu consumo supera el promedio doméstico. Instala regaderas de bajo flujo, evita bañarte más de 5 minutos y usa lavadora solo con carga completa.",
                    ahorro_est="hasta 30%"),
            Consejo(servicio="agua", nivel="alto",
                    titulo="Reutiliza el agua",
                    descripcion="El agua de enjuague de frutas o verduras puede usarse para regar plantas. Pequeños cambios generan gran impacto.",
                    ahorro_est="hasta 10%"),
            # ── General ───────────────────────────────────────────────────
            Consejo(servicio="general", nivel="bajo",
                    titulo="Hábitos verdes",
                    descripcion="Registrar tu consumo diariamente te ayuda a identificar picos antes de recibir una factura alta.",
                    ahorro_est=None),
        ]
        db.session.bulk_save_objects(defaults)
        db.session.commit()


# ─── RUTAS ───────────────────────────────────────────────────────────────────

@app.route("/health")
def health():
    return jsonify({"servicio": "consejos", "estado": "ok"})


@app.route("/consejos", methods=["GET"])
def obtener_consejos():
    """
    Devuelve consejos personalizados según servicio y consumo.
    Query params: servicio (electricidad|agua), consumo (número)
    """
    servicio = request.args.get("servicio", "general").lower()
    consumo  = request.args.get("consumo", type=float, default=0.0)

    nivel = _clasificar_nivel(servicio, consumo)

    consejos = Consejo.query.filter(
        (Consejo.servicio == servicio) | (Consejo.servicio == "general")
    ).filter_by(nivel=nivel).all()

    # Si no hay consejos del nivel exacto, devolver los generales
    if not consejos:
        consejos = Consejo.query.filter_by(servicio="general").all()

    return jsonify({
        "nivel":    nivel,
        "servicio": servicio,
        "consumo":  consumo,
        "consejos": [{
            "id":          c.id,
            "titulo":      c.titulo,
            "descripcion": c.descripcion,
            "ahorro_est":  c.ahorro_est,
        } for c in consejos],
    })


@app.route("/consejos", methods=["POST"])
def agregar_consejo():
    """El administrador agrega un nuevo consejo."""
    datos = request.get_json()
    required = ("servicio", "nivel", "titulo", "descripcion")
    if not datos or not all(k in datos for k in required):
        return jsonify({"error": f"Campos requeridos: {', '.join(required)}"}), 400

    consejo = Consejo(
        servicio    = datos["servicio"].lower(),
        nivel       = datos["nivel"].lower(),
        titulo      = datos["titulo"],
        descripcion = datos["descripcion"],
        ahorro_est  = datos.get("ahorro_est"),
    )
    db.session.add(consejo)
    db.session.commit()
    return jsonify({"mensaje": "Consejo agregado", "id": consejo.id}), 201


# ─────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    with app.app_context():
        db.create_all()
        _seed_consejos()
        print("Consejo Service corriendo en http://localhost:8004")
    app.run(port=8004, debug=True)
