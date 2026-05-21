"""
routes.py — CAPA DE PRESENTACIÓN (MVC Controllers)
Define todas las rutas HTTP de la aplicación.
Actúa como el "Controller" del patrón MVC:
  - Recibe input del usuario (request)
  - Llama a los servicios de negocio (services.py)
  - Selecciona la vista a renderizar (templates/)
"""

from flask import (Blueprint, render_template, redirect, url_for,
                   flash, request, jsonify)
from flask_login import login_user, logout_user, login_required, current_user
from models import db, Usuario, Medicion, Tarifa
from services import MedicionService, ConsejoService, ContextoCalculadora
import datetime

# Blueprint agrupa todas las rutas de la aplicación
bp = Blueprint("main", __name__)


# ══════════════════════════════════════════════════════════════════════════════
# AUTENTICACIÓN
# ══════════════════════════════════════════════════════════════════════════════

@bp.route("/")
def index():
    if current_user.is_authenticated:
        return redirect(url_for("main.dashboard"))
    return redirect(url_for("main.login"))


@bp.route("/registro", methods=["GET", "POST"])
def registro():
    if current_user.is_authenticated:
        return redirect(url_for("main.dashboard"))

    if request.method == "POST":
        nombre   = request.form.get("nombre", "").strip()
        email    = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirmar= request.form.get("confirmar", "")

        # Validaciones (Seguridad - Input Validation)
        errores = []
        if not nombre:
            errores.append("El nombre es requerido.")
        if not email or "@" not in email:
            errores.append("Correo electrónico inválido.")
        if len(password) < 6:
            errores.append("La contraseña debe tener al menos 6 caracteres.")
        if password != confirmar:
            errores.append("Las contraseñas no coinciden.")
        if Usuario.query.filter_by(email=email).first():
            errores.append("Ese correo ya está registrado.")

        if errores:
            for e in errores:
                flash(e, "error")
            return render_template("registro.html")

        usuario = Usuario(nombre=nombre, email=email)
        usuario.password = password
        db.session.add(usuario)
        db.session.commit()
        flash("¡Cuenta creada! Inicia sesión.", "success")
        return redirect(url_for("main.login"))

    return render_template("registro.html")


@bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("main.dashboard"))

    if request.method == "POST":
        email    = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        usuario = Usuario.query.filter_by(email=email).first()
        if usuario and usuario.verificar_password(password):
            login_user(usuario, remember=True)
            return redirect(url_for("main.dashboard"))

        flash("Correo o contraseña incorrectos.", "error")

    return render_template("login.html")


@bp.route("/logout")
@login_required
def logout():
    logout_user()
    flash("Sesión cerrada correctamente.", "info")
    return redirect(url_for("main.login"))


# ══════════════════════════════════════════════════════════════════════════════
# DASHBOARD PRINCIPAL
# ══════════════════════════════════════════════════════════════════════════════

@bp.route("/dashboard")
@login_required
def dashboard():
    """
    Vista principal del sistema.
    Muestra: resumen del mes actual, gráficas y consejos personalizados.
    """
    resumen_luz  = MedicionService.resumen_actual(current_user.id, "electricidad")
    resumen_agua = MedicionService.resumen_actual(current_user.id, "agua")

    stats_luz  = MedicionService.estadisticas_mensuales(current_user.id, "electricidad")
    stats_agua = MedicionService.estadisticas_mensuales(current_user.id, "agua")

    consejos_luz  = ConsejoService.obtener("electricidad", resumen_luz["actual"]["consumo"])
    consejos_agua = ConsejoService.obtener("agua", resumen_agua["actual"]["consumo"])

    ultimas = (
        Medicion.query
        .filter_by(usuario_id=current_user.id)
        .order_by(Medicion.fecha.desc())
        .limit(10)
        .all()
    )

    return render_template("dashboard.html",
        resumen_luz   = resumen_luz,
        resumen_agua  = resumen_agua,
        stats_luz     = stats_luz,
        stats_agua    = stats_agua,
        consejos_luz  = consejos_luz,
        consejos_agua = consejos_agua,
        ultimas       = ultimas,
    )


# ══════════════════════════════════════════════════════════════════════════════
# MÓDULO DE MEDICIONES
# ══════════════════════════════════════════════════════════════════════════════

@bp.route("/mediciones")
@login_required
def mediciones():
    """Lista todas las mediciones del usuario con filtro opcional por servicio."""
    servicio = request.args.get("servicio", "")
    query    = Medicion.query.filter_by(usuario_id=current_user.id)
    if servicio:
        query = query.filter_by(servicio=servicio)
    registros = query.order_by(Medicion.fecha.desc()).all()
    return render_template("mediciones.html", registros=registros, filtro=servicio)


@bp.route("/mediciones/nueva", methods=["GET", "POST"])
@login_required
def nueva_medicion():
    """Formulario para registrar una nueva lectura."""
    if request.method == "POST":
        servicio = request.form.get("servicio", "").lower()
        fecha_str = request.form.get("fecha", "")
        lectura_str = request.form.get("lectura", "")
        notas = request.form.get("notas", "")

        # Validación de entrada
        errores = []
        if servicio not in ("electricidad", "agua"):
            errores.append("Selecciona un servicio válido.")
        try:
            lectura = float(lectura_str)
            if lectura < 0:
                errores.append("La lectura no puede ser negativa.")
        except (ValueError, TypeError):
            errores.append("La lectura debe ser un número.")
            lectura = 0.0

        try:
            fecha = datetime.date.fromisoformat(fecha_str)
        except ValueError:
            errores.append("Fecha inválida.")
            fecha = datetime.date.today()

        if errores:
            for e in errores:
                flash(e, "error")
            return render_template("nueva_medicion.html", hoy=datetime.date.today().isoformat())

        try:
            medicion = MedicionService.registrar(
                current_user.id, servicio, lectura, fecha, notas
            )
            flash(
                f"Lectura registrada. Consumo: {medicion.consumo} — "
                f"Costo estimado: ${medicion.costo:.2f} MXN",
                "success"
            )
            return redirect(url_for("main.mediciones"))
        except ValueError as e:
            flash(str(e), "error")

    return render_template("nueva_medicion.html", hoy=datetime.date.today().isoformat())


@bp.route("/mediciones/<int:mid>/eliminar", methods=["POST"])
@login_required
def eliminar_medicion(mid):
    """Elimina una medición propia del usuario."""
    medicion = Medicion.query.filter_by(id=mid, usuario_id=current_user.id).first_or_404()
    db.session.delete(medicion)
    db.session.commit()
    flash("Medición eliminada.", "info")
    return redirect(url_for("main.mediciones"))


# ══════════════════════════════════════════════════════════════════════════════
# API JSON (para las gráficas con Chart.js)
# ══════════════════════════════════════════════════════════════════════════════

@bp.route("/api/estadisticas/<servicio>")
@login_required
def api_estadisticas(servicio):
    """Endpoint JSON para alimentar las gráficas del dashboard."""
    datos = MedicionService.estadisticas_mensuales(current_user.id, servicio)
    return jsonify(datos)


@bp.route("/api/calcular")
@login_required
def api_calcular():
    """Calcula en tiempo real el costo de un consumo dado (para vista previa)."""
    servicio = request.args.get("servicio", "electricidad")
    try:
        consumo = float(request.args.get("consumo", 0))
    except ValueError:
        return jsonify({"error": "consumo inválido"}), 400

    resultado = ContextoCalculadora.calcular(servicio, consumo)
    return jsonify(resultado)


# ══════════════════════════════════════════════════════════════════════════════
# TARIFAS (Administración)
# ══════════════════════════════════════════════════════════════════════════════

@bp.route("/tarifas")
@login_required
def tarifas():
    """Muestra las tarifas vigentes configuradas en el sistema."""
    t_luz  = Tarifa.query.filter_by(servicio="electricidad").order_by(Tarifa.limite_bajo).all()
    t_agua = Tarifa.query.filter_by(servicio="agua").order_by(Tarifa.limite_bajo).all()
    return render_template("tarifas.html", t_luz=t_luz, t_agua=t_agua)


@bp.route("/tarifas/<int:tid>/editar", methods=["POST"])
@login_required
def editar_tarifa(tid):
    """Actualiza el precio de un bloque tarifario."""
    tarifa = Tarifa.query.get_or_404(tid)
    try:
        tarifa.precio_bloque = float(request.form.get("precio", tarifa.precio_bloque))
        tarifa.actualizado   = datetime.datetime.utcnow()
        db.session.commit()
        flash("Tarifa actualizada correctamente.", "success")
    except ValueError:
        flash("El precio debe ser un número.", "error")
    return redirect(url_for("main.tarifas"))
