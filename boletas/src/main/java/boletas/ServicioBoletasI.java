package boletas;

import com.zeroc.Ice.Current;

import java.time.LocalDateTime;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.logging.Logger;

import Restaurante.Cuenta;
import Restaurante.ServicioBoletas;

/**
 * Implementación (servant) de la interfaz Slice ServicioBoletas.
 *
 * emitir es idempotente: si el servidor pide otra vez la boleta de un pago
 * (por ejemplo, porque la respuesta anterior se perdió por un timeout), se
 * devuelve la misma boleta con el mismo folio en vez de crear una nueva.
 * Ice atiende las llamadas con varios hilos, por eso se usan estructuras
 * seguras para concurrencia.
 */
public class ServicioBoletasI implements ServicioBoletas {

    private static final Logger LOG = Logger.getLogger("boletas");

    private final FormatoBoleta formato;
    // pagoId -> texto de la boleta ya emitida.
    private final Map<Integer, String> emitidas = new ConcurrentHashMap<>();
    // Número correlativo de boleta (solo de demostración).
    private final AtomicInteger ultimoFolio = new AtomicInteger();

    public ServicioBoletasI(String nombreLocal) {
        this.formato = new FormatoBoleta(nombreLocal);
    }

    @Override
    public String emitir(int pagoId, Cuenta datos, Current current) {
        // computeIfAbsent es atómico: dos llamadas simultáneas para el mismo
        // pago generan una sola boleta.
        return emitidas.computeIfAbsent(pagoId, id -> {
            int folio = ultimoFolio.incrementAndGet();
            LOG.info("Boleta " + folio + " emitida para el pago " + id);
            return formato.generar(folio, id, datos, LocalDateTime.now());
        });
    }
}
