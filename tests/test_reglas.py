"""Pruebas de las reglas de negocio a través de la interfaz Ice."""

import uuid

import pytest

import Restaurante
from conftest import EP, item, llevar_a_listo, pedir

MESA = 1
MESA_INEXISTENTE = 999
PLATO_INEXISTENTE = 999


# ------------------------------------------------------------ datos iniciales

def test_menu_cargado_con_precios_enteros(servicio):
    menu = servicio.obtenerMenu()
    assert len(menu) > 0
    assert all(isinstance(p.precio, int) and p.precio > 0 for p in menu)


def test_mesas_cargadas_y_libres(servicio):
    mesas = servicio.obtenerMesas()
    assert len(mesas) > 0
    assert not any(m.ocupada for m in mesas)


# ---------------------------------------------------------------- crear pedido

def test_crear_pedido_copia_nombre_y_precio_del_menu(servicio):
    menu = {p.id: p for p in servicio.obtenerMenu()}
    pedido = pedir(servicio, MESA, item(1, 2), item(2, 1))
    assert pedido.estado == EP.Pendiente
    assert pedido.numeroMesa == MESA
    detalle = {i.nombre: i for i in pedido.detalle}
    assert detalle[menu[1].nombre].cantidad == 2
    assert detalle[menu[1].nombre].precioUnitario == menu[1].precio
    assert detalle[menu[2].nombre].cantidad == 1


def test_plato_repetido_se_suma(servicio):
    pedido = pedir(servicio, MESA, item(1, 1), item(1, 2))
    assert [i.cantidad for i in pedido.detalle] == [3]


def test_mesa_ocupada_mientras_tenga_pedidos_sin_pagar(servicio):
    pedir(servicio, MESA)
    mesas = {m.numero: m.ocupada for m in servicio.obtenerMesas()}
    assert mesas[MESA] is True
    assert mesas[MESA + 1] is False


def test_una_mesa_puede_tener_varios_pedidos(servicio):
    a = pedir(servicio, MESA)
    b = pedir(servicio, MESA)
    activos = [p.id for p in servicio.obtenerPedidosActivos()]
    assert a.id != b.id and activos == [a.id, b.id]


def test_solicitud_repetida_no_duplica_el_pedido(servicio):
    solicitud = str(uuid.uuid4())
    primero = pedir(servicio, MESA, item(1, 2), solicitud=solicitud)
    reintento = pedir(servicio, MESA, item(1, 2), solicitud=solicitud)
    assert reintento.id == primero.id
    assert len(servicio.obtenerPedidosActivos()) == 1


@pytest.mark.parametrize("mesa, items", [
    pytest.param(MESA_INEXISTENTE, [item(1)], id="mesa_inexistente"),
    pytest.param(MESA, [item(PLATO_INEXISTENTE)], id="plato_inexistente"),
    pytest.param(MESA, [], id="pedido_vacio"),
    pytest.param(MESA, [item(1, 0)], id="cantidad_cero"),
    pytest.param(MESA, [item(1, -2)], id="cantidad_negativa"),
])
def test_pedido_invalido_se_rechaza(servicio, mesa, items):
    with pytest.raises(Restaurante.PedidoInvalido):
        servicio.crearPedido(mesa, items, str(uuid.uuid4()))
    assert servicio.obtenerPedidosActivos() == []


def test_solicitud_id_invalido_se_rechaza(servicio):
    with pytest.raises(Restaurante.PedidoInvalido):
        servicio.crearPedido(MESA, [item(1)], "no-es-un-uuid")


# ------------------------------------------------------------ cambio de estado

def test_ciclo_normal_de_cocina(servicio):
    pedido = pedir(servicio, MESA)
    servicio.cambiarEstado(pedido.id, EP.EnPreparacion)
    servicio.cambiarEstado(pedido.id, EP.Listo)
    assert servicio.obtenerPedidosActivos()[0].estado == EP.Listo


@pytest.mark.parametrize("pasos_previos, nuevo", [
    pytest.param([], EP.Listo, id="saltar_de_Pendiente_a_Listo"),
    pytest.param([], EP.Pendiente, id="repetir_Pendiente"),
    pytest.param([EP.EnPreparacion], EP.Pendiente, id="retroceder_a_Pendiente"),
    pytest.param([EP.EnPreparacion, EP.Listo], EP.EnPreparacion, id="retroceder_a_EnPreparacion"),
    pytest.param([EP.EnPreparacion, EP.Listo], EP.Pagado, id="Pagado_sin_cobrar"),
])
def test_cambio_de_estado_invalido(servicio, pasos_previos, nuevo):
    pedido = pedir(servicio, MESA)
    for estado in pasos_previos:
        servicio.cambiarEstado(pedido.id, estado)
    with pytest.raises(Restaurante.EstadoInvalido):
        servicio.cambiarEstado(pedido.id, nuevo)


def test_cambiar_estado_de_pedido_inexistente(servicio):
    with pytest.raises(Restaurante.EstadoInvalido):
        servicio.cambiarEstado(12345, EP.EnPreparacion)


# --------------------------------------------------------------------- cuenta

def test_cuenta_suma_todos_los_pedidos_sin_pagar(servicio):
    precios = {p.id: p.precio for p in servicio.obtenerMenu()}
    pedir(servicio, MESA, item(1, 2))
    pedir(servicio, MESA, item(1, 1), item(3, 1))
    cuenta = servicio.obtenerCuenta(MESA)
    assert cuenta.total == 3 * precios[1] + precios[3]
    assert {i.cantidad for i in cuenta.detalle} == {3, 1}


def test_cuenta_de_mesa_sin_pedidos_o_inexistente(servicio):
    with pytest.raises(Restaurante.PedidoInvalido):
        servicio.obtenerCuenta(MESA)
    with pytest.raises(Restaurante.PedidoInvalido):
        servicio.obtenerCuenta(MESA_INEXISTENTE)


# --------------------------------------------------------------------- cobro

def test_cobrar_mesa_sin_pedidos_se_rechaza(servicio):
    with pytest.raises(Restaurante.EstadoInvalido):
        servicio.cobrarMesa(MESA)


def test_cobrar_mesa_inexistente_se_rechaza(servicio):
    with pytest.raises(Restaurante.EstadoInvalido):
        servicio.cobrarMesa(MESA_INEXISTENTE)


def test_cobrar_con_pedidos_sin_terminar_se_rechaza(servicio):
    listo = pedir(servicio, MESA)
    llevar_a_listo(servicio, listo.id)
    pedir(servicio, MESA)  # este sigue Pendiente
    with pytest.raises(Restaurante.EstadoInvalido):
        servicio.cobrarMesa(MESA)
    assert len(servicio.obtenerPedidosActivos()) == 2  # nada cambió


def test_cobrar_mesa_paga_todo_y_libera_la_mesa(servicio):
    a = pedir(servicio, MESA, item(1, 2))
    b = pedir(servicio, MESA, item(2, 1))
    for p in (a, b):
        llevar_a_listo(servicio, p.id)
    total_esperado = servicio.obtenerCuenta(MESA).total

    resultado = servicio.cobrarMesa(MESA)

    assert resultado.pagoId > 0 and resultado.total == total_esperado
    assert servicio.obtenerPedidosActivos() == []
    assert not {m.numero: m.ocupada for m in servicio.obtenerMesas()}[MESA]
    with pytest.raises(Restaurante.EstadoInvalido):
        servicio.cobrarMesa(MESA)  # ya no quedan pedidos por cobrar


def test_boleta_de_pago_inexistente(servicio):
    with pytest.raises(Restaurante.PedidoInvalido):
        servicio.obtenerBoleta(12345)
