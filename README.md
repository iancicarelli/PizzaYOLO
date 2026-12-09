# Restaurante distribuido con ZeroC Ice

Prototipo del curso de Sistemas Distribuidos (Universidad de La Frontera): un sistema de
pedidos de restaurante con pantallas de **garzón**, **cocina** y **caja**, construido sobre el
middleware **ZeroC Ice 3.7**.

```
 Navegador (Angular)                      Servidor (Python 3)                 Boletas (Java 17)
 ┌───────────────────┐  Ice sobre WebSocket ┌──────────────────────┐ Ice/TCP ┌────────────────┐
 │ RestauranteService │ ───────────────────▶ │ ServicioRestaurante  │ ──────▶ │ ServicioBoletas │
 │  └ Observador  ◀───┼── callback (misma ── │  ├ lógica de negocio │         └────────────────┘
 └───────────────────┘   conexión, bidir.)   │  ├ notificador       │
        ▲ HTML/JS                            │  └ reintento boletas │  SQL   ┌────────────┐
        │                                    └──────────────────────┘ ─────▶ │ PostgreSQL │
 ┌───────────┐                                                               └────────────┘
 │   Nginx   │
 └───────────┘
```

| Componente | Lenguaje | Carpeta |
|---|---|---|
| web | Angular 20 + TypeScript, servido por Nginx | `web/` |
| servidor | Python 3.12 | `servidor/` |
| boletas | Java 17 | `boletas/` |
| db | PostgreSQL 16 | `db/` |
| contrato | Slice (única fuente de verdad) | `slice/Restaurante.ice` |

El código que generan los compiladores Slice (`slice2py`, `slice2java`, `slice2js`) se crea al
construir las imágenes de Docker; no se edita ni se versiona.

## Requisitos

- Docker Engine con el plugin `docker compose` (probado en Fedora 44, Docker 29.10.1, Compose 5.8.0).
- Nada más: todo se compila y ejecuta dentro de contenedores.

## Ejecución

```bash
docker compose up --build
```

La primera construcción descarga imágenes y dependencias (varios minutos). Cuando los
contenedores estén arriba:

| URL | Pantalla |
|---|---|
| http://localhost:8080/ | Inicio: elegir rol |
| http://localhost:8080/garzon | Garzón: mesas, menú, armar pedido, avisos de pedido listo |
| http://localhost:8080/cocina | Cocina: columnas Pendiente / En preparación / Listo |
| http://localhost:8080/caja | Caja: mesas ocupadas, cuenta, cobro y boleta |

Desde otro equipo de la red se usa `http://<IP-del-equipo>:8080`: el navegador toma el host del
servidor desde la URL de la página y se conecta al puerto `SERVIDOR_PUERTO` (10000). Ambos
puertos deben estar permitidos en el firewall del equipo anfitrión.

Para detener: `docker compose down`. Para borrar también los datos: `docker compose down -v`
(al volver a levantar, la base se crea de nuevo con el menú y las mesas iniciales).

## Configuración

| Archivo | Contenido |
|---|---|
| `.env` (plantilla: `.env.example`) | Puertos, credenciales de la base y zona horaria. Lo lee `docker compose`. |
| `config/servidor.cfg` | Propiedades Ice del servidor: thread pool, ACM, timeouts, reintentos. |
| `config/boletas.cfg` | Propiedades Ice del servicio de boletas. |
| `config/web.cfg` | Propiedades Ice del navegador: ACM, timeout de invocación, intervalo de reconexión. |

`.env` se versiona con valores de demostración para que `docker compose up --build` funcione
desde un clon limpio; en un despliegue real no se versionaría.

Los valores que dependen de `.env` (puertos, direcciones) se pasan a Ice por línea de comandos
desde `docker-compose.yml` (`--Servidor.Endpoints=...`, `--Boletas.Proxy=...`).

## Pruebas

```bash
./tests/ejecutar.sh               # todas (≈ 2 min, incluye la construcción)
./tests/ejecutar.sh -k concurrencia   # solo algunas (los argumentos van a pytest)
```

Corren en un proyecto de compose aparte (`restaurante-pruebas`), con su propia base de datos y
sin publicar puertos, así que no interfieren con la demo. Incluyen reglas de negocio,
concurrencia, callbacks, cliente caído, servicio de boletas caído o colgado, reinicio del
servidor y pruebas con un navegador Chromium real (51 en total). Resultados:
`docs/resultados_pruebas.md`; capturas de pantalla: `docs/capturas/`.

## Guion de la demo (con fallas)

Abrir tres pestañas: `/garzon`, `/cocina` y `/caja`. Todas deben mostrar **Conectado**.

1. **Flujo normal.** Garzón elige la mesa 3, agrega platos y pulsa *Enviar a cocina*. El pedido
   aparece al instante en Cocina (callback). Cocina pulsa *Iniciar preparación* y *Marcar listo*:
   al garzón le aparece el aviso *¡Pedido N listo!*. En Caja, elegir la mesa 3, ver la cuenta,
   *Cobrar mesa* y ver la boleta.
2. **Reglas del servidor.** Con un pedido aún pendiente, intentar cobrar la mesa en Caja: el
   servidor lo rechaza y la pantalla muestra el motivo.
3. **Cliente caído.** Cerrar la pestaña de Cocina y crear otro pedido desde Garzón: el sistema
   sigue funcionando. En `docker compose logs servidor` aparece *Observador eliminado*. Volver
   a abrir `/cocina`: se suscribe y carga los pedidos actuales.
4. **Reinicio del servidor.** `docker compose restart servidor`. Las pantallas pasan a
   **Desconectado (reintentando…)** y luego vuelven a **Conectado** solas, con los mismos
   pedidos (están en PostgreSQL).
5. **Servicio de boletas caído.** `docker compose stop boletas`. Llevar un pedido a *Listo* y
   cobrar: el pago se registra y la caja muestra *Boleta pendiente*. `docker compose start boletas`:
   en unos segundos el servidor la reintenta y la boleta aparece sola en la caja.
6. **Servicio de boletas colgado.** `docker compose pause boletas` y cobrar otra mesa: el cobro
   responde en ~3 s (timeout) con la boleta pendiente. `docker compose unpause boletas`.
7. **Concurrencia.** Se demuestra con las pruebas: `./tests/ejecutar.sh -k concurrencia`
   (8 clientes cobran la misma mesa a la vez y se genera un solo pago).

## Estructura

```
├── slice/        contrato Slice
├── servidor/     servidor Python (main, servicio, negocio, observadores, boletas)
├── boletas/      servicio Java (Maven)
├── web/          front Angular + plantilla Nginx
├── db/           esquema y datos iniciales de PostgreSQL
├── config/       archivos de configuración de Ice
├── tests/        pruebas (pytest + Playwright) y script para ejecutarlas
├── docs/         explicación del sistema y resultados de pruebas
└── docker-compose.yml
```

## Versiones fijadas

Ice 3.7.10 en los tres lenguajes (`python3-zeroc-ice` y `zeroc-ice-compilers` 3.7.10 en
Ubuntu 24.04, `com.zeroc:ice:3.7.10` en Maven, `ice@3.7.100` y `slice2js@3.7.100` en npm, que
son la versión 3.7.10 publicada en npm). Angular 20.3, Bootstrap 5.3.8, PostgreSQL 16.16,
Node 22.23.5, Nginx 1.31.2, Temurin 17.0.21. Las imágenes base usan etiquetas exactas, las
dependencias apt van con versión exacta y npm usa `package-lock.json`.
