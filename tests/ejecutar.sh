#!/usr/bin/env bash
# Ejecuta todas las pruebas dentro de Docker con un solo comando:
#   ./tests/ejecutar.sh            (todas)
#   ./tests/ejecutar.sh -k reglas  (argumentos extra van a pytest)
#
# Usa un proyecto de compose aparte ("restaurante-pruebas"), con su propia base
# de datos y sin publicar puertos: no interfiere con la demo si está corriendo.
# Al terminar elimina contenedores y volúmenes de prueba.
set -euo pipefail
cd "$(dirname "$0")/.."

compose=(docker compose -p restaurante-pruebas -f docker-compose.yml -f tests/compose.pruebas.yml)
trap '"${compose[@]}" down -v --remove-orphans >/dev/null 2>&1' EXIT

"${compose[@]}" build
"${compose[@]}" run --rm pruebas python3 -m pytest "$@"
