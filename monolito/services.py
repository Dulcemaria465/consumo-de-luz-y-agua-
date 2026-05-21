"""
services.py — CAPA DE LÓGICA DE NEGOCIO
Contiene las reglas del sistema, separadas completamente de la interfaz
y de la base de datos.

Patrones implementados:
  - Strategy: CalculadoraStrategy y sus implementaciones concretas
    (CalculadoraElectricidad, CalculadoraAgua) permiten agregar nuevos
    servicios (gas, internet) sin modificar el código existente.
"""

from models import Tarifa, Consejo, Medicion, db
import datetime
from collections import defaultdict
from abc import ABC, abstractmethod


# ══════════════════════════════════════════════════════════════════════════════
# PATRÓN STRATEGY — Cálculo de costos por tipo de servicio
# ══════════════════════════════════════════════════════════════════════════════

class CalculadoraStrategy(ABC):
    """
    Interfaz base del patrón Strategy.
    Define el contrato que toda estrategia de cálculo debe cumplir.
    """
    @abstractmethod
    def calcular(self, consumo: float, tarifas: list) -> dict:
        """
        Calcula el costo total dado un consumo y lista de bloques tarifarios.
        Retorna: {"costo_total": float, "desglose": list, "unidad": str}
        """
        pass

    @abstractmethod
    def nivel_consumo(self, consumo_mensual: float) -> str:
        """Clasifica el consumo en 'bajo', 'medio' o 'alto'."""
        pass


class CalculadoraElectricidad(CalculadoraStrategy):
    """
    Estrategia concreta para electricidad.
    Aplica tarifas por bloques (básico, intermedio, excedente) según CFE.
    """
    UMBRALES = {"bajo": 75, "medio": 140}  # kWh/mes

    def calcular(self, consumo: float, tarifas: list) -> dict:
        costo_total = 0.0
        desglose    = []
        restante    = consumo

        for tarifa in sorted(tarifas, key=lambda t: t.limite_bajo):
            if restante <= 0:
                break
            rango      = tarifa.limite_alto - tarifa.limite_bajo
            en_bloque  = min(restante, rango)
            subtotal   = round(en_bloque * tarifa.precio_bloque, 2)
            costo_total += subtotal
            desglose.append({
                "bloque":      f"{tarifa.limite_bajo}–{tarifa.limite_alto} kWh",
                "consumido":   round(en_bloque, 2),
                "precio_unit": tarifa.precio_bloque,
                "subtotal":    subtotal,
            })
            restante -= en_bloque

        return {
            "costo_total": round(costo_total, 2),
            "desglose":    desglose,
            "unidad":      "kWh",
        }

    def nivel_consumo(self, consumo_mensual: float) -> str:
        if consumo_mensual <= self.UMBRALES["bajo"]:
            return "bajo"
        elif consumo_mensual <= self.UMBRALES["medio"]:
            return "medio"
        return "alto"


class CalculadoraAgua(CalculadoraStrategy):
    """
    Estrategia concreta para agua potable.
    Aplica tarifas por bloques según COMAPA Tamaulipas.
    """
    UMBRALES = {"bajo": 8, "medio": 15}  # m³/mes

    def calcular(self, consumo: float, tarifas: list) -> dict:
        costo_total = 0.0
        desglose    = []
        restante    = consumo

        for tarifa in sorted(tarifas, key=lambda t: t.limite_bajo):
            if restante <= 0:
                break
            rango     = tarifa.limite_alto - tarifa.limite_bajo
            en_bloque = min(restante, rango)
            subtotal  = round(en_bloque * tarifa.precio_bloque, 2)
            costo_total += subtotal
            desglose.append({
                "bloque":      f"{tarifa.limite_bajo}–{tarifa.limite_alto} m³",
                "consumido":   round(en_bloque, 2),
                "precio_unit": tarifa.precio_bloque,
                "subtotal":    subtotal,
            })
            restante -= en_bloque

        return {
            "costo_total": round(costo_total, 2),
            "desglose":    desglose,
            "unidad":      "m³",
        }

    def nivel_consumo(self, consumo_mensual: float) -> str:
        if consumo_mensual <= self.UMBRALES["bajo"]:
            return "bajo"
        elif consumo_mensual <= self.UMBRALES["medio"]:
            return "medio"
        return "alto"


class ContextoCalculadora:
    """
    Contexto del patrón Strategy.
    Selecciona y ejecuta la estrategia correcta según el tipo de servicio.
    Extensible: agregar un nuevo servicio solo requiere añadir una entrada aquí.
    """
    _estrategias: dict[str, CalculadoraStrategy] = {
        "electricidad": CalculadoraElectricidad(),
        "agua":         CalculadoraAgua(),
    }

    @classmethod
    def calcular(cls, servicio: str, consumo: float) -> dict:
        """Calcula el costo consultando la BD para obtener las tarifas vigentes."""
        estrategia = cls._estrategias.get(servicio.lower())
        if not estrategia:
            raise ValueError(f"Servicio no reconocido: {servicio}")

        tarifas = (
            Tarifa.query
            .filter_by(servicio=servicio.lower())
            .order_by(Tarifa.limite_bajo)
            .all()
        )
        if not tarifas:
            return {"costo_total": 0.0, "desglose": [], "unidad": "?", "error": "Sin tarifas"}

        resultado = estrategia.calcular(consumo, tarifas)
        resultado["servicio"] = servicio
        resultado["consumo"]  = consumo
        return resultado

    @classmethod
    def nivel_consumo(cls, servicio: str, consumo_mensual: float) -> str:
        estrategia = cls._estrategias.get(servicio.lower())
        if not estrategia:
            return "bajo"
        return estrategia.nivel_consumo(consumo_mensual)


# ══════════════════════════════════════════════════════════════════════════════
# SERVICIOS DE NEGOCIO
# ══════════════════════════════════════════════════════════════════════════════

class MedicionService:
    """Lógica de negocio para el módulo de mediciones."""

    @staticmethod
    def registrar(usuario_id: int, servicio: str, lectura: float,
                  fecha: datetime.date, notas: str = "") -> Medicion:
        """
        Registra una nueva lectura.
        Calcula el consumo delta respecto a la lectura anterior
        y estima el costo usando la estrategia correspondiente.
        """
        # Validación: lecturas no negativas
        if lectura < 0:
            raise ValueError("La lectura del medidor no puede ser negativa.")

        # Calcular consumo delta
        ultima = (
            Medicion.query
            .filter_by(usuario_id=usuario_id, servicio=servicio)
            .order_by(Medicion.fecha.desc(), Medicion.creado_en.desc())
            .first()
        )
        consumo = 0.0
        if ultima and lectura >= ultima.lectura:
            consumo = round(lectura - ultima.lectura, 4)

        # Calcular costo (usando patrón Strategy)
        costo = 0.0
        if consumo > 0:
            resultado = ContextoCalculadora.calcular(servicio, consumo)
            costo = resultado.get("costo_total", 0.0)

        medicion = Medicion(
            usuario_id = usuario_id,
            servicio   = servicio.lower(),
            lectura    = lectura,
            consumo    = consumo,
            costo      = costo,
            fecha      = fecha,
            notas      = notas,
        )
        db.session.add(medicion)
        db.session.commit()
        return medicion

    @staticmethod
    def estadisticas_mensuales(usuario_id: int, servicio: str) -> list[dict]:
        """Agrupa consumo y costo por mes para generar gráficas."""
        mediciones = (
            Medicion.query
            .filter_by(usuario_id=usuario_id, servicio=servicio)
            .order_by(Medicion.fecha)
            .all()
        )
        por_mes = defaultdict(lambda: {"consumo": 0.0, "costo": 0.0, "registros": 0})
        for m in mediciones:
            clave = m.fecha.strftime("%Y-%m")
            por_mes[clave]["consumo"]   += m.consumo or 0
            por_mes[clave]["costo"]     += m.costo   or 0
            por_mes[clave]["registros"] += 1

        return [{"mes": k, **v} for k, v in sorted(por_mes.items())]

    @staticmethod
    def resumen_actual(usuario_id: int, servicio: str) -> dict:
        """
        Resumen del mes actual: consumo acumulado, costo estimado,
        comparación con el mes anterior.
        """
        hoy       = datetime.date.today()
        mes_actual = hoy.strftime("%Y-%m")
        mes_ant    = (hoy.replace(day=1) - datetime.timedelta(days=1)).strftime("%Y-%m")

        def _sumar_mes(mes: str) -> dict:
            total_c = total_k = 0.0
            mediciones = (
                Medicion.query
                .filter_by(usuario_id=usuario_id, servicio=servicio)
                .filter(db.func.strftime("%Y-%m", Medicion.fecha) == mes)
                .all()
            )
            for m in mediciones:
                total_c += m.consumo or 0
                total_k += m.costo   or 0
            return {"consumo": round(total_c, 2), "costo": round(total_k, 2)}

        actual   = _sumar_mes(mes_actual)
        anterior = _sumar_mes(mes_ant)

        variacion = 0.0
        if anterior["consumo"] > 0:
            variacion = round(
                ((actual["consumo"] - anterior["consumo"]) / anterior["consumo"]) * 100, 1
            )

        return {
            "mes_actual":   mes_actual,
            "actual":       actual,
            "anterior":     anterior,
            "variacion_pct": variacion,
        }


class ConsejoService:
    """Lógica de negocio para el módulo de consejos de ahorro."""

    @staticmethod
    def obtener(servicio: str, consumo_mensual: float) -> list[dict]:
        """
        Retorna consejos personalizados según el nivel de consumo detectado.
        """
        nivel = ContextoCalculadora.nivel_consumo(servicio, consumo_mensual)
        consejos = Consejo.query.filter(
            (Consejo.servicio == servicio.lower()) | (Consejo.servicio == "general")
        ).filter_by(nivel=nivel).all()

        if not consejos:
            consejos = Consejo.query.filter_by(servicio="general").all()

        return [{
            "titulo":      c.titulo,
            "descripcion": c.descripcion,
            "ahorro_est":  c.ahorro_est,
            "nivel":       nivel,
        } for c in consejos]
