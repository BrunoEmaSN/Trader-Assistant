# trader — asistente de terminal

Un solo comando para tres cosas, sobre un activo (NVDA primero):

- `trader context`: ficha de contexto en vivo (precio, eventos próximos, noticias, filings de la SEC).
- `trader backtest`: corre una estrategia sobre velas históricas y compara esquemas de salida (sin parciales, 50/25/25, con y sin breakeven).
- `trader config check`: valida la configuración y muestra qué fuentes están activas.

Es un **asistente informativo**: no envía órdenes ni da recomendaciones de compra o venta.

> **Estado (v0).** Todo está probado con respuestas simuladas (59 tests), pero **no se probó contra las APIs reales**: la primera corrida con tus claves es la validación de verdad (paso 8). Los precios y límites de los servicios que figuran abajo se revisaron en **diciembre de 2026** y cambian seguido: confirmalos en la página de cada proveedor antes de pagar nada.

---

## 1. ¿Necesito pagar algo?

**Para usar el programa hoy, no.** El contexto funciona con servicios gratuitos. Lo único que ningún servicio gratuito de Finnhub cubre son las **velas históricas**, que hacen falta solo para el backtest.

| Servicio | Para qué se usa | ¿Obligatorio? | Plan que alcanza | Qué pasa si falta |
|---|---|---|---|---|
| **Finnhub** | Precio, noticias y fecha de earnings | Solo para `context` | **Gratis** (60 pedidos/min, uso personal) | La ficha se muestra sin esas secciones y la fuente aparece como deshabilitada |
| **SEC EDGAR** | Filings oficiales (8-K, 10-Q, 10-K, Form 4) | Solo para `context` | **Gratis, sin clave** (solo hay que identificarse) | La ficha no muestra filings |
| **Datos históricos (velas)** | Backtest | Solo para `backtest` | Hay opciones **gratis con límites** y opciones **pagas** (ver sección 6) | `trader backtest` no puede correr |
| Calendario macro | FOMC, CPI, etc. | No | Se carga **a mano** desde fuentes oficiales | Sin eventos macro en la ficha |

**Qué es premium y por qué importa acá**

- En Finnhub, las **velas históricas (candles) son premium**. Varias páginas de terceros revisadas en noviembre y diciembre de 2026 coinciden en eso, pero **no coinciden en el precio**: algunas mencionan planes de datos de mercado desde unos USD 50 por mes y otra habla de un plan de USD 3.500 por mes para las velas diarias. Mirá `finnhub.io/pricing` antes de decidir.
- Según esas mismas páginas, el **calendario económico** (datos macro) tampoco está en el plan gratis. Por eso el calendario macro de este programa es un archivo que completás vos.
- El **calendario de earnings del plan gratuito** cubre más o menos el próximo mes. Si la próxima fecha de resultados de NVDA está más lejos, no va a aparecer: cargala a mano (sección 7).
- El plan gratuito de Finnhub es de **uso personal**. Si algún día querés mostrar estos datos a terceros o venderlos, necesitás otro plan.

**Qué tendrías que pagar solo si querés**: velas históricas de calidad para backtestear (sección 6), y en el futuro (v3) los datos de mercado en tiempo real de un broker, que suelen tener suscripciones aparte.

---

## 2. Instalación

Requiere Python 3.11 o superior.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e .                 # instala el comando `trader`
cp .env.example .env             # acá van las claves (secretos)
cp config.example.toml config.toml   # acá va todo lo demás
```

Probalo sin claves ni datos reales:

```bash
trader config check
trader backtest --data data/ejemplo_sintetico_5m.csv
trader context --once
```

El archivo `data/ejemplo_sintetico_5m.csv` son **precios inventados** (un camino aleatorio) para ver que el flujo funciona. Sus resultados no significan nada.

---

## 3. Guía: Finnhub (gratis)

1. Entrá a **finnhub.io** y creá una cuenta. El plan gratuito no pide tarjeta.
2. En el panel (dashboard) copiá tu **API key**.
3. Abrí `.env` y pegala:
   ```
   FINNHUB_API_KEY=tu_clave_aca
   ```
4. Verificá que funciona (hace 1 pedido):
   ```bash
   trader config check --online
   ```
   Tenés que ver `✓ Finnhub (en línea): clave válida; NVDA $...`.

**Límite de pedidos.** El plan gratuito permite 60 pedidos por minuto según las páginas consultadas. El programa trae por defecto un tope conservador de 30. Si lo querés subir, en `config.toml`:

```toml
[context]
finnhub_max_per_min = 60
```

Con la temporalidad `1m` el programa usa unos 10 pedidos por minuto, así que el valor por defecto sobra.

**Qué usa el programa de Finnhub:** cotización (`/quote`), noticias de la empresa (`/company-news`) y calendario de earnings (`/calendar/earnings`). Ninguno requiere plan pago según la documentación y las comparaciones revisadas.

---

## 4. Guía: SEC EDGAR (gratis, sin clave)

EDGAR no usa clave: pide que **te identifiques** con tu nombre y un email de contacto en cada pedido. Sin eso devuelve error 403.

1. Abrí `.env` y completá:
   ```
   SEC_USER_AGENT=Tu Nombre tu-email@ejemplo.com
   ```
2. Verificá:
   ```bash
   trader config check --online
   ```
   Tenés que ver `✓ SEC EDGAR (en línea): acceso correcto`.

La SEC limita a unos **10 pedidos por segundo** por usuario; el programa va muy por debajo de eso. No uses un email ajeno ni inventado: es para que la SEC pueda contactarte si algo anda mal.

---

## 5. Guía: backtest — formato del CSV de velas

`trader backtest` lee un CSV que vos le das (`[data] path` en `config.toml`). Un archivo = un activo y una temporalidad.

```csv
timestamp,open,high,low,close,volume
2026-01-05T14:30:00Z,100.0,101.2,99.8,100.9,18200
2026-01-05T14:35:00Z,100.9,101.5,100.6,101.1,15400
```

- Columnas obligatorias: una de fecha/hora (`timestamp`, `datetime`, `date`, `time`, `ts` o `t`) y `open`, `high`, `low`, `close`. `volume` es opcional.
- También se aceptan los nombres cortos `o,h,l,c,v`.
- La fecha/hora puede ser texto ISO o epoch (segundos o milisegundos). **Si no trae zona horaria se interpreta como UTC.**
- Para NVDA, usá precios **ajustados por splits** (tuvo splits en 2021 y 2024); si no, los stops y objetivos quedan mal en esas fechas.
- Si tu proveedor te da velas de 1 minuto, agrupalas a 5:
  ```bash
  python -m trader.data.resample --input nvda_1m.csv --output data/nvda_5m.csv --rule 5min
  ```
  Ojo: si el archivo incluye pre y post mercado, esas velas también se agrupan.

---

## 6. Guía: de dónde sacar velas históricas

Es la parte donde puede haber costo. Un comparativo de proveedores con plan gratuito, revisado el 1 de diciembre de 2026 (los límites salen de las páginas de precios de cada uno; confirmalos):

| Proveedor | Plan gratuito | Sirve para backtest de 5 minutos de NVDA | Notas |
|---|---|---|---|
| **Massive** (antes Polygon.io) | 5 pedidos/min, 2 años de historia de acciones de EE.UU., incluye agregados por minuto | **Es la opción gratuita más cercana** | Revisá en su documentación cómo pedir velas por rango de fechas; si te da velas de 1 minuto, agrupalas con la utilidad de la sección 5 |
| **Twelve Data** | 800 pedidos/día, 8/min | Depende de cuánta historia intradiaria da el plan gratuito: confirmalo | Licencia personal o interna |
| **Tiingo** | 1.000 pedidos/día, 30+ años de historia diaria | Para backtest con un CSV de velas **diarias** | Uso interno |
| **Alpha Vantage** | 25 pedidos/día; la serie diaria gratuita trae solo los últimos 100 días | Muy limitado | Las velas intradiarias son premium |
| **Finnhub** | No incluye velas históricas | No en el plan gratis | Ver sección 1 |
| **yfinance** (biblioteca no oficial) | Sin clave | Funciona hoy, **sin garantías** | Lee el sitio web de Yahoo; puede romperse sin aviso |

**Cómo usarlos, en general:**

1. Creá la cuenta del proveedor y sacá su clave.
2. Bajá las velas de NVDA a un archivo (con un script tuyo o con las herramientas del proveedor; cada uno documenta su API).
3. Guardalo como CSV con el formato de la sección 5 y apuntá `data.path` al archivo.
4. Corré `trader config check` para confirmar que lo encuentra, y después `trader backtest`.

Tené en cuenta que los datos gratuitos suelen cubrir poco tiempo. Con pocos meses de velas de 5 minutos, el backtest va a generar **pocos trades**, y el programa te va a avisar cuando haya menos de 30 por tramo (muestra chica).

---

## 7. Guía: calendario macro y fechas de earnings (manual)

El archivo `data/macro_events.json` (ruta en `[context] macro_file`) lo completás vos con fechas **de fuentes oficiales**:

- FOMC (Reserva Federal): calendario en `federalreserve.gov`.
- Datos de empleo e inflación (CPI): calendario de publicaciones en `bls.gov`.
- Resultados de NVIDIA: sección de relaciones con inversores de NVIDIA (`investor.nvidia.com`).

Formato (la hora debe llevar zona horaria; la Reserva Federal publica en hora de Nueva York):

```json
[
  {"name": "FOMC: decisión de tasas", "at": "AAAA-MM-DDTHH:MM:SS-05:00", "importance": "alta"},
  {"name": "NVDA: resultados trimestrales", "at": "AAAA-MM-DDTHH:MM:SS-05:00", "importance": "alta"}
]
```

Reemplazá `AAAA-MM-DD...` por la fecha real. Las entradas con formato inválido se saltean; `trader config check` te avisa si el JSON está roto. Los eventos aparecen en **PRÓXIMOS EVENTOS** con cuenta regresiva.

---

## 8. Verificar todo

```bash
trader config check            # sin red: valida configuración y muestra qué quedó activo
trader config check --online   # con 1 pedido a Finnhub y 1 a EDGAR: prueba las credenciales
```

Leyenda: `✓` ok · `!` aviso · `○` deshabilitado (falta una clave) · `✗` error.

Una fuente deshabilitada (`○`) no es un error: el programa sigue funcionando con las demás.

---

## 9. Configuración

**Prioridad (de menor a mayor):** valores por defecto → `config.toml` → variables de entorno `TRADER_SECCION__CLAVE` → flags de la línea de comandos.

- **`.env`**: solo secretos (`FINNHUB_API_KEY`, `SEC_USER_AGENT`). Si ponés una clave dentro de `config.toml`, el programa lo rechaza y te lo explica.
- **`config.toml`**: todo lo demás (ver `config.example.toml`, que está comentado).
- Archivo alternativo: `trader --config otro.toml ...` o la variable `TRADER_CONFIG`.
- Cualquier valor se puede pisar por entorno con doble guion bajo: `TRADER_EXITS__COST_R=0.1`, `TRADER_EXITS__TARGETS='[[0.5, 2.0]]'`.
- Si algo está mal, el programa no arranca y lista **todos** los problemas con el nombre del campo (`exits.targets: ...`).

| Sección | Claves principales |
|---|---|
| `[general]` | `asset`, `timeframe` (`1m` `5m` `15m` `1h` `1d`), `display_tz` |
| `[context]` | `alert_threshold` (0-100), `finnhub_max_per_min`, `db_path`, `macro_file` |
| `[exits]` | `targets` (pares fracción / múltiplo de R), `trail_span` (0 = sin trailing), `be_after_first`, `cost_r` |
| `[strategy]` | `name`, `params` |
| `[data]` | `provider`, `path`, `start`, `end` |
| `[backtest]` | `oos_fraction` (último tramo que queda fuera de muestra; 0 = sin corte) |
| `[alerts]` | reservado para la v1 |

**Sobre las salidas.** 1R es la distancia entre la entrada y el stop. Con `targets = [[0.50, 1.0], [0.25, 1.618]]` se cierra el 50% a 1R, el 25% a 1,618R y el 25% restante sale cuando el cierre cruza la EMA (o al final de la ventana del trade). Las fracciones deben sumar menos de 1 y los múltiplos tienen que ser crecientes.

---

## 10. Comandos

```bash
trader context                       # panel en vivo con el activo y la temporalidad de config.toml
trader context NVDA --tf 1m          # elegir activo y temporalidad al vuelo
trader context --once                # imprime una ficha y sale
trader backtest                      # usa la estrategia, los datos y las salidas de config.toml
trader backtest --oos 0.4 --export resultados.csv     # también .json
trader config check [--online]
```

**Cómo leer el backtest.** Se comparan las mismas entradas con tres esquemas de salida y se muestran dos tramos: **en muestra** y **fuera de muestra**. Mirá el tramo fuera de muestra: si una configuración solo funciona en el primero, probablemente es casualidad. Los trades que cruzan el corte no se asignan a ningún tramo (el programa te dice cuántos). La expectancy y el drawdown vienen en **R**, no en dinero, y ya descuentan `cost_r`.

---

## 11. Problemas frecuentes

| Mensaje | Causa y solución |
|---|---|
| `Configuración inválida: - exits.targets: ...` | El campo que nombra tiene un valor inválido; corregilo en `config.toml` |
| `acceso denegado (401/403): revisá la clave o el plan` (Finnhub) | Clave mal copiada, o ese dato requiere un plan pago |
| `acceso denegado (403)` (EDGAR) | Falta `SEC_USER_AGENT` o no tiene un email de contacto |
| `límite de pedidos alcanzado (429)` | Bajá `finnhub_max_per_min` o usá una temporalidad más lenta; el programa reintenta solo con espera creciente |
| `sin cotización para NVDA` | Finnhub devolvió vacío: probá `config check --online` y revisá la clave |
| Una fuente aparece con `✗` en la ficha | Falló esa fuente; las demás siguen. Revisá el mensaje al lado y tu conexión |
| `no existe el archivo de datos: ...` | Falta el CSV del backtest (sección 5) o `data.path` apunta mal |
| `nada cargado para los próximos 30 días` (en PRÓXIMOS EVENTOS) | El plan gratuito cubre aproximadamente un mes; cargala en `macro_events.json` |
| `la estrategia no generó ningún trade` | Pocos datos o parámetros muy exigentes |

---

## 12. Seguridad y licencias

- `.env` está en `.gitignore`. No lo subas a ningún repositorio ni lo compartas.
- Restringí los permisos: `chmod 600 .env`.
- Si una clave se filtra, generá una nueva en el panel del proveedor y reemplazala.
- El programa no registra las claves en ningún log y las muestra enmascaradas (`abcd…78`).
- Los planes gratuitos de Finnhub, Twelve Data y Tiingo son para **uso personal o interno**.
- La información del programa es **contexto**: no es una recomendación de inversión. Un buen resultado de backtest no garantiza resultados futuros.

---

## 13. Especificaciones

Las especificaciones del proyecto están en la carpeta [`spec/`](spec/README.md), con su versión, estado e historial: contexto de mercado (01), programa de terminal (02) y ejecución de órdenes con IBKR y Binance (03, en validación). Cada cambio de diseño se escribe ahí antes de tocar código.

## 14. Estructura y cómo extenderlo

```
trader/
  cli.py          comandos
  config.py       configuración por capas y validación
  exits.py        salidas parciales (agnóstico a estrategia y activo)
  backtest.py     corrida, tramos en/fuera de muestra, exportación
  checks.py       config check
  context/        módulo de contexto de mercado (fuentes, motor, ficha)
  data/           proveedores de velas (CSV)
  strategies/     estrategias de entrada
tests/            59 tests
spec/             especificaciones versionadas
```

**Agregar una estrategia** (solo decide entradas; las salidas las resuelve `exits.py`):

```python
# trader/strategies/mi_estrategia.py
import pandas as pd
from .base import Strategy

class MiEstrategia(Strategy):
    name = "mi_estrategia"
    defaults = {"periodo": 14}

    def generate_trades(self, df: pd.DataFrame, params: dict) -> pd.DataFrame:
        # devolvé un DataFrame con columnas:
        # i_entry, i_end (posiciones en df), side (+1 largo / -1 corto), entry, stop (precios)
        ...
```

Registrala en `trader/strategies/__init__.py` (`STRATEGIES`) y elegila con `[strategy] name = "mi_estrategia"`.

**Estrategia incluida.** `ejemplo_ruptura` existe solo para comprobar que el flujo funciona. No se evaluó que tenga ventaja estadística y el programa lo recuerda en cada corrida.

**Qué no hace todavía (hoja de ruta).**

- v1: seguimiento de posiciones abiertas (`pos`, `watch`) con alertas, y resumen del contexto con un modelo de lenguaje.
- v2: varios activos, filtros por eventos probados en el backtest, calculadora de tamaño de posición.
- v3: conexión con un broker (primero cuenta de práctica, solo lectura).
- Límites actuales: el horario de mercado no contempla feriados; la hora de earnings es aproximada; el precio llega por consultas periódicas, no por streaming; el seguimiento en vivo usa el último precio, mientras que el backtest usa máximos y mínimos de cada vela, así que no van a coincidir exactamente.
