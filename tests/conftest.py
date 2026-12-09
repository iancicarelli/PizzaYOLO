"""Utilidades comunes de las pruebas: clientes Ice, observadores de prueba y
limpieza de la base de datos.

Las pruebas son clientes Ice reales que hablan con el servidor por WebSocket,
igual que el navegador.
"""

import os
import queue
import time
import uuid

import Ice
import psycopg
import pytest

import Restaurante

EP = Restaurante.EstadoPedido
PROXY_SERVIDOR = f"ServicioRestaurante:ws -h servidor -p {os.environ['SERVIDOR_PUERTO']}"


def esperar(condicion, timeout_s=30.0, intervalo_s=0.5, mensaje="condición"):
    """Repite `condicion()` hasta que devuelva algo verdadero (sin lanzar excepción)."""
    limite = time.monotonic() + timeout_s
    ultimo_error = None
    while time.monotonic() < limite:
        try:
            resultado = condicion()
            if resultado:
                return resultado
        except Exception as e:  # el servicio puede no estar listo todavía
            ultimo_error = e
        time.sleep(intervalo_s)
    raise AssertionError(f"Tiempo agotado esperando {mensaje} (último error: {ultimo_error!r})")


class Cliente:
    """Un cliente Ice independiente (como una pestaña del navegador)."""

    def __init__(self):
        init = Ice.InitializationData()
        init.properties = Ice.createProperties()
        init.properties.setProperty("Ice.Default.InvocationTimeout", "15000")
        # Mismo ACM que el navegador: heartbeats siempre, no cerrar por inactividad.
        init.properties.setProperty("Ice.ACM.Client.Heartbeat", "3")
        init.properties.setProperty("Ice.ACM.Client.Close", "0")
        # Dos hilos: uno puede atender un callback mientras otro recibe respuestas.
        init.properties.setProperty("Ice.ThreadPool.Client.Size", "2")
        self.comunicador = Ice.initialize(init)
        self.servicio = Restaurante.ServicioRestaurantePrx.uncheckedCast(
            self.comunicador.stringToProxy(PROXY_SERVIDOR))

    def suscribir(self, demora_s=0.0):
        """Registra un observador sobre la conexión ya abierta (bidireccional)."""
        identidad = Ice.Identity(str(uuid.uuid4()), "")
        observador = ObservadorPrueba(identidad.name, demora_s)
        adaptador = self.comunicador.createObjectAdapter("")
        adaptador.add(observador, identidad)
        adaptador.activate()
        self.servicio.ice_getConnection().setAdapter(adaptador)
        self.servicio.suscribir(identidad)
        return observador

    def cerrar(self):
        self.comunicador.destroy()


class ObservadorPrueba(Restaurante.Observador):
    """Guarda los pedidos recibidos. `demora_s` simula un navegador lento o colgado."""

    def __init__(self, nombre, demora_s=0.0):
        self.nombre = nombre  # identidad con la que el servidor lo registra
        self.demora_s = demora_s
        self.recibidos = queue.Queue()

    def pedidoActualizado(self, p, current=None):
        time.sleep(self.demora_s)
        self.recibidos.put(p)

    def esperar_pedido(self, pedido_id, estado, timeout_s=10.0):
        limite = time.monotonic() + timeout_s
        while time.monotonic() < limite:
            try:
                p = self.recibidos.get(timeout=max(0.0, limite - time.monotonic()))
            except queue.Empty:
                break
            if p.id == pedido_id and p.estado == estado:
                return p
        raise AssertionError(f"No llegó el aviso del pedido {pedido_id} en estado {estado}")


@pytest.fixture(scope="session")
def cliente():
    c = Cliente()
    esperar(lambda: c.servicio.ice_ping() is None, timeout_s=90, mensaje="al servidor")
    yield c
    c.cerrar()


@pytest.fixture
def servicio(cliente):
    return cliente.servicio


@pytest.fixture
def nuevo_cliente():
    """Fábrica de clientes adicionales; se cierran al terminar la prueba."""
    creados = []

    def crear():
        c = Cliente()
        creados.append(c)
        return c

    yield crear
    for c in creados:
        try:
            c.cerrar()
        except Ice.Exception:
            pass


@pytest.fixture(autouse=True)
def base_limpia():
    """Cada prueba empieza sin pedidos ni pagos (el menú y las mesas se mantienen)."""
    with psycopg.connect("") as con:
        con.execute("TRUNCATE items_pedido, pedidos, pagos RESTART IDENTITY")


# ------------------------------------------------------------ ayudas de negocio

def item(plato_id, cantidad=1):
    return Restaurante.ItemSolicitado(plato_id, cantidad)


def pedir(servicio, mesa, *items, solicitud=None):
    return servicio.crearPedido(mesa, list(items) or [item(1)], solicitud or str(uuid.uuid4()))


def llevar_a_listo(servicio, pedido_id):
    servicio.cambiarEstado(pedido_id, EP.EnPreparacion)
    servicio.cambiarEstado(pedido_id, EP.Listo)
