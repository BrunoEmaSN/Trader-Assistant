# Spec 01 — Módulo de contexto de mercado

| | |
|---|---|
| **Versión** | 1.0 |
| **Estado** | Validada · implementada en v0 |
| **Fecha** | 2026-12-13 |
| **Código** | `trader/context/` |

## 1. Objetivo
Al elegir un activo (arrancando con NVDA), el módulo arma automáticamente una **ficha de contexto** con precio, eventos próximos, noticias y filings recientes, y la mantiene actualizada según la temporalidad en la que se opera. Es informativo: no genera señales ni ejecuta operaciones.

## 2. Flujo
Elegís activo y temporalidad → el módulo trae el contexto inicial → la ficha se refresca sola según reglas de cadencia → si entra un ítem de alta relevancia, se destaca y fuerza un refresco.

## 3. Fuentes, por nivel de confiabilidad
- **Nivel 1, oficiales:** SEC EDGAR (8-K, 10-Q, 10-K, Form 4), comunicados de relaciones con inversores y calendarios macro (Fed/FOMC, BLS, FRED).
- **Nivel 2, agregadores por API:** Finnhub (precio, noticias de la empresa, calendario de earnings).
- **Nivel 3, medios vía RSS:** solo si los términos de uso lo permiten; siempre se marca el medio de origen.
- **Fuera de v1:** redes sociales, foros y cuentas sin verificar.

## 4. Modelo de datos
Cada ítem: tipo (precio, noticia, filing, calendario), fuente, nivel de confiabilidad, hora de publicación y de ingesta (UTC), URL, titular, resumen, tickers relacionados, categoría del evento y puntaje de relevancia. Deduplicación por hash del contenido.

## 5. Pipeline
Ingesta → normalización → deduplicación → clasificación (resultados, regulación/exportaciones, macro, analistas, competencia, insiders) → puntaje de relevancia → resumen opcional con LLM (v1) → ficha.

## 6. Cadencia de actualización
- Precio: streaming o polling corto.
- Noticias y filings: cada pocos minutos.
- Calendario macro y de earnings: una vez por sesión, con cuenta regresiva.
- Se adapta a la temporalidad: en 1–5 min prioriza eventos inminentes y titulares de las últimas horas; en diario, la narrativa de varios días.
- Un ítem de alta relevancia fuerza un refresco inmediato.

## 7. Ficha de contexto (salida)
Precio, variación del día y gap de apertura · próximos eventos con cuenta regresiva · titulares recientes con fuente y antigüedad · filings recientes · activos correlacionados (AMD, SMH, QQQ) · estado de las fuentes. El resumen "qué está pasando" (v1) cita su ítem de origen en cada afirmación.

## 8. Reglas de confiabilidad
- Los números (precios, porcentajes, fechas) vienen siempre de datos estructurados, nunca de un LLM.
- Sin fuente, no se afirma.
- Cada ítem muestra su nivel y su antigüedad; los rumores se marcan como tales.
- Si una fuente falla, la ficha sigue con las demás y avisa cuál cayó.

## 9. Integración
Interfaz única `ContextProvider.get(asset, timeframe) -> ContextCard`, independiente de la estrategia de entrada y del módulo de salidas.

## 10. Requisitos técnicos
Python asíncrono, un adaptador por fuente con interfaz común, SQLite para caché e historial, claves en `.env`, límite de pedidos con reintentos y backoff, timestamps en UTC, logs por fuente.

## 11. Fases
| Fase | Contenido | Estado |
|---|---|---|
| v0 | Solo NVDA: Finnhub (precio, noticias, earnings), EDGAR, calendario macro local, terminal | **Hecha** |
| v1 | Resumen con LLM, con citas y clasificación de eventos | Pendiente |
| v2 | Multi-activo, correlacionados, filtros por eventos | Pendiente |
| v3 | Conexión con el backtest | Pendiente |

## 12. Criterios de aceptación de v0 (cumplidos con respuestas simuladas)
- Elegir NVDA muestra una ficha completa.
- Un 8-K nuevo aparece en la ficha en pocos minutos.
- Apagar una fuente no rompe el módulo.
- Todo ítem muestra fuente y hora.

## 13. Decisiones tomadas (defaults validados)
Interfaz de terminal primero · resumen con LLM local en v1 · solo planes gratuitos en v0 · solo NVDA al inicio · noticias en inglés en v0.

## 14. Notas de implementación v0 (diferencias con el texto original)
- El calendario macro es un archivo JSON cargado a mano (el calendario económico no está en el plan gratuito de Finnhub).
- El precio llega por consultas periódicas, no por streaming.
- El calendario de earnings del plan gratuito cubre aproximadamente el próximo mes.

## Historial de versiones

| Versión | Fecha | Cambio |
|---|---|---|
| 1.0 | 2026-12-13 | Spec validada con los defaults propuestos; implementada la fase v0 |
