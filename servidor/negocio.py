"""Reglas de negocio y persistencia del restaurante.

Cada operación pública abre su propia transacción en PostgreSQL: si se lanza
una excepción, todo lo hecho en ella se deshace. Las filas que se van a
modificar se bloquean con SELECT ... FOR UPDATE; así, si dos hilos del
servidor trabajan sobre la misma mesa o el mismo pedido, el segundo espera a
que el primero termine y luego ve el resultado ya actualizado.

Los métodos devuelven directamente las estructuras generadas desde Slice y
lanzan las excepciones del contrato (PedidoInvalido, EstadoInvalido).
"""

import uuid
from collections import defaultdict
from contextlib import contextmanager

import Restaurante

EP = Restaurante.EstadoPedido

# Ciclo de vida de un pedido: cada estado solo puede avanzar al siguiente.
ORDEN_ESTADOS = [EP.Pendiente, EP.EnPreparacion, EP.Listo, EP.Pagado]
ESTADO_POR_NOMBRE = {e.name: e for e in ORDEN_ESTADOS}


def siguiente_estado(estado):
    """Estado al que puede avanzar `estado`, o None si es el último."""
    i = ORDEN_ESTADOS.index(estado)
    return ORDEN_ESTADOS[i + 1] if i + 1 < len(ORDEN_ESTADOS) else None


class LogicaRestaurante:
    def __init__(self, pool):
        # Pool de conexiones compartido por todos los hilos del servidor.
        self._pool = pool

    @contextmanager
    def _cursor(self):
        """Cursor sobre una conexión del pool, dentro de una transacción:
        commit al salir del bloque `with`, rollback si se lanza una excepción."""
        with self._pool.connection() as conexion, conexion.cursor() as cur:
            yield cur

    # ------------------------------------------------------------------ lecturas

    def menu(self):
        with self._cursor() as cur:
            cur.execute("SELECT id, nombre, precio FROM platos ORDER BY id")
            return [Restaurante.Plato(*fila) for fila in cur]

    def mesas(self):
        with self._cursor() as cur:
            cur.execute("""
                SELECT m.numero,
                       EXISTS (SELECT 1 FROM pedidos p
                               WHERE p.numero_mesa = m.numero AND p.estado <> 'Pagado')
                FROM mesas m ORDER BY m.numero""")
            return [Restaurante.Mesa(*fila) for fila in cur]

    def pedidos_activos(self):
        with self._cursor() as cur:
            cur.execute("SELECT id FROM pedidos WHERE estado <> 'Pagado' ORDER BY id")
            return _leer_pedidos(cur, [fila[0] for fila in cur])

    def cuenta(self, numero_mesa):
        """Cuenta de los pedidos sin pagar de la mesa."""
        with self._cursor() as cur:
            _exigir_mesa(cur, numero_mesa, Restaurante.PedidoInvalido)
            cur.execute("SELECT id FROM pedidos WHERE numero_mesa = %s AND estado <> 'Pagado'",
                        (numero_mesa,))
            ids = [fila[0] for fila in cur]
            if not ids:
                raise Restaurante.PedidoInvalido(f"La mesa {numero_mesa} no tiene pedidos por pagar")
            return _calcular_cuenta(cur, numero_mesa, ids)

    def texto_boleta(self, pago_id):
        """Texto de la boleta del pago; cadena vacía si todavía está pendiente."""
        with self._cursor() as cur:
            cur.execute("SELECT texto_boleta FROM pagos WHERE id = %s", (pago_id,))
            fila = cur.fetchone()
            if fila is None:
                raise Restaurante.PedidoInvalido(f"No existe el pago {pago_id}")
            return fila[0] or ""

    # ------------------------------------------------------------- operaciones

    def crear_pedido(self, numero_mesa, solicitados, solicitud_id):
        """Crea un pedido. Devuelve (pedido, es_nuevo).

        Si ya existe un pedido con el mismo solicitud_id (el navegador
        reintentó), devuelve ese pedido sin crear otro y es_nuevo es False.
        """
        try:
            solicitud = uuid.UUID(solicitud_id)
        except ValueError:
            raise Restaurante.PedidoInvalido("solicitudId no es un UUID válido")
        if not solicitados:
            raise Restaurante.PedidoInvalido("El pedido está vacío")

        # Sumar cantidades si el mismo plato viene más de una vez.
        cantidades = defaultdict(int)
        for item in solicitados:
            if item.cantidad < 1:
                raise Restaurante.PedidoInvalido("La cantidad de cada plato debe ser al menos 1")
            cantidades[item.platoId] += item.cantidad

        with self._cursor() as cur:
            existente = _pedido_por_solicitud(cur, solicitud)
            if existente is not None:
                return existente, False

            _exigir_mesa(cur, numero_mesa, Restaurante.PedidoInvalido)
            cur.execute("SELECT id, nombre, precio FROM platos WHERE id = ANY(%s)",
                        (list(cantidades),))
            platos = {id_: (nombre, precio) for id_, nombre, precio in cur}
            faltantes = sorted(set(cantidades) - set(platos))
            if faltantes:
                raise Restaurante.PedidoInvalido(f"No existe el plato {faltantes[0]}")

            # ON CONFLICT: si otra petición con el mismo solicitud_id se adelantó,
            # PostgreSQL espera a que termine y no inserta nada.
            cur.execute("""
                INSERT INTO pedidos (numero_mesa, solicitud_id) VALUES (%s, %s)
                ON CONFLICT (solicitud_id) DO NOTHING RETURNING id""",
                        (numero_mesa, solicitud))
            fila = cur.fetchone()
            if fila is None:
                return _pedido_por_solicitud(cur, solicitud), False

            cur.executemany("""
                INSERT INTO items_pedido (pedido_id, plato_id, nombre, precio_unitario, cantidad)
                VALUES (%s, %s, %s, %s, %s)""",
                            [(fila[0], plato_id, *platos[plato_id], cantidad)
                             for plato_id, cantidad in cantidades.items()])
            return _leer_pedidos(cur, [fila[0]])[0], True

    def cambiar_estado(self, pedido_id, nuevo):
        """Avanza un pedido al estado siguiente (uso de cocina)."""
        if nuevo == EP.Pagado:
            raise Restaurante.EstadoInvalido("El estado Pagado solo se alcanza al cobrar la mesa")
        with self._cursor() as cur:
            cur.execute("SELECT estado FROM pedidos WHERE id = %s FOR UPDATE", (pedido_id,))
            fila = cur.fetchone()
            if fila is None:
                raise Restaurante.EstadoInvalido(f"No existe el pedido {pedido_id}")
            actual = ESTADO_POR_NOMBRE[fila[0]]
            if siguiente_estado(actual) != nuevo:
                raise Restaurante.EstadoInvalido(
                    f"El pedido {pedido_id} no puede pasar de {actual.name} a {nuevo.name}")
            cur.execute("UPDATE pedidos SET estado = %s WHERE id = %s", (nuevo.name, pedido_id))
            return _leer_pedidos(cur, [pedido_id])[0]

    def cobrar_mesa(self, numero_mesa):
        """Registra el pago de todos los pedidos sin pagar de la mesa.

        Devuelve (pago_id, cuenta, pedidos_pagados). El bloqueo de la fila de
        la mesa hace que dos cobros simultáneos se ejecuten en orden: el
        segundo ya no encuentra pedidos por pagar y se rechaza.
        """
        with self._cursor() as cur:
            cur.execute("SELECT numero FROM mesas WHERE numero = %s FOR UPDATE", (numero_mesa,))
            if cur.fetchone() is None:
                raise Restaurante.EstadoInvalido(f"No existe la mesa {numero_mesa}")
            cur.execute("""
                SELECT id, estado FROM pedidos
                WHERE numero_mesa = %s AND estado <> 'Pagado' ORDER BY id FOR UPDATE""",
                        (numero_mesa,))
            filas = cur.fetchall()
            if not filas:
                raise Restaurante.EstadoInvalido(f"La mesa {numero_mesa} no tiene pedidos por cobrar")
            sin_terminar = [str(id_) for id_, estado in filas if estado != EP.Listo.name]
            if sin_terminar:
                raise Restaurante.EstadoInvalido(
                    f"La mesa {numero_mesa} tiene pedidos sin terminar: {', '.join(sin_terminar)}")

            ids = [id_ for id_, _ in filas]
            cuenta = _calcular_cuenta(cur, numero_mesa, ids)
            cur.execute("INSERT INTO pagos (numero_mesa, total) VALUES (%s, %s) RETURNING id",
                        (numero_mesa, cuenta.total))
            pago_id = cur.fetchone()[0]
            cur.execute("UPDATE pedidos SET estado = %s, pago_id = %s WHERE id = ANY(%s)",
                        (EP.Pagado.name, pago_id, ids))
            return pago_id, cuenta, _leer_pedidos(cur, ids)

    # ------------------------------------------------------------------ boletas

    def pagos_sin_boleta(self):
        """Lista de (pago_id, cuenta) cuya boleta sigue pendiente."""
        with self._cursor() as cur:
            cur.execute("SELECT id, numero_mesa FROM pagos WHERE texto_boleta IS NULL ORDER BY id")
            pagos = cur.fetchall()
            resultado = []
            for pago_id, numero_mesa in pagos:
                cur.execute("SELECT id FROM pedidos WHERE pago_id = %s", (pago_id,))
                ids = [fila[0] for fila in cur]
                resultado.append((pago_id, _calcular_cuenta(cur, numero_mesa, ids)))
            return resultado

    def guardar_boleta(self, pago_id, texto):
        """Guarda el texto de la boleta solo si aún no tenía (no se sobrescribe)."""
        with self._cursor() as cur:
            cur.execute("UPDATE pagos SET texto_boleta = %s WHERE id = %s AND texto_boleta IS NULL",
                        (texto, pago_id))


# ---------------------------------------------------------------- auxiliares

def _exigir_mesa(cur, numero_mesa, excepcion):
    cur.execute("SELECT 1 FROM mesas WHERE numero = %s", (numero_mesa,))
    if cur.fetchone() is None:
        raise excepcion(f"No existe la mesa {numero_mesa}")


def _pedido_por_solicitud(cur, solicitud):
    cur.execute("SELECT id FROM pedidos WHERE solicitud_id = %s", (solicitud,))
    fila = cur.fetchone()
    return _leer_pedidos(cur, [fila[0]])[0] if fila else None


def _leer_pedidos(cur, ids):
    """Construye los Pedido (con su detalle) de los ids indicados."""
    if not ids:
        return []
    cur.execute("""
        SELECT pedido_id, nombre, cantidad, precio_unitario FROM items_pedido
        WHERE pedido_id = ANY(%s) ORDER BY id""", (ids,))
    detalle = defaultdict(list)
    for pedido_id, nombre, cantidad, precio in cur:
        detalle[pedido_id].append(Restaurante.Item(nombre, cantidad, precio))
    cur.execute("SELECT id, numero_mesa, estado FROM pedidos WHERE id = ANY(%s) ORDER BY id", (ids,))
    return [Restaurante.Pedido(id_, mesa, ESTADO_POR_NOMBRE[estado], detalle[id_])
            for id_, mesa, estado in cur]


def _calcular_cuenta(cur, numero_mesa, pedido_ids):
    """Agrupa los ítems de los pedidos por plato y precio, y suma el total."""
    cur.execute("""
        SELECT nombre, SUM(cantidad), precio_unitario FROM items_pedido
        WHERE pedido_id = ANY(%s)
        GROUP BY nombre, precio_unitario ORDER BY nombre""", (pedido_ids,))
    detalle = [Restaurante.Item(nombre, int(cantidad), precio) for nombre, cantidad, precio in cur]
    total = sum(item.cantidad * item.precioUnitario for item in detalle)
    return Restaurante.Cuenta(numero_mesa, detalle, total)
