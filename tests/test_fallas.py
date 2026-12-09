"""Pruebas de fallas: servicio de boletas caído o colgado, y reinicio del servidor.

Detienen, pausan o reinician contenedores del proyecto de pruebas mediante la
API de Docker; cada prueba deja los servicios funcionando al terminar.
"""

import time

import pytest

import docker_api
from conftest import EP, esperar, item, llevar_a_listo, pedir

MESA = 6
# Boletas.IntervaloReintento (10 s) + arranque de la JVM + margen.
ESPERA_REINTENTO_S = 45


def cobrar_mesa_lista(servicio):
    llevar_a_listo(servicio, pedir(servicio, MESA, item(1, 2)).id)
    return servicio.cobrarMesa(MESA)


@pytest.fixture
def boletas_detenido():
    docker_api.detener("boletas")
    yield
    docker_api.asegurar_funcionando("boletas")


@pytest.fixture
def boletas_pausado():
    docker_api.pausar("boletas")
    yield
    docker_api.asegurar_funcionando("boletas")


def test_boletas_caido_el_pago_se_registra_y_la_boleta_queda_pendiente(servicio, boletas_detenido):
    resultado = cobrar_mesa_lista(servicio)

    assert resultado.boletaPendiente is True
    assert resultado.textoBoleta == ""
    assert servicio.obtenerBoleta(resultado.pagoId) == ""
    assert servicio.obtenerPedidosActivos() == []  # el pago quedó registrado igual

    docker_api.iniciar("boletas")
    texto = esperar(lambda: servicio.obtenerBoleta(resultado.pagoId), timeout_s=ESPERA_REINTENTO_S,
                    mensaje="que el servidor reintente la boleta")
    assert f"Folio: {resultado.pagoId}" in texto


def test_boletas_colgado_el_cobro_termina_por_timeout(servicio, boletas_pausado):
    inicio = time.monotonic()
    resultado = cobrar_mesa_lista(servicio)
    duracion = time.monotonic() - inicio

    assert resultado.boletaPendiente is True
    # Boletas.Timeout = 3 s: el cobro no queda esperando indefinidamente.
    assert duracion < 6, f"el cobro tardó {duracion:.1f} s"

    docker_api.reanudar("boletas")
    esperar(lambda: servicio.obtenerBoleta(resultado.pagoId), timeout_s=ESPERA_REINTENTO_S,
            mensaje="que el servidor reintente la boleta")


def test_reinicio_del_servidor_no_pierde_pedidos_ni_boletas_pendientes(servicio, boletas_detenido):
    # Un pago con boleta pendiente y dos pedidos activos en estados distintos.
    pago = cobrar_mesa_lista(servicio)
    assert pago.boletaPendiente
    pendiente = pedir(servicio, MESA + 1, item(2, 1))
    en_preparacion = pedir(servicio, MESA + 2, item(3, 2))
    servicio.cambiarEstado(en_preparacion.id, EP.EnPreparacion)
    antes = servicio.obtenerPedidosActivos()

    docker_api.reiniciar("servidor")
    esperar(lambda: servicio.ice_ping() is None, timeout_s=60, mensaje="que el servidor vuelva")

    despues = servicio.obtenerPedidosActivos()
    assert [(p.id, p.estado, len(p.detalle)) for p in despues] == \
           [(p.id, p.estado, len(p.detalle)) for p in antes]
    assert {p.id for p in despues} == {pendiente.id, en_preparacion.id}
    assert servicio.obtenerBoleta(pago.pagoId) == ""  # sigue pendiente

    # El servidor reiniciado retoma el reintento de la boleta pendiente.
    docker_api.iniciar("boletas")
    esperar(lambda: servicio.obtenerBoleta(pago.pagoId), timeout_s=ESPERA_REINTENTO_S,
            mensaje="la boleta pendiente después del reinicio")
