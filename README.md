# WeatherQuant

WeatherQuant es un laboratorio **solo de investigación** para comprobar si existe una ventaja
estadística en los mercados diarios de temperatura de Polymarket. La primera estación es
Madrid-Barajas (`LEMD`, 40.4722, -3.5608, `Europe/Madrid`).

No contiene código para firmar, financiar wallets ni enviar órdenes. Solo consume APIs públicas,
produce señales hipotéticas y calcula resultados de paper trading.

## Qué integra

- Pronósticos ECMWF IFS y GFS a lead-times fijos mediante Open-Meteo Previous Runs API.
- Miembros de ensembles ECMWF IFS ENS y GFS ENS mediante Open-Meteo Ensemble API para captura
  prospectiva; nunca se sustituyen retroactivamente datos que no existan.
- Mercados cerrados/resueltos mediante Gamma API y precios históricos por token mediante Polymarket
  Data API v2.
- Observaciones meteorológicas de Madrid-Barajas mediante Open-Meteo Historical Weather API como
  control de calidad. La resolución de Polymarket sigue siendo la verdad contractual.
- Backtest walk-forward de 45 días, sin look-ahead, con umbrales de 5, 10 y 15 puntos porcentuales.
- ROI, drawdown máximo, Brier Score, Log Loss, bootstrap al 95%, slippage y costes.

## Ejecución

```bash
python -m venv .venv
. .venv/bin/activate
pip install -e '.[dev]'
weatherquant run --days 45 --output results
pytest
```

La ejecución online descarga únicamente registros observables. Si una serie o mercado no está
disponible, `summary.json` termina con `status: "insufficient_data"` y detalla los rechazos; no se
imputa ni inventa ningún histórico. También captura los miembros ECMWF/GFS y los precios de todos
los buckets disponibles para el día siguiente. Cada workflow recupera el último artefacto exitoso,
deduplica las observaciones y publica `ensemble_history.csv` y `price_snapshot_history.csv`. Así se
forma un archivo de vintages utilizable en futuras validaciones sin conceder permisos de escritura
al workflow. Los artefactos consolidados se conservan durante 90 días.

El workflow captura datos cada seis horas (`00:17`, `06:17`, `12:17` y `18:17` UTC) y registra
`lead_hours` contra el inicio del día objetivo en Madrid. WeatherQuant exige un mínimo de 30
operaciones antes de clasificar el resultado como ventaja positiva o negativa; por debajo de ese
umbral informa `insufficient_sample`, aunque el ROI observado sea extremo.

También se puede ejecutar reproduciblemente con CSV propios obtenidos de las APIs:

```bash
weatherquant backtest \
  --forecasts data/forecasts.csv \
  --markets data/markets.csv \
  --prices data/prices.csv \
  --output results
```

Los esquemas están documentados en [`docs/data-contract.md`](docs/data-contract.md). Los tiempos
son UTC; las temperaturas, °C; las probabilidades y precios, números en `[0, 1]`.

## Metodología

En cada fecha, el calibrador solo ve fechas anteriores. Ajusta por modelo un sesgo móvil con el
error de días ya resueltos y genera una distribución empírica de máximas diarias. Antes de asignar
un pronóstico a su bucket, aplica la regla contractual de Madrid: redondeo al entero más cercano,
con los valores terminados exactamente en `.5` hacia el entero superior, también para negativos.
La probabilidad de cada bucket se compara con el último precio observado antes del cutoff. Se compra una unidad
hipotética si `p_modelo - p_mercado` supera el umbral. El P&L descuenta slippage y coste proporcional
configurables. Todas las selecciones del mismo día comparten un presupuesto unitario para evitar
contar capital varias veces.

Los resultados no prueban causalidad ni garantizan rendimiento futuro. Un periodo de 45 días es
exploratorio y debe interpretarse junto con el número de mercados válidos y la cobertura de datos.

## Automatización

`.github/workflows/weatherquant.yml` ejecuta lint y tests, lanza la recopilación/backtest read-only y
publica `results/*.csv` y `results/*.json` como artefacto. El job no usa secretos, wallets ni permisos
de escritura.

## Seguridad del repositorio

El repositorio puede permanecer público sin que terceros puedan modificarlo: por defecto solo quien
tenga permisos de escritura puede publicar. Además, se recomienda proteger `main` con PR obligatorio,
checks obligatorios, historial lineal, bloqueo de force-push y borrado, y aplicación incluso a
administradores. Véase [`docs/repository-security.md`](docs/repository-security.md).

