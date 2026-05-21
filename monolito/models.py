"""
models.py — CAPA DE DATOS
Contiene la definición de todas las entidades del sistema y la instancia
única de la base de datos (Patrón Singleton aplicado a SQLAlchemy).

Entidades:
  Usuario, Servicio, Medicion, Tarifa, Consejo
"""

from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash
import datetime

# ─── PATRÓN SINGLETON ────────────────────────────────────────────────────────
# Una única instancia de SQLAlchemy es compartida por toda la aplicación.
# No se crea una nueva conexión por cada petición; Flask-SQLAlchemy
# gestiona el pool internamente a través de este objeto único.
db = SQLAlchemy()
# ─────────────────────────────────────────────────────────────────────────────


class Usuario(UserMixin, db.Model):
    """
    Entidad USUARIO.
    Representa al dueño de la cuenta y sus credenciales de acceso.
    """
    __tablename__ = "usuarios"

    id         = db.Column(db.Integer, primary_key=True)
    nombre     = db.Column(db.String(100), nullable=False)
    email      = db.Column(db.String(150), unique=True, nullable=False)
    _password  = db.Column("password", db.String(255), nullable=False)
    creado_en  = db.Column(db.DateTime, default=datetime.datetime.utcnow)

    # Relación: un usuario tiene muchas mediciones
    mediciones = db.relationship("Medicion", backref="usuario", lazy=True,
                                 cascade="all, delete-orphan")

    @property
    def password(self):
        raise AttributeError("La contraseña no es legible")

    @password.setter
    def password(self, valor):
        """Hashea la contraseña automáticamente al asignarla."""
        self._password = generate_password_hash(valor)

    def verificar_password(self, valor: str) -> bool:
        return check_password_hash(self._password, valor)

    def __repr__(self):
        return f"<Usuario {self.email}>"


class Medicion(db.Model):
    """
    Entidad MEDICION.
    Registro puntual del valor del medidor en una fecha dada.
    Almacena tanto la lectura bruta como el consumo calculado (delta).
    """
    __tablename__ = "mediciones"

    id          = db.Column(db.Integer, primary_key=True)
    usuario_id  = db.Column(db.Integer, db.ForeignKey("usuarios.id"), nullable=False)
    servicio    = db.Column(db.String(20), nullable=False)    # "electricidad" | "agua"
    lectura     = db.Column(db.Float, nullable=False)         # valor del medidor
    consumo     = db.Column(db.Float, default=0.0)            # delta respecto a lectura anterior
    costo       = db.Column(db.Float, default=0.0)            # costo estimado en MXN
    fecha       = db.Column(db.Date,  nullable=False, default=datetime.date.today)
    creado_en   = db.Column(db.DateTime, default=datetime.datetime.utcnow)
    notas       = db.Column(db.String(200), nullable=True)

    def to_dict(self):
        return {
            "id":       self.id,
            "servicio": self.servicio,
            "lectura":  self.lectura,
            "consumo":  self.consumo,
            "costo":    self.costo,
            "fecha":    self.fecha.isoformat(),
            "notas":    self.notas or "",
        }

    def __repr__(self):
        return f"<Medicion {self.servicio} {self.fecha} {self.consumo}>"


class Tarifa(db.Model):
    """
    Entidad TARIFA.
    Define el costo por unidad de consumo (bloques tarifarios).
    Usada por el patrón Strategy para calcular costos.
    """
    __tablename__ = "tarifas"

    id            = db.Column(db.Integer, primary_key=True)
    servicio      = db.Column(db.String(20), nullable=False)
    limite_bajo   = db.Column(db.Float, default=0.0)
    limite_alto   = db.Column(db.Float, default=9999.0)
    precio_bloque = db.Column(db.Float, nullable=False)
    unidad        = db.Column(db.String(10), default="kWh")   # "kWh" o "m³"
    actualizado   = db.Column(db.DateTime, default=datetime.datetime.utcnow)

    def __repr__(self):
        return f"<Tarifa {self.servicio} {self.limite_bajo}-{self.limite_alto}>"


class Consejo(db.Model):
    """
    Entidad CONSEJO.
    Mensajes educativos mostrados según el nivel de consumo del usuario.
    """
    __tablename__ = "consejos"

    id          = db.Column(db.Integer, primary_key=True)
    servicio    = db.Column(db.String(20), nullable=False)   # "electricidad" | "agua" | "general"
    nivel       = db.Column(db.String(10), nullable=False)   # "bajo" | "medio" | "alto"
    titulo      = db.Column(db.String(100), nullable=False)
    descripcion = db.Column(db.String(400), nullable=False)
    ahorro_est  = db.Column(db.String(40), nullable=True)

    def __repr__(self):
        return f"<Consejo {self.servicio} {self.nivel}>"


def seed_datos_iniciales(db_instance):
    """
    Pobla la base de datos con tarifas y consejos por defecto.
    Solo se ejecuta si las tablas están vacías.
    """
    if Tarifa.query.count() == 0:
        tarifas = [
            # Electricidad (CFE - Tarifa 1 doméstica, Tamaulipas 2026)
            Tarifa(servicio="electricidad", limite_bajo=0,   limite_alto=75,   precio_bloque=0.890,  unidad="kWh"),
            Tarifa(servicio="electricidad", limite_bajo=75,  limite_alto=140,  precio_bloque=1.066,  unidad="kWh"),
            Tarifa(servicio="electricidad", limite_bajo=140, limite_alto=9999, precio_bloque=2.859,  unidad="kWh"),
            # Agua (COMAPA - Tarifa doméstica, Tamaulipas 2026)
            Tarifa(servicio="agua", limite_bajo=0,   limite_alto=10,   precio_bloque=12.50, unidad="m³"),
            Tarifa(servicio="agua", limite_bajo=10,  limite_alto=9999, precio_bloque=22.80, unidad="m³"),
        ]
        db_instance.session.bulk_save_objects(tarifas)

    if Consejo.query.count() == 0:
        consejos = [
            Consejo(servicio="electricidad", nivel="bajo",
                    titulo="¡Consumo eficiente!",
                    descripcion="Tu consumo está en el rango básico de CFE. Mantén el hábito de apagar luces en cuartos desocupados.",
                    ahorro_est="hasta 5%"),
            Consejo(servicio="electricidad", nivel="medio",
                    titulo="Revisa aparatos en standby",
                    descripcion="Cargadores y televisores en reposo pueden representar hasta el 10% del consumo. Desconéctalos cuando no los uses.",
                    ahorro_est="hasta 10%"),
            Consejo(servicio="electricidad", nivel="alto",
                    titulo="Consumo excedente detectado",
                    descripcion="Estás en la tarifa más alta de CFE. Cambia focos por LED, ajusta el A/C a 24°C y usa electrodomésticos en horario nocturno.",
                    ahorro_est="hasta 25%"),
            Consejo(servicio="agua", nivel="bajo",
                    titulo="Consumo responsable de agua",
                    descripcion="¡Bien hecho! Tu consumo es eficiente. Continúa revisando que no haya goteos en llaves e inodoros.",
                    ahorro_est="hasta 3%"),
            Consejo(servicio="agua", nivel="medio",
                    titulo="Atención a pequeñas fugas",
                    descripcion="Una llave goteando desperdicia hasta 30 litros por día. Revisa empaques y válvulas periódicamente.",
                    ahorro_est="hasta 15%"),
            Consejo(servicio="agua", nivel="alto",
                    titulo="Consumo elevado de agua",
                    descripcion="Instala regaderas de bajo flujo, usa la lavadora solo con carga completa y cierra la llave mientras te cepillas los dientes.",
                    ahorro_est="hasta 30%"),
            Consejo(servicio="general", nivel="bajo",
                    titulo="Registra diariamente",
                    descripcion="El registro diario te permite detectar picos de consumo antes de recibir una factura sorpresa al final del mes.",
                    ahorro_est=None),
        ]
        db_instance.session.bulk_save_objects(consejos)

    db_instance.session.commit()
