# Market Scanner On Demand

En Actions → Market Scanner On Demand → Run workflow elige scalp, swing o ambos.
También puedes usar la CLI desde la raíz del repositorio.

```sh
gh workflow run market-scanner.yml -f mode=ambos
gh run list --workflow market-scanner.yml --limit 3
gh run view RUN_ID --log | grep MARKET_SCAN_SUMMARY
gh run download RUN_ID -n market-scan -D scan-RUN_ID
```

El artifact market-scan dura siete días. Para analizarlo con ChatGPT, adjunta market-scan.json o proporciona acceso al run. Pide que compare hasta tres activos distintos según evidencias, contexto semanal, liquidez, costes y vigencia. Comprueba de nuevo las edades al leerlo. Si han pasado más de 60 segundos desde el precio o el libro, repite el escaneo antes de usarlo para scalp.

## Ejecución local

Con Python 3.12 en un entorno virtual, desde la raíz, instala requests y ejecuta las pruebas sin red o la consulta real.

```sh
python -m pip install requests==2.32.5
python -m unittest discover -s market_scanner -v
python -m market_scanner --mode ambos
```

Solo consultas GET públicas. Sin claves de exchange ni órdenes. Hasta doce trabajadores con sesiones por hilo, espaciado por proveedor y reintentos limitados para problemas de transporte y servidor.

## Interpretación

- summary registra cobertura, tiempos, errores y hasta tres candidatos por horizonte. candidates conserva el ranking completo. errors detalla fallos parciales. Un run verde puede tener huecos. Una ejecución sin velas o sin precios utilizables para scalp cuando se solicita devuelve error y conserva el JSON.
- assets agrupa los 15 activos fijos y hasta 35 adicionales por volumen cotizado en USDT en 24 h. Se excluyen monedas estables y fiat conocidas. Se prioriza Binance Spot, Binance USDⓈ-M, Bybit lineal y OKX Spot en ese orden. markets contiene las observaciones iniciales. derivatives prioriza perpetuos Binance, Bybit y OKX. Funding es una fracción por intervalo del contrato y oi conserva unidades nativas. Verifica symbol para múltiplos como 1000PEPE.
- Tiempos Unix en ms UTC. quote incluye último precio, libro de diez niveles [precio, cantidad] y edad en segundos del dato más antiguo entre ticker y libro. Binance Spot carece de timestamp de profundidad y usa el inicio local de consulta. El timestamp del ticker mide la actualización de la instantánea y puede diferir del último cruce.
- frames contiene hasta 150 velas cerradas [apertura_ms, O, H, L, C, volumen nativo] por serie. Con menos de 51 velas continuas se conserva la serie con indicadores nulos. El ranking usa primero Binance Spot (con perpetuo cripto si hay catálogo USDⓈ-M), después OKX Spot y por último derivados si faltan mercados. RSI, ATR y ADX usan Wilder 14, MACD usa 12/26/9, RVOL compara el volumen con la media de las 20 velas anteriores. rs_btc20 divide el factor de retorno de 20 periodos por el de BTC y resta uno cuando los cierres coinciden.
- Soporte y resistencia usan los 20 extremos anteriores. Se busca cierre de ruptura, barrido con recuperación, retesteo de la ruptura previa o retroceso a EMA20. BOS y CHOCH usan cruces de pivotes confirmados por dos barras a cada lado, a favor o en contra de la estructura previa.
- Scalp usa señal 5m y contexto 15m/1h. Swing usa 1h y 4h/1d, con edad máxima de 300 s. Al menos un contexto debe acompañar según EMA20 frente a SMA50. Cada confirmación suma dos puntos y cada evento, ADX ≥ 20, RVOL > 1 y fortaleza relativa favorable suman uno cada uno.
- Entrada al ask para LONG o bid para SHORT hasta un ATR del cierre. SL tras el extremo de la vela más 0,2 ATR, a distancia mínima de un ATR. Objetivos a 1, 2 y 3 veces el riesgo. El ratio neto descuenta 12 puntos básicos por lado (supuesto de comisión y deslizamiento) del beneficio y los añade a la pérdida. Se exige TP2 neto ≥ 1. Funding futuro y coste de préstamo no incluidos. Las señales SHORT sobre spot describen dirección, sin asumir disponibilidad de préstamo. Los niveles son hipótesis sin garantía de ejecución o rentabilidad.
