# Resultados de pruebas

Este documento registra solo pruebas que realmente se ejecutaron, con su resultado.

## Entorno

| | |
|---|---|
| Fecha | 2026-12-09 (última ejecución completa) |
| Anfitrión | Fedora 44 (kernel 7.3.6), SELinux activo |
| Docker | Engine 29.10.1, Compose 5.8.0 |
| Comando | `./tests/ejecutar.sh --durations=12` |
| Resultado | **51 aprobadas, 0 fallidas** (`51 passed in 93.75s`) |

Las pruebas corren en el contenedor `pruebas` (Python 3.12, pytest 7.4.4, Ice 3.7.10,
Playwright 1.65.3 con Chromium) contra los servicios reales `servidor`, `boletas`, `web` y `db`
de un proyecto de compose aparte.

## Reglas de negocio (`tests/test_reglas.py`): 27/27 aprobadas

| Prueba | Verifica | Resultado |
|---|---|---|
| `test_menu_cargado_con_precios_enteros` | Menú inicial con precios enteros positivos | Aprobada |
| `test_mesas_cargadas_y_libres` | Mesas iniciales, todas libres | Aprobada |
| `test_crear_pedido_copia_nombre_y_precio_del_menu` | Pedido nuevo en estado Pendiente con nombre y precio del menú | Aprobada |
| `test_plato_repetido_se_suma` | El mismo plato dos veces se suma en una línea | Aprobada |
| `test_mesa_ocupada_mientras_tenga_pedidos_sin_pagar` | Ocupación de mesa calculada por pedidos sin pagar | Aprobada |
| `test_una_mesa_puede_tener_varios_pedidos` | Varios pedidos por mesa | Aprobada |
| `test_solicitud_repetida_no_duplica_el_pedido` | Mismo `solicitudId` devuelve el mismo pedido | Aprobada |
| `test_pedido_invalido_se_rechaza[mesa_inexistente]` | `PedidoInvalido` | Aprobada |
| `test_pedido_invalido_se_rechaza[plato_inexistente]` | `PedidoInvalido` | Aprobada |
| `test_pedido_invalido_se_rechaza[pedido_vacio]` | `PedidoInvalido` | Aprobada |
| `test_pedido_invalido_se_rechaza[cantidad_cero]` | `PedidoInvalido` | Aprobada |
| `test_pedido_invalido_se_rechaza[cantidad_negativa]` | `PedidoInvalido` | Aprobada |
| `test_solicitud_id_invalido_se_rechaza` | `solicitudId` que no es UUID | Aprobada |
| `test_ciclo_normal_de_cocina` | Pendiente → EnPreparacion → Listo | Aprobada |
| `test_cambio_de_estado_invalido[saltar_de_Pendiente_a_Listo]` | No se saltan estados | Aprobada |
| `test_cambio_de_estado_invalido[repetir_Pendiente]` | No se repite el estado | Aprobada |
| `test_cambio_de_estado_invalido[retroceder_a_Pendiente]` | No se retrocede | Aprobada |
| `test_cambio_de_estado_invalido[retroceder_a_EnPreparacion]` | No se retrocede | Aprobada |
| `test_cambio_de_estado_invalido[Pagado_sin_cobrar]` | Pagado solo con `cobrarMesa` | Aprobada |
| `test_cambiar_estado_de_pedido_inexistente` | `EstadoInvalido` | Aprobada |
| `test_cuenta_suma_todos_los_pedidos_sin_pagar` | Cuenta agrupada y total correcto | Aprobada |
| `test_cuenta_de_mesa_sin_pedidos_o_inexistente` | `PedidoInvalido` | Aprobada |
| `test_cobrar_mesa_sin_pedidos_se_rechaza` | `EstadoInvalido` | Aprobada |
| `test_cobrar_mesa_inexistente_se_rechaza` | `EstadoInvalido` | Aprobada |
| `test_cobrar_con_pedidos_sin_terminar_se_rechaza` | `EstadoInvalido` y nada cambia | Aprobada |
| `test_cobrar_mesa_paga_todo_y_libera_la_mesa` | Pago total, mesa libre, segundo cobro rechazado | Aprobada |
| `test_boleta_de_pago_inexistente` | `PedidoInvalido` | Aprobada |

## Servicio de boletas (`tests/test_boletas.py`): 3/3 aprobadas

| Prueba | Verifica | Resultado |
|---|---|---|
| `test_cobro_entrega_la_boleta` | El cobro devuelve la boleta, con folio igual al `pagoId`, y queda guardada en el servidor | Aprobada |
| `test_emitir_no_duplica_boletas_del_mismo_pago` | Llamar dos veces a `emitir` con el mismo `pagoId` devuelve el mismo texto | Aprobada |
| `test_folio_es_el_pago_y_no_se_repite_tras_reiniciar_boletas` | Folio = `pagoId`; tras reiniciar el contenedor `boletas`, un pago nuevo no repite folio y el mismo pago conserva el suyo | Aprobada |

## Callbacks y clientes caídos (`tests/test_callbacks.py`): 5/5 aprobadas

| Prueba | Verifica | Resultado |
|---|---|---|
| `test_observador_recibe_creacion_y_cambios` | Callback bidireccional por la conexión del cliente | Aprobada |
| `test_todos_los_observadores_reciben_el_aviso` | Tres observadores reciben el mismo aviso | Aprobada |
| `test_reintento_de_la_misma_solicitud_no_vuelve_a_notificar` | Un reintento con el mismo `solicitudId` no genera avisos | Aprobada |
| `test_cliente_caido_se_elimina_sin_afectar_a_los_demas` | Cliente cerrado: el sano recibe el aviso y el registro del servidor muestra "Observador eliminado" con la identidad del caído | Aprobada |
| `test_cliente_colgado_no_bloquea_la_operacion` | Con un observador que tarda 8 s, `cambiarEstado` responde en < 1 s, el sano recibe el aviso y el colgado se elimina por `InvocationTimeoutException` | Aprobada (5,1 s) |

## Concurrencia (`tests/test_concurrencia.py`): 4/4 aprobadas

Cada prueba usa 8 clientes con conexiones propias que lanzan la petición a la vez (barrera).

| Prueba | Verifica | Resultado |
|---|---|---|
| `test_cobros_simultaneos_de_la_misma_mesa_generan_un_solo_pago` | 1 éxito, 7 `EstadoInvalido`, 1 fila en `pagos` | Aprobada |
| `test_misma_solicitud_enviada_en_paralelo_crea_un_solo_pedido` | Los 8 reciben el mismo pedido, 1 fila en `pedidos` | Aprobada |
| `test_mismo_cambio_de_estado_en_paralelo_se_aplica_una_vez` | 1 éxito y 7 `EstadoInvalido` | Aprobada |
| `test_pedidos_simultaneos_en_distintas_mesas` | 8 pedidos distintos y 8 mesas ocupadas | Aprobada |

## Fallas (`tests/test_fallas.py`): 3/3 aprobadas

| Prueba | Falla simulada | Verifica | Resultado |
|---|---|---|---|
| `test_boletas_caido_el_pago_se_registra_y_la_boleta_queda_pendiente` | `boletas` detenido | Pago registrado, boleta pendiente; al iniciar `boletas` el servidor la reintenta y la guarda | Aprobada (8,7 s) |
| `test_boletas_colgado_el_cobro_termina_por_timeout` | `boletas` pausado | El cobro responde en < 6 s con la boleta pendiente (timeout de 3 s); al reanudar se emite | Aprobada (9,6 s) |
| `test_reinicio_del_servidor_no_pierde_pedidos_ni_boletas_pendientes` | `servidor` reiniciado | Mismos pedidos activos (id, estado, detalle) y boleta pendiente; después del reinicio la boleta se emite | Aprobada (18,8 s) |

## Navegador real (`tests/test_navegador.py`): 9/9 aprobadas

| Prueba | Verifica | Resultado |
|---|---|---|
| `test_flujo_completo_entre_pantallas` | Garzón envía → Cocina lo ve y avanza → aviso al garzón → Caja ve la cuenta ($19.600), cobra y muestra la boleta | Aprobada |
| `test_pantalla_se_reconecta_resuscribe_y_recarga` | Al cortar la red, la pantalla muestra "Desconectado"; al volver, "Conectado", muestra el pedido creado durante el corte (recarga) y recibe un pedido nuevo (resuscripción) | Aprobada (6,5 s) |
| `test_caja_muestra_boleta_pendiente_y_luego_la_boleta` | Con `boletas` detenido la caja muestra "Boleta pendiente"; al volver el servicio la boleta aparece sola | Aprobada (10,2 s) |
| `test_inicio_muestra_conectado` | La pantalla de inicio muestra la insignia verde "Conectado" | Aprobada |
| `test_garzon_mesa_resaltada_coincide_con_pedidos_mostrados` | Al cambiar entre mesas 3 → 5 → 3 hay una sola mesa resaltada, es la elegida, el encabezado la nombra y la lista muestra exactamente sus pedidos; un aviso de otra mesa no altera la lista; los botones de mesa no tienen transición de color | Aprobada |
| `test_garzon_ocupacion_de_mesa_coincide_con_sus_pedidos` | Con la siguiente respuesta del servidor retenida, al llegar el aviso de un pedido nuevo la mesa se marca "ocupada" junto con su pedido en la lista | Aprobada |
| `test_garzon_reenvio_tras_cambiar_de_mesa_crea_el_pedido_en_la_mesa_nueva` | Se pierde la respuesta de un envío para la mesa 3; el garzón cambia a la mesa 5 y reenvía: el pedido se crea en la 5 y el mensaje dice "mesa 5" | Aprobada (8,6 s) |
| `test_caja_al_cambiar_de_mesa_no_muestra_la_cuenta_anterior` | Con la cuenta de la mesa 5 retenida, tras pasar de la mesa 3 a la 5 no se ve el total de la 3 y "Cobrar mesa" está deshabilitado; al llegar la cuenta, se muestra $10.900 y se habilita | Aprobada |
| `test_caja_ignora_la_respuesta_atrasada_de_otra_mesa` | La cuenta de la mesa 3 llega después de elegir la 5: se descarta y sigue mostrándose la cuenta de la mesa 5 | Aprobada |

## Verificación de que las pruebas detectan errores

Se introdujeron a propósito dos errores en el servidor, se ejecutaron las pruebas afectadas y
luego se restauró el código original.

| Error introducido | Prueba que debía fallar | Resultado |
|---|---|---|
| Quitar `FOR UPDATE` en `cobrar_mesa` | `test_cobros_simultaneos_de_la_misma_mesa_generan_un_solo_pago` | Falló, como se esperaba |
| Notificar de forma síncrona (`pedidoActualizado` en vez de `pedidoActualizadoAsync`) | `test_cliente_colgado_no_bloquea_la_operacion` | Falló, como se esperaba |

## Correcciones del 2026-12-09: cada prueba antes y después

Las pruebas nuevas se ejecutaron primero contra el código **sin corregir**, para confirmar que
reproducen el problema, y luego contra el código corregido.

| Problema | Prueba | Sin corregir | Corregido |
|---|---|---|---|
| Caja: al cambiar de mesa se veía la cuenta anterior con "Cobrar mesa" activo | `test_caja_al_cambiar_de_mesa_no_muestra_la_cuenta_anterior` | Falló: seguía visible el total anterior | Aprobada |
| Caja: una respuesta atrasada de otra mesa reemplazaba la cuenta | `test_caja_ignora_la_respuesta_atrasada_de_otra_mesa` | Falló: terminó mostrando la cuenta de la mesa 3 | Aprobada |
| Folios repetidos al reiniciar el servicio Java | `test_folio_es_el_pago_y_no_se_repite_tras_reiniciar_boletas` | Falló: `Folio: 1   Pago: 900101` | Aprobada |
| Garzón: mesa "libre" con pedidos en la lista si se atrasaba `obtenerMesas` | `test_garzon_ocupacion_de_mesa_coincide_con_sus_pedidos` | Falló: la mesa seguía "libre" | Aprobada |
| Garzón: reenviar tras cambiar de mesa devolvía el pedido de la mesa anterior | `test_garzon_reenvio_tras_cambiar_de_mesa_crea_el_pedido_en_la_mesa_nueva` | Falló: solo existía el pedido de la mesa 3 | Aprobada |
| Inicio muestra "Conectado" | `test_inicio_muestra_conectado` | Aprobada (ya funcionaba: la insignia está en la barra común) | Aprobada |
| Garzón: mesa resaltada y pedidos mostrados | `test_garzon_mesa_resaltada_coincide_con_pedidos_mostrados` | Aprobada (el resaltado en el DOM ya coincidía) | Aprobada |

Sobre la última fila: al regenerar las capturas, una imagen mostró la mesa anterior aún en azul
junto a los pedidos de la nueva. Se inspeccionó el DOM en ese instante: la clase de resaltado ya
estaba en la mesa correcta, pero la transición de color de Bootstrap (0,15 s) seguía en curso.
Se quitó esa transición de los botones de mesa y se agregó a la prueba la comprobación
`transition-duration: 0s`. Esa comprobación se agregó después de la corrección; no se ejecutó
contra el CSS anterior.

Las pruebas nuevas de navegador se ejecutaron tres veces seguidas con el mismo resultado
(7 aprobadas en cada corrida), para descartar que fallen al azar.

## Capturas de pantalla

Regeneradas el 2026-12-09 con el código corregido, sobre una demo con la base de datos vacía,
en `docs/capturas/`:

| Archivo | Muestra |
|---|---|
| `01_inicio.png` | Elección de rol, con "Conectado" |
| `02_garzon_armando_pedido.png` | Mesa elegida y pedido en armado |
| `03_cocina_columnas.png` | Pedidos en Pendiente y En preparación |
| `04_garzon_aviso_listo.png` | Aviso "¡Pedido listo!"; mesa resaltada y lista de la misma mesa |
| `05_caja_cobro_rechazado.png` | El servidor rechaza cobrar una mesa con pedidos sin terminar |
| `06_caja_cuenta.png` | Cuenta de la mesa |
| `07_caja_boleta.png` | Boleta emitida (folio = número de pago) |
| `08_caja_boleta_pendiente.png` | Servicio de boletas detenido: pago registrado, boleta pendiente |
| `09_caja_boleta_reintentada.png` | La boleta aparece sola al volver el servicio |
| `10_cocina_desconectada.png` | Servidor detenido: "Desconectado (reintentando…)" |
| `11_cocina_reconectada.png` | Reconexión automática con los pedidos intactos |

## Otras verificaciones ejecutadas

| Verificación | Resultado |
|---|---|
| Fase 1: Angular 20 → Python por Ice sobre WebSocket con callback de vuelta, en Chromium | Funcionó (menú recibido y callback mostrado en la página) |
| `docker compose up --build` desde una copia limpia (solo archivos versionables) y recorrido garzón → cocina → caja en Chromium | Los cuatro contenedores quedaron en ejecución y el recorrido terminó con la boleta |
| Fecha de la boleta con `ZONA_HORARIA=America/Santiago` | 20:21 local con 23:21 UTC (UTC−3), correcto |
