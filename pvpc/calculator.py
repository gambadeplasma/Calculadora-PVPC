"""Funciones puras para estimar el coste de energía con PVPC."""

from __future__ import annotations

from collections.abc import Sequence
from math import isfinite

from pvpc.esios_client import PricePoint


def calculate_energy_cost(prices: Sequence[PricePoint], consumption_kwh: Sequence[float]) -> float:
    """Devuelve el coste en euros: suma de consumo horario × precio horario."""
    if len(prices) != len(consumption_kwh):
        raise ValueError("Debe indicarse un consumo para cada precio horario.")

    total = 0.0
    for consumption, price in zip(consumption_kwh, prices):
        if not isfinite(consumption) or consumption < 0:
            raise ValueError("El consumo debe ser un número válido y no puede ser negativo.")
        total += consumption * price.price_eur_kwh
    return total
