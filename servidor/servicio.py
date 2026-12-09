"""Implementación (servant) de la interfaz Slice ServicioRestaurante.

Solo traduce cada operación remota a la lógica de negocio y, cuando cambia
un pedido, avisa a los observadores. Ice ejecuta estos métodos en los hilos
de su thread pool, así que pueden correr varios a la vez.
"""

import Restaurante


class ServicioRestauranteI(Restaurante.ServicioRestaurante):
    def __init__(self, logica, notificador, boletas):
        self._logica = logica
        self._notificador = notificador
        self._boletas = boletas

    def obtenerMenu(self, current=None):
        return self._logica.menu()

    def obtenerMesas(self, current=None):
        return self._logica.mesas()

    def obtenerPedidosActivos(self, current=None):
        return self._logica.pedidos_activos()

    def crearPedido(self, numeroMesa, solicitados, solicitudId, current=None):
        pedido, es_nuevo = self._logica.crear_pedido(numeroMesa, solicitados, solicitudId)
        if es_nuevo:  # un reintento del mismo pedido no vuelve a notificar
            self._notificador.notificar([pedido])
        return pedido

    def cambiarEstado(self, pedidoId, nuevo, current=None):
        pedido = self._logica.cambiar_estado(pedidoId, nuevo)
        self._notificador.notificar([pedido])

    def obtenerCuenta(self, numeroMesa, current=None):
        return self._logica.cuenta(numeroMesa)

    def cobrarMesa(self, numeroMesa, current=None):
        # 1) Registrar el pago en una transacción (no depende del servicio de boletas).
        pago_id, cuenta, pagados = self._logica.cobrar_mesa(numeroMesa)
        self._notificador.notificar(pagados)
        # 2) Pedir la boleta; si el servicio no responde queda pendiente.
        texto = self._boletas.emitir(pago_id, cuenta)
        return Restaurante.ResultadoPago(pago_id, cuenta.total, texto is None, texto or "")

    def obtenerBoleta(self, pagoId, current=None):
        return self._logica.texto_boleta(pagoId)

    def suscribir(self, observador, current=None):
        self._notificador.suscribir(observador, current.con)
