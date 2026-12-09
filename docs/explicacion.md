# Cómo funciona el sistema

## 1. Visión general

Hay cuatro procesos, cada uno en su contenedor:

- **web** (Nginx): solo entrega los archivos de la aplicación Angular. No participa en la
  comunicación Ice.
- **servidor** (Python): toda la lógica de negocio. Es el único que accede a la base de datos.
  Publica el objeto `ServicioRestaurante` en un endpoint **WebSocket** (`ws`), porque un
  navegador no puede abrir conexiones TCP crudas.
- **boletas** (Java): publica `ServicioBoletas` en un endpoint **TCP**. Solo lo llama el servidor.
- **db** (PostgreSQL): pedidos, pagos y boletas. Lo que no está aquí se pierde al reiniciar.

Recorrido de un pedido:

1. El garzón pulsa *Enviar a cocina*. El componente llama a `RestauranteService.crearPedido`,
   que invoca `crearPedido` por Ice sobre WebSocket.
2. Un hilo del thread pool del servidor ejecuta `ServicioRestauranteI.crearPedido`
   (`servidor/servicio.py`), que llama a `LogicaRestaurante.crear_pedido` (`servidor/negocio.py`):
   valida, guarda el pedido en una transacción y devuelve el `Pedido`.
3. El servidor llama a `Notificador.notificar`, que envía `pedidoActualizado(pedido)` a
   cada navegador suscrito, de forma **asíncrona**, y responde al garzón sin esperar esos avisos.
4. Cada navegador recibe el callback en su `ObservadorI` y actualiza su lista de pedidos: la
   cocina ve aparecer el pedido.

## 2. El contrato Slice (`slice/Restaurante.ice`)

Es la única definición de tipos y operaciones. De él se generan el código Python, Java y
TypeScript al construir las imágenes. No se modificó.

- `struct` (Plato, Mesa, Pedido, Cuenta…) se transmiten por valor.
- `EstadoPedido` es un `enum`; en la base se guarda con su nombre (`'Pendiente'`, …).
- Las excepciones `PedidoInvalido` y `EstadoInvalido` llevan un `motivo` que la pantalla
  muestra tal cual.
- Las operaciones marcadas `idempotent` (consultas y `emitir`) pueden repetirse sin cambiar el
  resultado. Ice puede reintentarlas solo si una conexión falla a mitad de camino; con las
  demás no lo hace si existe la posibilidad de que el servidor ya las haya ejecutado.
- `suscribir(Ice::Identity)` recibe solo la **identidad** del observador, no un proxy: el
  servidor arma el proxy sobre la conexión por la que llegó la llamada (ver sección 4).

## 3. Servidor Python (`servidor/`)

| Archivo | Responsabilidad |
|---|---|
| `main.py` | Arranque: configuración Ice, espera a la base, crea el pool de conexiones, publica el servant, inicia el hilo de boletas, apaga ordenadamente con SIGTERM. |
| `servicio.py` | Servant de `ServicioRestaurante`: traduce cada operación a la lógica y dispara las notificaciones. |
| `negocio.py` | Reglas de negocio y SQL. Cada operación es una transacción. |
| `observadores.py` | Lista de observadores protegida con un candado y envío asíncrono de callbacks. |
| `boletas.py` | Cliente del servicio Java con timeout y el hilo de reintento de boletas pendientes. |

### Concurrencia

- **Thread pool:** `Ice.ThreadPool.Server.Size=4` y `SizeMax=8` (`config/servidor.cfg`). Ice
  atiende hasta 8 peticiones a la vez, cada una en su hilo.
- **Pool de conexiones a la base:** `psycopg_pool.ConnectionPool` con hasta `SizeMax + 1`
  conexiones (una por hilo de Ice y otra para el hilo de boletas). Cada operación toma su propia
  conexión, de modo que las transacciones de dos hilos no se mezclan.
- **Transacciones:** `LogicaRestaurante._cursor()` entrega un cursor dentro de una transacción:
  *commit* al salir del bloque `with` y *rollback* si se lanzó una excepción (por ejemplo,
  `PedidoInvalido`).
- **Bloqueos de fila (`SELECT … FOR UPDATE`):**
  - `cobrar_mesa` bloquea la fila de la mesa. Si dos cajas cobran la misma mesa a la vez, la
    segunda transacción espera; cuando la primera hace commit, la segunda ya no encuentra
    pedidos por pagar y lanza `EstadoInvalido`. Resultado: **un solo pago**.
  - `cambiar_estado` bloquea la fila del pedido: dos clics simultáneos no pueden avanzarlo dos veces.
- **Pedidos duplicados:** la columna `solicitud_id` es `UNIQUE`. El navegador genera un UUID
  por pedido y lo reutiliza si reintenta. El servidor primero busca ese UUID; si dos peticiones
  iguales llegan a la vez, `INSERT … ON CONFLICT (solicitud_id) DO NOTHING` deja que solo una
  inserte y la otra devuelve el pedido existente.
- **Lista de observadores:** un `threading.Lock` protege el diccionario. Para notificar se toma
  una copia con el candado y se llama a la red **fuera** del candado, para no bloquear a los demás
  hilos mientras se envían avisos.

### Notificaciones sin bloqueo y cliente caído

`Notificador.notificar` usa `pedidoActualizadoAsync`, que encola el envío y retorna de
inmediato con un *future*. Al completarse, `_al_terminar` revisa si hubo excepción (conexión
cerrada, `InvocationTimeoutException` tras `Observadores.Timeout` = 5 s, etc.) y, en ese caso,
elimina a **ese** observador. Los demás no se ven afectados. Solo se elimina si el proxy sigue
siendo el mismo; si el navegador ya se reconectó con la misma identidad, la suscripción nueva
se conserva.

### Boletas

`cobrarMesa` hace dos pasos separados:

1. Registra el pago en una transacción (`cobrar_mesa`): inserta en `pagos` con
   `texto_boleta = NULL` y marca los pedidos como `Pagado`. Esto no depende del servicio Java.
2. Pide la boleta (`GestorBoletas.emitir`) con `ice_invocationTimeout` y `ice_timeout`
   (`Boletas.Timeout` = 3 s). Si responde, se guarda el texto; si no, la boleta queda pendiente.

Un hilo (`reintento-boletas`) revisa cada `Boletas.IntervaloReintento` segundos los pagos con
`texto_boleta IS NULL` y los vuelve a pedir. Como las pendientes están en la base, tras un
reinicio del servidor el hilo las sigue reintentando. `guardar_boleta` solo escribe si aún no
había texto, así que un reintento nunca sobrescribe una boleta ya guardada.

### Arranque

PostgreSQL puede tardar en aceptar conexiones aunque el contenedor ya esté iniciado. Además del
`healthcheck` de compose, `esperar_base_datos` reintenta `BaseDatos.Reintentos` veces. Los
datos de conexión vienen de las variables estándar de PostgreSQL (`PGHOST`, `PGUSER`, …), que
compose toma de `.env`.

## 4. Callbacks con conexión bidireccional

El navegador no puede aceptar conexiones entrantes, así que el servidor no puede "llamarlo"
de la forma habitual. Ice resuelve esto reutilizando la conexión que abrió el navegador:

1. El navegador crea un adaptador **sin endpoints** (`createObjectAdapter("")`) y registra en
   él su `ObservadorI` con una identidad UUID.
2. Obtiene la conexión de su proxy (`ice_getConnection()`) y le asocia el adaptador
   (`conexion.setAdapter(adaptador)`). Desde ahí, las peticiones que lleguen *por esa conexión*
   se despachan a ese adaptador.
3. Llama a `suscribir(identidad)`.
4. El servidor crea el proxy con `current.con.createProxy(identidad)`, que es un proxy
   **fijo** a esa conexión. Las llamadas a `pedidoActualizado` viajan por el mismo WebSocket
   en sentido inverso.

### ACM (heartbeats)

Ice cierra las conexiones inactivas. Para que la conexión del callback no se cierre:

- Navegador (`config/web.cfg`): `Ice.ACM.Client.Heartbeat=3` (siempre envía heartbeats,
  cada `Timeout/4` = 5 s) y `Ice.ACM.Client.Close=0` (nunca cierra por inactividad).
- Servidor (`config/servidor.cfg`): `Ice.ACM.Server.Timeout=60` y `Close=4`. Si en 60 s no
  llega nada por una conexión (ni siquiera un heartbeat), el cliente está caído y la conexión
  se cierra.

## 5. Servicio de boletas Java (`boletas/`)

- `Main.java`: lee la configuración, publica el servant y espera. El *shutdown hook* apaga Ice
  cuando Docker envía SIGTERM.
- `ServicioBoletasI.java`: el **folio de la boleta es el `pagoId`**. Ese número lo asigna
  PostgreSQL en el servidor, es único y no depende de la memoria del proceso Java: aunque el
  servicio se reinicie, nunca repite un folio y un mismo pago siempre recibe el mismo. (Antes se
  usaba un contador en memoria que volvía a 1 al reiniciar; el contrato Slice no cambió, porque
  `emitir` ya recibe el `pagoId`.)
- `emitir` usa `ConcurrentHashMap.computeIfAbsent(pagoId, …)`, que es atómico: aunque lleguen
  dos llamadas simultáneas para el mismo pago, se genera **una sola** boleta y las llamadas
  siguientes devuelven el mismo texto.
- `FormatoBoleta.java`: arma el texto (montos en formato chileno, leyenda "Sin validez tributaria").

El mapa de boletas emitidas vive en memoria. La copia que vale es la que guarda el servidor en
`pagos`: una vez guardada, el servidor no vuelve a pedirla.

## 6. Front Angular (`web/`)

### Integración de Ice 3.7 con Angular

La biblioteca `ice` para JavaScript trae una versión para navegador (`lib/Ice.min.js`) que
define el objeto global `window.Ice`. El código que genera `slice2js` también se registra en
`window` (`window.Restaurante`). Por eso:

- `angular.json` carga ambos archivos en `"scripts"` (scripts globales, antes de la aplicación).
- En TypeScript solo se importan **tipos** (`import type`), que salen de los `.d.ts` generados
  con `--typescript`. Los valores se toman de `globalThis`.

Si se importara `ice` como módulo, el empaquetador intentaría incluir `require("net")`, que
solo existe en Node.js.

### Un solo servicio con Ice

`RestauranteService` (`web/src/app/servicios/restaurante.service.ts`) es el único archivo que
usa Ice. Expone:

- Señales (*signals*) de solo lectura: `conectado`, `menu`, `mesas`, `pedidos`.
- La ocupación de cada mesa (`mesas`) se **calcula con la misma lista de pedidos** que muestran
  las pantallas (ocupada = tiene pedidos sin pagar, la misma regla del servidor). Del servidor
  solo se piden los números de mesa al conectar. Así la marca "ocupada" nunca contradice los
  pedidos visibles. Antes se pedía `obtenerMesas` tras cada aviso, y una respuesta atrasada o
  desordenada podía mostrar una mesa "libre" con pedidos en la lista.
- `cambios`: un observable con cada pedido que avisa el servidor (el garzón lo usa para los
  avisos de pedido listo y la caja para refrescar la cuenta).
- Métodos que devuelven promesas con tipos simples (`modelos.ts`) y convierten las
  excepciones de Ice en `Error` con el motivo legible.

La aplicación no usa zone.js (`provideZonelessChangeDetection`): la vista se actualiza cuando
cambia una señal, también si el cambio viene de un callback de Ice.

### Reconexión

`conectar()` obtiene la conexión, le asocia el adaptador, registra un *close callback*, se
suscribe y luego recarga menú, mesas y pedidos. Primero se suscribe y después recarga: así
ningún cambio queda entre la carga y la suscripción. Si algo falla o la conexión se cierra,
`alPerderConexion()` muestra **Desconectado** y programa otro intento en `Web.ReintentoMs`. Al
reconectar, todo el ciclo se repite.

### Configuración

El host del servidor es `location.hostname` (el mismo de la página). El puerto viene de `.env`:
Nginx lo publica como `/config/entorno.cfg` (plantilla `web/nginx/default.conf.template`). El
resto de la configuración Ice del navegador está en `config/web.cfg`, montado en Nginx. Los dos
archivos usan el formato `clave=valor` de Ice y se cargan en un objeto `Ice.Properties`.

### Pantallas

- **Garzón:** elige mesa, agrega platos, ajusta cantidades y envía. El `solicitudId` identifica
  un borrador exacto (mesa y platos): se conserva si se reenvía el mismo borrador, así que
  reenviar no duplica nada, y se renueva cuando el borrador cambia. Si un envío pierde su
  respuesta y el garzón cambia de mesa, el reenvío crea el pedido en la mesa nueva en vez de
  devolver el de la anterior. El resaltado de la mesa elegida y la lista "Pedidos sin pagar de la
  mesa" salen de la misma señal (`mesaSeleccionada`), y los botones de mesa no tienen la
  transición de color de Bootstrap, así que el resaltado cambia en el mismo instante que la
  lista. Muestra avisos flotantes cuando un pedido pasa a *Listo*.
- **Cocina:** tres columnas calculadas desde `pedidos()`. El botón solo invoca `cambiarEstado`;
  la tarjeta cambia de columna cuando llega el callback.
- **Caja:** mesas ocupadas, cuenta y cobro. Al cambiar de mesa, la cuenta anterior se borra
  y se muestra "Cargando la cuenta…". *Cobrar mesa* solo se habilita cuando la cuenta mostrada es
  la de la mesa elegida (`cuentaVigente`). Si llega tarde la respuesta de una mesa que ya no
  está elegida, se ignora. Mientras se cobra no se puede cambiar de mesa. Si la boleta queda
  pendiente, consulta `obtenerBoleta` cada `Web.ReintentoMs` hasta que aparezca.

## 7. Base de datos (`db/`)

- `platos`, `mesas`: datos iniciales.
- `pedidos`: estado con `CHECK` de los cuatro valores, `solicitud_id UUID UNIQUE`, y un `CHECK`
  que exige `pago_id` si y solo si el estado es `Pagado`.
- `items_pedido`: copia del nombre y precio del plato al momento del pedido, para que la cuenta
  no cambie si el menú cambiara después.
- `pagos`: total y `texto_boleta` (NULL = pendiente).
- "Mesa ocupada" no se guarda: se calcula (existe algún pedido de la mesa sin pagar). No hay
  dato duplicado que pueda quedar inconsistente.

## 8. Docker y Fedora

- Cada componente tiene un Dockerfile con **etapas** (*multi-stage*): una genera el código desde
  Slice y compila; la final solo contiene lo necesario para ejecutar.
- Contexto de construcción = raíz del repositorio, para que todas las imágenes lean el mismo
  `slice/Restaurante.ice`.
- SELinux: los volúmenes montados llevan `:Z` (privado, `db/`) o `:z` (compartido, `config/`),
  para que Docker reetiquete los archivos y el contenedor pueda leerlos.
- `db` tiene `healthcheck` (`pg_isready`), y `servidor` espera a que esté sano y además
  reintenta por su cuenta.

## 9. Pruebas (`tests/`)

- Las pruebas son clientes Ice reales en Python (`pytest`) que hablan con el servidor por
  WebSocket, igual que el navegador. Antes de cada prueba se vacían pedidos y pagos.
- Las pruebas de fallas detienen, pausan o reinician contenedores con la API HTTP de Docker
  (`tests/docker_api.py`, por el socket `/var/run/docker.sock`).
- Las pruebas de navegador usan Chromium (Playwright). Como el front se conecta al host de la
  URL, `socat` reenvía `localhost:8080 → web` y `localhost:10000 → servidor`. Matar `socat`
  simula que se corta la red del navegador.
- `RetenedorRespuestas` intercepta el WebSocket de Ice de una página y retiene respuestas del
  servidor (mensajes Ice de tipo 2, según el byte 8 de la cabecera). Así se simulan respuestas
  lentas, perdidas o desordenadas sin tocar el código de la aplicación.
- `tests/ejecutar.sh` levanta un proyecto de compose aparte, ejecuta todo y lo elimina.

## 10. Límites conocidos

- Los observadores viven en memoria: al reiniciarse el servidor, la lista empieza vacía y cada
  navegador vuelve a suscribirse al reconectar (lo hace solo).
- El mapa de boletas del servicio Java vive en memoria. Si se reinicia justo después de emitir
  una boleta cuya respuesta no alcanzó a llegar, al reintentar genera el texto de nuevo, con el
  **mismo folio** (el `pagoId`) pero otra hora. El servidor guarda solo el primer texto que recibe.
- Navegadores como Chrome retrasan los temporizadores de pestañas en segundo plano. Si eso
  atrasa los heartbeats más de 60 s, el servidor cierra la conexión y la pantalla se reconecta.
- Sin autenticación ni TLS (fuera de alcance).

---

# Preguntas probables del profesor

**¿Por qué WebSocket entre el navegador y el servidor, y TCP hacia boletas?**
El navegador solo puede abrir conexiones HTTP/WebSocket; Ice 3.7 trae el transporte `ws`, que
encapsula el protocolo Ice en mensajes WebSocket. Entre servidores no hay esa restricción y TCP
es más directo.

**¿Cómo llega un callback al navegador si este no acepta conexiones?**
Por la misma conexión que abrió el navegador (bidireccional). El navegador asocia un adaptador
a su conexión con `setAdapter` y el servidor crea el proxy del observador con
`current.con.createProxy(identidad)`. Ver sección 4.

**¿Qué pasa si un navegador se cierra o se cuelga?**
La notificación es asíncrona. Si el navegador se cerró, la llamada falla de inmediato; si está
colgado, falla al vencer `Observadores.Timeout` (5 s). En ambos casos `_al_terminar` lo elimina
de la lista. La operación que originó el aviso ya había respondido. Lo prueban
`test_cliente_caido_se_elimina_sin_afectar_a_los_demas` y
`test_cliente_colgado_no_bloquea_la_operacion`, que verifica que `cambiarEstado` responde en
menos de 1 s aunque un observador tarde 8 s.

**¿Para qué sirven los heartbeats (ACM)?**
Para que Ice no cierre por inactividad la conexión que se usa para los callbacks, y para que el
servidor detecte clientes que desaparecieron sin cerrar la conexión: si en 60 s no recibe ni un
heartbeat, la cierra.

**¿Cómo evitan que dos cobros simultáneos generen dos pagos?**
`cobrar_mesa` hace `SELECT … FROM mesas … FOR UPDATE` dentro de una transacción. La segunda
transacción espera a la primera y, al continuar, ya no hay pedidos por pagar, así que se
rechaza. Lo prueba `test_cobros_simultaneos_de_la_misma_mesa_generan_un_solo_pago` con 8 clientes
a la vez. Comprobamos que la prueba falla si se quitan los `FOR UPDATE`.

**¿Para qué sirve `solicitudId`?**
Si el navegador envía un pedido y la respuesta se pierde (por ejemplo, se cae la conexión), no
sabe si el pedido se creó. Reenvía con el mismo UUID; el servidor lo encuentra
(`UNIQUE` + `ON CONFLICT DO NOTHING`) y devuelve el pedido existente en vez de crear otro. Si el
garzón cambia la mesa o los platos antes de reenviar, es otro pedido y se genera otro UUID
(lo prueba `test_garzon_reenvio_tras_cambiar_de_mesa_crea_el_pedido_en_la_mesa_nueva`).

**Python tiene GIL. ¿Sirve de algo el thread pool?**
El GIL se libera durante la entrada/salida (consultas a PostgreSQL, red), que es casi todo el
trabajo del servidor, y el runtime de Ice (escrito en C++) maneja la red fuera del GIL. Lo
importante es que varias peticiones *se intercalan*: por eso hacen falta transacciones,
bloqueos de fila y el candado de la lista de observadores.

**¿Por qué el candado no se mantiene mientras se notifica?**
Porque enviar mensajes por la red puede tardar; si se hiciera con el candado tomado, un
`suscribir` de otro hilo quedaría esperando. Se copia la lista con el candado y se notifica sin él.

**¿Qué pasa si el servicio de boletas está caído?**
El pago se registra igual (transacción independiente), la caja recibe `boletaPendiente = true`
y el hilo de reintento pide la boleta cada 10 s hasta lograrlo. Cada llamada tiene un timeout
de 3 s. Lo prueban `test_boletas_caido…`, `test_boletas_colgado…` y, desde la pantalla,
`test_caja_muestra_boleta_pendiente_y_luego_la_boleta`.

**¿Cómo garantizan que `emitir` no duplique boletas?**
En Java, `computeIfAbsent` sobre un `ConcurrentHashMap` genera la boleta una sola vez por
`pagoId`; las llamadas repetidas devuelven el mismo texto. En el servidor, `guardar_boleta`
solo escribe si `texto_boleta IS NULL`.

**¿Por qué el folio es el `pagoId` y no un contador del servicio Java?**
Un contador en memoria vuelve a 1 cada vez que el servicio se reinicia y repite folios. El
`pagoId` lo genera la secuencia de PostgreSQL: es único, persistente y el servidor ya lo envía
en `emitir`, así que no hubo que cambiar el contrato Slice. Lo prueba
`test_folio_es_el_pago_y_no_se_repite_tras_reiniciar_boletas`, que reinicia el contenedor.

**¿Cómo evitan que la caja cobre una mesa mostrando la cuenta de otra?**
Al elegir una mesa se borra la cuenta anterior; cada respuesta se compara con la mesa elegida
en ese momento y se descarta si llegó atrasada; y el botón *Cobrar mesa* solo se habilita si la
cuenta en pantalla es de la mesa elegida. Las pruebas retienen respuestas del servidor en el
WebSocket (`RetenedorRespuestas`) para reproducir esos atrasos de forma exacta.

**Si se reinicia el servidor, ¿qué se pierde?**
Nada de los datos: pedidos, pagos y boletas pendientes están en PostgreSQL. Se pierde la lista
de observadores (en memoria), pero cada pantalla detecta la desconexión, reintenta, se vuelve a
suscribir y recarga el estado. Lo prueban
`test_reinicio_del_servidor_no_pierde_pedidos_ni_boletas_pendientes` y
`test_pantalla_se_reconecta_resuscribe_y_recarga`.

**¿Por qué el navegador se suscribe antes de recargar y no al revés?**
Si recargara primero, un cambio ocurrido entre la carga y la suscripción no le llegaría por
ningún lado. Suscribiéndose primero, cualquier cambio posterior llega por callback.

**¿Dónde se validan las reglas, en el front o en el servidor?**
En el servidor (`negocio.py`). El front solo ayuda (por ejemplo, avisa que hay pedidos sin
terminar), pero cualquier cliente que llame directamente por Ice recibe las mismas excepciones.

**¿Por qué la cocina no actualiza la tarjeta al pulsar el botón?**
Para tener una sola fuente de verdad: la tarjeta cambia cuando llega el callback del servidor,
igual en todas las pantallas abiertas.

**¿Cómo se integra Ice 3.7 con Angular?**
Como scripts globales (`lib/Ice.min.js` y el `Restaurante.js` generado) e `import type` para
los tipos. Ver sección 6.

**¿Qué es el código generado y por qué no está en el repositorio?**
Son las clases y proxies que `slice2py`, `slice2java` y `slice2js` producen desde
`Restaurante.ice`. Se generan al construir cada imagen; así el contrato es la única fuente de
verdad y no hay copias desactualizadas.

**¿Qué hace `:Z` / `:z` en los volúmenes?**
En Fedora, SELinux impide que un contenedor lea archivos del anfitrión que no tengan la
etiqueta adecuada. `:Z` los reetiqueta para un solo contenedor y `:z` para compartirlos entre
varios (`config/` lo usan el servidor, boletas y web).

**¿Qué es configurable y dónde?**
Puertos, credenciales y zona horaria en `.env`. Thread pool, ACM, timeouts, reintentos e
identidades en `config/*.cfg`. El código no tiene esos valores escritos.
