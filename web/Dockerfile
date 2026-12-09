# Construcción del front Angular y publicación con Nginx.
# Contexto de construcción: la raíz del repositorio (necesita slice/ y web/).

# --- Etapa 1: compilar Slice a TypeScript y construir Angular ---
# Imagen completa (no slim): slice2js compila su compilador con node-gyp.
FROM node:22.23.5-bookworm AS construccion
WORKDIR /app/web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY slice/ /app/slice/
COPY web/ ./
RUN npm run build

# --- Etapa 2: servir los archivos estáticos ---
FROM nginx:1.31.2-alpine
# La plantilla genera /config.json con el puerto del servidor tomado de .env.
COPY web/nginx/default.conf.template /etc/nginx/templates/default.conf.template
COPY --from=construccion /app/web/dist/ /usr/share/nginx/html/
