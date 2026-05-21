# 💧⚡ Sistema de Monitoreo: Consumo de Agua y Electricidad

**Materia:** Arquitectura y Diseño de Software  
**Docente:** Juan Carlos Hernandez Marin  
**Equipo:** Del Angel Del Angel Dulce María · Netro Alvarez Julia Estefania  
**Grupo:** 6M / 2026

---

## Estructura del Proyecto

```
proyecto_consumo/
├── microservicios/          ← FASE 1: Arquitectura distribuida
│   ├── api-gateway/         ← Punto de entrada único (puerto 8000)
│   ├── auth-service/        ← Registro, login, sesiones (puerto 8001)
│   ├── medicion-service/    ← Lecturas de medidores (puerto 8002)
│   ├── tarifa-service/      ← Precios kWh y m³ (puerto 8003)
│   └── consejo-service/     ← Recomendaciones de ahorro (puerto 8004)
└── monolito/                ← FASE 2: Arquitectura N-Capas (todo-en-uno)
    ├── app.py               ← Servidor Flask principal
    ├── models.py            ← Capa de Datos (ORM)
    ├── services.py          ← Capa de Lógica de Negocio (Strategy)
    ├── routes.py            ← Capa de Presentación (MVC Controllers)
    ├── static/              ← CSS, JS, íconos
    └── templates/           ← HTML (Views)
```

---

## Cómo ejecutar

### Opción A — Microservicios (requiere 5 terminales o Docker)
```bash
# Terminal 1
cd microservicios/auth-service && python app.py

# Terminal 2
cd microservicios/medicion-service && python app.py

# Terminal 3
cd microservicios/tarifa-service && python app.py

# Terminal 4
cd microservicios/consejo-service && python app.py

# Terminal 5 (gateway al final)
cd microservicios/api-gateway && python app.py
# Abrir: http://localhost:8000
```

### Opción B — Monolito (recomendado para desarrollo/académico)
```bash
pip install flask flask-sqlalchemy flask-login werkzeug

cd monolito
python app.py
# Abrir: http://localhost:5000
```

---

## Patrones implementados

| Patrón | Dónde | Para qué |
|--------|-------|----------|
| MVC | `routes.py` + `templates/` + `models.py` | Separar interfaz, lógica y datos |
| Strategy | `services.py` → `CalculadoraStrategy` | Algoritmo de costo diferente por servicio |
| Singleton | `models.py` → `db` (SQLAlchemy instance) | Una sola conexión a BD |
| N-Capas | Toda la estructura del monolito | Mantenibilidad y escalabilidad |

---

## Dependencias
```
flask>=3.0
flask-sqlalchemy>=3.1
flask-login>=0.6
werkzeug>=3.0
```
