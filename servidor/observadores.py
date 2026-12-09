"""Lista de observadores (navegadores suscritos) y envío de notificaciones.

- La lista se protege con un candado: la usan varios hilos del servidor a la vez.
- Las notificaciones son asíncronas (pedidoActualizadoAsync): enviarlas no
  bloquea la operación que originó el cambio.
- Si una notificación falla (navegador cerrado, red caída, timeout), ese
  observador se elimina; los demás siguen recibiendo avisos.
"""

import logging
import threading

import Ice
import Restaurante

log = logging.getLogger("observadores")


class Notificador:
    def __init__(self, timeout_ms):
        self._timeout_ms = timeout_ms
        self._candado = threading.Lock()
        self._observadores = {}  # Ice.Identity -> ObservadorPrx

    def suscribir(self, identidad, conexion):
        """Registra al observador del navegador.

        El navegador no acepta conexiones entrantes, así que el proxy se crea
        sobre la misma conexión que abrió el navegador (conexión bidireccional).
        Si la identidad ya existía (reconexión), se reemplaza su proxy.
        """
        proxy = Restaurante.ObservadorPrx.uncheckedCast(conexion.createProxy(identidad))
        proxy = proxy.ice_invocationTimeout(self._timeout_ms)
        with self._candado:
            self._observadores[identidad] = proxy
            total = len(self._observadores)
        log.info("Observador suscrito: %s (total %d)", Ice.identityToString(identidad), total)

    def cantidad(self):
        with self._candado:
            return len(self._observadores)

    def notificar(self, pedidos):
        """Envía cada pedido a todos los observadores, sin esperar respuesta."""
        with self._candado:
            copia = list(self._observadores.items())  # no se llama a la red con el candado tomado
        for identidad, proxy in copia:
            for pedido in pedidos:
                futuro = proxy.pedidoActualizadoAsync(pedido)
                futuro.add_done_callback(
                    lambda f, i=identidad, p=proxy: self._al_terminar(f, i, p))

    def _al_terminar(self, futuro, identidad, proxy):
        if futuro.exception() is None:
            return
        with self._candado:
            # Solo se elimina si sigue siendo el mismo proxy: si el navegador ya
            # se reconectó y volvió a suscribirse, no se borra la suscripción nueva.
            if self._observadores.get(identidad) is proxy:
                del self._observadores[identidad]
                log.warning("Observador eliminado %s: %s", Ice.identityToString(identidad),
                            type(futuro.exception()).__name__)
