"""Pruebas de extremo a extremo con un navegador real (Chromium + Playwright).

El front toma el host del servidor desde la URL de la página. Para que dentro
de Docker funcione igual que en el equipo, socat reenvía:
    localhost:8080              -> web:80        (la página)
    localhost:SERVIDOR_PUERTO   -> servidor      (Ice sobre WebSocket)
Detener el reenvío simula que la red del navegador se corta.
"""

import os
import signal
import socket
import subprocess

import pytest
from playwright.sync_api import expect, sync_playwright

import docker_api
from conftest import esperar, item, llevar_a_listo, pedir

PUERTO_SERVIDOR = int(os.environ["SERVIDOR_PUERTO"])
PUERTO_WEB_LOCAL = 8080
URL = f"http://localhost:{PUERTO_WEB_LOCAL}"
MESA = 7
ESPERA_MS = 15_000


class Reenvio:
    def __init__(self):
        self._procesos = []

    def iniciar(self):
        for local, destino in ((PUERTO_WEB_LOCAL, "web:80"),
                               (PUERTO_SERVIDOR, f"servidor:{PUERTO_SERVIDOR}")):
            # Sesión propia: al cortar se terminan también las conexiones abiertas (procesos hijos).
            self._procesos.append(subprocess.Popen(
                ["socat", f"TCP-LISTEN:{local},fork,reuseaddr", f"TCP:{destino}"],
                start_new_session=True))
            esperar(lambda: socket.create_connection(("localhost", local), timeout=1).close() or True,
                    timeout_s=10, mensaje=f"reenvío del puerto {local}")

    def cortar(self):
        for proceso in self._procesos:
            os.killpg(proceso.pid, signal.SIGTERM)
            proceso.wait()
        self._procesos = []


@pytest.fixture
def reenvio():
    r = Reenvio()
    r.iniciar()
    yield r
    r.cortar()


@pytest.fixture
def navegador(reenvio):
    with sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


def abrir(navegador, ruta):
    pagina = navegador.new_page(viewport={"width": 1400, "height": 900})
    pagina.goto(URL + ruta)
    expect(pagina.locator("#estado-conexion")).to_have_text("Conectado", timeout=ESPERA_MS)
    return pagina


def test_flujo_completo_entre_pantallas(navegador):
    garzon, cocina, caja = abrir(navegador, "/garzon"), abrir(navegador, "/cocina"), abrir(navegador, "/caja")

    # Garzón arma y envía el pedido.
    garzon.click(f"button.mesa[data-mesa='{MESA}']")
    garzon.click("button.agregar[data-plato='1']")
    garzon.click("button.agregar[data-plato='1']")
    garzon.click("button.agregar[data-plato='7']")
    garzon.click("#enviar-pedido")
    expect(garzon.locator("#pedido-enviado")).to_be_visible(timeout=ESPERA_MS)

    # Cocina lo recibe por callback y lo avanza.
    expect(cocina.locator("[data-columna='Pendiente'] .pedido")).to_have_count(1, timeout=ESPERA_MS)
    cocina.click("[data-columna='Pendiente'] .pedido button.avanzar")
    expect(cocina.locator("[data-columna='EnPreparacion'] .pedido")).to_have_count(1, timeout=ESPERA_MS)
    cocina.click("[data-columna='EnPreparacion'] .pedido button.avanzar")
    expect(cocina.locator("[data-columna='Listo'] .pedido")).to_have_count(1, timeout=ESPERA_MS)

    # Garzón recibe el aviso de pedido listo.
    expect(garzon.locator(".aviso-listo")).to_have_count(1, timeout=ESPERA_MS)

    # Caja ve la mesa ocupada, la cuenta, cobra y muestra la boleta.
    caja.click(f".mesa-ocupada[data-mesa='{MESA}']")
    expect(caja.locator("#total-cuenta")).to_have_text("$19.600", timeout=ESPERA_MS)
    caja.click("#cobrar")
    expect(caja.locator("#texto-boleta")).to_contain_text("TOTAL", timeout=ESPERA_MS)
    expect(cocina.locator(".pedido")).to_have_count(0, timeout=ESPERA_MS)
    expect(caja.locator(".mesa-ocupada")).to_have_count(0, timeout=ESPERA_MS)


def test_pantalla_se_reconecta_resuscribe_y_recarga(navegador, reenvio, servicio):
    cocina = abrir(navegador, "/cocina")

    reenvio.cortar()  # se corta la red del navegador
    expect(cocina.locator("#estado-conexion")).to_contain_text("Desconectado", timeout=ESPERA_MS)

    # Mientras está desconectada, otro cliente crea un pedido (el aviso no le llega).
    perdido = pedir(servicio, MESA)

    reenvio.iniciar()
    expect(cocina.locator("#estado-conexion")).to_have_text("Conectado", timeout=ESPERA_MS)
    # Recargó el estado: aparece el pedido creado durante la desconexión.
    expect(cocina.locator(f".pedido[data-pedido='{perdido.id}']")).to_be_visible(timeout=ESPERA_MS)
    # Volvió a suscribirse: los avisos nuevos llegan de nuevo por callback.
    nuevo = pedir(servicio, MESA)
    expect(cocina.locator(f".pedido[data-pedido='{nuevo.id}']")).to_be_visible(timeout=ESPERA_MS)


def test_caja_muestra_boleta_pendiente_y_luego_la_boleta(navegador, servicio):
    llevar_a_listo(servicio, pedir(servicio, MESA, item(2, 1)).id)
    caja = abrir(navegador, "/caja")
    docker_api.detener("boletas")
    try:
        caja.click(f".mesa-ocupada[data-mesa='{MESA}']")
        caja.click("#cobrar")
        expect(caja.locator("#pago-registrado")).to_be_visible(timeout=ESPERA_MS)
        expect(caja.locator("#boleta-pendiente")).to_be_visible()
    finally:
        docker_api.asegurar_funcionando("boletas")
    # El servidor reintenta y la caja, que consulta periódicamente, muestra la boleta.
    expect(caja.locator("#texto-boleta")).to_contain_text("TOTAL", timeout=45_000)
