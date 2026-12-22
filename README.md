# Calculadora PVPC

Aplicación local en Python para consultar los precios horarios del PVPC publicados por ESIOS y estimar el coste del consumo eléctrico horario.

## Requisitos

- Python 3.10 o superior.
- Un token de acceso a la API de ESIOS.
- Conexión a Internet.

## Instalación en Windows

Abre PowerShell en esta carpeta y ejecuta:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Si PowerShell impide activar el entorno, puedes instalar dependencias sin activarlo:

```powershell
py -m pip install -r requirements.txt
```

## Configuración del token

El token se lee de `ESIOS_API_TOKEN` en el archivo `.env`, que está excluido de Git:

```text
ESIOS_API_TOKEN=tu_token_de_esios
```

El proyecto ya incluye un `.env` local con el token proporcionado para esta instalación. No compartas ese archivo ni lo añadas al control de versiones. Si necesitas reemplazar el token, edita `.env`. También puedes copiar `.env.example` como `.env` en una instalación nueva.

## Ejecución

```powershell
python -m streamlit run app.py
```

Streamlit abrirá la calculadora en el navegador. Elige la fecha y la zona eléctrica, pulsa **Consultar precios** e introduce el consumo en kWh de las horas que quieras estimar. Los precios consultados se guardan en caché durante una hora para reducir llamadas a la API.

## Qué calcula

La aplicación consulta el indicador PVPC horario `1001` de ESIOS, que publica el término de energía activa en €/MWh. Lo convierte a €/kWh y calcula:

```text
coste estimado (€) = suma de [consumo horario (kWh) × PVPC horario (€/kWh)]
```

La estimación cubre el término de energía PVPC. **No es una factura completa**: no incluye impuestos, potencia contratada ni otros conceptos. Los datos pueden no estar disponibles todavía para fechas cuyos precios aún no se hayan publicado.

## Pruebas

```powershell
python -m unittest discover -s tests -v
```

Las pruebas de cálculo no necesitan token ni conexión a ESIOS.
# Calculadora-PVPC
