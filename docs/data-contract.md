# Contrato de datos

## `forecasts.csv`

Columnas: `target_date`, `issued_at`, `model`, `member`, `daily_max_c`.
`issued_at` debe ser ISO-8601 con zona. El backtest rechaza emisiones posteriores al cutoff.

## `markets.csv`

Una fila por contrato/binario: `date`, `market_id`, `token_id`, `bucket`, `lower_c`, `upper_c`,
`lower_inclusive`, `upper_inclusive`, `resolved`, `outcome` y `question`. Los límites vacíos representan
colas abiertas. `outcome` debe ser exactamente 0 o 1 y solo se acepta si `resolved=true`.

## `prices.csv`

Columnas: `token_id`, `timestamp`, `price`. Para cada cutoff se usa el último precio real anterior o
igual al cutoff. No se interpola.

## Resultados

- `trades.csv`: paper trades y P&L, una fila por contrato seleccionado.
- `metrics.csv`: métricas por umbral.
- `daily.csv`: equity y drawdown por día y umbral.
- `summary.json`: estado, cobertura, configuración y métricas.
- `data_quality.json`: filas rechazadas y motivos.

