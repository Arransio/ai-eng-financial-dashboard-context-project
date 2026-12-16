# Informe de caching

Qué he cacheado en el proyecto, dónde, durante cuánto tiempo y por qué. También lo que he
decidido no cachear. Rama: `feature/caching-optimisation`.

## Un aviso antes de empezar

Este proyecto es pequeño: la API no tiene base de datos, genera 360 movimientos de prueba en
memoria, y todos los endpoints responden en 2 o 3 milisegundos. Así que no voy a vender que
el caching aquí cambia la vida a nadie. Lo he tratado como lo haría en un proyecto de verdad:
medir primero, cachear solo lo que tiene sentido y dejar escrito el porqué.

Tampoco tengo telemetría de tráfico real, así que la frecuencia de llamadas la estimo a partir
de lo que hace el frontend.

## Cómo he medido

- **Backend.** He añadido a `main.py` el middleware de tiempos del enunciado, que escribe una
  línea por petición con lo que tarda y si salió de caché. Además he lanzado 400 peticiones
  seguidas a cada endpoint contra el servidor arrancado, tres rondas, alternando la caché
  apagada y encendida para que el ruido de la máquina afecte igual a las dos.
- **Frontend.** He cronometrado las dos funciones que calculan los datos del dashboard y he
  mirado qué archivos de JavaScript se piden al cargar.

`/health` no hace nada y tarda unos 1,2 ms. Eso es lo que cuesta FastAPI más la red, y es el
suelo: ningún endpoint puede bajar de ahí.

## Decisiones en el backend

### Repaso de todos los endpoints

| Endpoint | Qué cuesta | Cada cuánto se llama | Cada cuánto cambian los datos | ¿Cacheo? |
|---|---|---|---|---|
| `/health` | Nada | Lo llamaría un monitor cada pocos segundos | No hay datos | No |
| `/api/metrics` | Generar los datos, filtrar, y serializar 360 filas (26 kB) | Una vez por cada carga del dashboard, siempre igual | Una vez al día | **Sí** |
| `/api/metrics/summary` | Generar, filtrar y agrupar por periodo | Sería el típico de un gráfico: se repite con los mismos parámetros | Una vez al día | **Sí** |
| `/api/metrics/b2b` y `/b2c` | Como `/api/metrics` pero con menos filas | Nadie lo llama ahora mismo | Una vez al día | Solo los datos base |
| `/api/metrics/facets` | Generar y recorrer la lista | Una vez al montar unos filtros | Una vez al día | Solo los datos base |
| `/api/metrics/categories/top` | Generar y sumar por categoría | Nadie lo llama ahora mismo | Una vez al día | Solo los datos base |
| `/api/metrics/alerts` | Generar, agrupar y comparar | Nadie lo llama ahora mismo | Una vez al día | Solo los datos base |
| `/api/metrics/comparison` | Generar y filtrar dos rangos | Depende de las fechas que elija cada uno | Una vez al día | Solo los datos base |

Los datos "cambian una vez al día" porque son de prueba con una semilla fija: salen siempre
los mismos, pero las fechas se calculan a partir del día de hoy.

### Lo primero que vi: todos los endpoints repetían el mismo trabajo

Los ocho endpoints de datos empezaban igual, generando los 360 movimientos desde cero. Lo
medí por separado:

| Trabajo | Tiempo |
|---|---|
| Generar los 360 movimientos | 0,77 ms |
| Convertirlos al esquema de respuesta | 0,32 ms |
| Hacer el resumen mensual | 0,36 ms |

Generar los datos es lo más caro de cada petición y el resultado es idéntico siempre. Era el
candidato más claro, y además beneficia a todos los endpoints de golpe.

### Qué he cacheado

Hay dos niveles, los dos en memoria dentro del proceso (`backend/app/cache.py`, una clase
pequeña con caducidad y un tope de entradas):

**1. Los datos base, para todos los endpoints**

- **Qué:** la lista de movimientos (`get_movements()` en `routes.py`).
- **TTL:** 5 minutos.
- **Clave:** el día de hoy.

**2. La respuesta ya montada de `/api/metrics`**

- **Coste:** es el endpoint con la respuesta más grande (360 filas, 26 kB).
- **Frecuencia:** es el único que usa el dashboard, una vez por carga y siempre sin filtros, o
  sea que la consulta es idéntica para todo el mundo.
- **TTL:** 60 segundos.
- **Clave:** el día más todos los filtros (`start_date`, `end_date`, `category`,
  `operation_type`).

**3. La respuesta ya montada de `/api/metrics/summary`**

- **Coste:** es de los que más tardaban sin caché, porque además de generar tiene que agrupar.
- **Frecuencia:** hoy no lo llama nadie. Lo elijo porque es el endpoint pensado para pintar
  gráficos, que es justo el patrón de "la misma consulta una y otra vez".
- **TTL:** 60 segundos.
- **Clave:** el día más `group_by` y todos los filtros.

En los dos endpoints guardo el JSON ya serializado, no los objetos. Si guardara los objetos,
FastAPI volvería a validarlos y a serializarlos en cada petición y me ahorraría bastante menos.

Para poder ver qué pasa, estos dos endpoints devuelven una cabecera `X-Cache` con `HIT` o
`MISS`.

### Resultado

Mediana de 400 peticiones, tres rondas:

| Endpoint | Sin caché | Con caché |
|---|---|---|
| `/health` (referencia) | 1,17 ms | 1,25 ms |
| `/api/metrics` | 3,30 ms | 1,21 ms |
| `/api/metrics/summary` | 3,40 ms | 1,15 ms |
| `/api/metrics/summary?group_by=day` | 3,63 ms | 1,23 ms |
| `/api/metrics/b2b` | 2,93 ms | 1,93 ms |
| `/api/metrics/facets` | 2,61 ms | 1,37 ms |
| `/api/metrics/categories/top` | 3,05 ms | 1,25 ms |
| `/api/metrics/alerts` | 3,78 ms | 1,98 ms |
| `/api/metrics/comparison` | 3,41 ms | 1,56 ms |

Los dos endpoints con la respuesta cacheada se quedan en lo mismo que tarda `/health`, es
decir, ya no hacen trabajo propio. Los demás mejoran solo por no regenerar los datos.

En el log del middleware se ve igual:

```
GET /api/metrics -> 200 | 37.8ms | cache=MISS
GET /api/metrics -> 200 | 0.7ms | cache=HIT
GET /api/metrics -> 200 | 0.8ms | cache=HIT
```

(La primera tarda tanto porque es la primera petición del servidor recién arrancado.)

### ¿Y con más datos?

El enunciado pide probar con volumen realista. Aquí no hay base de datos que rellenar, así que
hice la prueba a mano multiplicando los datos por 50, sin dejarlo en el código:

| Con 18 000 movimientos | Tiempo |
|---|---|
| Generar | 95 ms |
| Convertir al esquema | 71 ms |
| Resumir | 30 ms |

Con ese tamaño cada petición pasaría de 100 ms, y ahí la caché ya no sería un detalle: es la
diferencia entre 100 ms y 1 ms.

### Invalidación

No hay endpoints de escritura, así que ahora mismo nada puede cambiar los datos desde fuera.
Aun así está resuelto de dos formas:

- **Cambio de día.** Es lo único que cambia los datos hoy. Como el día forma parte de la
  clave, al cambiar la fecha las entradas de ayer dejan de usarse y se generan las nuevas.
- **A mano.** `invalidate_metrics_cache()` vacía los dos niveles. Está preparada para que la
  llame cualquier operación de escritura que se añada. Hay un test que simula que los datos
  cambian: mientras no se invalida se sigue sirviendo lo viejo, y después de invalidar la
  siguiente petición ya trae lo nuevo.

Y como red de seguridad, todo caduca solo por TTL.

### Datos privados

No aplica. No hay usuarios ni sesiones, todas las respuestas son iguales para cualquiera que
las pida, así que compartir la clave de caché no filtra nada. Si algún día hay login y datos
por usuario, la clave tendría que incluir el usuario.

## Decisiones en el frontend

El frontend es React con Vite (no Next.js), así que uso `React.lazy`.

### Lazy loading

Los dos componentes que se cargan en diferido son los gráficos:

- `IncomeOutcomePlot` (`income-outcome-plot.tsx`)
- `ProfitPercentPlot` (`profit-percent-plot.tsx`)

Tengo que ser claro en una cosa: esto no lo he hecho en esta tarea, lo hice en la auditoría de
rendimiento anterior y ya estaba en `main`. Aquí lo he revisado y lo documento, porque son
los únicos dos componentes del proyecto donde tiene sentido.

Por qué está justificado:

- Son los únicos que usan Recharts, que es con diferencia lo que más pesa: 343 kB (101 kB
  comprimido), frente a 216 kB (69 kB) de todo lo demás junto.
- La cabecera y las cuatro tarjetas de KPI no necesitan Recharts para nada. Antes tenían que
  esperar a que se descargara entero.
- En móvil los gráficos quedan por debajo de las tarjetas, fuera de pantalla. Solo se piden
  cuando haces scroll hasta ellos. Quien entra, mira los KPIs y se va, nunca descarga Recharts.

El resto de componentes (cabecera, tarjetas) son pequeños y se ven nada más entrar, así que
cargarlos en diferido solo añadiría un parpadeo.

### useMemo

En `use-financial-data.ts` había tres estados: los KPIs, la serie mensual y el de carga. Los
dos primeros en realidad se calculan a partir de los movimientos, así que ahora guardo solo
los movimientos y lo demás lo derivo.

Medí las dos funciones con 360 movimientos:

| Función | Tiempo |
|---|---|
| `computeKPIs` | 0,009 ms |
| `computeMonthlyData` | 0,57 ms |

- **`computeMonthlyData` va con `useMemo`**, dependiendo de `[movements]`. Tarda 60 veces más
  que la otra porque crea una fecha y la formatea por cada movimiento. Y hay un motivo más
  importante que el tiempo: el resultado es el array que reciben los gráficos. Con `useMemo`
  es el mismo array en cada render, y los gráficos solo se redibujan cuando los datos cambian
  de verdad. Redibujar los gráficos es lo más caro que hace esta página.
- **`computeKPIs` no lleva `useMemo`**. Son cuatro sumas y tarda 9 microsegundos. Memoizarlo
  sería justo lo que el enunciado dice que no hagamos.

El beneficio hoy es pequeño, porque el componente se renderiza pocas veces. Donde se notará
es cuando se añadan filtros o cualquier otro estado al dashboard: cada cambio volvería a
renderizar, y sin el `useMemo` se recalcularía la serie y se redibujarían los dos gráficos
aunque los datos fueran los mismos.

## Intercambios reconocidos

**Frescura contra rendimiento, en los 60 segundos de las respuestas.** Cachear significa que
alguien puede ver datos de hace un minuto. Para este caso me parece aceptable: son cifras
agregadas de un panel financiero (totales, márgenes, evolución mensual), no un saldo en tiempo
real ni algo sobre lo que se opere al momento. Nadie toma una decisión distinta porque el
total del año lleve 60 segundos de retraso. Si fueran movimientos de una cuenta que el usuario
acaba de crear y espera ver, 60 segundos sería demasiado, y ahí invalidaría al escribir en vez
de fiarme del TTL.

Con los datos de prueba actuales este riesgo es teórico, porque los datos no cambian durante
el día. He elegido el TTL pensando en qué pasaría con datos reales.

**Por qué 5 minutos para los datos base y no más.** Podrían vivir todo el día, porque solo
cambian con la fecha. Pongo 5 minutos para que, si mañana esto lee de una base de datos, el
valor por defecto no sea una barbaridad.

**Memoria contra aciertos.** Cada combinación distinta de filtros es una entrada nueva.
Alguien podría pedir miles de rangos de fechas diferentes y llenar la memoria, así que la
caché de respuestas tiene un tope de 256 entradas y tira la más antigua.

**Caché en el proceso contra Redis.** Elegí en proceso porque la API corre en un solo
contenedor y no quería meter un servicio más para datos de prueba. El coste: si se levantan
varios procesos, cada uno tiene su copia y `invalidate_metrics_cache()` solo limpia la del
proceso que la llama. Con más de una instancia habría que pasar a Redis.

## Qué no se cacheó y por qué

- **`/health`.** Sirve para saber si la API está viva ahora mismo. Si lo cacheo podría decir
  que está bien cuando no lo está. Y no hay nada que ahorrar.
- **`/api/metrics/comparison`.** Lo consideré. Recibe dos fechas libres, así que casi cada
  petición sería distinta: muchas entradas y pocos aciertos. Se queda con la caché de los datos
  base, que sí le sirve.
- **`b2b`, `b2c`, `facets`, `categories/top` y `alerts`.** No les cacheo la respuesta porque
  ahora mismo no los llama nadie y no tengo forma de justificar la frecuencia. Ya se benefician
  de los datos base. Si la telemetría enseña que alguno recibe tráfico repetido, añadirlo son
  unas pocas líneas.
- **`computeKPIs` en el frontend.** Explicado arriba: demasiado barato para memoizarlo.
- **Caché del navegador (`Cache-Control`).** No lo he puesto. Sería el siguiente paso lógico
  para `/api/metrics`, pero entonces la invalidación ya no depende del servidor y quería
  dejar eso para cuando haya datos reales.

## Comprobaciones

- Tests del backend: pasan los 28 (los 19 que había más 9 nuevos de caché: caducidad, tope de
  entradas, que la segunda petición sale de caché, que filtros distintos no comparten entrada,
  la invalidación y el cambio de día).
- Frontend: tests, lint y build pasan.
- El dashboard en el navegador enseña los mismos números y gráficos que antes, con una sola
  petición a la API.
