-- Esquema de la base de datos del restaurante.
-- PostgreSQL ejecuta los archivos de esta carpeta solo la primera vez
-- (cuando el volumen de datos está vacío).

-- Platos del menú. Precios en pesos chilenos (enteros).
CREATE TABLE platos (
    id      SERIAL PRIMARY KEY,
    nombre  TEXT    NOT NULL UNIQUE,
    precio  INTEGER NOT NULL CHECK (precio > 0)
);

-- Mesas del local. "Ocupada" no se guarda: se calcula (tiene pedidos sin pagar).
CREATE TABLE mesas (
    numero  INTEGER PRIMARY KEY CHECK (numero > 0)
);

-- Un pago por cada cobro de mesa. texto_boleta es NULL mientras la boleta
-- está pendiente (servicio de boletas caído); el servidor la reintenta.
CREATE TABLE pagos (
    id            SERIAL PRIMARY KEY,
    numero_mesa   INTEGER     NOT NULL REFERENCES mesas (numero),
    total         INTEGER     NOT NULL CHECK (total > 0),
    texto_boleta  TEXT,
    creado_en     TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE pedidos (
    id            SERIAL PRIMARY KEY,
    numero_mesa   INTEGER     NOT NULL REFERENCES mesas (numero),
    estado        TEXT        NOT NULL DEFAULT 'Pendiente'
                  CHECK (estado IN ('Pendiente', 'EnPreparacion', 'Listo', 'Pagado')),
    -- UUID generado por el navegador: si reintenta, no se crea un duplicado.
    solicitud_id  UUID        NOT NULL UNIQUE,
    pago_id       INTEGER     REFERENCES pagos (id),
    creado_en     TIMESTAMPTZ NOT NULL DEFAULT now(),
    -- Un pedido tiene pago si y solo si está Pagado.
    CHECK ((estado = 'Pagado') = (pago_id IS NOT NULL))
);

-- Detalle de cada pedido. Nombre y precio se copian del menú al crear el
-- pedido, para que la cuenta no cambie si el menú cambiara después.
CREATE TABLE items_pedido (
    id               SERIAL PRIMARY KEY,
    pedido_id        INTEGER NOT NULL REFERENCES pedidos (id),
    plato_id         INTEGER NOT NULL REFERENCES platos (id),
    nombre           TEXT    NOT NULL,
    precio_unitario  INTEGER NOT NULL,
    cantidad         INTEGER NOT NULL CHECK (cantidad >= 1)
);

-- Consultas frecuentes: pedidos sin pagar de una mesa y boletas pendientes.
CREATE INDEX pedidos_activos_por_mesa ON pedidos (numero_mesa) WHERE estado <> 'Pagado';
CREATE INDEX pagos_sin_boleta ON pagos (id) WHERE texto_boleta IS NULL;
