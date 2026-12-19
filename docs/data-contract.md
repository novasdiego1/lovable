# Contrato de datos

## `forecasts.csv`

Columnas: `target_date`, `issued_at`, `model`, `member`, `daily_max_c`.
`issued_at` debe ser ISO-8601 con zona. El backtest rechaza emisiones posteriores al cutoff.

## `markets.csv`

Una fila por contrato/binario: `date`, `market_id`, `token_id`, `bucket`, `lower_c`, `upper_c`,
`lower_inclusive`, `upper_inclusive`, `resolved`, `outcome` y `question`. Los límites vacíos representan
colas abiertas. `outcome` debe ser exactamente 0 o 1 y solo se acepta si `resolved=true`.

Para Madrid, `daily_max_c` se transforma al entero contractual antes de comprobar el bucket mediante
`floor(daily_max_c + 0.5)`. Esto reproduce tanto `16.5 → 17` como `-8.5 → -8`.

## `prices.csv`

Columnas: `token_id`, `timestamp`, `price`. Para cada cutoff se usa el último precio real anterior o
igual al cutoff. No se interpola.

## Resultados

- `trades.csv`: paper trades y P&L, una fila por contrato seleccionado.
- `metrics.csv`: métricas por umbral.
- `daily.csv`: equity y drawdown por día y umbral.
- `prospective_ensembles.csv`: captura ECMWF/GFS del día siguiente en la ejecución actual.
- `ensemble_history.csv`: vintages acumulados de ensembles, deduplicados por fecha objetivo,
  emisión, modelo y miembro. `lead_hours` mide las horas restantes hasta las 00:00 locales del día
  objetivo en Madrid.
- `price_snapshot_history.csv`: snapshots acumulados de precios por fecha objetivo, instante de
  captura y token. `observed_at` conserva el instante real devuelto por Polymarket.
- `metrics.csv`: incluye intervalos bootstrap al 95% para ROI, Brier Score y Log Loss, el mínimo de
  operaciones y un veredicto que permanece en `insufficient_sample` hasta alcanzar 30 operaciones.
- `summary.json`: estado, cobertura, configuración y métricas.
- `data_quality.json`: filas rechazadas y motivos.

El workflow descarga el último artefacto exitoso de `main` antes de ejecutar y vuelve a publicar el
histórico consolidado. Si no existe un artefacto anterior, comienza un histórico nuevo sin rellenar
las observaciones ausentes.

