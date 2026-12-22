"""Interfaz Streamlit de la Calculadora PVPC."""

from __future__ import annotations

import io
import os
from datetime import date, datetime, time
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st
from dotenv import load_dotenv

from pvpc.calculator import calculate_energy_cost
from pvpc.esios_client import EsiosError, PricePoint, fetch_pvpc_prices

load_dotenv()

MADRID = ZoneInfo("Europe/Madrid")

ZONES = {
    "Península": 8741,
    "Canarias": 8742,
    "Baleares": 8743,
    "Ceuta": 8744,
    "Melilla": 8745,
}


@st.cache_data(ttl=3600, show_spinner=False)
def get_prices(token: str, selected_date: date, geo_id: int) -> list[PricePoint]:
    """Guarda en caché los precios para no repetir llamadas a ESIOS."""
    return fetch_pvpc_prices(token, selected_date, geo_id)


def format_es(value: float, decimals: int = 2) -> str:
    """Formatea un número con separadores españoles."""
    formatted = f"{value:,.{decimals}f}"
    return formatted.replace(",", "_").replace(".", ",").replace("_", ".")


def make_hour_label(timestamp) -> str:
    offset = timestamp.strftime("%z")
    offset = f"{offset[:3]}:{offset[3:]}" if offset else ""
    return f"{timestamp:%H:%M} {offset}".strip()


def _read_uploaded_csv(uploaded_file) -> pd.DataFrame:
    """Lee un CSV subido tolerando separadores y decimales comunes en Espa€a."""
    raw = uploaded_file.getvalue()
    for sep in (";", ",", "\t"):
        try:
            df = pd.read_csv(io.BytesIO(raw), sep=sep, decimal=",", encoding="utf-8-sig")
        except Exception:
            continue
        if len(df.columns) == 1 and sep != "\t":
            # Probable separador incorrecto; intentar siguiente.
            continue
        if not df.empty:
            return df
    # €ltimo intento: autodetecci€n de pandas.
    uploaded_file.seek(0)
    return pd.read_csv(uploaded_file, sep=None, engine="python", encoding="utf-8-sig")


def load_consumption_from_csv(uploaded_file, expected_hours: list[str]) -> list[float]:
    """Extrae consumos horarios (kWh) desde un CSV.

    Formatos admitidos:
    - Una columna de consumo con el mismo número de filas que horas.
    - Columnas tipo "Hora"/"hour" y "Consumo (kWh)"/"consumo"/"kwh".
    - Si hay más filas que horas, se usan las primeras que correspondan.
    """
    df = _read_uploaded_csv(uploaded_file)
    if df.empty:
        raise ValueError("El CSV est€ vac€o.")

    normalized = {str(col).strip().lower(): col for col in df.columns}

    hour_col = next(
        (normalized[key] for key in ("hora", "hour", "datetime", "fecha_hora", "fecha", "time") if key in normalized),
        None,
    )
    consumption_col = next(
        (
            normalized[key]
            for key in (
                "consumo (kwh)",
                "consumo_kwh",
                "consumo",
                "kwh",
                "consumption",
                "consumption_kwh",
                "energia",
                "energía",
                "value",
            )
            if key in normalized
        ),
        None,
    )

    # Si no se identifica columna de consumo, usar la primera num€rica o la €nica columna.
    if consumption_col is None:
        numeric_cols = [col for col in df.columns if pd.to_numeric(df[col], errors="coerce").notna().any()]
        if len(numeric_cols) == 1:
            consumption_col = numeric_cols[0]
        elif len(df.columns) == 1:
            consumption_col = df.columns[0]
        elif hour_col is not None and len(df.columns) == 2:
            consumption_col = [col for col in df.columns if col != hour_col][0]
        else:
            raise ValueError(
                "No se encontr€ la columna de consumo. Usa una columna llamada 'Consumo (kWh)' o una sola columna con valores."
            )

    series = pd.to_numeric(
        df[consumption_col].astype(str).str.replace(".", "", regex=False).str.replace(",", ".", regex=False).str.strip(),
        errors="coerce",
    )

    if hour_col is not None:
        hours = df[hour_col].astype(str).str.strip()
        # Normaliza etiquetas tipo "00:00", "00:00:00", "2026-01-01 00:00".
        lookup: dict[str, float] = {}
        for raw_hour, value in zip(hours, series):
            if pd.isna(value):
                continue
            key = raw_hour
            for candidate in (raw_hour, raw_hour[:5], raw_hour[-5:], raw_hour[-8:-3]):
                candidate = candidate.strip()
                if candidate:
                    lookup.setdefault(candidate, float(value))
            # Intentar parsear datetime completo.
            try:
                parsed = pd.to_datetime(raw_hour, errors="raise")
                lookup.setdefault(parsed.strftime("%H:%M"), float(value))
            except Exception:
                pass

        result: list[float] = []
        missing = []
        for label in expected_hours:
            hour_key = label[:5]
            if hour_key in lookup:
                result.append(lookup[hour_key])
            elif label in lookup:
                result.append(lookup[label])
            else:
                result.append(0.0)
                missing.append(hour_key)
        if len(missing) == len(expected_hours):
            # No coincidieron horas; caer al modo posicional si los tama€os encajan.
            pass
        else:
            return result

    values = series.fillna(0.0).astype(float).tolist()
    if len(values) < len(expected_hours):
        raise ValueError(
            f"El CSV tiene {len(values)} filas de consumo pero se esperaban {len(expected_hours)} (una por hora)."
        )
    if len(values) > len(expected_hours):
        values = values[: len(expected_hours)]
    return values


st.set_page_config(page_title="Calculadora PVPC", page_icon="⚡", layout="wide")
st.title("⚡ Calculadora del precio de la luz — PVPC")
st.write(
    "Consulta el precio horario del PVPC publicado por ESIOS y estima el coste de tu consumo. "
    "Los precios mostrados son el término de energía; no representan una factura completa."
)

with st.sidebar:
    st.header("Consulta")
    selected_date = st.date_input("Fecha", value=date.today())
    zone_name = st.selectbox("Zona eléctrica", options=list(ZONES))
    st.caption("Los precios del día siguiente suelen publicarse por la tarde.")

    token = os.getenv("ESIOS_API_TOKEN", "").strip()
    if not token:
        token = st.text_input(
            "Token de ESIOS",
            type="password",
            help="Se usa solo durante esta sesión. Para guardarlo localmente, consulta el README.",
        ).strip()

    load_prices = st.button("Consultar precios", type="primary", use_container_width=True)

if not token:
    st.info("Configura el token de ESIOS en el archivo local `.env` y pulsa **Consultar precios**.")
    st.stop()

if load_prices:
    try:
        with st.spinner("Consultando precios horarios en ESIOS…"):
            prices = get_prices(token, selected_date, ZONES[zone_name])
        st.session_state["pvpc_prices"] = prices
        st.session_state["pvpc_query"] = (selected_date, ZONES[zone_name])
    except EsiosError as exc:
        st.error(str(exc))
        st.stop()

query = st.session_state.get("pvpc_query")
if not query:
    st.info("Elige la fecha y zona y pulsa **Consultar precios**.")
    st.stop()

if query != (selected_date, ZONES[zone_name]):
    st.warning("Has cambiado la fecha o la zona. Pulsa **Consultar precios** para actualizar los datos.")
    st.stop()

prices: list[PricePoint] = st.session_state["pvpc_prices"]
price_frame = pd.DataFrame(
    {
        "Hora": [make_hour_label(point.timestamp) for point in prices],
        "Precio (€/kWh)": [point.price_eur_kwh for point in prices],
        "Precio (€/MWh)": [point.price_eur_mwh for point in prices],
    }
)

minimum = min(prices, key=lambda point: point.price_eur_kwh)
maximum = max(prices, key=lambda point: point.price_eur_kwh)
col_min, col_max, col_avg = st.columns(3)
col_min.metric("Hora más barata", make_hour_label(minimum.timestamp), f"{format_es(minimum.price_eur_kwh, 4)} €/kWh")
col_max.metric("Hora más cara", make_hour_label(maximum.timestamp), f"{format_es(maximum.price_eur_kwh, 4)} €/kWh")
col_avg.metric(
    "Precio medio simple",
    f"{format_es(sum(p.price_eur_kwh for p in prices) / len(prices), 4)} €/kWh",
)

st.subheader(f"Precios horarios · {selected_date:%d/%m/%Y} · {zone_name}")
chart_data = price_frame.set_index("Hora")[["Precio (€/kWh)"]]
st.line_chart(chart_data, y="Precio (€/kWh)", use_container_width=True)
with st.expander("Ver tabla de precios"):
    st.dataframe(
        price_frame.style.format(
            {"Precio (€/kWh)": "{:.5f}", "Precio (€/MWh)": "{:.2f}"},
            decimal=",",
            thousands=".",
        ),
        hide_index=True,
        use_container_width=True,
    )

st.subheader("Carga tu consumo desde CSV (opcional)")
st.write(
    "Sube un CSV con tu consumo horario y se usar€ para calcular el coste con los precios consultados. "
    "Formatos válidos: una columna con 24/25 valores de kWh, o columnas de hora y consumo (por ejemplo `Hora;Consumo (kWh)`)."
)

uploaded = st.file_uploader("Archivo CSV de consumo", type=["csv"], accept_multiple_files=False)
csv_consumption: list[float] | None = None
if uploaded is not None:
    try:
        csv_consumption = load_consumption_from_csv(uploaded, price_frame["Hora"].tolist())
        st.success(f"CSV cargado: {uploaded.name}. Se han le€do {len(csv_consumption)} valores de consumo.")
    except Exception as exc:
        st.error(f"No se pudo leer el CSV: {exc}")

st.subheader("Estima el coste de tu consumo")
st.write("Introduce los kWh consumidos en cada hora o usa los valores cargados desde el CSV. Las horas sin consumo pueden dejarse en cero.")
default_consumption = csv_consumption if csv_consumption is not None else [0.0] * len(prices)
consumption_frame = pd.DataFrame(
    {
        "Hora": [make_hour_label(point.timestamp) for point in prices],
        "Consumo (kWh)": default_consumption,
    }
)
consumption = st.data_editor(
    consumption_frame,
    hide_index=True,
    use_container_width=True,
    num_rows="fixed",
    key=f"consumo_{selected_date}_{ZONES[zone_name]}_{uploaded.name if uploaded else 'manual'}",
    column_config={
        "Hora": st.column_config.TextColumn(disabled=True),
        "Consumo (kWh)": st.column_config.NumberColumn(min_value=0.0, step=0.1, format="%.3f"),
    },
)

try:
    hourly_consumption = pd.to_numeric(consumption["Consumo (kWh)"], errors="coerce").fillna(0).tolist()
    total_kwh = sum(hourly_consumption)
    total_cost = calculate_energy_cost(prices, hourly_consumption)
except (ValueError, KeyError) as exc:
    st.error(f"No se pudo calcular el consumo: {exc}")
else:
    cost_col, usage_col, weighted_col = st.columns(3)
    cost_col.metric("Coste estimado de energía", f"{format_es(total_cost, 2)} €")
    usage_col.metric("Consumo introducido", f"{format_es(total_kwh, 3)} kWh")
    weighted_price = total_cost / total_kwh if total_kwh else 0.0
    weighted_col.metric("Precio medio ponderado", f"{format_es(weighted_price, 5)} €/kWh")

    st.subheader("Tabla de precios y consumo")
    detail_frame = pd.DataFrame(
        {
            "Hora": [make_hour_label(point.timestamp) for point in prices],
            "Precio (€/kWh)": [point.price_eur_kwh for point in prices],
            "Consumo (kWh)": hourly_consumption,
            "Coste (€)": [c * p.price_eur_kwh for c, p in zip(hourly_consumption, prices)],
        }
    )
    st.dataframe(
        detail_frame.style.format(
            {
                "Precio (€/kWh)": "{:.5f}",
                "Consumo (kWh)": "{:.3f}",
                "Coste (€)": "{:.4f}",
            },
            decimal=",",
            thousands=".",
        ),
        hide_index=True,
        use_container_width=True,
    )

    csv_out = detail_frame.to_csv(index=False, sep=";", decimal=",", encoding="utf-8-sig").encode("utf-8-sig")
    st.download_button(
        "Descargar tabla (CSV)",
        data=csv_out,
        file_name=f"pvpc_{selected_date:%Y-%m-%d}_{zone_name.lower()}.csv",
        mime="text/csv",
        use_container_width=False,
    )


st.caption(
    "Estimación del término de energía PVPC según ESIOS (indicador 1001). "
    "No incluye impuestos, potencia contratada ni otros conceptos de la factura."
)
