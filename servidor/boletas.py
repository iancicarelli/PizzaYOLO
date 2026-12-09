"""Cliente del servicio de boletas (Java) y reintento de boletas pendientes.

Si el servicio de boletas no responde, el pago ya quedó registrado en la base
con la boleta pendiente (texto_boleta NULL). Un hilo en segundo plano revisa
cada cierto tiempo los pagos pendientes y vuelve a pedir la boleta. Cada
llamada tiene un timeout para que un servicio colgado no bloquee al servidor.
"""

import logging
import threading

import Ice
import Restaurante

log = logging.getLogger("boletas")


class GestorBoletas:
    def __init__(self, comunicador, logica):
        props = comunicador.getProperties()
        timeout_ms = props.getPropertyAsInt("Boletas.Timeout")
        self._intervalo = props.getPropertyAsInt("Boletas.IntervaloReintento")
        # ice_timeout limita el establecimiento de la conexión TCP;
        # ice_invocationTimeout limita la llamada completa.
        self._proxy = (Restaurante.ServicioBoletasPrx
                       .uncheckedCast(comunicador.propertyToProxy("Boletas.Proxy"))
                       .ice_timeout(timeout_ms)
                       .ice_invocationTimeout(timeout_ms))
        self._logica = logica
        self._detener = threading.Event()
        self._hilo = threading.Thread(target=self._reintentar_periodicamente,
                                      name="reintento-boletas", daemon=True)

    def iniciar(self):
        self._hilo.start()

    def detener(self):
        self._detener.set()

    def emitir(self, pago_id, cuenta):
        """Pide la boleta y la guarda. Devuelve el texto, o None si quedó pendiente.

        emitir es idempotente en el servicio Java: pedir dos veces la boleta de
        un mismo pago devuelve el mismo texto, por eso reintentar es seguro.
        """
        try:
            texto = self._proxy.emitir(pago_id, cuenta)
        except Ice.Exception as e:
            log.warning("Boleta del pago %d pendiente: %s", pago_id, type(e).__name__)
            return None
        self._logica.guardar_boleta(pago_id, texto)
        log.info("Boleta del pago %d emitida", pago_id)
        return texto

    def _reintentar_periodicamente(self):
        while not self._detener.wait(self._intervalo):
            try:
                for pago_id, cuenta in self._logica.pagos_sin_boleta():
                    if self.emitir(pago_id, cuenta) is None:
                        break  # el servicio sigue caído: se espera al próximo ciclo
            except Exception:
                # Por ejemplo, la base de datos no disponible: se intenta en el próximo ciclo.
                log.exception("Error al reintentar boletas pendientes")
