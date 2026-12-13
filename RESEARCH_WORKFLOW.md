# Night Desk — flujo de investigación reproducible

Este ejercicio reconstruye dos anuncios de NVIDIA. El resultado final es una
comparación que cualquier analista puede abrir, volver a calcular y discutir
con las mismas fuentes. Cada paso incluye qué evidencia se conserva y qué
conclusión permite.

## Prueba de uso con un segundo analista

Usa la [rama de revisión](https://github.com/aleksarriola-max/night-desk/tree/codex/nvidia-earnings-replay)
y guarda el SHA del checkout que usará el participante.
Para reconstruirla en una carpeta vacía, instala `requirements.txt` y
ejecuta `python scripts/build_replays.py out/review-test --local --with-pinned-seals`.
La prueba usa el brief de un turno aislado y el informe generado desde
esa revisión. Conserva el ancho de pantalla y el método de navegación
empleados para poder repetir la sesión en condiciones comparables.

| Tarea para el participante | Punto de partida | Resultado que debe anotar |
| --- | --- | --- |
| Averigua si Night Desk publicó el turno retenido y qué datos quedaron incompletos. Abre la última publicación desde ese brief. | `withheld/site/index.html` del [artefacto de Archil](https://github.com/aleksarriola-max/night-desk/actions/runs/49078276865/artifacts/16660907089) | Decisión, fuente afectada, empresas y título del brief anterior. |
| Comprueba con las fuentes cómo cambió la expectativa de NVIDIA para FY2028 y mide la reacción bursátil relativa. | `out/review-test/review.html` | Las dos cifras, sus páginas y el retorno relativo con su unidad. |
| Reconstruye qué podía afirmar Night Desk antes del resultado de Micron y qué rango omitió. | `out/review-test/review.html` | Referencia de EPS, hora de corte de cada sello, hora de observación en Archil, fecha límite, umbrales, muestras y rangos. |

Lee una tarea a la vez y guarda la clave para el final. Anota por tarea
el tiempo transcurrido, la primera ruta elegida, el punto donde pidió
ayuda, las fuentes que abrió y la respuesta que entregó. Marca si la
completó, si necesitó ayuda o si quedó sin resolver. Repite la misma
tarea tras corregir el punto de fricción y registra el cambio observado.

| Tarea | Ancho y método de navegación | Tiempo | Primera ruta | Ayuda solicitada | Fuentes abiertas | Respuesta y estado |
| --- | --- | --- | --- | --- | --- | --- |
| Publicación retenida | | | | | | |
| Llamadas y mercado de NVIDIA | | | | | | |
| Sellos de Micron | | | | | | |

<details>
<summary>Clave para la persona que observa</summary>

- **Turno retenido.** La actualización de resultados quedó incompleta
  para AMD y Broadcom. El aviso indica que se retuvo la publicación.
  **Last brief with changes** abre la vista archivada. Verifica su nombre
  contra el enlace del brief usado en esa sesión.
- **NVIDIA.** La expectativa de crecimiento de ingresos de FY2028 pasó
  de 70 % en la página 7 de la llamada anterior a 75 % en la página 8
  de Q3. El retorno de NVDA fue −2,89 % y el Nasdaq Composite avanzó
  0,42 % en la misma ventana regular. La diferencia fue −3,31 puntos
  porcentuales.
- **Micron.** La referencia era USD 38,15 por acción de EPS diluido
  ajustado. Ambos cortes fueron el 12 de diciembre de 2026 alrededor
  de las 15:04:53 UTC. Archil observó cada sello unos 0,18 segundos
  después de su corte. La fecha límite era el 17 de diciembre a las
  16:00 ET. Para superar la referencia, había 11 casos comparables y un rango
  relativo de −5,46 a +11,38 puntos porcentuales. Para superar la
  referencia por al menos 10 %, había 6 casos y el rango quedó sin
  estimar. Ambos recibos preceden al anuncio.

</details>

## 1. Reconstruir el conocimiento disponible

Instala las dependencias con `python -m pip install -r requirements.txt`.
Ejecuta los comandos desde la raíz del repositorio.

```bash
python -m nightdesk.cli replay examples/nvda-fy27q3.json --as-of 2026-11-17T16:00:00-05:00
python -m nightdesk.cli replay examples/nvda-fy27q3.json --as-of 2026-11-17T16:20:51-05:00
```

En el primer archivo identifica el dato de Argus, su hora de disponibilidad
y su base de EPS. En el segundo, identifica por separado los dos EPS
publicados. El dato ajustado se compara con la estimación ajustada. La
referencia de Argus es el trabajo de un analista.

**Comprobación.** El primer corte contiene la guía de ingresos y el EPS
ajustado de referencia. Excluye el EPS del trimestre, el cierre siguiente
y la revisión de la llamada de Q3.

## 2. Comparar el resultado operativo con la reacción de mercado

```bash
python -m nightdesk.cli replay examples/nvda-fy27q1.json --site out/workflow/q1
python -m nightdesk.cli replay examples/nvda-fy27q2.json --site out/workflow/q2
python -m nightdesk.cli replay examples/nvda-fy27q3.json --site out/workflow/q3 --scenario-history examples/nvda-fy27q1.json examples/nvda-fy27q2.json
python -m nightdesk.cli replay examples/nvda-fy27q2.json --verify out/workflow/q2/replay.json
python -m nightdesk.cli replay examples/nvda-fy27q3.json --verify out/workflow/q3/replay.json
python -m nightdesk.cli compare-replays out/workflow/q1/replay.json out/workflow/q2/replay.json out/workflow/q3/replay.json --output out/workflow/compare.html
```

Abre `out/workflow/compare.html`. El caso compara el resultado de ingresos
con el punto medio de la guía previa. El retorno observado usa los dos
cierres regulares del evento. El retorno relativo resta el movimiento del
Nasdaq Composite durante la misma ventana.

| Caso | Ingresos frente al punto medio | Retorno de NVDA | Retorno relativo |
| --- | ---: | ---: | ---: |
| Q1 FY2027 | +4.62% | −1.77% | −1.86 pp |
| Q2 FY2027 | +5.71% | +8.74% | +7.16 pp |
| Q3 FY2027 | +7.22% | −2.89% | −3.31 pp |

La reacción del mercado puede incorporar noticias adicionales. Los tres
eventos describen un contraste observado y no alcanzan para calibrar una
regla de predicción.

## 3. Auditar una tesis

En el replay de Q3 abre **Call review** y las dos citas de crecimiento.
La llamada anterior expone aproximadamente 70% y Q3 revisa la expectativa a
75%. Cada cita conserva página, hora y huellas de extracción. En
**Analyst notes**, revisa el contrapunto de margen y la condición que
cambiaría la tesis. En **Research checkpoints**, abre **Rule definitions**
para leer las condiciones y **Evaluated checkpoints and evidence** para
ver los resultados. El verificador reconstruye los umbrales y estados
con los replays incluidos y exige los dos archivos. Las fechas de la
sección corresponden a la disponibilidad de los datos de referencia.
Los sellos de escenarios previos al anuncio se comprueban aparte, con
sus recibos.

Para contrastar una cifra con el documento primario, usa el
`sec-exhibit-receipt.json` del artefacto de CI. Se generó extrayendo los
ingresos, el EPS GAAP y el EPS ajustado del anexo oficial y comparándolos
con los casos de Q1, Q2 y Q3. El recibo de transcripción confirma el pasaje en la página
citada; la interpretación sigue siendo un juicio del analista. En Q1, abre
**Call review** para verificar los USD 38 mil millones de hyperscale. El corte
de esa etapa usa la fecha de modificación que devuelve el CDN para el PDF
corregido, como referencia para esa versión del archivo.

## 4. Evaluar si hay evidencia para un escenario

```bash
python -m nightdesk.cli return-scenarios examples/nvda-fy27q3.json examples/nvda-fy27q1.json examples/nvda-fy27q2.json
python -m nightdesk.cli return-study examples/nvda-fy27q1.json examples/nvda-fy27q2.json examples/nvda-fy27q3.json
```

**Comprobación.** El escenario de Q3 tiene dos comparables elegibles, Q1 y Q2, porque los tres casos tienen
consenso previo publicado por Newsquawk. La evaluación todavía tiene cero
eventos puntuables en común. Para ampliar el estudio,
incorpora eventos con la misma base y política de ajuste de EPS, método de estimación y ventana,
con marca de disponibilidad y ambos cierres del mercado. Evalúa en orden
cronológico y compara los rangos en los mismos eventos antes de informar
un resultado predictivo.

El estudio informa cuántos eventos tuvieron un rango disponible para cada método en `available_folds`.
La comparación usa los eventos donde ambos métodos producen un rango. En
`mean_interval_score_pp`, un valor menor indica mejor desempeño. Para el
intervalo central del 50%, la métrica suma al ancho cuatro veces la
distancia al límite más cercano cuando el retorno queda fuera.
[Referencia metodológica](https://sites.stat.washington.edu/raftery/Research/PDF/Gneiting2007jasa.pdf#page=13)

### Auditar una abstención con el estudio completo

```bash
python scripts/build_replays.py out/workflow/study --local --with-pinned-seals
```

1. Abre `out/workflow/study/review.html` y busca **Events without both paired
   scores**. En **AVGO Q2 FY2026**, el retorno observado fue −12,59 % y el
   retorno relativo fue −12,50 puntos porcentuales. Ambos rangos quedaron
   sin estimar. El historial del emisor tenía cinco resultados comparables
   y todos habían superado su referencia de EPS. El mínimo era ocho.
2. Abre **Evidence at cutoff** en esa fila. El corte del 3 de junio de 2026
   a las 16:00 ET permite identificar los cinco casos desde Q1 FY2025
   hasta Q1 FY2026. Abre uno para comprobar la base del EPS, la fuente de
   referencia y los dos cierres. Los conteos de exclusión consideran
   candidatos de todo el estudio y agrupan motivos como política de
   ajustes distinta o un resultado aún desconocido al corte.
3. En la tabla de eventos puntuados, busca **AMD Q2 FY2026**. El retorno de
   la acción de −7,044 % quedó dentro del rango histórico del emisor y por
   debajo del límite inferior de −7,042 % del rango condicionado. El
   informe muestra tres decimales en esa fila para que la diferencia
   se pueda comprobar. Abre **Prior events used** y rastrea el primer
   trimestre de AMD de 2024 hasta su consenso, comunicado y cierres.
4. Contrasta las dos filas con `return-study.json`. En cada evento,
   `training_inputs` identifica por SHA-256 los resultados usados en el
   historial. `excluded_candidate_counts` registra el descarte y
   `realized_scenario` indica la categoría conocida al publicarse el EPS.
   Usa `replay-cases.json` para resolver cada huella a su replay.

En **Compare earnings replays**, combina **Issuer**, **Release year** y
**Fiscal quarter**. Por ejemplo, AMD Q4 FY2023 se publicó en 2024. La URL
conserva los filtros y **Export matching EPS events (CSV)** exporta las
filas de EPS visibles, con los cuatro cierres, el retorno del índice y los
enlaces y localizadores de las cotizaciones. Combina **Stock move** y
**Relative move** para aislar casos que subieron pero quedaron por debajo
del Nasdaq Composite. La gráfica relativa y el CSV usan la misma selección.

En **Scenario evaluation**, descarga **Download the EPS and market
event rows (CSV)** para revisar los casos elegibles en una hoja de
cálculo. Cada fila conserva la base y fuente de referencia de EPS,
las horas y valores de los dos cierres de cada serie, el factor por
desdoblamiento aplicado a la acción, los tres retornos con su precisión
original y la ruta del replay. También exporta las URLs y localizadores
de las seis observaciones y las horas de disponibilidad de ambos EPS. La columna `eps_surprise_pct` queda
vacía cuando la referencia es cero o negativa. El verificador vuelve
a generar el CSV a partir de los replays incluidos.

Abre **Observed moves by issuer** para revisar los conteos por empresa. En
la revisión de 53 casos hubo 47 eventos que superaron su referencia de EPS.
La acción cayó en 5 de 10 casos de AMD, 4 de 8 de Broadcom, 10 de 17 de Micron
y 8 de 12 de NVIDIA. Los cinco eventos en línea o por debajo provienen de
AMD y Micron. Los conteos describen los eventos observados y conservan la
ventana de cierre regular de cada caso.

**Resultado medido.** En la revisión de 52 casos había 51 eventos
elegibles. Se puntuaron ambos métodos en 11 eventos, nueve de Micron, uno
de AMD y uno de NVIDIA. En esos 11, el rango condicionado cubrió 4
retornos de la acción y el historial del emisor cubrió 5. Ambos
cubrieron 5 retornos relativos. Una abstención y un fallo de cobertura
responden a preguntas distintas. La abstención de Broadcom identifica un
déficit de evidencia al corte. El fallo de AMD mide un rango que sí
pudo construirse y evaluarse. [Revisión reproducible](https://github.com/aleksarriola-max/night-desk/tree/1ac3dae523eb34cf624566cdcc8073ae073d5575) · [Verificación en Archil](https://github.com/aleksarriola-max/night-desk/actions/runs/49072570399)

### Revisar una perspectiva anual de AMD

En el paquete de revisión, abre **Trace AMD’s 2024 GPU outlook** para recorrer
las cuatro perspectivas y el cierre anual, con un enlace a cada observación.

En Q4 FY2023, AMD elevó a más de USD 3.5 mil millones su perspectiva de
ingresos de GPU para centros de datos en 2024. En Q1 FY2024 elevó esa
perspectiva a más de USD 4 mil millones. En julio la llevó a más de USD 4.5
mil millones y en octubre a más de USD 5 mil millones. En el cierre de Q4 FY2024,
la empresa declaró más de USD 5 mil millones de ingresos de IA para centros
de datos. Los replays conservan la definición y el límite inferior de cada
cifra. La comparación es una lectura retrospectiva de las llamadas. Usa
las páginas del emisor para comprobar el alcance de cada término. El anexo
de cierre anual aporta una medida de producto más cercana a la perspectiva:
AMD declaró más de USD 5 mil millones de ingresos de aceleradores Instinct.
El anexo y la llamada sustentan límites inferiores, por lo que el caso
no calcula una sorpresa porcentual entre ambas cifras.
[Perspectiva de Q4 FY2023](https://d1io3yog0oux5.cloudfront.net/_a1f509c1e220d5c28f1d2dcf24bab29b/amd/db/841/8897/webcast_transcript/AMD+4Q23call.pdf#page=3) ·
[Revisión de Q1 FY2024](https://d1io3yog0oux5.cloudfront.net/_a1f509c1e220d5c28f1d2dcf24bab29b/amd/db/841/8898/webcast_transcript/AMD+1Q24call.pdf#page=3) ·
[Revisión de Q2 FY2024](https://d1io3yog0oux5.cloudfront.net/_a1f509c1e220d5c28f1d2dcf24bab29b/amd/db/841/8899/webcast_transcript/AMD+2Q24call.pdf#page=3) ·
[Revisión de Q3 FY2024](https://d1io3yog0oux5.cloudfront.net/_a1f509c1e220d5c28f1d2dcf24bab29b/amd/db/841/8900/webcast_transcript/AMD+3Q24call.pdf#page=4) ·
[Resultado de Q4 FY2024](https://d1io3yog0oux5.cloudfront.net/_a1f509c1e220d5c28f1d2dcf24bab29b/amd/db/841/9090/webcast_transcript/2025-02-04+AMD+4Q+Earnings+call.pdf#page=2) ·
[Anexo de la SEC](https://www.sec.gov/Archives/edgar/data/2488/000000248825000009/q42024991.htm)

### Diagnosticar un turno incompleto

En el [artefacto de la prueba aislada en Archil](https://github.com/aleksarriola-max/night-desk/actions/runs/49074874886),
compara `partial/run-report.json` y `withheld/run-report.json` con el
brief `site/index.html` de cada directorio. La prueba dejó sin respuesta
los resultados de AMD en el primer turno y los de AMD y Broadcom en el
segundo, incluso durante el reintento. Los tickers sin confirmar se reparten
entre los ejecutores configurados para la fuente. Cada recuperación exige
un resultado confirmado del ticker en el reintento.

- **AMD:** tres de cuatro empresas confirmadas en resultados, un
  reintento sin recuperación y cobertura parcial.
- **AMD y Broadcom:** dos de cuatro confirmadas y publicación retenida.
  El enlace **Last brief with changes** mantiene accesible el brief
  publicado previamente.

En el JSON, `source_failures.earnings` identifica los emisores y el
motivo. El brief muestra los emisores en **Incomplete refreshes by
source**. El resumen de Actions usa la misma información. Una nueva
ejecución del verificador guarda también `actions-summary.md` en ambos
directorios para comparar las tres representaciones.

### Comprobar el historial que observó el turno nocturno

```bash
nightdesk --disk NOMBRE backtest --point-in-time
nightdesk --disk NOMBRE backtest --point-in-time --json
```

El JSON conserva las filas del archivo consultadas en cada corte. Para
reconstruir un caso, toma la hora `cutoff` y consulta el EPS del expediente
con `nightdesk --disk NOMBRE packet TICKER --eps-as-of FECHA_HORA`.
El corte del expediente aplica a su historial y revisiones de EPS. El
resto de las secciones presenta el archivo actual.

En el espacio aislado de Archil con cuatro emisores, el modo retrospectivo
evaluó 71 eventos. El modo con corte histórico excluyó los 71 porque sus
capturas no aportaban seis resultados previos disponibles al corte. Esa
medición describe la cobertura de ese archivo. Los replays curados usan
recibos de fuentes con sus propias fechas de disponibilidad.
[Medición en Archil](https://github.com/aleksarriola-max/night-desk/actions/runs/49005741371)

### Medir cuánto cambia la comparación al retirar datos de entrenamiento

El paquete de 24 casos incluye dos trimestres de Micron por debajo del
punto medio de guía. Los cuatro eventos puntuables son resultados
posteriores de Micron que superaron su referencia. El ejercicio conserva
esos cuatro resultados y vuelve a calcular los rangos al retirar las
observaciones negativas del historial.
[Paquete de 24 casos](https://github.com/aleksarriola-max/night-desk/actions/runs/49008467064/artifacts/16631317474)

| Muestra | Retorno relativo dentro del rango histórico | Dentro del rango condicionado | Puntuación media histórica | Puntuación media condicionada |
| --- | ---: | ---: | ---: | ---: |
| 24 casos, con ambos trimestres negativos | 2 de 4 | 3 de 4 | 23.09 | 23.91 |
| 23 casos, sin Micron Q2 FY2023 | 2 de 4 | 3 de 4 | 23.96 | 23.91 |
| 22 casos, sin Micron Q1 ni Q2 FY2023 | 3 de 4 | 3 de 4 | 23.91 | 23.91 |

Con los 24 casos, el rango condicionado cubre un retorno más y su amplitud
media es de 16.18 puntos porcentuales, frente a los 12.67 del historial
simple. La puntuación conjunta penaliza tanto la amplitud como la
distancia de los retornos que quedaron fuera. En esa métrica, un valor
menor favorece al historial simple en esta muestra. La diferencia cambia
al retirar trimestres del entrenamiento. Sigue faltando evidencia pareada
para evaluar la categoría de EPS al nivel o por debajo de la referencia.

```bash
python - <<'PY'
from pathlib import Path
from nightdesk.replay import replay
from nightdesk.return_study import matched_intervals, validate

added_later = {"mu-fy23q3", "mu-fy23q4", "nvda-fy25q4", "nvda-fy26q1"}
cases = sorted(path for path in Path("examples").glob("*-fy??q?.json") if path.stem not in added_later)
for omitted in (set(), {"mu-fy23q2"}, {"mu-fy23q1", "mu-fy23q2"}):
    report = validate([replay(path) for path in cases if path.stem not in omitted])
    matched = [
        (fold["ticker"], fold["quarter"])
        for fold in report["folds"]
        if matched_intervals(fold) is not None
    ]
    print(sorted(omitted), matched, report["scores"])
PY
```

### Extensión de 24 a 26 casos

Micron Q3 FY2023 reportó una pérdida de $1.43 por acción ajustada frente a
una pérdida de $1.58 en el punto medio de su guía previa. La sorpresa fue
de +$0.15 por acción. La acción cayó 4.09% en la ventana de cierres.
La base negativa entra en el escenario de superar la referencia en dólares.
Las pruebas con umbrales porcentuales excluyen este evento.
[Guía previa](https://www.sec.gov/Archives/edgar/data/723125/000072312523000018/a2023q2ex991-pressrelease.htm) · [Comunicado de Q3](https://www.sec.gov/Archives/edgar/data/723125/000072312523000038/a2023q3ex991-pressrelease.htm)

La primera extensión permitió puntuar un quinto evento posterior de Micron con ambos
métodos. El rango relativo incluyó 3 de 5 resultados en cada método. La
puntuación media fue 21.45 con historial del emisor y 22.74 con el historial
condicionado al EPS. Los cinco eventos puntuados pertenecen a Micron.

En Q4 FY2023, la pérdida ajustada fue de $1.07 frente al punto medio de
guía de $1.19 de pérdida. La acción cayó 4.41% y quedó 5.24 puntos
porcentuales por debajo del Nasdaq Composite. Con los 26 casos hay seis
eventos puntuables, todos de Micron. Los dos métodos cubren 4 de 6 retornos
relativos. El historial simple obtiene 20.74 de puntuación media de
intervalo frente a 22.41 del condicionado al EPS.
[Guía de Q4](https://www.sec.gov/Archives/edgar/data/723125/000072312523000038/a2023q3ex991-pressrelease.htm) · [Comunicado de Q4](https://www.sec.gov/Archives/edgar/data/723125/000072312523000051/a2023q4ex991-pressrelease.htm)

### NVIDIA Q4 FY2025 con una referencia temprana

El comunicado reportó $0.89 de EPS ajustado frente a $0.85 del consenso
publicado por Interactive Brokers Campus. La versión de la referencia
estaba disponible desde el 8 de enero, varias semanas antes del anuncio
del 26 de febrero. La sorpresa fue de $0.04 por acción, o 4.71%. Entre
los dos cierres, la acción perdió 8.48% y quedó 5.70 puntos porcentuales
por debajo del Nasdaq Composite. La referencia temprana usa otra fuente y
se mantiene fuera del grupo de consenso publicado por Newsquawk.
[Referencia previa](https://www.interactivebrokers.com/campus/?p=217064) · [Comunicado de NVIDIA](https://www.sec.gov/Archives/edgar/data/1045810/000104581025000021/q4fy25pr.htm)

El comentario escrito de la CFO documenta $11.0 mil millones de ingresos de
Blackwell y un margen bruto ajustado de 73.5%, frente a 75.0% en el trimestre
anterior. El brief enlaza ambos datos. La condición de revisión de margen
usa 70.5%, el límite inferior de la guía de 71.0% más o menos 50 puntos
básicos. [Comentario de la CFO](https://www.sec.gov/Archives/edgar/data/1045810/000104581025000021/q4fy25cfocommentary.htm)

Q1 FY2026 activó esa revisión. El margen ajustado reportado de 61.0% quedó
9.5 puntos porcentuales por debajo de 70.5%. NVIDIA también informó 71.3%
al excluir un cargo de $4.5 mil millones relacionado con H20. El verificador
exige la misma base para evaluar el umbral y registra la cifra sin el cargo
como contexto. El replay de Q1 conserva el informe y los precios y se
abstiene de puntuar la sorpresa del EPS porque la base de la estimación previa
no se verificó como comparable. [Comunicado de NVIDIA](https://www.sec.gov/Archives/edgar/data/1045810/000104581025000115/q1fy26pr.htm)

## 5. Comprobar operación y preparar la entrega

La [ejecución #39 de GitHub Actions](https://github.com/aleksarriola-max/night-desk/actions/runs/48970112484)
verificó los replays en Archil, extrajo las cifras de la SEC, comprobó las
transcripciones y recuperó una publicación interrumpida en una microVM nueva.
El paquete descargable incluye `bundle-manifest.json`. Después de
descomprimirlo, ejecuta:

```bash
python scripts/replay_bundle.py verify path/to/unzipped-bundle
```

### Diagnosticar un turno desde su recibo

La integración del 12 de diciembre usó AMD, AVGO, MU y NVDA, con dos grupos
paralelos por fuente y un espacio aislado en Archil. Los tiempos son los
observados en esa ejecución. [Registro de CI](https://github.com/aleksarriola-max/night-desk/actions/runs/49004477790)

| Corrida | Cobertura de emisores | Resultado observado |
| --- | --- | --- |
| Turno completo | 4 de 4 | 123 cambios verificados y brief publicado en 26.0 s |
| Repetición con las mismas entradas | 4 de 4 | 0 cambios en 8.5 s. El archivo de investigación conservó sus huellas |
| Falla simulada de AMD y aviso de EPS ambiguo para MU | 3 de 4 | 0 cambios en 28.4 s. El aviso aparece en el sitio y en el recibo de cobertura. El último brief con cambios sigue disponible |
| Fallas simuladas de AMD y AVGO | 2 de 4 | Vista previa en 27.5 s, salida 3 y recibo de retención confirmado en Archil. El archivo de investigación conservó sus huellas |

Descarga el artefacto `night-desk-live-cli-verification` y abre
`verification.json`. Para rastrear un intento, busca su
`attempt_id` y `coverage_sha256` en el `run-report.json` correspondiente.
El informe de la corrida parcial conserva el emisor y la fecha en
`ambiguous_eps`. Ese aviso documenta el dato en disputa mientras la
cobertura sigue reflejando qué emisores devolvieron una respuesta.
[Artefacto de verificación](https://github.com/aleksarriola-max/night-desk/actions/runs/49004477790/artifacts/16629448257)

Desde un entorno con acceso al mismo disco, `check-run` vuelve a consultar
el recibo archivado y `verify` coteja la cobertura y la evidencia del archivo.

```bash
nightdesk --disk NOMBRE check-run ruta/al/run-report.json
nightdesk --disk NOMBRE verify
```

Si el estado es `confirmed_from_archil` y la respuesta archivada está
verificada, agrega `--restore-to out/recuperado` para volver a generar el
brief y el sitio en un directorio nuevo a partir de esa respuesta. En la
prueba de desconexión, la etapa duró 0,752 s, incluidos 0,186 s de consulta
al archivo. El brief restaurado coincidió byte por byte con el entregado
en el turno.

Si el estado es `publication_withheld`, abre el diagnóstico del turno y
la última publicación desde el sitio. El recibo de retención confirma la
hora, el total de empresas y cuáles quedaron incompletas. Una discrepancia
en esos campos devuelve `run_report_mismatch`. En la misma prueba,
Archil confirmó que los fallos simulados de AMD y AVGO dejaron la cobertura
en 2 de 4 y que el intento quedó retenido.
[Turno aislado, recuperación y retención](https://github.com/aleksarriola-max/night-desk/actions/runs/49121538348/artifacts/16679825858)

El turno programado en `main` se verifica por separado en el historial del
workflow, mediante una corrida con evento `schedule` y un log que confirme
la ejecución en Archil.
[Historial del turno nocturno](https://github.com/aleksarriola-max/night-desk/actions/workflows/nightly.yml)

En la comparación de rangos se muestra el número de eventos puntuados por
emisor. El análisis de sensibilidad retira todos los eventos de un emisor a
la vez, conservando los rangos ajustados originalmente. Con un solo emisor
puntuado, retirarlo deja cero eventos. En ese caso, la cobertura observada
describe a ese emisor en esta muestra y la validación entre emisores sigue
pendiente.

### Preparar el siguiente sello prospectivo de NVIDIA

Para buscar la transcripción de un trimestre, consulta el índice oficial.
El comando devuelve el enlace publicado, la observación y la huella del
índice. Un trimestre ausente se reporta como `unlisted`. Usa el enlace
encontrado para verificar la portada fiscal y el pasaje de interés antes de
agregar un localizador al plan nocturno.

```bash
python -m pip install playwright==1.66.0
python -m playwright install chromium
python -m nightdesk.cli transcript-discover --ticker NVDA --fiscal-quarter 2027Q3
```

Chromium se usa cuando el HTML inicial de NVIDIA aún no contiene los enlaces.
El campo `index_representation` indica si la huella corresponde a la respuesta
HTTP o al HTML renderizado.

El turno nocturno conserva la observación del índice en Archil. Usa el hash
del nombre de archivo de `archive_path` en el informe para recuperar la misma
observación desde otro proceso.

```bash
python -m nightdesk.cli --disk NOMBRE transcript-discover --ticker NVDA --archived SHA256
```

Confirma la hora prevista de publicación en el anuncio de NVIDIA. Usa un
corte anterior a la publicación y registra la fuente de esa hora en
`scheduled_release.url`. La [página de resultados de NVIDIA](https://investor.nvidia.com/financial-info/financial-reports/)
anuncia el próximo evento cuando se confirma la fecha.

Usa `examples/upcoming/mu-fy27q1.json` como referencia para el esquema.
Completa `ticker`, `quarter`, ventana, benchmark y una referencia de EPS con
fecha de disponibilidad, valor, unidad, base y localizador en la fuente.
Conserva el archivo fuente de esa referencia para la revisión posterior.
Si la referencia corresponde al consenso, verifica el proveedor y la
política de ajustes. La serie de NVIDIA Q1 a Q3 FY2027 incluye compensación
en acciones en el EPS ajustado. La serie histórica que la excluía pertenece
a otro grupo de comparabilidad. Con el mínimo de ocho casos del emisor por
intervalo, los tres trimestres recientes dejan los intervalos sin estimar.

Ejecuta la captura en un entorno con Archil configurado y guarda el recibo
fuera del directorio generado de revisión. El comando acepta fuentes
públicas HTTPS y exige que la observación de Archil preceda al anuncio.

```bash
python -m nightdesk.cli seal-scenarios path/to/nvda-target.json examples/nvda-fy27q1.json examples/nvda-fy27q2.json examples/nvda-fy27q3.json > nvda-scenario-seal.json
```

Tras el anuncio, verifica la hora efectiva de publicación. Obtén el
comunicado SEC, conserva el localizador del EPS y arma el caso de replay
con la misma base que el sello. Registra el cierre de la acción y el índice
en ambos extremos de la ventana. Para NVIDIA, `--verify-on-disk` verifica
las dos copias del sello en Archil. Comprueba el comunicado de NVIDIA
contra la fuente SEC. Para Micron, el extractor también puede comprobar
el resultado directamente contra el comunicado archivado y devuelve
`checked_release_archive` cuando lo verifica.

```bash
python -m nightdesk.cli reconcile-scenario nvda-scenario-seal.json path/to/nvda-outcome.json --verify-on-disk
```

### Evaluar los dos sellos prospectivos de Micron

En el informe, abre **Historical inputs in this seal** debajo de los rangos.
Cada fila enlaza un replay cuya huella coincide con la versión registrada
en el sello. El desglose permite revisar los retornos del grupo incluso
cuando hay pocos casos para publicar un rango. El sello de +10% excluyó
Micron Q2 FY2024 porque su referencia de EPS ajustado era −USD 0.28 por
acción. El sello de cualquier superación sí pudo comparar valores absolutos. Si el paquete contiene
todas las versiones fijadas en el sello, el verificador recalcula los
rangos y conteos del historial del emisor y del conjunto de pares.

El flujo integrado genera y verifica un paquete por etapa. Ejecuta la
primera operación cuando el comunicado esté archivado en Archil y la
segunda al publicarse los cierres de la ventana.

```sh
python scripts/advance_micron_review.py status --public --check-market
python scripts/advance_micron_review.py status --check-edgar
python scripts/advance_micron_review.py release out/micron-release-review --check-edgar
python scripts/advance_micron_review.py market out/micron-market-review --check-edgar
```

El modo `status --public` devuelve el corte y el enlace del emisor sin
credenciales de Archil. Tras el corte consulta EDGAR con `SEC_CONTACT`
y marca el estado del archivo como `unchecked`. Con `--check-market`, el
resultado incorpora la ventana esperada según el calendario de Nasdaq. Antes
del corte muestra las horas previstas bajo el supuesto de que la SEC acepte
el comunicado después del cierre regular. Al encontrar el comunicado,
recalcula la ventana con la hora de aceptación observada. Después del cierre distingue
si todavía faltan los precios o si ambos cierres ya están disponibles. Cuando
faltan cotizaciones, `missing_closes` identifica cada dato y la fecha
exacta de la ventana. Si el Nasdaq ya tiene una fila posterior, esa fila no
sustituye el cierre pendiente. La consulta no publica un informe ni registra
un resultado en Archil. Al construir los paquetes de resultados o de mercado,
`--check-edgar` conserva el HTML público de la SEC como
`sealed-public-exhibit.html.bin`. La verificación offline repite la
comparación con el texto archivado. Esta opción requiere `SEC_CONTACT` al
construir el paquete por primera vez.

El modo `status --check-edgar` consulta los dos sellos en Archil y devuelve JSON. Tras el corte
programado, `--check-edgar` distingue entre un comunicado que aún no aparece
en el índice público y un EX-99.1 ya listado que espera su registro en
Archil. Para confirmar la coincidencia, comprueba el trimestre en el texto
del anexo. Devuelve el accession, el cierre fiscal que indica el comunicado
y las huellas del índice y del anexo HTML consultado. Después de archivar el comunicado,
`--check-edgar` coteja el accession, la URL del anexo, la hora de
aceptación y el cierre fiscal con el archivo de Archil. También normaliza el
HTML público con el mismo extractor del archivo y exige que coincida la
huella SHA-256 del texto completo. El resultado
`edgar_corroboration: confirmed` indica que coincidieron. Las consultas
anteriores a la hora de aceptación conservan el estado de espera.
La consulta es de solo lectura.

Si todavía no
hay un comunicado archivado o faltan cierres, los comandos indican la espera
en el campo `status`. Los errores de descarga e integridad siguen devolviendo
un código de error. Usa `status: verified` para detectar un paquete terminado.

Ambas operaciones usan el registro de los dos sellos y generan su propia
página `review.html`. El directorio de salida aparece cuando el paquete
completo pasa la verificación. Si falta el comunicado o alguno de los
cierres, el comando conserva la etapa anterior y permite repetir el intento.
Si el directorio de esa etapa ya existe, el comando revisa el manifiesto,
los sellos y los recibos sin volver a consultar fuentes. Devuelve
`reused: true` cuando el paquete coincide. Si el directorio pertenece a
otra etapa, indica el conflicto y conserva los archivos existentes.
Puedes agregar `--disk NOMBRE` y, para el mercado, `--calendar-document RUTA`
si ya conservas una copia oficial del calendario de Nasdaq. Si la
descarga del calendario recibe un HTTP 403, el comando indica cómo usar
esa copia. El verificador conserva su huella junto a las cotizaciones.

**Ensayo de mercado.** Para Micron Q4 FY2026 se descargaron los cierres de
septiembre y octubre de la acción y el CSV de FRED. Al usar una copia
guardada del calendario de Nasdaq, el recibo reprodujo los cuatro precios
del caso curado para el 30 de septiembre y el 1 de octubre. La acción
subió 3,03 % y el índice 0,04 %, una diferencia de 2,99 puntos
porcentuales. El recibo se recalculó sin red desde esos archivos. Con el
mismo calendario, un comunicado de Q1 FY2027 después del cierre del 17
de diciembre usaría los cierres regulares del 17 y 18 a las 16:00 ET.
La ventana definitiva se valida con la aceptación real del anexo.
[Calendario de Nasdaq](https://www.nasdaq.com/market-activity/stock-market-holiday-schedule) · [Índice de FRED](https://fred.stlouisfed.org/graph/fredgraph.csv?id=NASDAQCOM&cosd=2026-09-30&coed=2026-10-07) · [Micron en septiembre](https://quantellect.ai/us/stocks/nasdaq/mu/price-history/2026-09) · [Micron en octubre](https://quantellect.ai/us/stocks/nasdaq/mu/price-history/2026-10)

Los comandos siguientes permiten reproducir cada paso por separado.

Ejecuta desde la raíz del repositorio con acceso al disco donde se selló el
escenario. Define `ND_DISK` si tu entorno usa otro nombre para ese disco.
Para comprobar qué información había antes del anuncio, restaura primero los
dos recibos registrados en `examples/upcoming/verified-seals.json`.

```bash
python -m pip install -e '.[market]'
python scripts/build_replays.py out/micron-review --local
python scripts/restore_review_seals.py out/micron-review
```

Después de que el turno ingiera el comunicado de la SEC, construye y verifica
la etapa del EPS. Los dos sellos comparten un resultado, cada uno con su
propio umbral. El informe de esta etapa muestra el EPS y deja pendiente el
retorno.

```bash
nightdesk prepare-micron-release out/micron-review/micron-any-beat-pre-release-seal.json --output out/micron-release.json
python scripts/restore_review_seals.py out/micron-review --release-only out/micron-release.json
python scripts/replay_bundle.py create out/micron-review --review-page
python scripts/replay_bundle.py verify out/micron-review --seal-registry examples/upcoming/verified-seals.json
```

Después del siguiente cierre regular, captura el mercado y agrega la etapa
final al mismo paquete. Conserva el recibo y los archivos por su huella para
que el verificador pueda recalcular los dos resultados sin conexión.

```bash
python scripts/capture_micron_market.py out/micron-release.json --output out/micron-market.json --documents-dir out/micron-market-sources
python scripts/restore_review_seals.py out/micron-review --release-only out/micron-release.json --market-receipt out/micron-market.json --market-documents out/micron-market-sources
python scripts/replay_bundle.py create out/micron-review --review-page
python scripts/replay_bundle.py verify out/micron-review --seal-registry examples/upcoming/verified-seals.json
```

En `out/micron-review/review.html` comprueba el retorno de la acción, el
retorno relativo y el resultado de cada sello. Abre las citas para comprobar
el EPS ajustado, el GAAP y los ingresos disponibles. Si el mercado todavía no
publicó los cierres, conserva el paquete de la etapa del EPS y vuelve a
capturar al estar disponibles. Las tres etapas se ensayaron con un comunicado
histórico y un sello simulado en Archil. [Prueba de integración](https://github.com/aleksarriola-max/night-desk/actions/runs/49027347832)

Usa [DEMO.md](DEMO.md) para revisar la grabación y el texto de la entrada.
Antes de enviar, abre desde una sesión anónima el repositorio y el video
de YouTube. Guarda el enlace de la publicación en X como comprobante
de entrega. El video narrado ya se preparó localmente y su publicación
sigue pendiente de autorización.


## Actualizar transcripciones autorizadas

Usa un archivo JSON con un arreglo de 1 a 50 localizadores. Cada objeto debe
incluir `ticker` (AMD, MU o NVDA), `fiscal_quarter` (por ejemplo `2027Q3`),
`source` (PDF público de relaciones con inversionistas), `available_at`
(fecha de disponibilidad sustentada con zona horaria), `page` (entero desde
1) y `evidence` (texto exacto de esa página cuyo uso está autorizado).
Conserva el respaldo de la fecha de disponibilidad. Durante el procesamiento
se comprueba que no sea futura.

```sh
nightdesk --disk NOMBRE transcript-refresh plan.json
nightdesk --disk NOMBRE run --transcript-plan plan.json
nightdesk --disk NOMBRE packet NVDA
```

La primera operación se puede reintentar de forma independiente y devuelve
código 1 si falla algún localizador. La segunda agrega el resultado por
localizador a `out/run-report.json`. Con `--site`, la vista enlaza las páginas
verificadas y muestra cuándo se comprobó cada PDF. La publicación utiliza sus
controles habituales de cobertura de filings, EPS e insiders. Cada documento
se descarga una vez por lote. En Archil se guarda el recibo direccionado por
su hash. Repetir el mismo plan con los mismos bytes y versión del extractor
conserva la clave. El plan queda local. El recibo conserva hashes y el enlace
de página. El plan identifica los documentos y las páginas a verificar.


Para una consulta histórica, usa
`nightdesk --disk NOMBRE packet NVDA --transcripts-as-of 2026-08-27T00:00:00Z`.
La vista usa el instante de disponibilidad documentado para cada recibo,
incluye el límite exacto y conserva el trimestre fiscal de la página.
Para los recibos con `timing_basis: verified_at`, el paquete muestra el
instante de comprobación como límite conservador. Los demás recibos usan
la disponibilidad documentada en el plan. Puedes combinarla con `--eps-as-of` para filtrar también
el consenso y las observaciones EPS. El corte EPS excluye los backfills y
usa la hora real de captura si se registró. Con `--filings-as-of` puedes
filtrar los filings y sus anexos por la hora de aceptación de EDGAR.
Los registros antiguos requieren un manifiesto con hora de aceptación.
El corte describe aceptación en EDGAR. La hora de difusión pública puede
ser posterior. Las operaciones de insiders y el dossier muestran el
archivo actual. Cada captura de consenso incluye la ruta del
JSON en Archil. El campo `consensus_evidence` del paquete JSON expone la
estimación y el instante de observación que deben coincidir con ese archivo.


### Verificar un PDF oficial por enlace directo

```sh
nightdesk transcript-inspect --ticker MU --fiscal-quarter 2026Q4 --source URL_OFICIAL_PDF --evidence extracto.txt --plan-output plan.json
nightdesk --disk NOMBRE transcript-refresh plan.json
```

El comando comprueba el emisor y el trimestre en la portada y busca una
coincidencia única. Devuelve la página, los hashes y el instante de
verificación. `timing_basis: verified_at` indica cuándo se comprobó el
documento. El plan conserva ese instante y los hashes del PDF y del extracto.
La actualización vuelve a descargar el PDF y archiva el recibo si coincide.
Si el proveedor reemplaza el PDF, el plan devuelve `publisher_pdf_changed`.
La hora original de publicación requiere evidencia independiente.
Para Micron, el PDF de intervenciones preparadas cubre la parte preparada
de la llamada.

### Descubrir transcripciones en AMD

```sh
nightdesk transcript-discover --fiscal-quarter 2026Q3
nightdesk --disk NOMBRE run --discover-transcripts
```

El índice de relaciones con inversionistas de AMD identifica los documentos
por trimestre fiscal. Las entradas de año completo aparecen como Q4.
El resultado conserva el hash del HTML consultado y la hora de observación
del enlace. Si entran dos enlaces distintos para el mismo trimestre,
el trimestre queda marcado como ambiguo. La hora de observación del índice
es distinta de la fecha de publicación del PDF. Para registrar un hallazgo
en Archil, se debe verificar la página con el plan de transcripciones.
La opción del turno se ejecuta si AMD está en la lista y registra el resultado
en `out/run-report.json`.


Un localizador AMD puede omitir `source` para resolverlo por trimestre en
el índice oficial. Los campos `page`, `evidence` y `available_at` siguen
siendo necesarios para verificar la evidencia. El reporte conserva el hash
del índice y cuándo se observó el enlace. Un trimestre sin enlace único
falla en descubrimiento y el lote sigue procesando los demás localizadores.

La verificación por plan exige que el PDF identifique al emisor y al
trimestre antes de registrar el recibo. Los formatos comprobados son las
llamadas de AMD y NVIDIA y las notas preparadas de Micron. Un documento
con portada ambigua falla en la etapa de verificación.


### Reconstruir un paquete de investigación histórico

```sh
nightdesk --disk NOMBRE packet NVDA --as-of 2026-11-17T16:00:00-05:00 --json
```

El corte común usa la hora de captura para consenso y EPS, la disponibilidad
documentada para transcripciones y la aceptación en EDGAR para filings,
anexos y Form 4. Los Form 4 se filtran por aceptación, aunque la transacción
haya ocurrido antes. Los registros de insiders sin hora de aceptación quedan
fuera de la vista histórica. El dossier y las conclusiones archivadas se
consultan en la vista actual. El paquete reconstruye una vista del archivo
disponible hoy y conserva los relojes de cada fuente.

### Comprobar el turno programado y su cadencia

```sh
python scripts/check_nightly_schedule.py --expected-utc 10:30
python scripts/check_nightly_schedule.py --history 7
python scripts/check_nightly_schedule.py --expected-utc 10:30 --report out/scheduled/run-report.json
nightdesk --disk NOMBRE check-run out/scheduled/run-report.json
```

La consulta de estado lee el historial público de GitHub Actions y obtiene el
cron del archivo del workflow fijado al commit que GitHub ejecutó. La opción
`--history` incluye varias corridas y verifica el cron de cada revisión. La consulta con `--report`
consulta el intento exacto del informe descargado y coteja el evento
`schedule` y el commit. Sigue funcionando cuando aparece otra corrida o
GitHub vuelve a ejecutar el mismo workflow.
El comando `nightdesk check-run` consulta Archil para confirmar la evidencia de la misma corrida.
Si GitHub aún carece de una corrida programada en `main`, el estado es
`awaiting_first_scheduled_run`.

El comando compara la creación del evento programado en `main` con las
10:30 UTC de la misma fecha. Los informes nuevos incluyen el cron del
evento de GitHub. Para un cron diario con hora fija, el comando deduce la
hora UTC y comprueba cualquier hora explícita contra ese valor. El resultado conserva el desfase
con signo y la hora de inicio publicada por GitHub. En el primer
intento calcula también la diferencia entre creación e inicio. Para
un reintento, esa diferencia queda sin calcular porque la creación
pertenece al evento original. Un único desfase describe la ejecución
observada y deja abierta la puntualidad del cron. La consulta sin `--report`
incluye `daily_window` a partir del cron verificado. Muestra el vencimiento
más reciente y si GitHub registró una creación desde esa hora hasta el momento
de la consulta. Una corrida anterior permanece en el historial.
