"""Punto de entrada del servidor Python del restaurante.

Arranque:
1. Lee la configuración Ice (archivo --Ice.Config y opciones --Prefijo.X=valor).
2. Espera a que PostgreSQL acepte conexiones (reintentos configurables).
3. Publica ServicioRestaurante en un adaptador WebSocket.
4. Inicia el hilo que reintenta boletas pendientes.

Los datos de conexión a la base (host, usuario, clave...) vienen de las
variables de entorno estándar de PostgreSQL (PGHOST, PGUSER, ...), que
docker-compose toma de .env.
"""

import logging
import signal
import sys
import time

import Ice
import psycopg
from psycopg_pool import ConnectionPool

from boletas import GestorBoletas
from negocio import LogicaRestaurante
from observadores import Notificador
from servicio import ServicioRestauranteI

# Prefijos de propiedades propias que se aceptan también por línea de comandos.
PREFIJOS = ["Servidor", "Boletas", "Observadores", "BaseDatos"]

log = logging.getLogger("servidor")


def leer_propiedades(argv):
    propiedades = Ice.createProperties(argv)  # procesa --Ice.Config y --Ice.*
    for prefijo in PREFIJOS:
        propiedades.parseCommandLineOptions(prefijo, argv)
    return propiedades


def esperar_base_datos(intentos, espera_s):
    """Reintenta conectar a PostgreSQL: al arrancar con docker compose la base
    puede tardar en estar lista."""
    for intento in range(1, intentos + 1):
        try:
            with psycopg.connect(""):
                return
        except psycopg.OperationalError as e:
            log.warning("Base de datos no disponible (intento %d/%d): %s",
                        intento, intentos, str(e).strip().splitlines()[0])
            time.sleep(espera_s)
    raise SystemExit("No se pudo conectar a la base de datos")


def main():
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s [%(name)s] %(message)s")
    init = Ice.InitializationData()
    init.properties = leer_propiedades(sys.argv)

    with Ice.initialize(init) as comunicador:
        props = comunicador.getProperties()
        esperar_base_datos(props.getPropertyAsInt("BaseDatos.Reintentos"),
                           props.getPropertyAsInt("BaseDatos.EsperaReintento"))

        # Una conexión por hilo como máximo: el pool de Ice y el de la base calzan.
        hilos = props.getPropertyAsInt("Ice.ThreadPool.Server.SizeMax")
        with ConnectionPool("", min_size=1, max_size=hilos + 1) as pool:
            logica = LogicaRestaurante(pool)
            notificador = Notificador(props.getPropertyAsInt("Observadores.Timeout"))
            boletas = GestorBoletas(comunicador, logica)

            adaptador = comunicador.createObjectAdapter("Servidor")
            adaptador.add(ServicioRestauranteI(logica, notificador, boletas),
                          Ice.stringToIdentity(props.getProperty("Servidor.Identidad")))
            adaptador.activate()
            boletas.iniciar()

            # docker stop envía SIGTERM: apagar Ice ordenadamente.
            signal.signal(signal.SIGTERM, lambda *_: comunicador.shutdown())
            signal.signal(signal.SIGINT, lambda *_: comunicador.shutdown())
            log.info("Servidor escuchando en %s", props.getProperty("Servidor.Endpoints"))
            comunicador.waitForShutdown()
            boletas.detener()
    log.info("Servidor detenido")


if __name__ == "__main__":
    main()
