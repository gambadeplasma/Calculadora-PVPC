"""Cliente mínimo para la API de indicadores de ESIOS."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import requests

BASE_URL = "https://api.esios.ree.es/indicators/1001"
MADRID = ZoneInfo("Europe/Madrid")


class EsiosError(RuntimeError):
    """Error legible al consultar o interpretar la API de ESIOS."""


@dataclass(frozen=True)
class PricePoint:
    """Precio PVPC para una hora, en €/MWh."""

    timestamp: datetime
    price_eur_mwh: float

    @property
    def price_eur_kwh(self) -> float:
        return self.price_eur_mwh / 1000


def fetch_pvpc_prices(
    token: str,
    selected_date: date,
    geo_id: int,
    *,
    timeout: int = 20,
) -> list[PricePoint]:
    """Obtiene el PVPC horario de una zona y fecha local española."""
    if not token.strip():
        raise EsiosError("Falta el token de ESIOS. Configúralo en el archivo .env.")

    start = datetime.combine(selected_date, time.min, tzinfo=MADRID)
    end = datetime.combine(selected_date + timedelta(days=1), time.min, tzinfo=MADRID) - timedelta(seconds=1)
    params = [
        ("start_date", start.isoformat()),
        ("end_date", end.isoformat()),
        ("geo_ids[]", str(geo_id)),
    ]
    headers = {
        "Accept": "application/json; application/vnd.esios-api-v1+json",
        "Content-Type": "application/json",
        "x-api-key": token.strip(),
        "User-Agent": "CalculadoraPVPC/1.0",
    }

    try:
        response = requests.get(BASE_URL, headers=headers, params=params, timeout=timeout)
    except requests.Timeout as exc:
        raise EsiosError("ESIOS tardó demasiado en responder. Prueba de nuevo en unos minutos.") from exc
    except requests.RequestException as exc:
        raise EsiosError("No se pudo conectar con ESIOS. Comprueba tu conexión a Internet.") from exc

    if response.status_code in (401, 403):
        raise EsiosError("ESIOS ha rechazado el token. Comprueba que sea válido y tenga acceso a la API.")
    if response.status_code == 429:
        raise EsiosError("ESIOS ha limitado temporalmente las consultas. Espera un poco y vuelve a intentarlo.")
    if response.status_code >= 500:
        raise EsiosError(f"ESIOS no está disponible en este momento (HTTP {response.status_code}).")
    if not response.ok:
        raise EsiosError(f"La consulta a ESIOS ha fallado (HTTP {response.status_code}).")

    try:
        payload: dict[str, Any] = response.json()
        values = payload["indicator"]["values"]
    except (ValueError, KeyError, TypeError) as exc:
        raise EsiosError("La respuesta de ESIOS no tiene el formato esperado.") from exc

    prices: list[PricePoint] = []
    for item in values:
        if item.get("geo_id") not in (None, geo_id) or item.get("value") is None:
            continue
        raw_datetime = item.get("datetime") or item.get("datetime_utc")
        if not raw_datetime:
            continue
        try:
            timestamp = datetime.fromisoformat(raw_datetime.replace("Z", "+00:00"))
            if timestamp.tzinfo is None:
                timestamp = timestamp.replace(tzinfo=MADRID)
            value = float(item["value"])
        except (ValueError, TypeError, KeyError):
            continue
        prices.append(PricePoint(timestamp=timestamp.astimezone(MADRID), price_eur_mwh=value))

    prices.sort(key=lambda point: point.timestamp)
    if not prices:
        raise EsiosError(
            "ESIOS no ha devuelto precios para esa fecha y zona. "
            "Puede que los datos aún no estén publicados o no estén disponibles."
        )
    return prices
