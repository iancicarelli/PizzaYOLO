# Imagen de pruebas: cliente Ice en Python (pytest) + navegador Chromium (Playwright).
# Basada en Ubuntu 24.04, igual que el servidor, para usar los mismos paquetes de Ice.
FROM mcr.microsoft.com/playwright/python:v1.65.3-noble

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONPATH=/pruebas/generado

RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      python3-zeroc-ice=3.7.10-2.1build1 \
      zeroc-ice-compilers=3.7.10-2.1build1 \
      python3-psycopg=3.1.17-2 \
      python3-pytest=7.4.4-1 \
      socat=1.8.0.0-4ubuntu0.1 \
 && rm -rf /var/lib/apt/lists/*
# Cliente Python de Playwright; la imagen ya trae los navegadores de esta versión.
RUN pip install --no-cache-dir playwright==1.65.3

WORKDIR /pruebas
COPY slice/ slice/
RUN mkdir generado \
 && slice2py -I/usr/share/ice/slice --output-dir generado slice/Restaurante.ice
COPY tests/*.py tests/pytest.ini ./

CMD ["python3", "-m", "pytest"]
