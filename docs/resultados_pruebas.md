# Resultados de pruebas

Este documento registra solo pruebas que realmente se ejecutaron, con su resultado.

## Entorno

| | |
|---|---|
| Fecha | 2026-12-08 |
| Anfitrión | Fedora 44 (kernel 7.3.6), SELinux activo |
| Docker | Engine 29.10.1, Compose 5.8.0 |
| Comando | `./tests/ejecutar.sh --durations=0` |
| Duración total | 1 min 20 s (incluye construir imágenes en caché y levantar el proyecto de pruebas) |
| Resultado | **44 aprobadas, 0 fallidas** (`44 passed in 71.63s`) |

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

## Servicio de boletas (`tests/test_boletas.py`): 2/2 aprobadas

| Prueba | Verifica | Resultado |
|---|---|---|
| `test_cobro_entrega_la_boleta` | El cobro devuelve la boleta y queda guardada en el servidor | Aprobada |
| `test_emitir_no_duplica_boletas_del_mismo_pago` | Llamar dos veces a `emitir` con el mismo `pagoId` devuelve el mismo texto (mismo folio) | Aprobada |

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
| `test_boletas_caido_el_pago_se_registra_y_la_boleta_queda_pendiente` | `boletas` detenido | Pago registrado, boleta pendiente; al iniciar `boletas` el servidor la reintenta y la guarda | Aprobada (9,7 s) |
| `test_boletas_colgado_el_cobro_termina_por_timeout` | `boletas` pausado | El cobro responde en < 6 s con la boleta pendiente (timeout de 3 s); al reanudar se emite | Aprobada (10,1 s) |
| `test_reinicio_del_servidor_no_pierde_pedidos_ni_boletas_pendientes` | `servidor` reiniciado | Mismos pedidos activos (id, estado, detalle) y boleta pendiente; después del reinicio la boleta se emite | Aprobada (17,9 s) |

## Navegador real (`tests/test_navegador.py`): 3/3 aprobadas

| Prueba | Verifica | Resultado |
|---|---|---|
| `test_flujo_completo_entre_pantallas` | Garzón envía → Cocina lo ve y avanza → aviso al garzón → Caja ve la cuenta ($19.600), cobra y muestra la boleta | Aprobada |
| `test_pantalla_se_reconecta_resuscribe_y_recarga` | Al cortar la red, la pantalla muestra "Desconectado"; al volver, "Conectado", muestra el pedido creado durante el corte (recarga) y recibe un pedido nuevo (resuscripción) | Aprobada (6,5 s) |
| `test_caja_muestra_boleta_pendiente_y_luego_la_boleta` | Con `boletas` detenido la caja muestra "Boleta pendiente"; al volver el servicio la boleta aparece sola | Aprobada (10,2 s) |

## Verificación de que las pruebas detectan errores

Se introdujeron a propósito dos errores en el servidor, se ejecutaron las pruebas afectadas y
luego se restauró el código original.

| Error introducido | Prueba que debía fallar | Resultado |
|---|---|---|
| Quitar `FOR UPDATE` en `cobrar_mesa` | `test_cobros_simultaneos_de_la_misma_mesa_generan_un_solo_pago` | Falló, como se esperaba |
| Notificar de forma síncrona (`pedidoActualizado` en vez de `pedidoActualizadoAsync`) | `test_cliente_colgado_no_bloquea_la_operacion` | Falló, como se esperaba |

## Otras verificaciones ejecutadas

| Verificación | Resultado |
|---|---|
| Fase 1: Angular 20 → Python por Ice sobre WebSocket con callback de vuelta, en Chromium | Funcionó (menú recibido y callback mostrado en la página) |
| `docker compose up --build` desde una copia limpia (solo archivos versionables) y recorrido garzón → cocina → caja en Chromium | Los cuatro contenedores quedaron en ejecución y el recorrido terminó con la boleta |
| Fecha de la boleta con `ZONA_HORARIA=America/Santiago` | 20:21 local con 23:21 UTC (UTC−3), correcto |
