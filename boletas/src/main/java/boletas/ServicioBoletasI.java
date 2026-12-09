package boletas;

import com.zeroc.Ice.Current;

import java.time.LocalDateTime;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import java.util.logging.Logger;

import Restaurante.Cuenta;
import Restaurante.ServicioBoletas;

/**
 * Implementación (servant) de la interfaz Slice ServicioBoletas.
 *
 * El folio de la boleta es el pagoId. Ese número lo asigna la base de datos
 * del servidor, es único y no depende de la memoria de este proceso: aunque el
 * servicio se reinicie, un pago nuevo nunca recibe un folio ya usado y un mismo
 * pago siempre recibe el mismo folio.
 *
 * emitir es idempotente: si el servidor pide otra vez la boleta de un pago
 * (por ejemplo, porque la respuesta anterior se perdió por un timeout), se
 * devuelve el mismo texto en vez de crear otro. Ice atiende las llamadas con
 * varios hilos, por eso se usa un mapa seguro para concurrencia.
 */
public class ServicioBoletasI implements ServicioBoletas {

    private static final Logger LOG = Logger.getLogger("boletas");

    private final FormatoBoleta formato;
    // pagoId -> texto de la boleta ya emitida por este proceso.
    private final Map<Integer, String> emitidas = new ConcurrentHashMap<>();

    public ServicioBoletasI(String nombreLocal) {
        this.formato = new FormatoBoleta(nombreLocal);
    }

    @Override
    public String emitir(int pagoId, Cuenta datos, Current current) {
        // computeIfAbsent es atómico: dos llamadas simultáneas para el mismo
        // pago generan una sola boleta.
        return emitidas.computeIfAbsent(pagoId, folio -> {
            LOG.info("Boleta con folio " + folio + " emitida");
            return formato.generar(folio, datos, LocalDateTime.now());
        });
    }
}
