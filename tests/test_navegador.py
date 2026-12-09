"""Pruebas de extremo a extremo con un navegador real (Chromium + Playwright).

El front toma el host del servidor desde la URL de la página. Para que dentro
de Docker funcione igual que en el equipo, socat reenvía:
    localhost:8080              -> web:80        (la página)
    localhost:SERVIDOR_PUERTO   -> servidor      (Ice sobre WebSocket)
Detener el reenvío simula que la red del navegador se corta.

RetenedorRespuestas intercepta el WebSocket de Ice de una página y puede
retener respuestas del servidor, para simular respuestas lentas o perdidas.
"""

import os
import re
import signal
import socket
import subprocess
import time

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


class RetenedorRespuestas:
    """Se interpone en el WebSocket de Ice de una página.

    En el protocolo Ice, el byte 8 de la cabecera es el tipo de mensaje
    (2 = respuesta). Con `retener(n)` las próximas n respuestas no llegan al
    navegador hasta llamar a `liberar()`; el resto del tráfico pasa normal.
    """

    TIPO_RESPUESTA = 2

    def __init__(self, pagina):
        self._pendientes = 0
        self._retenidas = []
        pagina.route_web_socket(lambda url: url.startswith("ws://"), self._conectar)

    def _conectar(self, ws):
        servidor = ws.connect_to_server()
        ws.on_message(servidor.send)
        servidor.on_message(lambda mensaje: self._desde_servidor(ws, mensaje))

    def _desde_servidor(self, ws, mensaje):
        es_respuesta = isinstance(mensaje, bytes) and len(mensaje) > 8 and mensaje[8] == self.TIPO_RESPUESTA
        if es_respuesta and self._pendientes > 0:
            self._pendientes -= 1
            self._retenidas.append((ws, mensaje))
        else:
            ws.send(mensaje)

    def retener(self, cantidad=1):
        self._pendientes = cantidad

    def liberar(self):
        for ws, mensaje in self._retenidas:
            ws.send(mensaje)
        self._retenidas = []


def abrir(navegador, ruta, retenedor=False):
    """Abre una pantalla y espera "Conectado". Con retenedor=True devuelve (página, retenedor)."""
    pagina = navegador.new_page(viewport={"width": 1400, "height": 900})
    control = RetenedorRespuestas(pagina) if retenedor else None
    pagina.goto(URL + ruta)
    expect(pagina.locator("#estado-conexion")).to_have_text("Conectado", timeout=ESPERA_MS)
    return (pagina, control) if retenedor else pagina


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


# --------------------------------------------- inicio y garzón: mesa y pedidos

def test_inicio_muestra_conectado(navegador):
    inicio = abrir(navegador, "/")  # abrir() ya exige "Conectado"
    expect(inicio.locator("#estado-conexion")).to_have_class("badge text-bg-success")


def boton_mesa(pagina, mesa):
    return pagina.locator(f"button.mesa[data-mesa='{mesa}']")


def esperar_pedidos_listados(pagina, mesa, ids):
    """La lista "Pedidos sin pagar de la mesa" muestra exactamente `ids`, todos de `mesa`."""
    filas = pagina.locator("[data-pedido-mesa]")
    expect(filas).to_have_count(len(ids), timeout=ESPERA_MS)
    for pedido_id in ids:
        expect(pagina.locator(f"[data-pedido='{pedido_id}'][data-pedido-mesa='{mesa}']")).to_be_visible()


def test_garzon_mesa_resaltada_coincide_con_pedidos_mostrados(navegador, servicio):
    de_la_3 = [pedir(servicio, 3).id, pedir(servicio, 3).id]
    de_la_5 = [pedir(servicio, 5).id]
    garzon = abrir(navegador, "/garzon")
    # El resaltado cambia sin transición de color, igual que la lista.
    expect(boton_mesa(garzon, 1)).to_have_css("transition-duration", "0s")

    for mesa, esperados in ((3, de_la_3), (5, de_la_5), (3, de_la_3)):
        boton_mesa(garzon, mesa).click()
        expect(garzon.locator("button.mesa.btn-primary")).to_have_count(1)
        expect(boton_mesa(garzon, mesa)).to_have_class(re.compile(r"\bbtn-primary\b"))
        expect(garzon.locator("h2", has_text="Nuevo pedido")).to_contain_text(f"mesa {mesa}")
        esperar_pedidos_listados(garzon, mesa, esperados)

    # Un pedido nuevo de otra mesa (llega por callback) no aparece en la lista de la mesa elegida.
    pedir(servicio, 5)
    time.sleep(1)
    expect(boton_mesa(garzon, 3)).to_have_class(re.compile(r"\bbtn-primary\b"))
    esperar_pedidos_listados(garzon, 3, de_la_3)


def test_garzon_ocupacion_de_mesa_coincide_con_sus_pedidos(navegador, servicio):
    """Al llegar el aviso de un pedido nuevo, la mesa debe marcarse ocupada aunque
    otra respuesta del servidor (por ejemplo, la lista de mesas) se atrase."""
    garzon, retenedor = abrir(navegador, "/garzon", retenedor=True)
    boton_mesa(garzon, 6).click()
    expect(boton_mesa(garzon, 6)).to_contain_text("libre")

    retenedor.retener()  # se atrasa la próxima respuesta del servidor a esta pantalla
    pedido = pedir(servicio, 6)

    esperar_pedidos_listados(garzon, 6, [pedido.id])
    expect(boton_mesa(garzon, 6)).to_contain_text("ocupada", timeout=3000)
    retenedor.liberar()


def test_garzon_reenvio_tras_cambiar_de_mesa_crea_el_pedido_en_la_mesa_nueva(navegador, servicio):
    """Si la respuesta de un envío se pierde y el garzón cambia de mesa antes de
    reenviar, el pedido debe crearse en la mesa resaltada, no devolverse el de la anterior."""
    garzon, retenedor = abrir(navegador, "/garzon", retenedor=True)
    garzon.click("button.mesa[data-mesa='3']")
    garzon.click("button.agregar[data-plato='1']")
    retenedor.retener()  # la respuesta de crearPedido no llega: vence el timeout
    garzon.click("#enviar-pedido")
    expect(garzon.locator(".alert-danger")).to_be_visible(timeout=ESPERA_MS)

    garzon.click("button.mesa[data-mesa='5']")
    garzon.click("#enviar-pedido")

    expect(garzon.locator("#pedido-enviado")).to_contain_text("mesa 5", timeout=ESPERA_MS)
    mesas = sorted(p.numeroMesa for p in servicio.obtenerPedidosActivos())
    assert mesas == [3, 5]  # el primero sí se creó en la 3; el reenvío, en la 5


# ------------------------------------------------- caja: cambio de mesa

def preparar_dos_mesas(servicio):
    """Mesa 3 con $8.900 (plato 1) y mesa 5 con $10.900 (plato 3)."""
    pedir(servicio, 3, item(1, 1))
    pedir(servicio, 5, item(3, 1))


def test_caja_al_cambiar_de_mesa_no_muestra_la_cuenta_anterior(navegador, servicio):
    preparar_dos_mesas(servicio)
    caja, retenedor = abrir(navegador, "/caja", retenedor=True)
    caja.click(".mesa-ocupada[data-mesa='3']")
    expect(caja.locator("#total-cuenta")).to_have_text("$8.900", timeout=ESPERA_MS)

    retenedor.retener()  # la cuenta de la mesa 5 tarda en llegar
    caja.click(".mesa-ocupada[data-mesa='5']")

    expect(caja.locator("#total-cuenta")).to_have_count(0)
    expect(caja.locator("#cobrar")).to_be_disabled()
    retenedor.liberar()
    expect(caja.locator("#total-cuenta")).to_have_text("$10.900", timeout=ESPERA_MS)
    expect(caja.locator("#cobrar")).to_be_enabled()


def test_caja_ignora_la_respuesta_atrasada_de_otra_mesa(navegador, servicio):
    preparar_dos_mesas(servicio)
    caja, retenedor = abrir(navegador, "/caja", retenedor=True)

    retenedor.retener()  # la cuenta de la mesa 3 queda atrasada
    caja.click(".mesa-ocupada[data-mesa='3']")
    caja.click(".mesa-ocupada[data-mesa='5']")
    expect(caja.locator("#total-cuenta")).to_have_text("$10.900", timeout=ESPERA_MS)

    retenedor.liberar()  # llega la respuesta vieja de la mesa 3
    time.sleep(1)
    expect(caja.locator("#total-cuenta")).to_have_text("$10.900")
    expect(caja.locator("h2", has_text="Cuenta de la mesa")).to_have_text("Cuenta de la mesa 5")
