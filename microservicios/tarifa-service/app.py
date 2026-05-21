"""
TARIFA SERVICE — Puerto 8003
Microservicio responsable de: gestionar las tarifas de electricidad y agua.
Patrón: Strategy — cada tipo de servicio tiene su propio algoritmo de cálculo.
"""

from flask import Flask, request, jsonify
from flask_sqlalchemy import SQLAlchemy
import datetime

app = Flask(__name__)
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///tarifas.db"

# ─── SINGLETON ───────────────────────────────────────────────────────────────
db = SQLAlchemy(app)
# ─────────────────────────────────────────────────────────────────────────────


# ─── MODELO ──────────────────────────────────────────────────────────────────
class Tarifa(db.Model):
    id           = db.Column(db.Integer, primary_key=True)
    servicio     = db.Column(db.String(20), nullable=False)   # "electricidad" | "agua"
    precio_base  = db.Column(db.Float, nullable=False)        # precio por unidad base
    limite_bajo  = db.Column(db.Float, default=0)             # rango inferior del bloque
    limite_alto  = db.Column(db.Float, default=9999)          # rango superior del bloque
    precio_bloque= db.Column(db.Float, nullable=False)        # precio en ese bloque
    unidad       = db.Column(db.String(10), default="kWh")    # "kWh" o "m³"
    actualizado  = db.Column(db.DateTime, default=datetime.datetime.utcnow)
# ─────────────────────────────────────────────────────────────────────────────


# ─── PATRÓN STRATEGY ─────────────────────────────────────────────────────────
class CalculadoraStrategy:
    """Interfaz base del patrón Strategy."""
    def calcular(self, consumo: float, tarifas: list) -> dict:
        raise NotImplementedError


class CalculadoraElectricidad(CalculadoraStrategy):
    """
    Estrategia para electricidad (CFE - tarifas por bloques):
    - Básico:   0–75 kWh
    - Intermedio: 76–140 kWh
    - Excedente: >140 kWh
    """
    def calcular(self, consumo: float, tarifas: list) -> dict:
        costo_total = 0.0
        desglose    = []

        for tarifa in sorted(tarifas, key=lambda t: t.limite_bajo):
            if consumo <= 0:
                break
            rango      = tarifa.limite_alto - tarifa.limite_bajo
            en_bloque  = min(consumo, rango)
            costo      = en_bloque * tarifa.precio_bloque
            costo_total += costo
            desglose.append({
                "bloque":     f"{tarifa.limite_bajo}–{tarifa.limite_alto} kWh",
                "consumido":  round(en_bloque, 2),
                "precio_unit": tarifa.precio_bloque,
                "subtotal":   round(costo, 2),
            })
            consumo -= en_bloque

        return {"costo_total": round(costo_total, 2), "desglose": desglose, "unidad": "kWh"}


class CalculadoraAgua(CalculadoraStrategy):
    """
    Estrategia para agua (OOMSAPAS/COMAPA):
    - Básico: 0–10 m³
    - Excedente: >10 m³ con precio mayor
    """
    def calcular(self, consumo: float, tarifas: list) -> dict:
        costo_total = 0.0
        desglose    = []

        for tarifa in sorted(tarifas, key=lambda t: t.limite_bajo):
            if consumo <= 0:
                break
            rango     = tarifa.limite_alto - tarifa.limite_bajo
            en_bloque = min(consumo, rango)
            costo     = en_bloque * tarifa.precio_bloque
            costo_total += costo
            desglose.append({
                "bloque":      f"{tarifa.limite_bajo}–{tarifa.limite_alto} m³",
                "consumido":   round(en_bloque, 2),
                "precio_unit": tarifa.precio_bloque,
                "subtotal":    round(costo, 2),
            })
            consumo -= en_bloque

        return {"costo_total": round(costo_total, 2), "desglose": desglose, "unidad": "m³"}


# Contexto del patrón Strategy
class ContextoCalculadora:
    _estrategias = {
        "electricidad": CalculadoraElectricidad(),
        "agua":         CalculadoraAgua(),
    }

    @classmethod
    def calcular(cls, servicio: str, consumo: float, tarifas: list) -> dict:
        estrategia = cls._estrategias.get(servicio.lower())
        if not estrategia:
            raise ValueError(f"Servicio desconocido: {servicio}")
        return estrategia.calcular(consumo, tarifas)
# ─────────────────────────────────────────────────────────────────────────────


def _seed_tarifas():
    """Inserta tarifas iniciales si la BD está vacía (basadas en CFE y COMAPA 2026)."""
    if Tarifa.query.count() == 0:
        defaults = [
            # Electricidad (CFE Tamaulipas - tarifa doméstica 1)
            Tarifa(servicio="electricidad", precio_base=0.890, limite_bajo=0,   limite_alto=75,   precio_bloque=0.890,  unidad="kWh"),
            Tarifa(servicio="electricidad", precio_base=0.890, limite_bajo=75,  limite_alto=140,  precio_bloque=1.066,  unidad="kWh"),
            Tarifa(servicio="electricidad", precio_base=0.890, limite_bajo=140, limite_alto=9999, precio_bloque=2.859,  unidad="kWh"),
            # Agua (COMAPA Tamaulipas - tarifa doméstica)
            Tarifa(servicio="agua", precio_base=12.50, limite_bajo=0,   limite_alto=10,   precio_bloque=12.50, unidad="m³"),
            Tarifa(servicio="agua", precio_base=12.50, limite_bajo=10,  limite_alto=9999, precio_bloque=22.80, unidad="m³"),
        ]
        db.session.bulk_save_objects(defaults)
        db.session.commit()


# ─── RUTAS ───────────────────────────────────────────────────────────────────

@app.route("/health")
def health():
    return jsonify({"servicio": "tarifas", "estado": "ok"})


@app.route("/tarifas", methods=["GET"])
def listar_tarifas():
    servicio = request.args.get("servicio")
    query    = Tarifa.query
    if servicio:
        query = query.filter_by(servicio=servicio.lower())
    tarifas = query.order_by(Tarifa.servicio, Tarifa.limite_bajo).all()
    return jsonify([{
        "id":            t.id,
        "servicio":      t.servicio,
        "unidad":        t.unidad,
        "limite_bajo":   t.limite_bajo,
        "limite_alto":   t.limite_alto,
        "precio_bloque": t.precio_bloque,
    } for t in tarifas])


@app.route("/calcular", methods=["POST"])
def calcular():
    """Calcula el costo de consumo usando la estrategia correspondiente."""
    datos = request.get_json()
    if not datos or "servicio" not in datos or "consumo" not in datos:
        return jsonify({"error": "Campos requeridos: servicio, consumo"}), 400

    try:
        consumo  = float(datos["consumo"])
        servicio = datos["servicio"].lower()
    except (ValueError, TypeError):
        return jsonify({"error": "consumo debe ser un número"}), 400

    if consumo < 0:
        return jsonify({"error": "El consumo no puede ser negativo"}), 422

    tarifas = Tarifa.query.filter_by(servicio=servicio).order_by(Tarifa.limite_bajo).all()
    if not tarifas:
        return jsonify({"error": f"No hay tarifas para: {servicio}"}), 404

    try:
        resultado = ContextoCalculadora.calcular(servicio, consumo, tarifas)
        resultado["servicio"] = servicio
        resultado["consumo"]  = consumo
        return jsonify(resultado)
    except ValueError as e:
        return jsonify({"error": str(e)}), 400


@app.route("/tarifas/<int:tarifa_id>", methods=["PUT"])
def actualizar_tarifa(tarifa_id):
    """Permite al administrador actualizar el precio de un bloque tarifario."""
    tarifa = Tarifa.query.get_or_404(tarifa_id)
    datos  = request.get_json()

    if "precio_bloque" in datos:
        tarifa.precio_bloque = float(datos["precio_bloque"])
    if "precio_base" in datos:
        tarifa.precio_base = float(datos["precio_base"])
    tarifa.actualizado = datetime.datetime.utcnow()
    db.session.commit()
    return jsonify({"mensaje": "Tarifa actualizada", "id": tarifa.id})


# ─────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    with app.app_context():
        db.create_all()
        _seed_tarifas()
        print("Tarifa Service corriendo en http://localhost:8003")
    app.run(port=8003, debug=True)
