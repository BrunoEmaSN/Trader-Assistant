# Especificaciones

Acá viven las especificaciones del proyecto, una por archivo. Se escriben **antes** del código, se validan y recién después se implementan.

## Índice

| # | Especificación | Versión | Estado | Implementación |
|---|---|---|---|---|
| 01 | [Módulo de contexto de mercado](01-modulo-contexto-mercado.md) | 1.0 | Validada | v0 hecha (`trader/context`) |
| 02 | [Programa de terminal `trader`](02-programa-terminal.md) | 1.0 | Validada | v0 hecha (`trader/`) |
| 03 | [Ejecución de órdenes (IBKR y Binance)](03-ejecucion-ordenes.md) | 1.1 | En validación | Sin implementar |
| — | [Plantilla](_plantilla.md) | — | — | — |

## Convenciones

- **Versionado `MAYOR.MENOR`.** Un cambio que quita o reemplaza algo (una plataforma, una decisión) sube el número mayor; un ajuste o una aclaración sube el menor. Cada archivo lleva su **historial de versiones**.
- **Estados:** Borrador → En validación → Validada → Implementada (por fase).
- **Fases (`v0`, `v1`, …)** son entregas de código; **la versión de la spec** es el texto. No son lo mismo.
- Las decisiones descartadas se anotan en el historial de la spec, con el motivo, para no volver a discutirlas sin información nueva.
- Los datos de servicios externos (planes, límites, puertos) se revisaron en **diciembre de 2026** y deben reconfirmarse antes de implementar.

## Historial global

| Fecha | Cambio |
|---|---|
| 2026-12-13 | Se crea la carpeta con las specs 01, 02 y 03 |
| 2026-12-13 | Spec 03 pasa a v1.1: se quita Bull Market |
