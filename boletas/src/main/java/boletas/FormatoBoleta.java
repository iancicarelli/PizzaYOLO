package boletas;

import java.text.NumberFormat;
import java.time.LocalDateTime;
import java.time.format.DateTimeFormatter;
import java.util.Locale;

import Restaurante.Cuenta;
import Restaurante.Item;

/** Arma el texto de una boleta de demostración (sin validez tributaria). */
public class FormatoBoleta {

    private static final int ANCHO = 40;
    private static final Locale CHILE = Locale.forLanguageTag("es-CL");
    private static final DateTimeFormatter FECHA = DateTimeFormatter.ofPattern("dd-MM-yyyy HH:mm:ss");

    private final String nombreLocal;

    public FormatoBoleta(String nombreLocal) {
        this.nombreLocal = nombreLocal;
    }

    /** @param folio número de la boleta (es el pagoId asignado por el servidor). */
    public String generar(int folio, Cuenta cuenta, LocalDateTime fecha) {
        String linea = "-".repeat(ANCHO) + "\n";
        StringBuilder sb = new StringBuilder();
        sb.append(centrar(nombreLocal)).append('\n');
        sb.append(centrar("BOLETA DE DEMOSTRACIÓN")).append('\n');
        sb.append(centrar("Sin validez tributaria")).append('\n');
        sb.append(linea);
        sb.append(String.format("Folio: %d   Mesa: %d%n", folio, cuenta.numeroMesa));
        sb.append("Fecha: ").append(FECHA.format(fecha)).append('\n');
        sb.append(linea);
        for (Item item : cuenta.detalle) {
            String izquierda = item.cantidad + " x " + item.nombre;
            sb.append(columnas(izquierda, pesos(item.cantidad * item.precioUnitario))).append('\n');
        }
        sb.append(linea);
        sb.append(columnas("TOTAL", pesos(cuenta.total))).append('\n');
        return sb.toString();
    }

    /** Formato de pesos chilenos: $ 12.345 */
    private static String pesos(int monto) {
        return "$ " + NumberFormat.getIntegerInstance(CHILE).format(monto);
    }

    private static String centrar(String texto) {
        int margen = Math.max(0, (ANCHO - texto.length()) / 2);
        return " ".repeat(margen) + texto;
    }

    private static String columnas(String izquierda, String derecha) {
        int espacio = Math.max(1, ANCHO - izquierda.length() - derecha.length());
        return izquierda + " ".repeat(espacio) + derecha;
    }
}
