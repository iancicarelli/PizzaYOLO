"""Pruebas de concurrencia: varias peticiones simultáneas desde clientes distintos.

Cada hilo usa su propio cliente (su propia conexión), como varias pantallas
abiertas a la vez. Una barrera hace que todos lancen la petición al mismo tiempo.
"""

import threading
import uuid
from concurrent.futures import ThreadPoolExecutor

import psycopg

import Restaurante
from conftest import EP, item, llevar_a_listo, pedir

MESA = 4
PARALELOS = 8


def en_paralelo(nuevo_cliente, funcion):
    """Ejecuta funcion(servicio) en PARALELOS hilos a la vez. Devuelve una lista
    con el resultado o la excepción de cada hilo."""
    clientes = [nuevo_cliente() for _ in range(PARALELOS)]
    for c in clientes:
        c.servicio.ice_ping()  # abrir las conexiones antes de la largada
    barrera = threading.Barrier(PARALELOS)

    def tarea(cliente):
        barrera.wait()
        try:
            return funcion(cliente.servicio)
        except Exception as e:  # se devuelve para contarla
            return e

    with ThreadPoolExecutor(PARALELOS) as ejecutor:
        return list(ejecutor.map(tarea, clientes))


def contar_filas(tabla):
    with psycopg.connect("") as con:
        return con.execute(f"SELECT count(*) FROM {tabla}").fetchone()[0]


def test_cobros_simultaneos_de_la_misma_mesa_generan_un_solo_pago(servicio, nuevo_cliente):
    for _ in range(2):
        llevar_a_listo(servicio, pedir(servicio, MESA, item(1, 1)).id)

    resultados = en_paralelo(nuevo_cliente, lambda s: s.cobrarMesa(MESA))

    exitos = [r for r in resultados if isinstance(r, Restaurante.ResultadoPago)]
    rechazos = [r for r in resultados if isinstance(r, Restaurante.EstadoInvalido)]
    assert len(exitos) == 1
    assert len(rechazos) == PARALELOS - 1
    assert contar_filas("pagos") == 1


def test_misma_solicitud_enviada_en_paralelo_crea_un_solo_pedido(servicio, nuevo_cliente):
    solicitud = str(uuid.uuid4())

    resultados = en_paralelo(nuevo_cliente, lambda s: pedir(s, MESA, item(2, 1), solicitud=solicitud))

    assert len({r.id for r in resultados}) == 1  # todos reciben el mismo pedido
    assert contar_filas("pedidos") == 1


def test_mismo_cambio_de_estado_en_paralelo_se_aplica_una_vez(servicio, nuevo_cliente):
    pedido = pedir(servicio, MESA)

    resultados = en_paralelo(nuevo_cliente, lambda s: s.cambiarEstado(pedido.id, EP.EnPreparacion))

    assert resultados.count(None) == 1  # cambiarEstado devuelve None si funciona
    assert all(isinstance(r, Restaurante.EstadoInvalido) for r in resultados if r is not None)


def test_pedidos_simultaneos_en_distintas_mesas(servicio, nuevo_cliente):
    contador = iter(range(1, PARALELOS + 1))
    candado = threading.Lock()

    def pedir_en_mesa_propia(s):
        with candado:
            mesa = next(contador)
        return pedir(s, mesa, item(1, 1))

    resultados = en_paralelo(nuevo_cliente, pedir_en_mesa_propia)

    assert all(isinstance(r, Restaurante.Pedido) for r in resultados)
    assert len({r.id for r in resultados}) == PARALELOS
    ocupadas = [m.numero for m in servicio.obtenerMesas() if m.ocupada]
    assert ocupadas == list(range(1, PARALELOS + 1))
