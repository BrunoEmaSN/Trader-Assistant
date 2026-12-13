# Spec 03 — Ejecución de órdenes (Interactive Brokers y Binance)

| | |
|---|---|
| **Versión** | 1.1 |
| **Estado** | En validación |
| **Fecha** | 2026-12-13 |
| **Depende de** | Spec 02 (`trader`), módulo de salidas (`trader/exits.py`) |
| **Código** | `trader/execution/` (sin implementar) |

> Esta spec involucra dinero real. Todo lo que no se pueda verificar con las plataformas queda marcado como "a verificar". No es asesoramiento financiero, legal ni impositivo.

## 1. Objetivo
Que el programa envíe y gestione órdenes en **Interactive Brokers (IBKR)** y **Binance**, con **perfil de prueba y perfil real** en cada una, usando el plan de salidas existente (entrada, stop, objetivos 50/25/25, trailing).

## 2. Alcance y fuera de alcance
**Dentro:** IBKR (acciones, empezando por NVDA) y Binance spot; cuentas de prueba y reales; motor de riesgo; auditoría.
**Fuera:** retiros y transferencias · futuros, margen y apalancamiento (en v1) · opciones · automatizar webs de brokers por scraping o simulación de navegador · cualquier ejecución que no pase por el motor de riesgo.

## 3. Perfiles de cuenta
Cada combinación plataforma/modo es un perfil con credenciales propias. Nunca se mezclan claves de prueba y reales.

```toml
[execution]
active_profile = "ibkr_paper"        # por defecto SIEMPRE un perfil de prueba
live_requires_confirmation = true

[profiles.ibkr_paper]   broker = "ibkr"    mode = "paper"  port = 4002  client_id = 11
[profiles.ibkr_live]    broker = "ibkr"    mode = "live"   port = 4001  client_id = 12
[profiles.binance_test] broker = "binance" mode = "paper"
[profiles.binance_live] broker = "binance" mode = "live"
```
Los secretos van en `.env` con nombres distintos por perfil (`BINANCE_TEST_KEY`, `BINANCE_LIVE_KEY`, …).

## 4. Interfaz común
Cada plataforma es un adaptador con las mismas operaciones: conectar, cuentas, posiciones, saldo, enviar/modificar/cancelar órdenes y un flujo de eventos de ejecución. Cada adaptador declara sus **capacidades**:

| | IBKR | Binance spot |
|---|---|---|
| Stop nativo | sí | sí |
| Bracket / OCO | bracket | OCO y OTOCO |
| Mercado / límite | sí | sí |
| Filtros de instrumento (tick, mínimo) | por contrato | por símbolo: validar antes de enviar |

## 5. Del plan de salidas a órdenes
Un `TradePlan` (entrada, stop, objetivos, trailing) se traduce según las capacidades:
- **Nativo:** en IBKR un bracket; en Binance un OTOCO (la orden de entrada dispara un OCO de objetivo más stop). El stop sigue activo en el broker aunque el programa se caiga.
- **Emulado:** el trailing con EMA siempre lo gestiona el programa, por lo que requiere que esté corriendo. Los parciales posteriores al primero se reenvían al ejecutarse el anterior.
- **Regla de seguridad:** en un perfil real no se abre una posición sin un stop vivo en el broker.

## 6. Ciclo de vida de una orden
Propuesta → validada por riesgo → confirmada → enviada → parcial / completa / rechazada / cancelada.
- ID propio por orden (idempotencia: un reintento no duplica).
- **Reconciliación al iniciar:** posiciones y órdenes abiertas reales contra lo que cree la base local. Si no coinciden, no se opera hasta resolverlo.
- Contempla fills parciales, desconexiones y rechazos (saldo, símbolo, filtros de precio y cantidad).

## 7. Rieles de seguridad (motor de riesgo)
Todo pasa por el mismo motor, sin excepciones:
- **Perfil de prueba por defecto.** Usar uno real exige elegirlo explícitamente y escribir su nombre como confirmación.
- **Confirmación humana en cada orden real** (`auto = false` por defecto).
- **Límites configurables, definidos por el usuario:** riesgo máximo por operación, pérdida máxima diaria, tamaño máximo de posición, máximo de órdenes por día, lista de símbolos permitidos y horario permitido.
- **Interruptor de emergencia:** `trader halt` cancela órdenes abiertas y bloquea nuevas; `trader resume` lo levanta.
- **Dry-run:** `order preview` muestra qué enviaría sin enviar.
- Un futuro agente LLM nunca habla directo con un adaptador: solo propone planes que pasan por este motor.

## 8. Seguridad de credenciales
- **Binance real:** clave solo con trading de spot, **sin retiros, sin transferencias, sin margen ni futuros, con restricción por IP**. El programa se niega a operar si detecta permisos peligrosos. En la red de pruebas no hay permisos granulares ni restricción de IP.
- **IBKR:** API solo en localhost; un `client_id` distinto por proceso; "Read-Only API" desactivado solo en el perfil que opera.
- Los logs nunca incluyen secretos. Auditoría en SQLite de solo agregado: órdenes, fills y eventos.

## 9. Comandos
`trader broker status | doctor` · `trader positions` · `trader order preview | place | cancel | list` · `trader halt | resume`.
`doctor` verifica conexión, permisos, reloj, saldo y que el perfil sea el esperado.

## 10. Particularidades por plataforma

**Interactive Brokers**
- No hay API REST propia para este uso: se opera mediante un socket local contra **TWS o IB Gateway, que deben estar abiertos y logueados** mientras el programa corre.
- Puertos por defecto (a verificar en tu instalación): TWS 7496 real / 7497 prueba; Gateway 4001 real / 4002 prueba.
- TWS arranca con "Read-Only API" activado, lo que bloquea todas las órdenes: hay que desactivarlo a propósito.
- La cuenta de prueba tiene su propio login; sus datos de mercado dependen de las suscripciones de la cuenta real, si se comparten.
- Biblioteca candidata: `ib_async`. Contrato de NVDA: acción, ruteo SMART, USD.
- A verificar: reinicios y reautenticaciones periódicas de TWS/Gateway; el programa debe tolerar desconexiones y reconciliar al reconectar.

**Binance (spot)**
- Red de pruebas en `testnet.binance.vision`: las claves se generan entrando con GitHub, con fondos ficticios de prueba. Son independientes de las claves reales.
- Una clave nueva no puede operar por defecto: hay que habilitar trading en la gestión de API.
- Soporta OCO, OTO y OTOCO.
- Los límites de pedidos son por IP, no por clave; exceder los límites termina en bloqueos temporales que escalan.
- A verificar: disponibilidad del servicio y términos según tu residencia.
- Activos cripto: el módulo de contexto hoy solo cubre NVDA, así que se operarían sin ficha de contexto.

## 11. Paper no es real
Los entornos de prueba simulan: fills ideales, sin colas ni deslizamiento reales, y la red de pruebas de Binance tiene precios y liquidez propios. Un buen resultado en paper no garantiza nada. El pase a real exige un **checklist**: `doctor` sin errores, reconciliación limpia durante un período definido en paper y capital inicial mínimo. Se hace de a un broker por vez.

## 12. Pruebas
Un broker simulado en memoria y los mismos tests de contrato para cada adaptador. Tests del motor de riesgo (cada límite bloquea lo que debe). Integración opcional contra paper y testnet; **nunca contra cuentas reales en CI**.

## 13. Fases
| Fase | Contenido | Estado |
|---|---|---|
| v0 | Modelo de órdenes, motor de riesgo, broker simulado, `order preview`; sin red | Pendiente |
| v1 | IBKR con cuenta de prueba | Pendiente |
| v2 | Binance testnet | Pendiente |
| v3 | Perfiles reales, un broker por vez, con límites mínimos | Pendiente |
| v4 | Integración con `watch` y con el agente LLM | Pendiente |

## 14. Criterios de aceptación de v0
- Ninguna orden supera los límites, y cada límite tiene un test.
- Sin perfil elegido se usa uno de prueba; uno real exige confirmación escrita.
- `halt` bloquea cualquier envío.
- Con el broker simulado, un plan 50/25/25 genera las órdenes esperadas.

## 15. Decisiones a validar (con propuesta por defecto)
- **Orden de integración:** IBKR → Binance.
- **Real con confirmación humana** en cada orden; el modo automático queda para después de un período largo en paper.
- **Binance solo spot.**
- **Stop nativo obligatorio** en perfiles reales.
- **Dimensionamiento por riesgo:** la cantidad se calcula a partir de cuánto se está dispuesto a perder por operación (en R) y la distancia al stop.

## 16. Referencias (consultadas en diciembre de 2026)
- IBKR: documentación de `ib_async` (pypi.org/project/ib-async), adaptador de NautilusTrader para IBKR (nautilustrader.io/docs/latest/integrations/interactive_brokers/) y guía de cuentas paper (fintegrationfs.com/post/ibkr-paper-trading-api).
- Binance: documentación de la API spot y su testnet (developers.binance.com/en/docs/products/spot/testnet/rest-api; github.com/binance/binance-spot-api-docs).

## Historial de versiones

| Versión | Fecha | Cambio |
|---|---|---|
| 1.0 | 2026-12-13 | Borrador inicial con tres plataformas: IBKR, Binance y Bull Market |
| 1.1 | 2026-12-13 | **Se quita Bull Market.** Motivo: no se encontró una API oficial y fiable para clientes minoristas; las alternativas halladas eran librerías de terceros que inician sesión en la web o automatizan el navegador, frágiles y probablemente contrarias a los términos del broker. Se podría reconsiderar si el broker confirma por escrito acceso oficial a una API de órdenes. Se renumeran las fases |
