# Night Desk — meta de producto y entrega

## Meta de nivel maestro

1. Mostrar en Proof la interrupción y recuperación de una publicación real en Archil. Identificar ambos briefs, mostrar su contenido y publicar el primer tiempo observado por cada lector junto al recibo.
2. Validar el recorrido de investigación en Chrome, desde la watchlist hasta la fuente y los escenarios. Registrar fricción observada, resolverla y verificar la corrección con teclado y móvil.
3. Preservar los sellos y conciliar los escenarios de Micron con fuentes fechadas cuando se publiquen el EPS y los cierres. Mantener las hipótesis y las observaciones identificadas.
4. Reproducir recuperación, aislamiento e incrementalidad en Archil con insumos fijados, recibos íntegros y costos acotados. Medir la entrega pública cuando se autorice.
5. Entregar capturas, instrucciones de reproducción y límites verificados. Fusionar, desplegar o publicar requiere autorización.

### De paquete de revisión a escritorio de uso diario

La tarea principal es abrir Night Desk después del turno, encontrar qué cambió para las empresas que sigo y decidir qué revisar antes del próximo reporte. El escritorio debe llevar a esa tarea desde la portada. Proof queda disponible desde cada afirmación para quien quiera comprobar cómo se obtuvo.

| Prioridad | Resultado para el usuario | Cómo comprobarlo |
| --- | --- | --- |
| 1. Primera visita | Desde Tonight puedo seguir una empresa y abrir mi Morning Brief o mi calendario. Ambas vistas heredan la selección y explican cuándo faltan observaciones o llamadas. | Una persona que no conozca el proyecto sigue un emisor, llega a un resultado y abre una fuente. Cronometrar y registrar cada paso que requiera ayuda. |
| 2. Volver cada mañana | El escritorio muestra qué cambió desde mi visita anterior y separa la corrida de anoche del último brief completo. Puedo marcar investigaciones como leídas y recuperar mi selección local. | Abrir el mismo escritorio antes y después de una corrida quieta, una parcial y una completa. Comparar el brief visible, el indicador de cambios y los estados leídos. |
| 3. Preparar una decisión de investigación | Desde una llamada futura puedo llegar al escenario, comprobar sus datos y compartirlo. Después del reporte puedo revisar el resultado observado sobre el mismo expediente. | Hacer el recorrido de Micron con teclado y móvil. Conciliar el EPS oficial y el siguiente cierre con los sellos cuando estén disponibles. |
| 4. Operar el producto | Cada actualización presenta cobertura, fecha y procedencia. Una corrida incompleta y una publicación interrumpida conservan el último brief completo. | Repetir en staging y, tras autorización, observar una promoción real y su tiempo de primera lectura en Pages. |
| 5. Mantener el código | Identificar los puntos de entrada que sirven el flujo diario, generan evidencia y ejecutan experimentos. Consolidar rutas de datos duplicadas donde afecten publicación, mantenimiento o pruebas. | Una persona puede reconstruir el escritorio y ubicar la implementación del turno y de sus recibos desde el README. Los enlaces, sellos y verificadores se mantienen operativos tras cada consolidación. |

Para la demo, abrir Tonight, seguir un emisor y mostrar dónde aparece su información. Luego abrir la evidencia de una publicación interrumpida para explicar el papel de Archil. El paquete de revisión sigue siendo un medio para probar la aplicación y reproducir sus resultados.

### Ciclo de auditoría

En cada vuelta, revisar todas las áreas de la tabla con la revisión y los artefactos vigentes. Priorizar las brechas por impacto en la tarea del usuario, la confianza en la evidencia y la capacidad de reproducir la entrega. Corregir las brechas alcanzables y comprobar el cambio en el flujo real. Registrar qué se demostró, qué falta y de qué depende. Volver a auditar después de cada conjunto de cambios. Un check verde demuestra únicamente los casos cubiertos por ese check.

### Cómo se demuestra el nivel maestro por área

| Área | Base comprobada | Mejora pendiente y criterio de aceptación |
| --- | --- | --- |
| Experiencia de usuario | En Chrome se probó seguir a Micron, abrir su llamada y llegar al laboratorio. Proof tiene un acceso directo desde la portada. | Observar primeras visitas con el protocolo de usabilidad. Cada persona debe poder encontrar el reporte, explicar un escenario y abrir su fuente. Registrar dónde necesitó ayuda y volver a probar después de corregir la fricción. |
| UI y accesibilidad | Hay capturas móvil y escritorio, controles de animación, pruebas de toque, teclado y zoom al 200 %. | Revisar portada, calendario, laboratorio y Proof con un lector de pantalla. La conclusión, su estado y el enlace a la evidencia deben aparecer en un orden comprensible, con foco visible e instrucciones que funcionen sin depender del color. |
| Frontend | La watchlist, el filtro de calendario, la zona horaria, el ICS, la comparación y el laboratorio tienen pruebas de navegador. | Probar combinaciones de almacenamiento bloqueado, ausencia de datos, enlaces con filtros y navegación hacia atrás. Cada caso debe conservar un camino para seguir investigando y explicar el estado que el usuario ve. |
| Backend e investigación | Se reconstruyen 53 replays y se verifican los sellos de Micron con las versiones exactas de entrenamiento. | Conciliar los sellos con el EPS publicado y los cierres observados. Cada resultado debe exponer fuente, fecha, base, ventana y comparables. Cuando falte evidencia, conservar la abstención y explicar por qué. |
| Archil y reproducibilidad | Dos corridas de recuperación, prueba incremental y recuperación de forks con recibos conservados. | Repetir las mediciones con insumos y revisión fijados. Conservar las observaciones individuales, demostrar igualdad de salidas y registrar la limpieza de cada espacio temporal. La latencia pública se mide por separado. |
| Operación y workflows | CI verifica la revisión, staging reproduce un turno histórico y el PR separa verificación de despliegue. | Tras autorización, comprobar en producción qué brief ve el lector durante la promoción y el rollback. Registrar primera verificación pública, ID de corrida y huella del paquete. |
| Entrega de hackathon | Hay un video narrado local, borrador de publicación y una reconstrucción desde el ZIP público. | Confirmar acceso anónimo al video y a la versión que se mencione en la entrada. Toda publicación y despliegue requieren autorización. |

### Primera vuelta, base 95289c4

| Área | Evidencia de esta vuelta | Siguiente verificación |
| --- | --- | --- |
| Experiencia | Chrome confirmó que una watchlist funciona dentro de la página con almacenamiento bloqueado y que se puede exportar. | Observar si una primera visita descubre cómo seguir a Micron y cómo abrir la fuente sin ayuda. |
| UI y accesibilidad | Chrome verificó el foco de los cinco destinos de Proof, controles de Micron de al menos 44 px y el recorrido a 390 y 1440 px. | Probar los anuncios del formulario y los cambios de foco con un lector de pantalla. |
| Frontend | El recorrido comprueba que la elección de un ejemplo, la edición del EPS y la restauración de la referencia actualizan el resultado. | Revisar la restauración del contexto al volver del laboratorio al calendario filtrado. |
| Investigación y Micron | El paquete verificó 53 replays, los 370 archivos y los sellos originales. El explorador muestra el tamaño y la ausencia de muestra junto al EPS. | Conciliar con el EPS y los cierres observados cuando estén disponibles. |
| Backend y Archil | El verificador acepta los dos recibos originales y rechaza tiempos manipulados. Los sellos y recibos archivados no cambiaron en esta vuelta. | Verificar la evidencia accesible desde el mismo paquete que se utilizará para entregar la aplicación. |
| Workflows y operación | El staging local validó un turno parcial tras el rollback, preservó el último brief completo y mostró las dos fechas por separado. | Medir esa distinción en la entrega pública cuando se autorice. |
| Entrega | La rama de revisión y su ZIP de código son públicos. El video local corresponde a una revisión anterior fijada. | Mantener explícita la referencia del video y verificar los enlaces externos si se autoriza publicarlos. |

### Segunda vuelta, base f3e1e89

| Área | Evidencia de esta vuelta | Siguiente verificación |
| --- | --- | --- |
| Experiencia y frontend | El calendario restaura zona horaria y filtros al volver del laboratorio. Desde un punto seleccionado en Compare se puede llegar con teclado a su evidencia de mercado y volver a la misma selección. | Observar el recorrido completo con una persona que abra Night Desk por primera vez. |
| UI y accesibilidad | El laboratorio de Micron comunica el estado del formulario y la selección del escenario con controles de teclado. | Revisar los anuncios y el orden de lectura con un lector de pantalla. |
| Investigación | El trabajo de fuentes validó cuatro eventos del calendario. Los índices de ACN y NKE se pudieron interpretar. MU y ORCL siguen señalados como fuentes sin extracción verificada en esa corrida. [Corrida de fuentes](https://github.com/aleksarriola-max/night-desk/actions/runs/49227417810) | Confirmar el EPS ajustado de Micron y los cierres regulares con evidencia fechada. |
| Backend y workflows | El comando de estado conserva el resultado de la consulta al emisor cuando el calendario de Nasdaq devuelve HTTP 403. La captura de mercado sigue exigiendo evidencia del calendario. | Conseguir el documento oficial aceptado por el verificador y repetir la captura cuando existan los cierres. |
| Archil | Esta vuelta conservó los sellos y los recibos históricos. | Repetir la reconstrucción desde el paquete final y conservar las observaciones y la limpieza del espacio de prueba. |
| Operación y entrega | La rama del PR contiene esta revisión. | Medir la recuperación pública y comprobar la entrega externa cuando se autoricen. |

La verificación del paquete también reconstruye el panel principal de recuperación a partir del recibo. En una copia de prueba, se cambió el titular por una afirmación falsa y se regeneró el manifiesto. El verificador rechazó la copia. Chrome comprobó ambos recibos y los recorridos de calendario, laboratorio y comparación a 390 y 1440 px.

Chrome confirmó que el enlace de evidencia del laboratorio enfoca una región con el título del checkpoint y que su tabla histórica tiene un nombre accesible. Queda pendiente escuchar el recorrido con un lector de pantalla.

El verificador reconstruye desde el sello y el recibo las secciones de escenarios de Proof y del laboratorio. Rechazó dos copias con los textos alterados incluso después de regenerar el manifiesto. El paquete original pasó con 53 replays, 370 archivos y los recibos fijados de Micron.

### Reproducción de la matriz incremental

En la revisión bbb7c08 se ejecutaron tres repeticiones locales de cinco cargas con uno y cuatro workers. Las 30 muestras pasaron el verificador. Los hashes de todos los insumos, los inventarios de cambios y los hashes de referencia de salida coincidieron con el piloto de Archil en bb6d985. Esta comprobación compara resultados e invalidación de la caché. Las latencias de Archil siguen siendo las de una sola pasada de su propio recibo.

```bash
python scripts/measure_archil_incremental.py out/incremental-local.json --sweep --repetitions 3
python -c 'import json; from pathlib import Path; from scripts.replay_bundle import verify_incremental_sweep; paths = ("out/incremental-local.json", "docs/evidence/archil-incremental-sweep.json"); local, archil = (json.loads(Path(p).read_bytes()) for p in paths); verify_incremental_sweep(local); verify_incremental_sweep(archil); assert all(local[k] == archil[k] for k in ("inputs", "changed_cases_by_scenario", "reference_sha256"))'
```

### Tercera vuelta, base 5771893

| Área | Evidencia de esta vuelta | Criterio pendiente |
| --- | --- | --- |
| Experiencia y personalización | Con almacenamiento bloqueado, Chrome exportó la lista desde el calendario y la restauró en Morning Brief. Un respaldo inválido dejó la lista intacta. | Observar el recorrido con una persona que abra Night Desk por primera vez. |
| UI, accesibilidad y frontend | El selector de semana enfoca el resumen por teclado. Proof conserva la legibilidad de la tabla de Micron en móvil y permite recorrerla con el teclado. Compare cuenta puntos, casos sin sorpresa porcentual y casos sin retorno observado para la medida seleccionada. | Escuchar el recorrido en un lector de pantalla y documentar fallos de anuncio u orden si aparecen. |
| Investigación y Micron | Se verificó que Proof y el laboratorio reproducen las secciones del recibo y el sello. Los rangos siguen ligados a los comparables. | Conciliar el comunicado, los cierres y los escenarios cuando estén disponibles las fuentes. |
| Archil y reproducibilidad | Se cotejaron los dos paneles de recuperación con los recibos y se reprodujeron localmente las salidas del piloto incremental. | Repetir las latencias en Archil con insumos fijados y retener el recibo de limpieza. |
| CI y entrega | Se verificó el ZIP exacto de CI de la revisión f1059f0 por SHA-256, con 370 archivos. Chrome abrió ocho rutas al 200 %. La corrección de cobertura de Compare también pasó su CI. [ZIP verificado](https://github.com/aleksarriola-max/night-desk/actions/runs/49230022590/artifacts/16724308183) · [CI de Compare](https://github.com/aleksarriola-max/night-desk/actions/runs/49231587487) | Verificar el artefacto de la revisión autorizada para entrega y sus enlaces públicos. |
| Operación | La segunda corrida programada dejó informe estructurado y un brief idéntico al incluido en su sitio. Se confirmó el ZIP contra la huella reportada por GitHub. [Artefacto de la corrida](https://github.com/aleksarriola-max/night-desk/actions/runs/49196172877/artifacts/16710576477) | Medir cadencia, diagnosticar la cobertura de AMD y medir recuperación pública después de la autorización de despliegue. |

El turno automático del 14 de diciembre registró el intento a las 02:07:33 UTC. Confirmó 20 de 20 emisores para cada fuente de filings, earnings e insiders, con cero cambios verificados. No promovió una alerta nueva. La prueba de transcripciones verificó cinco entradas de NVIDIA y dos de Micron. Las 14 entradas de AMD quedaron en estado `index_unavailable`. El disparo figura como programado y el informe conserva el cron de las 10:30 UTC. La hora observada y el cron declarado siguen siendo distintos. [Corrida programada](https://github.com/aleksarriola-max/night-desk/actions/runs/49196172877)

El diagnóstico posterior confirmó que el turno omitió la consulta a AMD al excluirlo de la watchlist general, aunque el plan pedía búsquedas en su índice. La corrección permite la consulta cuando el plan la solicita. En una comprobación local de solo lectura se verificaron los 14 localizadores y sus huellas contra las fuentes oficiales de AMD. Queda pendiente observar el arreglo en un turno programado de Archil.

En Chrome para Windows se abrió el paquete generado de 5771893 en una ventana de invitado. Windows UI Automation identificó el campo de EPS y los dos botones como controles, y expuso el resultado como estado con el nombre Scenario result. Al elegir el escenario superior, el árbol accesible mostró +2,62 %, 11 comparables y el intervalo histórico. Al elegir el inferior, mostró −2,62 % y el mensaje de historial insuficiente con cero casos. Esta observación comprueba lo que recibe la interfaz de accesibilidad de Windows. Queda pendiente validar el anuncio hablado y su orden con un lector de pantalla.

La repetición en Archil se ejecutó en un segundo disco temporal con la revisión c0bdbbe. Sus 10 muestras reprodujeron las mismas huellas de insumo, motor y salida del piloto original. El workflow confirmó la eliminación del disco. Con ocho cambios, se reutilizaron 45 casos, se reprocesaron ocho y el total fue 0,973 s con uno y 0,932 s con cuatro workers. Proof conserva los dos recibos y presenta las mediciones como dos observaciones independientes. [Corrida](https://github.com/aleksarriola-max/night-desk/actions/runs/49284560718) · [Artefacto verificado](https://github.com/aleksarriola-max/night-desk/actions/runs/49284560718/artifacts/16749339956)

Se descargó anónimamente el ZIP público fijado a e3b0720 y se reconstruyeron los 371 archivos sin credenciales de Archil. Chrome pasó el recorrido del paquete extraído a 390 y 1440 px. La comparación inicial con CI detectó diferencias de salto de línea de Windows. Después de fijar LF en las salidas de texto generadas, 369 huellas coincidieron sin contexto de CI. Las dos páginas restantes incluyen los enlaces de procedencia de CI. Al reproducir por separado esos metadatos verificados, coincidieron byte por byte el manifiesto y las 371 huellas. [Artefacto de referencia](https://github.com/aleksarriola-max/night-desk/actions/runs/49285230979/artifacts/16749443419)

### Cuarta vuelta, base 3a6c9ed

| Área | Comprobado | Criterio abierto |
| --- | --- | --- |
| Experiencia y personalización | Chrome restauró una watchlist exportada con almacenamiento bloqueado. Replay Practice conserva y comunica el alcance de la nota al revelar una etapa. | Observación de una persona que abra la app por primera vez. |
| UI y accesibilidad | Chrome pasó móvil y escritorio. Windows UI Automation recibió el estado y los resultados de ambas ramas del simulador de Micron. | Anuncios hablados y orden de lectura en un lector de pantalla. |
| Frontend y calendario | La agenda confirma cuatro llamadas por comunicado. La última prueba distingue un índice no disponible de un índice sin anuncios de llamadas. El verificador coteja agenda y descargas con el feed. | Encontrar una fuente de descubrimiento interpretable para Oracle y Micron. |
| Investigación y captura | Los 53 replays se reconstruyen con los sellos fijados. El estado de Micron se valida contra los recibos antes de mostrarlo. El workflow de fuentes confirmó los 14 localizadores de AMD. [Artefacto de AMD](https://github.com/aleksarriola-max/night-desk/actions/runs/49286723656/artifacts/16748924774) | Informe oficial de Micron, los dos cierres verificados y la observación del arreglo de AMD en un turno de Archil. |
| Archil y reproducibilidad | Dos ensayos incrementales en la nube produjeron las mismas huellas. El segundo verificó la eliminación del disco. Las salidas se reprodujeron también localmente, y los paquetes Windows y Linux coincidieron con los mismos metadatos. | Comprobar la recuperación pública con el paquete autorizado. |
| Workflows y operación | El ensayo de publicación local rechaza rutas y recibos de una revisión obsoleta. CI verifica la revisión sin credenciales y ya comprobó el nuevo arranque de Chromium. | La cadencia sigue abierta. A las 12:38 UTC, el último turno programado seguía siendo el que comenzó a las 02:06:50 UTC. |
| Entrega | El video de 75 segundos se decodificó con audio, y su paquete fijado de 370 archivos se verificó. La rama de revisión se mantiene en el PR abierto. | Autorización para YouTube y X, comprobación anónima del video y confirmación del registro en Archil. |

Las reglas de Archil piden un repositorio público con README, un proyecto construido en Archil, un demo de YouTube accesible por enlace y una publicación en X con ambos enlaces, @archildata y #ArchilHolidayHack. El plazo oficial de X es el 14 de diciembre a las 11:59 p. m. del Pacífico. La medición en producción y la prueba con participantes forman parte de la meta de producto de Night Desk. [Reglas oficiales](https://archil.com/holiday-hackathon)

### Quinta vuelta, base bfc3894

| Área | Evidencia | Criterio abierto |
| --- | --- | --- |
| Personalización y accesibilidad | El recorrido de Chrome abre el escritorio con teclado, sigue Micron, entrega el foco a la llamada confirmada y continúa al laboratorio. El control se ejecuta con un brief anterior y una corrida parcial simulada. [CI](https://github.com/aleksarriola-max/night-desk/actions/runs/49295593193) | Observación con una persona nueva y escucha de los anuncios del laboratorio. |
| Calendario e investigación | La ficha, el escritorio y la descarga distinguen la última hora conocida. La descarga confirmada se probó desde Chrome. El simulador muestra diferencia de EPS en dólares y porcentaje. El recorrido a 200 % verificó la navegación por teclado y los sellos se comprobaron al reconstruir el paquete. | Informe oficial de Micron, cierre regular posterior y observación del plan de AMD en una corrida programada. |
| Archil y publicación | El ensayo aislado verificó 373 archivos y el turno parcial de EDGAR registró un cambio. Chromium comprobó que Morning Brief indicaba la ausencia de un brief completo. La conservación de un brief previo pasó en un escenario de prueba separado. [Ensayo aislado](https://github.com/aleksarriola-max/night-desk/actions/runs/49294265365) | Confirmar la pareja de brief e informe estructurado en producción. La última corrida programada observada sigue en la revisión 02c0d5a de main. [Corrida programada](https://github.com/aleksarriola-max/night-desk/actions/runs/49196172877) |

### Sexta vuelta, base d3f5c15

En Windows pasaron las 234 pruebas de Python de esta revisión. Chromium verificó las rutas de lectura diaria y el candidato de staging. La suite de Windows emitió advertencias de dependencias.

| Área | Evidencia | Criterio abierto |
| --- | --- | --- |
| Uso diario y personalización | Tonight abre el brief y el calendario con la watchlist activa. Se probó seguir a Micron, abrir un filing de prueba, marcarlo como leído y volver al escritorio. Morning Brief enlaza filings y observaciones de EPS que cambiaron. También conserva la visita más reciente al reabrir un brief anterior. [Ensayo de entrada en Pages](https://github.com/aleksarriola-max/night-desk/actions/runs/49312128597) | Observar a una persona nueva completar el recorrido sin ayuda y registrar el tiempo hasta encontrar un dato verificable. |
| Interfaz y accesibilidad | Chrome verificó el flujo por teclado, los controles del calendario, las tablas de Proof y el laboratorio en móvil y escritorio. Se probó el zoom al 200 %. Los archivos de calendario filtrados se verifican contra las huellas de la agenda. | Escuchar los anuncios del laboratorio y del brief con un lector de pantalla. La ventana del Narrador no quedó disponible durante el intento. |
| Frontend y mantenimiento | Watchlist, calendario e historial usan un JavaScript compartido con nombre derivado del contenido. La extracción a su propio archivo mantuvo los bytes generados. Las pruebas del paquete detectan si ese archivo cambia aun después de regenerar el manifiesto. | Medir tiempos de carga en producción después de una publicación autorizada. |
| Calendario e investigación | Se reconfirmaron las cuatro llamadas existentes contra anuncios del emisor. Los índices quedaron enlazados en Earnings Week. Micron comparte hipótesis por URL y muestra rangos sellados de la acción y frente al Nasdaq. | El descubrimiento automático aún no pudo leer los índices de Micron y Oracle. Sigue pendiente conciliar el comunicado de Micron y el siguiente cierre con los sellos. |
| Archil y reproducibilidad | La repetición de staging generó un informe parcial con un cambio verificado de EDGAR y preservó seis hallazgos archivados en un paquete de 374 archivos. Chromium abrió el escritorio desde la entrada de Pages. Los recibos de recuperación e incrementalidad se mantienen en Proof. [Staging verificado](https://github.com/aleksarriola-max/night-desk/actions/runs/49315668335) | Observar la promoción pública con un brief estructurado y medir qué ve el usuario durante el cambio. |
| Operación | El primer ensayo de esta revisión falló al cargar el renderizador sin un analizador HTML opcional. Se separó la configuración de fuentes del analizador, se añadió una regresión local y pasó la repetición en Archil. La última corrida programada observada en producción sigue en la revisión 02c0d5a. [Fallo inicial](https://github.com/aleksarriola-max/night-desk/actions/runs/49314765556) · [Corrida en producción](https://github.com/aleksarriola-max/night-desk/actions/runs/49196172877) | Comprobar la cadencia y el plan completo de fuentes en producción. |
| Entrega | El video local de 75 segundos empieza con el recorrido diario. El ZIP incluye las capturas en video, los subtítulos y los 373 archivos de la revisión f3d9815. La reconstrucción, Chrome y el CI de esa revisión pasaron. [Código de la demo](https://github.com/aleksarriola-max/night-desk/tree/f3d98158d83d22650d746a1d3c399d44413d2693) · [CI de la demo](https://github.com/aleksarriola-max/night-desk/actions/runs/49313555256) | Publicación autorizada, comprobación anónima del video y confirmación de la entrada al concurso. |

### Séptima vuelta, aplicación 195b11d

| Área | Qué quedó verificado | Criterio abierto |
| --- | --- | --- |
| Recorrido diario y Micron | Desde Earnings Week se abre el laboratorio y se llega con teclado a la sección del resultado. Morning Brief conserva el enlace de la watchlist cuando la llamada ya salió del calendario. Chrome cubrió el estado pendiente con el reloj adelantado. | Conciliar el reporte oficial y los cierres con los sellos originales cuando estén disponibles. |
| Recuperación y accesibilidad | Desde Morning Brief se llega al ensayo controlado en Proof. Chrome abrió ambos briefs y verificó su contenido contra el recibo. Los dos briefs abiertos caben en la página de 320 a 1440 px. Se verificaron ocho rutas al 200 % de zoom de Chrome. [Capturas](https://github.com/aleksarriola-max/night-desk/actions/runs/49320169309/artifacts/16774070044) | Observar el recorrido con una persona nueva y escuchar los anuncios con un lector de pantalla. |
| Reproducción | Una copia limpia reconstruyó los 53 replays. También se descargó el paquete de CI, se verificaron 373 archivos y los sellos con sus datos de entrenamiento, y se repitió el recorrido en Chrome sobre esos archivos. [CI](https://github.com/aleksarriola-max/night-desk/actions/runs/49320169309) · [Paquete](https://github.com/aleksarriola-max/night-desk/actions/runs/49320169309/artifacts/16772125260) | Verificar el mismo recorrido desde la URL pública tras la autorización correspondiente. |
| Operación y entrega | El preflight de Pages conservó el brief del sitio público y verificó la entrada bajo el prefijo del proyecto. La ejecución dejó el despliegue desactivado. [Preflight](https://github.com/aleksarriola-max/night-desk/actions/runs/49320991184) · [Artefacto](https://github.com/aleksarriola-max/night-desk/actions/runs/49320991184/artifacts/16773710969) | Confirmar una corrida programada con el informe estructurado en producción y las verificaciones externas de entrega. |

### Octava vuelta, aplicación f399a80

| Área | Evidencia | Criterio abierto |
| --- | --- | --- |
| Experiencia diaria | Una sesión nueva a 390 px siguió a Micron desde Morning Brief con teclado y conservó la selección al recargar. El acceso al resultado sigue visible cuando la llamada sale de la agenda. La recuperación de filtros preserva la semana elegida y devuelve el foco al filtro. | Observar el recorrido con un lector nuevo y registrar dónde necesita ayuda. |
| Interfaz y accesibilidad | Chrome abrió con teclado el brief archivado desde Tonight y comprobó el contraste mínimo de 4.5:1 del indicador parcial y su texto secundario con el informe de Archil. Las ocho rutas estáticas se prueban con JavaScript desactivado. Micron conserva ambos escenarios y sus recibos en ese modo. | Verificar los anuncios con un lector de pantalla y medir la carga desde la versión pública. |
| Calendario y fuentes | El ensayo oficial reconfirmó cuatro horas. Los índices de Micron y Oracle devolvieron HTTP 403 en Chrome y la consulta directa no encontró enlaces reconocibles. El caso tentativo simulado se probó a 390 y 1440 px. El archivo individual y el exportado por watchlist coincidieron y conservaron la última hora y el estado tentativo. [Calendario y diagnósticos](https://github.com/aleksarriola-max/night-desk/actions/runs/49323961750/artifacts/16772078190) | Mejorar el descubrimiento para esos dos emisores y probar la reimportación de una invitación actualizada en un cliente de calendario. |
| Archil y continuidad | El ensayo aislado sobre 0ef263e obtuvo un cambio verificado con cobertura parcial y conservó seis hallazgos. Chrome volvió a abrir la edición archivada con el código corregido. El archivo de la edición coincidió byte por byte con el del ensayo. [Ejecución](https://github.com/aleksarriola-max/night-desk/actions/runs/49327382704) · [Artefacto](https://github.com/aleksarriola-max/night-desk/actions/runs/49327382704/artifacts/16777030581) | Observar un turno programado con informe estructurado y verificar su promoción desde la URL pública tras autorización. |
| Investigación y entrega | Los dos sellos originales se verificaron durante la compilación de 374 archivos y 53 replays. La prueba de retorno posterior a la llamada verificó el acceso al estado pendiente mediante un reloj de prueba. | Contrastar el reporte y el siguiente cierre real con los sellos, verificar la reproducción pública del video y confirmar la inscripción. |

### Verificación con Narrador de Windows

- En Chrome, al activar el escenario de EPS superior de Micron, el historial de voz del Narrador registró la variación frente a la guía, los 11 casos comparables y los rangos históricos de la acción y frente al Nasdaq.
- Para Morning Brief se abrieron dos ediciones simuladas en el mismo perfil y origen local. Chrome mostró un filing nuevo al abrir la segunda, pero el historial del Narrador solo registró la carga de la página. Con la corrección de `6839a8f`, la misma secuencia registró el anuncio de un filing nuevo sin mover el foco al aviso. Pasó también el recorrido automatizado con el brief retenido a 390 y 1440 px.
- La prueba comprobó la transcripción del lector de pantalla integrado en Windows. El historial de Narrador también registró la instrucción para corregir un EPS inválido después de escribir texto en el campo. Quedan por probar otros lectores y el recorrido desde el sitio público.

### Último turno programado observado en producción

La descarga de la corrida programada 49196172877 contiene un `run-report.json` que identifica el commit 02c0d5a y la expresión `30 10 * * *`. GitHub registró el inicio a las 02:06:50 UTC del 14 de diciembre. El informe del agente quedó fechado a las 02:07:33 UTC. Se confirmaron 20 de 20 empresas para las fuentes intentadas, se verificaron cero cambios y el informe registró que no se publicó otro brief. La corrida tiene un artefacto interno del sitio. Sigue pendiente observar un turno del código del PR con la proyección pública estructurada y comprobar la cadencia real. [Corrida programada](https://github.com/aleksarriola-max/night-desk/actions/runs/49196172877) · [Informe descargado](https://github.com/aleksarriola-max/night-desk/actions/runs/49196172877/artifacts/16710576477)

### Rendimiento de la navegación y la portada

El CSS común se separó en una hoja con nombre derivado de su contenido. En ocho rutas equivalentes, el HTML y el CSS bajaron de 170 796 a 105 967 bytes con gzip. Coincidieron las 16 comparaciones de capturas de Chrome a 390 y 1440 px. El preflight verificó la carga bajo el prefijo de Pages. [Preflight](https://github.com/aleksarriola-max/night-desk/actions/runs/49371978529/artifacts/16799402873)

La portada WebP conserva los mismos píxeles que el PNG y bajó de 1 190 687 a 651 600 bytes. En Chrome móvil local, con caché desactivada, 1,5 Mb/s de descarga y 100 ms de latencia simulada, la mediana del fin de la respuesta de la imagen pasó de 6,84 a 3,96 segundos desde la navegación. Se hicieron tres cargas por formato. El paquete verificado incluye ambos formatos. La medición de la versión pública queda pendiente de un despliegue autorizado. [Artefacto](https://github.com/aleksarriola-max/night-desk/actions/runs/49373084835/artifacts/16800861872)

## Resultado

Un analista puede abrir el brief de la mañana y reconstruir qué sabía Night Desk antes del reporte, qué publicó la compañía, qué dijo la dirección, qué hizo la acción y qué evidencia cambiaría la tesis. Un segundo analista puede repetir el flujo con los mismos insumos y comprobar cada afirmación material.

## Entrega de Archil

Fecha límite: lunes 14 de diciembre, 11:59 p. m. PT. Prioridad: un replay íntegro de NVDA y una corrida real sobre Archil. Si una fuente del caso carece de historial verificable, la pantalla debe mostrar esa limitación junto al dato; cualquier escenario manual debe indicar autor y fecha del supuesto.

| Orden | Entregable | Criterio de aceptación |
| --- | --- | --- |
| 1 | Base de release | Las correcciones de cobertura, EPS y vista previa pasan sus regresiones. Registrar resultado en Windows, Linux/CI y Archil como verificaciones independientes. |
| 2 | Evento de referencia | Un trimestre de NVDA con hora de anuncio y fuente, comunicado, trimestre de contraste y precios de una ventana documentada. Guardar un manifiesto con procedencia, fechas, unidades, base y hashes. |
| 3 | Antes del anuncio | El escenario queda fijado con fecha de corte y versión de insumos. Probar que un documento o estimación publicados después del corte no entran. Si falta un consenso histórico, mostrarlo como desconocido o usar un supuesto explícito para la demo. |
| 4 | Después del anuncio | Recalcular EPS publicado, diferencia frente al escenario y retorno observado. Una cita abre el fragmento que respalda cada cifra material. La reacción del precio y la explicación de la tesis aparecen como campos distintos. |
| 5 | Brief | La primera vista muestra el estado de la corrida, evento, dato principal y enlace a evidencia. Vista móvil y teclado permiten recorrer el flujo. Los estados completos, parciales y sin cambios se distinguen en texto. |
| 6 | Prueba de Archil | Con un proceso nuevo, recuperar el contexto del disco. Ejecutar dos veces sobre los mismos insumos y comparar evidencia, resultados y registros. Documentar en README la versión ejecutada y el resultado observado. |
| 7 | Presentación | README ejecutable, video de 60–90 segundos accesible por enlace y borrador de X con ambos enlaces, @archildata y #ArchilHolidayHack. Confirmar acceso anónimo al repo y video y registrar el enlace final de la entrega cuando se publique. |

### Guion del caso

1. Abrir el escenario fechado y mostrar los datos disponibles al corte.
2. Ejecutar el replay y recuperar la memoria desde el disco de Archil.
3. Mostrar una diferencia relevante entre el reporte actual y el trimestre de contraste.
4. Abrir la evidencia de esa diferencia y la ventana del movimiento de mercado.
5. Repetir la verificación. Enseñar el estado que aparece cuando falta una fuente.

## Estándar de producto

### Investigación financiera y evidencia

- Entidad: ticker, identificador estable, trimestre fiscal, hora de publicación con zona horaria y hora de primera observación. Una revisión posterior conserva la versión anterior.
- Afirmación: sujeto, métrica, valor, unidad, moneda, base GAAP o ajustada, período y evidencia. Una diferencia entre bases queda identificada antes de calcular una sorpresa.
- Fuente: empezar con documentos de relaciones con inversionistas y SEC; agregar transcripciones con acceso y uso permitidos. Conservar URL, tipo, fragmento, localizador, fecha y hash.
- Comparación: comunicado frente a consenso histórico, trimestre frente a trimestre, guía actual frente a guía anterior, y Q&A frente a los comentarios preparados. Mantener citas para ambos lados.
- Tesis: hechos, interpretación, evidencia contraria, pregunta pendiente y condición que cambiaría la conclusión. Cada interpretación conserva su vínculo con los hechos que la sustentan.
- Aceptación: fixtures con emisor equivocado, fechas posteriores al corte, dato ausente, cero explícito, EPS de distinta base, documento corregido y transcripción incompleta.

### Escenarios y evaluación

- Usar ventanas predefinidas según la hora del anuncio. Registrar el precio de referencia, el final de la ventana, la política de splits, el benchmark y el calendario de negociación.
- Mostrar retorno bruto y retorno relativo al benchmark con sus insumos. Guardar la sorpresa del EPS como una variable aparte.
- Estimar rangos solo después de definir casos comparables, tamaño de muestra y respaldo mínimo. Si falta evidencia, mostrar casos históricos y abstención.
- Hacer evaluación walk-forward con los datos disponibles en cada evento. Comparar con el historial incondicional del emisor y un baseline agrupado; informar tamaño de muestra, cobertura de intervalos, amplitud y errores por régimen.
- Aceptación: prueba que detecte fuga temporal, splits y anuncios antes/después del cierre; tabla reproducible de resultados fuera de muestra. Cualquier afirmación predictiva requiere evidencia frente al baseline.

### Backend y operación

- Identidad estable por evento y versión de documento. Versionar entradas, reglas y resultados; tratar SQLite como índice reconstruible.
- Modelar captura, normalización, verificación y publicación como etapas con estados explícitos. Publicar el manifiesto de un brief cuando estén disponibles sus artefactos.
- Ejercitar deduplicación, reintentos, dos ejecuciones simultáneas, revisión de una fuente y caída durante la publicación. Mantener el último brief completo disponible en una falla parcial.
- Medir cobertura, tiempo por etapa, deduplicación, fallas por fuente y trabajo rehecho. Comparar la persistencia en Archil con una ejecución nueva usando los mismos insumos.
- Aceptación: recuperar un fallo inducido sin perder evidencia ni duplicar resultados; rederivar desde el manifiesto en un proceso limpio.

### Frontend y workflow

- Entrada: brief con estado de actualización, cambio principal, acciones y evidencia. Navegación por empresa, evento y fecha.
- Detalle: expectativa sellada, publicación, mercado y tesis en orden cronológico. Tabla textual equivalente para las gráficas. Evidencia visible al pulsar o con teclado.
- Revisión: abrir fuente, revisar cálculo, exportar caso y comparar versiones. Una cita histórica conserva su significado al abrir el archivo días después.
- Aceptación: recorrer el flujo con teclado y en móvil, comprobar foco visible y contraste, y probar consultas con fuentes parciales o archivos históricos.

## Dominio demostrable

| Disciplina | Evidencia de dominio |
| --- | --- |
| Análisis de resultados | Caso anotado que reconcilia bases de EPS, distingue guía de resultados y rastrea cambios de discurso con citas. |
| Diseño cuantitativo | Replay sin fuga temporal, comparación con baselines y errores explicados por caso. |
| Ingeniería de datos | Contratos de esquema, ejemplos de revisión y recuperación reproducible. |
| Diseño de producto | Tres tareas observables: orientarse en el brief, comprobar una afirmación y reconstruir el escenario previo. Registrar dónde se atora el usuario y medir de nuevo tras corregir. |
| Operación y comunicación | Runbook con comandos y fallas reales, evidencia de CI/Archil, demo que muestra el flujo y registro de limitaciones conocidas. |

En cada entrega registrar commit, entrada y salida reproducibles, pruebas, entorno, fallas abiertas y responsable de cualquier paso externo. CI, las corridas nuevas de Archil, el video y la publicación se verifican en sus respectivos entornos.

## Evidencia de la entrega al 13 de diciembre de 2026

Archil pide usar su plataforma, ofrecer un repositorio público con instrucciones, publicar una demo en YouTube accesible por enlace y registrar la entrada en X. La entrada en X debe estar visible antes de las 11:59 p. m., hora del Pacífico, del 14 de diciembre. [Reglas oficiales](https://archil.com/holiday-hackathon)

| Criterio | Evidencia disponible | Estado |
| --- | --- | --- |
| Uso de Archil | La ejecución fijada verifica los resultados de la SEC, recupera los dos sellos y prueba la recuperación de una publicación interrumpida. [CI y Archil](https://github.com/aleksarriola-max/night-desk/actions/runs/48995767447) | Verificado para esta revisión |
| Turno nocturno en main | GitHub registró el evento `schedule` en `main`, commit `bde91cf22fbab046104d25562c0f5b5d5202ca2f`, intento 1, a las 02:11:33 UTC del 13 de diciembre. El log de Archil reportó cobertura 20/20, cero errores de ingesta y cero cambios verificados. Se descargó el artefacto y su brief coincide con el log. La revisión desplegada subía únicamente `out/site`. El emparejamiento con `run-report.json` requiere una corrida de la revisión que lo publica. El workflow fijado al commit de producción confirma las 10:30 UTC del cron. El 13 de diciembre a las 10:50 UTC, la API solo mostraba la corrida de las 02:11:33 UTC. La puntualidad sigue pendiente. [Corrida programada](https://github.com/aleksarriola-max/night-desk/actions/runs/49055041236) · [Artefacto](https://github.com/aleksarriola-max/night-desk/actions/runs/49055041236/artifacts/16650594208) | Primera corrida automática verificada con el log y el brief. Informe estructurado y cadencia pendientes |
| Código e instrucciones | El README de la revisión fijada se leyó sin iniciar sesión. El flujo local reconstruye los casos a partir de JSON. [Revisión del código](https://github.com/aleksarriola-max/night-desk/tree/e1a0e23e116ad773d1626bb0bc5f04c3280eaab9) | Acceso público comprobado |
| Reproducción para jueces | Se descargó la revisión fijada sin credenciales y se reconstruyeron los 21 casos en un directorio limpio. El registro de casos, la evaluación walk-forward, el análisis por umbrales y los puntos de control coinciden con el ZIP de la demo. El verificador de esa misma revisión validó los 150 archivos y exigió los dos sellos registrados. | Verificado en Windows |
| Revisión de investigación actual | La revisión `a31910b165e55ce3abee1dd86e7b8f5ba471855a` reconstruye 53 casos, 52 elegibles para el estudio. El paquete local verifica 344 archivos e incluye los dos sellos de Micron y sus versiones exactas de entrenamiento. Los tres trabajos de CI pasaron y los 170 tests del repositorio pasaron en Windows. [Código fijado](https://github.com/aleksarriola-max/night-desk/tree/a31910b165e55ce3abee1dd86e7b8f5ba471855a) · [CI](https://github.com/aleksarriola-max/night-desk/actions/runs/49124101697) · [Paquete](https://github.com/aleksarriola-max/night-desk/actions/runs/49124101697/artifacts/16680107887) | Verificado para esta revisión |
| Sello prospectivo de NVIDIA | El caso Q3 FY2027 reconstruye el contexto histórico al corte. El registro de sellos prospectivos contiene los dos recibos de Micron. Para el siguiente trimestre de NVIDIA, la página oficial aún muestra que la fecha del próximo evento se anunciará más adelante. Para preparar el sello hacen falta la hora oficial, una referencia de EPS fechada con su base y una captura de Archil estrictamente anterior al anuncio. [Calendario oficial de NVIDIA](https://investor.nvidia.com/financial-info/financial-reports/) | Pendiente |
| Evidencia de la demo | El ZIP coincide con la huella de GitHub Actions. Se verificaron sus 150 archivos, los 21 casos, los resultados históricos y los dos sellos fijados. [Paquete de revisión](https://github.com/aleksarriola-max/night-desk/actions/runs/48995767447/artifacts/16625489718) | Verificado. GitHub solicita iniciar sesión para descargar el ZIP |
| YouTube | Video local de 62 segundos con narración y subtítulos. SHA-256 del MP4 con subtítulos impresos: `230654717147209410877bce8ee2819c4467fdb99e5f3aca20af4b3ad0757b17`. | Falta autorización, carga y verificación de reproducción por enlace |
| X | Borrador con el repositorio, la mención a @archildata y #ArchilHolidayHack. | Falta autorización, enlace de YouTube y verificación del post publicado |
| Registro personal | La página del concurso ofrece el registro mediante Archil. | Estado sin verificar |
| Micron Q1 FY2027 | Los dos sellos se recuperaron de Archil y sus rangos se recalcularon con las versiones de entrenamiento fijadas. Ambos enlaces de guía se probaron con teclado a 320 px. Llevan al piso de $37,15 de la banda del emisor. El punto medio sellado es $38,15 de EPS ajustado. [Recibos y estado](https://github.com/aleksarriola-max/night-desk/actions/runs/49115098378/artifacts/16676248044) | Pendiente del comunicado y del siguiente cierre regular |


### Cómo repetir los controles de la revisión actual

```bash
python -m pip install -r requirements.txt
python scripts/build_replays.py out/judge-current --local --with-pinned-seals
python -m nightdesk.cli replay out/judge-current/input.json --verify out/judge-current/replay.json
python scripts/replay_bundle.py verify out/judge-current --seal-registry examples/upcoming/verified-seals.json
```

| Control | Evidencia y alcance |
| --- | --- |
| Caso principal NVDA Q3 FY2027 | El paquete fija el insumo y las fases. Las fuentes de resultados, mercado y llamadas se verifican en el trabajo `archil-replay`. La visita con teclado llevó desde las condiciones de la tesis a la observación correspondiente a 320 y 1440 px. [Reconstrucción y verificación de fuentes](https://github.com/aleksarriola-max/night-desk/actions/runs/49063033864) · [Revisión de navegación y pruebas](https://github.com/aleksarriola-max/night-desk/actions/runs/49060098551) |
| Evaluación walk-forward | La revisión contiene 53 casos y 52 son elegibles. Once permiten puntuar ambos métodos del emisor y dos permiten además puntuar el rango de pares. En los once eventos comunes, los intervalos nominales del 50 % cubrieron 5 retornos de la acción con el historial del emisor y 4 con el rango condicionado. Ambos cubrieron 5 retornos relativos al Nasdaq. La puntuación media de intervalo (menor es mejor) pasó de 24,53 a 24,29 para la acción y de 24,23 a 23,83 frente al índice. El rango condicionado fue más ancho en ambas medidas. Micron aporta 9 de los 11 eventos comunes. Al puntuar únicamente los otros dos eventos con sus intervalos originales, la diferencia condicionada menos historial es de −0,70 para la acción y −0,34 frente al índice. Dos eventos aportan evidencia limitada sobre la generalización a otros emisores. [Código fijado](https://github.com/aleksarriola-max/night-desk/tree/d5830b98d726f90c33b1fb86f5d752ac7897dce4) · [Datos de la corrida](https://github.com/aleksarriola-max/night-desk/actions/runs/49110083374/artifacts/16674832050) |
| Consultas históricas de llamadas | En el turno aislado se verificaron 4 de 4 páginas previstas. Archil devolvió las dos de AMD Q3 FY2024 y las de comentarios preparados de Micron Q3 y Q4 FY2026 al consultar sus cortes de verificación. Las consultas previas devolvieron cero. La comparación de las sesiones de analistas de Micron cita transcripciones de terceros y corrobora el calendario de capacidad con los PDF de Micron. El cotejo del Q&A con audio original sigue pendiente. [Recibos del turno](https://github.com/aleksarriola-max/night-desk/actions/runs/49078276865/artifacts/16660907089) |
| Recuperación y operación | Se descargó el artefacto del turno aislado con fallos simulados de AMD y Broadcom y se verificó su SHA-256 de GitHub. Contiene el diagnóstico del intento retenido, la vista previa y el último brief publicado. Este último coincide byte por byte con el de un turno anterior. A las 13:28 UTC del 13 de diciembre, GitHub seguía mostrando una sola ejecución programada para la revisión vigente de `main`. El informe estructurado y el plan de transcripciones siguen pendientes de observar en un turno programado de producción. [Diagnóstico verificado](https://github.com/aleksarriola-max/night-desk/actions/runs/49110714717/artifacts/16674358343) · [Corrida programada en main](https://github.com/aleksarriola-max/night-desk/actions/runs/49055041236) |
| Publicación simultánea y recuperación | Dos ejecuciones de Archil invocaron el publicador en el mismo espacio de prueba. La primera entró en la sección protegida y siguió sin emitir otro brief porque no había cambios. La segunda recibió la respuesta de bloqueo y su intento no quedó registrado. En el mismo control, una caída después de escribir el registro dejó el diario pendiente. Tras retirar el bloqueo residual del proceso de prueba que ya había terminado, otro proceso revirtió la escritura parcial, confirmó el nuevo brief y comprobó que los dos hallazgos eran únicos. La intervención sobre el bloqueo fue manual y ocurrió en el espacio aislado. [CI y Archil](https://github.com/aleksarriola-max/night-desk/actions/runs/49108920678) |
| Revisión y exportación | Las dos descargas de un caso se verificaron byte por byte y reprodujeron NVDA. La comparación a 320 px exportó las cuatro filas visibles de Broadcom con retorno negativo, con base de EPS y ventana de mercado. Las pruebas de teclado y ancho cubren el recorrido técnico. La observación con un segundo analista sigue pendiente. [Exportación de caso](https://github.com/aleksarriola-max/night-desk/actions/runs/49060529933) · [Comparación y CSV](https://github.com/aleksarriola-max/night-desk/actions/runs/49060937016) |
## Verificación pública del 14 de diciembre

GitHub Pages sirvió el manifiesto de la revisión fusionada `f497191399880b6c2c566ec0d999792d22ab9b82`. Se descargaron Morning Brief, Proof, Earnings Week, el calendario, el brief archivado y los cinco recibos de recuperación, procesamiento incremental y bifurcaciones de Micron. Se comprobaron los bytes y SHA-256 de los diez archivos contra el manifiesto. Una segunda lectura del manifiesto devolvió los mismos bytes.

El estado estructurado de producción sigue pendiente. Pages conserva el brief del 12 de diciembre. El repositorio carece de la variable `NIGHTDESK_PUBLISH_NIGHTLY` y la revisión fusionada dispone del artefacto de CI necesario para una futura promoción autorizada.

La prueba automatizada `verify_first_visit_setup` pasó en Chrome contra Pages a 390 y 1440 píxeles CSS con perfiles nuevos y reloj fijo. Verificó seguir Micron, el filtro del brief, la agenda personalizada, ambos escenarios y su enlace a Proof, la persistencia de preferencias, el replay de NVIDIA y la ruta al resultado de Micron después del evento. Falta observar la primera visita con lectores independientes.
