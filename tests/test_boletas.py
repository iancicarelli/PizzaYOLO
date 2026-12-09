"""Pruebas del servicio de boletas (Java) y de su uso desde el servidor."""

import os

import pytest

import docker_api
import Restaurante
from conftest import esperar, item, llevar_a_listo, pedir

MESA = 2
PROXY_BOLETAS = f"ServicioBoletas:tcp -h boletas -p {os.environ['BOLETAS_PUERTO']}"


@pytest.fixture
def boletas(cliente):
    """Proxy directo al servicio Java; espera a que la JVM termine de arrancar."""
    proxy = Restaurante.ServicioBoletasPrx.uncheckedCast(
        cliente.comunicador.stringToProxy(PROXY_BOLETAS))
    esperar(lambda: proxy.ice_ping() is None, timeout_s=60, mensaje="al servicio de boletas")
    return proxy


def cobrar_un_pedido(servicio, *items):
    pedido = pedir(servicio, MESA, *items)
    llevar_a_listo(servicio, pedido.id)
    return servicio.cobrarMesa(MESA)


def test_cobro_entrega_la_boleta(servicio, boletas):
    resultado = cobrar_un_pedido(servicio, item(1, 2))
    assert resultado.boletaPendiente is False
    assert "Sin validez tributaria" in resultado.textoBoleta
    assert f"Folio: {resultado.pagoId}" in resultado.textoBoleta
    # La boleta queda guardada en el servidor.
    assert servicio.obtenerBoleta(resultado.pagoId) == resultado.textoBoleta


def test_emitir_no_duplica_boletas_del_mismo_pago(boletas):
    cuenta = Restaurante.Cuenta(MESA, [Restaurante.Item("Pizza", 1, 1000)], 1000)
    pago_id = 900001  # id que el servidor nunca usa en estas pruebas
    primera = boletas.emitir(pago_id, cuenta)
    segunda = boletas.emitir(pago_id, cuenta)
    otra = boletas.emitir(pago_id + 1, cuenta)
    assert primera == segunda  # mismo texto y mismo folio
    assert otra != primera


def test_folio_es_el_pago_y_no_se_repite_tras_reiniciar_boletas(boletas):
    cuenta = Restaurante.Cuenta(MESA, [Restaurante.Item("Pizza", 1, 1000)], 1000)
    antes = boletas.emitir(900101, cuenta)
    assert "Folio: 900101" in antes

    docker_api.reiniciar("boletas")  # se pierde la memoria del servicio Java
    esperar(lambda: boletas.ice_ping() is None, timeout_s=60, mensaje="que boletas vuelva")

    assert "Folio: 900102" in boletas.emitir(900102, cuenta)  # no vuelve a empezar desde 1
    assert "Folio: 900101" in boletas.emitir(900101, cuenta)  # el mismo pago, el mismo folio
