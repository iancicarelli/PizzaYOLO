# Servicio de boletas en Java 17.
# Contexto de construcción: la raíz del repositorio (necesita slice/ y boletas/).

# --- Etapa 1: generar el código Java desde el contrato Slice ---
FROM ubuntu:noble-20261120.1 AS slice
RUN apt-get update \
 && apt-get install -y --no-install-recommends zeroc-ice-compilers=3.7.10-2.1build1 \
 && rm -rf /var/lib/apt/lists/*
COPY slice/ /slice/
RUN mkdir /generado \
 && slice2java -I/usr/share/ice/slice --output-dir /generado /slice/Restaurante.ice

# --- Etapa 2: compilar con Maven ---
FROM maven:3.9.16-eclipse-temurin-17 AS construccion
WORKDIR /app
COPY boletas/pom.xml .
# Descargar dependencias en una capa aparte (se reutiliza si el pom no cambia).
RUN mvn -q -B dependency:go-offline
COPY boletas/src/ src/
# El código generado se agrega junto al propio; no se versiona.
COPY --from=slice /generado/ src/main/java/
RUN mvn -q -B -o package

# --- Etapa 3: imagen final, solo con el JRE ---
FROM eclipse-temurin:17.0.21.1_2-jre-noble
WORKDIR /app
COPY --from=construccion /app/target/boletas.jar .
CMD ["java", "-jar", "boletas.jar", "--Ice.Config=/config/boletas.cfg"]
