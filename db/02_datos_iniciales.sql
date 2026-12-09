-- Datos iniciales: menú y mesas (no hay administración del menú en este prototipo).
INSERT INTO platos (nombre, precio) VALUES
    ('Pizza margarita',       8900),
    ('Pizza pepperoni',       9900),
    ('Pizza cuatro quesos',  10900),
    ('Pizza vegetariana',     9500),
    ('Calzone',               8500),
    ('Ensalada César',        6500),
    ('Bebida 500 ml',         1800),
    ('Jugo natural',          2500),
    ('Tiramisú',              4200);

INSERT INTO mesas (numero) SELECT generate_series(1, 10);
