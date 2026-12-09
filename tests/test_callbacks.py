"""Pruebas de los callbacks bidireccionales y de clientes caídos o colgados."""

import time

import docker_api
from conftest import EP, esperar, pedir

MESA = 5


def test_observador_recibe_creacion_y_cambios(nuevo_cliente):
    cliente = nuevo_cliente()
    observador = cliente.suscribir()

    pedido = pedir(cliente.servicio, MESA)
    observador.esperar_pedido(pedido.id, EP.Pendiente)
    cliente.servicio.cambiarEstado(pedido.id, EP.EnPreparacion)
    observador.esperar_pedido(pedido.id, EP.EnPreparacion)


def test_todos_los_observadores_reciben_el_aviso(nuevo_cliente):
    observadores = [nuevo_cliente().suscribir() for _ in range(3)]
    otro = nuevo_cliente()

    pedido = pedir(otro.servicio, MESA)

    for o in observadores:
        o.esperar_pedido(pedido.id, EP.Pendiente)


def test_reintento_de_la_misma_solicitud_no_vuelve_a_notificar(nuevo_cliente):
    cliente = nuevo_cliente()
    observador = cliente.suscribir()
    pedido = pedir(cliente.servicio, MESA, solicitud="0b6f2c1e-5a43-4f7e-9d7a-2a1f1f1f1f1f")
    observador.esperar_pedido(pedido.id, EP.Pendiente)

    pedir(cliente.servicio, MESA, solicitud="0b6f2c1e-5a43-4f7e-9d7a-2a1f1f1f1f1f")

    time.sleep(1)
    assert observador.recibidos.empty()


def test_cliente_caido_se_elimina_sin_afectar_a_los_demas(nuevo_cliente):
    sano = nuevo_cliente()
    observador_sano = sano.suscribir()
    caido = nuevo_cliente()
    observador_caido = caido.suscribir()
    caido.cerrar()  # el navegador se cierra sin avisar

    pedido = pedir(sano.servicio, MESA)

    observador_sano.esperar_pedido(pedido.id, EP.Pendiente)
    esperar(lambda: f"Observador eliminado {observador_caido.nombre}" in docker_api.registros("servidor"),
            timeout_s=10, mensaje="que el servidor elimine al observador caído")


def test_cliente_colgado_no_bloquea_la_operacion(nuevo_cliente):
    sano = nuevo_cliente()
    observador_sano = sano.suscribir()
    pedido = pedir(sano.servicio, MESA)
    observador_sano.esperar_pedido(pedido.id, EP.Pendiente)
    colgado = nuevo_cliente()
    observador_colgado = colgado.suscribir(demora_s=8)  # más que Observadores.Timeout (5 s)

    inicio = time.monotonic()
    sano.servicio.cambiarEstado(pedido.id, EP.EnPreparacion)
    duracion = time.monotonic() - inicio

    # La operación responde sin esperar al observador colgado...
    assert duracion < 1.0, f"cambiarEstado tardó {duracion:.2f} s"
    # ...y el observador sano recibe el aviso de inmediato.
    observador_sano.esperar_pedido(pedido.id, EP.EnPreparacion, timeout_s=2)
    # Al vencer Observadores.Timeout, el servidor lo da por caído y lo elimina.
    esperar(lambda: f"Observador eliminado {observador_colgado.nombre}: InvocationTimeoutException"
            in docker_api.registros("servidor"), timeout_s=15, mensaje="timeout del observador colgado")
