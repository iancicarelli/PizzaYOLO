# Imagen del servidor Python. El código Slice se genera aquí y no se versiona.
# Contexto de construcción: la raíz del repositorio (necesita slice/ y servidor/).
FROM ubuntu:noble-20261120.1

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/generado

RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      python3=3.12.3-0ubuntu2.1 \
      python3-zeroc-ice=3.7.10-2.1build1 \
      zeroc-ice-compilers=3.7.10-2.1build1 \
      python3-psycopg=3.1.17-2 \
      python3-psycopg-pool=3.1.17-2 \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Generar el código Python desde el contrato (única fuente de verdad).
COPY slice/ slice/
RUN mkdir generado \
 && slice2py -I/usr/share/ice/slice --output-dir generado slice/Restaurante.ice

COPY servidor/*.py ./

CMD ["python3", "main.py", "--Ice.Config=/config/servidor.cfg"]
