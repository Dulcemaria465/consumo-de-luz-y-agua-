"""
API GATEWAY — Puerto 8000
Punto de entrada único para todos los microservicios.
Responsabilidades:
  1. Enrutar peticiones al servicio correcto
  2. Validar JWT en cada petición protegida (llama a Auth Service)
  3. Agregar datos de múltiples servicios en una sola respuesta (para el dashboard)
"""

from flask import Flask, request, jsonify, Response
from functools import wraps
import requests, os

app = Flask(__name__)

# URLs de los microservicios (configurables por variables de entorno)
AUTH_URL     = os.environ.get("AUTH_URL",     "http://localhost:8001")
MEDICION_URL = os.environ.get("MEDICION_URL", "http://localhost:8002")
TARIFA_URL   = os.environ.get("TARIFA_URL",   "http://localhost:8003")
CONSEJO_URL  = os.environ.get("CONSEJO_URL",  "http://localhost:8004")

TIMEOUT = 5  # segundos


# ─── MIDDLEWARE DE AUTENTICACIÓN ─────────────────────────────────────────────

def requiere_auth(f):
    """Decorador que valida el JWT antes de ejecutar el endpoint."""
    @wraps(f)
    def decorado(*args, **kwargs):
        auth_header = request.headers.get("Authorization", "")
        if not auth_header.startswith("Bearer "):
            return jsonify({"error": "Token requerido (Bearer)"}), 401

        token = auth_header.split(" ", 1)[1]
        try:
            resp = requests.post(
                f"{AUTH_URL}/validar",
                json={"token": token},
                timeout=TIMEOUT,
            )
            if resp.status_code != 200 or not resp.json().get("valido"):
                return jsonify({"error": "Token inválido o expirado"}), 401
            # Pasar datos del usuario a la función
            request.usuario_id = resp.json()["usuario_id"]
            request.nombre     = resp.json()["nombre"]
        except requests.RequestException:
            return jsonify({"error": "Auth Service no disponible"}), 503

        return f(*args, **kwargs)
    return decorado


def _proxy(url: str, method: str = "GET", **kwargs):
    """Proxy genérico: reenvía la petición y retorna la respuesta."""
    try:
        resp = requests.request(method, url, timeout=TIMEOUT, **kwargs)
        return Response(resp.content, status=resp.status_code,
                        content_type=resp.headers.get("Content-Type", "application/json"))
    except requests.RequestException as e:
        return jsonify({"error": f"Servicio no disponible: {str(e)}"}), 503


# ─── RUTAS PÚBLICAS (sin autenticación) ──────────────────────────────────────

@app.route("/health")
def health():
    """Verifica el estado de todos los microservicios."""
    servicios = {
        "auth":      AUTH_URL,
        "medicion":  MEDICION_URL,
        "tarifa":    TARIFA_URL,
        "consejo":   CONSEJO_URL,
    }
    estado = {}
    for nombre, url in servicios.items():
        try:
            r = requests.get(f"{url}/health", timeout=2)
            estado[nombre] = "ok" if r.status_code == 200 else "error"
        except requests.RequestException:
            estado[nombre] = "no disponible"
    return jsonify({"gateway": "ok", "servicios": estado})


@app.route("/auth/registro", methods=["POST"])
def registro():
    return _proxy(f"{AUTH_URL}/registro", "POST", json=request.get_json())


@app.route("/auth/login", methods=["POST"])
def login():
    return _proxy(f"{AUTH_URL}/login", "POST", json=request.get_json())


# ─── RUTAS PROTEGIDAS ────────────────────────────────────────────────────────

@app.route("/mediciones", methods=["POST"])
@requiere_auth
def crear_medicion():
    datos = request.get_json() or {}
    datos["usuario_id"] = request.usuario_id
    return _proxy(f"{MEDICION_URL}/mediciones", "POST", json=datos)


@app.route("/mediciones", methods=["GET"])
@requiere_auth
def listar_mediciones():
    params = {**request.args, "usuario_id": request.usuario_id}
    return _proxy(f"{MEDICION_URL}/mediciones/{request.usuario_id}", "GET", params=request.args)


@app.route("/mediciones/<int:mid>", methods=["PUT"])
@requiere_auth
def actualizar_medicion(mid):
    return _proxy(f"{MEDICION_URL}/mediciones/{mid}", "PUT", json=request.get_json())


@app.route("/mediciones/<int:mid>", methods=["DELETE"])
@requiere_auth
def eliminar_medicion(mid):
    return _proxy(f"{MEDICION_URL}/mediciones/{mid}", "DELETE")


@app.route("/tarifas", methods=["GET"])
@requiere_auth
def tarifas():
    return _proxy(f"{TARIFA_URL}/tarifas", "GET", params=request.args)


@app.route("/calcular", methods=["POST"])
@requiere_auth
def calcular():
    return _proxy(f"{TARIFA_URL}/calcular", "POST", json=request.get_json())


@app.route("/consejos", methods=["GET"])
@requiere_auth
def consejos():
    return _proxy(f"{CONSEJO_URL}/consejos", "GET", params=request.args)


@app.route("/dashboard", methods=["GET"])
@requiere_auth
def dashboard():
    """
    Endpoint agregador: combina datos de varios servicios en una sola respuesta
    para el frontend del dashboard.
    """
    uid = request.usuario_id
    resultado = {"usuario_id": uid, "nombre": request.nombre}

    # 1. Estadísticas de electricidad
    try:
        r = requests.get(f"{MEDICION_URL}/estadisticas/{uid}",
                         params={"servicio": "electricidad"}, timeout=TIMEOUT)
        resultado["electricidad"] = r.json() if r.ok else []
    except requests.RequestException:
        resultado["electricidad"] = []

    # 2. Estadísticas de agua
    try:
        r = requests.get(f"{MEDICION_URL}/estadisticas/{uid}",
                         params={"servicio": "agua"}, timeout=TIMEOUT)
        resultado["agua"] = r.json() if r.ok else []
    except requests.RequestException:
        resultado["agua"] = []

    # 3. Últimas 5 mediciones (ambos servicios)
    try:
        r = requests.get(f"{MEDICION_URL}/mediciones/{uid}",
                         params={"limite": 5}, timeout=TIMEOUT)
        resultado["ultimas_mediciones"] = r.json() if r.ok else []
    except requests.RequestException:
        resultado["ultimas_mediciones"] = []

    # 4. Tarifas vigentes
    try:
        r = requests.get(f"{TARIFA_URL}/tarifas", timeout=TIMEOUT)
        resultado["tarifas"] = r.json() if r.ok else []
    except requests.RequestException:
        resultado["tarifas"] = []

    return jsonify(resultado)


# ─────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    print("API Gateway corriendo en http://localhost:8000")
    print("Servicios esperados en puertos 8001–8004")
    app.run(port=8000, debug=True)
