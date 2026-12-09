"""Control mínimo de los contenedores del proyecto de pruebas.

Usa la API HTTP de Docker a través del socket Unix montado en el contenedor de
pruebas (ver tests/compose.pruebas.yml). Sirve para simular fallas: detener,
pausar o reiniciar un servicio, y leer sus registros.
"""

import http.client
import json
import os
import socket
import urllib.parse

SOCKET = "/var/run/docker.sock"
PROYECTO = os.environ["PROYECTO_COMPOSE"]


class _ConexionUnix(http.client.HTTPConnection):
    def __init__(self):
        super().__init__("localhost", timeout=60)

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.connect(SOCKET)


def _pedir(metodo, ruta):
    con = _ConexionUnix()
    try:
        con.request(metodo, ruta)
        respuesta = con.getresponse()
        cuerpo = respuesta.read()
    finally:
        con.close()
    if respuesta.status >= 400:
        raise RuntimeError(f"Docker {metodo} {ruta}: {respuesta.status} {cuerpo!r}")
    return cuerpo


def _contenedor(servicio):
    filtros = json.dumps({"label": [f"com.docker.compose.project={PROYECTO}",
                                    f"com.docker.compose.service={servicio}"]})
    lista = json.loads(_pedir("GET", "/containers/json?all=1&filters=" + urllib.parse.quote(filtros)))
    if not lista:
        raise RuntimeError(f"No se encontró el contenedor del servicio {servicio}")
    return lista[0]["Id"]


def detener(servicio):
    _pedir("POST", f"/containers/{_contenedor(servicio)}/stop?t=10")


def iniciar(servicio):
    _pedir("POST", f"/containers/{_contenedor(servicio)}/start")


def reiniciar(servicio):
    _pedir("POST", f"/containers/{_contenedor(servicio)}/restart?t=10")


def pausar(servicio):
    """Congela el proceso: la conexión TCP sigue abierta pero nadie responde."""
    _pedir("POST", f"/containers/{_contenedor(servicio)}/pause")


def reanudar(servicio):
    _pedir("POST", f"/containers/{_contenedor(servicio)}/unpause")


def asegurar_funcionando(servicio):
    """Deja el servicio corriendo, venga detenido, pausado o ya funcionando."""
    estado = json.loads(_pedir("GET", f"/containers/{_contenedor(servicio)}/json"))["State"]
    if estado["Paused"]:
        reanudar(servicio)
    elif not estado["Running"]:
        iniciar(servicio)


def registros(servicio):
    """Salida estándar y de error del contenedor, como texto."""
    datos = _pedir("GET", f"/containers/{_contenedor(servicio)}/logs?stdout=1&stderr=1")
    # Sin TTY, Docker antepone a cada bloque 8 bytes: tipo (1), relleno (3), largo (4).
    texto, i = [], 0
    while i + 8 <= len(datos):
        largo = int.from_bytes(datos[i + 4:i + 8], "big")
        texto.append(datos[i + 8:i + 8 + largo].decode("utf-8", "replace"))
        i += 8 + largo
    return "".join(texto)
