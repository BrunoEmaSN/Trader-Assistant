# Spec 02 — Programa de terminal `trader`

| | |
|---|---|
| **Versión** | 1.0 |
| **Estado** | Validada · v0 implementada |
| **Fecha** | 2026-12-13 |
| **Depende de** | Spec 01, módulo de salidas parciales (`trader/exits.py`) |
| **Código** | `trader/` |

## 1. Objetivo
Un solo comando que junta el módulo de contexto y el de salidas parciales. Sirve para ver el contexto en vivo, backtestear una estrategia comparando esquemas de salida y (v1) seguir una posición abierta contra su plan. Es un asistente: **no envía órdenes** (eso lo cubre la spec 03). Se configura con un archivo y un `.env`.

## 2. Comandos
| Comando | Qué hace | Fase |
|---|---|---|
| `trader context NVDA --tf 5m` | Panel de contexto en vivo (`--once` imprime una ficha) | v0 ✔ |
| `trader backtest` | Corre la estrategia sobre datos históricos y compara salidas (sin parciales, 50/25/25, con/sin breakeven), con tramos en muestra y fuera de muestra | v0 ✔ |
| `trader config check [--online]` | Valida la configuración y muestra qué fuentes están activas; `--online` prueba credenciales | v0 ✔ |
| `trader pos add\|list\|close` | Registro manual de posiciones | v1 |
| `trader watch` | Panel con contexto y posiciones: 1R, TP1/TP2, trailing, resultado en R y alertas | v1 |

## 3. Configuración
Por capas, cada una pisa a la anterior: valores por defecto → `config.toml` → variables `TRADER_SECCION__CLAVE` → flags de la CLI.
- `.env`: solo secretos (`FINNHUB_API_KEY`, `SEC_USER_AGENT`). Un secreto dentro de `config.toml` se rechaza.
- `config.toml`: todo lo demás. Se valida al arrancar, y los errores nombran el campo.
- Secciones: `[general]`, `[context]`, `[exits]`, `[strategy]`, `[data]`, `[backtest]`, `[alerts]` (ver `config.example.toml`).

## 4. Arquitectura
Un paquete instalable con comando `trader`, que reutiliza `context` y `exits` como librerías.
- `config`: carga por capas y validación.
- `data`: `DataProvider.load(symbol, timeframe, start, end)` → velas OHLCV en UTC (v0: CSV).
- `strategies`: `Strategy.generate_trades(df, params)` → `i_entry`, `i_end`, `side`, `entry`, `stop`. Se registran por nombre.
- `backtest`, `checks`, `cli` (y, en v1, `positions` y `watch`).

## 5. Datos históricos
El backtest necesita velas históricas, y las velas históricas son un dato premium en Finnhub. Por eso la v0 lee **CSV propios** y el proveedor es un adaptador intercambiable.

## 6. Seguimiento en vivo vs. backtest
`watch` usa el último precio por polling; el backtest usa máximos y mínimos de cada vela y la regla conservadora de que gana el stop. No van a coincidir exactamente, sobre todo con gaps. El programa lo aclara en pantalla.

## 7. Evitar autoengaño en el backtest
- Tramo fuera de muestra activado por defecto, con resultados por separado.
- Costos siempre descontados (`cost_r`).
- El reporte indica cuántas variantes se compararon y avisa si hay menos de 30 trades por tramo.
- Una estrategia de ejemplo se rotula como tal en cada corrida.

## 8. Requisitos técnicos
Python 3.11+, `pyproject.toml` con `trader` como comando, `rich` para la terminal, SQLite para el historial del contexto, JSON para las posiciones. Los secretos nunca se loguean. Tests con respuestas simuladas y un backtest de resultado conocido.

## 9. Fases
| Fase | Contenido | Estado |
|---|---|---|
| v0 | Configuración por capas, `context`, `backtest` con CSV, `config check`, estrategia de ejemplo | **Hecha** |
| v1 | `pos` y `watch` con alertas; resumen del contexto con LLM | Pendiente |
| v2 | Multi-activo, filtros por eventos validados en backtest, calculadora de tamaño de posición | Pendiente |
| v3 | Conexión con brokers → ver spec 03 | Pendiente |

## 10. Criterios de aceptación de v0 (cumplidos)
- Con configuración inválida, el programa dice qué campo falla y no arranca.
- `trader backtest` sobre un CSV de prueba reproduce un caso de resultado conocido.
- `context` y `config check` funcionan sin claves, mostrando fuentes deshabilitadas.
- Cambiar los objetivos en `config.toml` cambia el resultado sin tocar código.

## 11. Decisiones tomadas (defaults validados)
Estrategia de entrada: una de **ejemplo**, solo para probar el flujo (falta la estrategia propia) · un solo comando con subcomandos · TOML + `.env` · sin órdenes hasta la spec 03 · posiciones por carga manual.

## Historial de versiones

| Versión | Fecha | Cambio |
|---|---|---|
| 1.0 | 2026-12-13 | Spec validada ("lo veo bien"); implementada la fase v0; se agrega README de configuración de APIs |
