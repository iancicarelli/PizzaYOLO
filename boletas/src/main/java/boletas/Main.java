package boletas;

import com.zeroc.Ice.Communicator;
import com.zeroc.Ice.InitializationData;
import com.zeroc.Ice.ObjectAdapter;
import com.zeroc.Ice.Properties;
import com.zeroc.Ice.Util;

import java.util.logging.Logger;

/**
 * Punto de entrada del servicio de boletas.
 *
 * Lee la configuración Ice (archivo --Ice.Config y opciones --Boletas.X=valor),
 * publica el objeto ServicioBoletas en un adaptador TCP y espera hasta que
 * el proceso reciba la orden de terminar.
 */
public final class Main {

    private static final Logger LOG = Logger.getLogger("boletas");

    private Main() {
    }

    public static void main(String[] args) {
        InitializationData init = new InitializationData();
        init.properties = Util.createProperties(args); // procesa --Ice.Config y --Ice.*
        init.properties.parseCommandLineOptions("Boletas", args);

        try (Communicator comunicador = Util.initialize(init)) {
            // docker stop envía SIGTERM: la JVM ejecuta este hook y Ice se apaga ordenadamente.
            Runtime.getRuntime().addShutdownHook(new Thread(comunicador::shutdown));

            Properties props = comunicador.getProperties();
            ObjectAdapter adaptador = comunicador.createObjectAdapter("Boletas");
            adaptador.add(new ServicioBoletasI(props.getProperty("Boletas.NombreLocal")),
                    Util.stringToIdentity(props.getProperty("Boletas.Identidad")));
            adaptador.activate();

            LOG.info("Servicio de boletas escuchando en " + props.getProperty("Boletas.Endpoints"));
            comunicador.waitForShutdown();
        }
        LOG.info("Servicio de boletas detenido");
    }
}
