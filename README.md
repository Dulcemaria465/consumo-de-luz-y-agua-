# 💧⚡ Sistema de Monitoreo: Consumo de Agua y Electricidad

**Materia:** Arquitectura y Diseño de Software  
**Docente:** Juan Carlos Hernandez Marin  
**Equipo:** Del Angel Del Angel Dulce María · Netro Alvarez Julia Estefania  
**Grupo:** 6M / 2026

---

## Estructura del Proyecto

```txt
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