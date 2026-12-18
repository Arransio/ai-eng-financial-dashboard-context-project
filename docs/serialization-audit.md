# Auditoría de serialización del backend

Repaso de todos los endpoints de la API para ver qué devuelve cada uno y dejarlos con un
esquema de respuesta claro. Rama: `feature/serialization-audit`.

## Antes de empezar: no hay auth ni base de datos

El enunciado recomienda empezar por las rutas de autenticación, pero este proyecto no tiene.
No hay registro, login ni usuarios, y tampoco base de datos ni ORM: los movimientos se
generan en memoria con datos de prueba. Así que aquí no hay contraseñas, tokens ni emails que
se puedan escapar por una respuesta.

Lo más parecido a "devolver el objeto del ORM tal cual" es devolver el modelo interno
`FinancialMovement` directamente, y eso sí pasaba en tres rutas.

Tampoco hay endpoints de escritura (todo son `GET`), así que no hay esquemas de entrada que
separar de los de salida. Lo que entra son parámetros de la URL y ya estaban validados
(valores cerrados, fechas y límites). Si mandas algo raro devuelve un 422.

## Cómo lo he mirado

Para cada endpoint me he preguntado qué recibe, qué debería devolver y qué devolvía de verdad.
Para decidir qué campos hacen falta he mirado quién lo usa: el único cliente es el dashboard,
que solo llama a `GET /api/metrics` y de cada movimiento lee la fecha, el importe y el tipo
de operación.

## Los endpoints y cómo estaban

| Ruta | Para qué sirve | Qué devolvía | Estado |
|---|---|---|---|
| `/health` | Saber si la API está viva | Un `dict` suelto, sin `response_model` | ❌ Sin serializar |
| `/api/metrics` | Lista de movimientos (la usa el dashboard) | El modelo interno entero | ⚠️ Parcial |
| `/api/metrics/b2b` | Movimientos B2B | El modelo interno entero | ⚠️ Parcial |
| `/api/metrics/b2c` | Movimientos B2C | El modelo interno entero | ⚠️ Parcial |
| `/api/metrics/categories/top` | Categorías con más importe | Esquema propio, con un campo de sobra | ⚠️ Parcial |
| `/api/metrics/facets` | Opciones para los filtros | Esquema propio | ✅ Bien |
| `/api/metrics/summary` | Ingresos, gastos y neto por periodo | Esquema propio | ✅ Bien |
| `/api/metrics/comparison` | Un periodo contra el anterior | Esquema propio | ✅ Bien |
| `/api/metrics/alerts` | Periodos con gasto disparado | Esquema propio | ✅ Bien |

En total: 1 sin serializar, 4 a medias y 4 que ya estaban bien.

## Qué había que arreglar y por qué

**`/health`**. Devolvía un diccionario hecho a mano. Funciona, pero el contrato no está
escrito en ningún sitio: si alguien añade una clave al diccionario, sale por la API sin que
nada avise. Ahora tiene su esquema (`HealthResponse`) y solo puede devolver `{"status": "ok"}`.

**Los tres listados** (`/api/metrics`, `/b2b` y `/b2c`). Devolvían el modelo interno con sus
cinco campos. Dos problemas:

- Sobran datos. El dashboard usa tres campos y los otros dos (`category` y `business_type`)
  viajaban en los 360 movimientos para nada. En `/b2b` y `/b2c` además `business_type` es
  absurdo, porque la propia ruta ya te dice de qué tipo son.
- La respuesta estaba atada al modelo interno. Cualquier campo que se le añada mañana para
  uso interno habría salido por la API automáticamente.

Ahora los tres devuelven `MovementListItem`, que solo tiene `create_date`, `amount` y
`operation_type`. Comparten esquema porque a los tres les vale la misma lista de campos.

**`/api/metrics/categories/top`**. Cada elemento repetía el `operation_type`, que es justo lo
que el cliente manda en la URL. No aporta nada, así que lo he quitado. Ahora devuelve
`category` y `total_amount`.

**Los otros cuatro** ya tenían su esquema con los campos justos. No les he cambiado la forma,
solo he movido sus esquemas al mismo archivo que los demás.

## Decisiones

- **Un archivo para los contratos.** Todos los esquemas de respuesta están en
  `backend/app/schemas.py`. `FinancialMovement` se queda en `routes.py` como modelo interno y
  ya no se devuelve en ninguna ruta.
- **Campos escritos uno a uno.** Prefiero que se vea qué sale exactamente antes que heredar
  del modelo interno y fiarme.
- **No se pierde información.** Lo que he quitado de las respuestas se sigue pudiendo sacar:
  la categoría con el filtro `category` o con `categories/top`, y el tipo de negocio con las
  rutas `/b2b` y `/b2c`. Si algún día hace falta ver esos campos fila a fila, lo suyo es crear
  un esquema de detalle aparte y no volver a engordar el listado.
- **Relaciones anidadas.** No hay ninguna, los datos son planos, así que no ha habido que
  decidir nada aquí.
- **He tocado el frontend.** Al cambiar lo que devuelve la API he actualizado el tipo de
  TypeScript y los datos de ejemplo para que coincidan, que es lo que pide la regla de
  contratos del repo.

## Cuánto se ahorra

Tamaño del JSON sin comprimir, sin filtros:

| Ruta | Antes | Después |
|---|---|---|
| `/api/metrics` (360 movimientos) | 41,7 kB | 26,1 kB |
| `/api/metrics/b2b` (203) | 23,6 kB | 14,7 kB |
| `/api/metrics/b2c` (157) | 18,1 kB | 11,4 kB |
| `/api/metrics/categories/top` | 313 B | 205 B |

Más o menos un 37 % menos en los listados.

## Comprobaciones

- Tests del backend: pasan los 19. Había 15; he tenido que adaptar 5 porque comprobaban los
  filtros leyendo campos que ya no se devuelven (ahora comparan contra los datos internos), y
  he añadido 4 que vigilan el contrato: que todas las rutas tengan `response_model`, que el
  modelo interno no aparezca en la documentación y que los listados devuelvan solo sus tres
  campos.
- Frontend: tests, lint y build pasan, y el dashboard enseña los mismos números que antes.
- He lanzado peticiones reales con el servidor arrancado a `/health`, `/api/metrics`,
  `/api/metrics/b2b`, `/api/metrics/categories/top`, `/api/metrics/facets` y
  `/api/metrics/comparison`, y lo que devuelven coincide con su esquema. `/docs` carga bien y
  enseña los esquemas nuevos.

## Cómo queda

| Ruta | `response_model` | Estado |
|---|---|---|
| `/health` | `HealthResponse` | ✅ |
| `/api/metrics` | `list[MovementListItem]` | ✅ |
| `/api/metrics/b2b` | `list[MovementListItem]` | ✅ |
| `/api/metrics/b2c` | `list[MovementListItem]` | ✅ |
| `/api/metrics/categories/top` | `list[TopCategoryItem]` | ✅ |
| `/api/metrics/facets` | `MetricsFacets` | ✅ |
| `/api/metrics/summary` | `list[MetricsSummaryItem]` | ✅ |
| `/api/metrics/comparison` | `MetricsComparison` | ✅ |
| `/api/metrics/alerts` | `list[MetricsAlert]` | ✅ |

## Cosas que he visto y no he tocado

No son de serialización, pero las dejo apuntadas:

- Ninguna ruta comprueba que la fecha de inicio sea anterior a la de fin. En `comparison`, si
  las mandas al revés, calcula un periodo anterior sin sentido en vez de dar error.
- El CORS está abierto a cualquier origen.
- Las dependencias del backend no tienen versión fijada.
- Si hubiera algún cliente fuera de este repo leyendo los campos que he quitado, dejaría de
  recibirlos. En el repo no hay ninguno.
