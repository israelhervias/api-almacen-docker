# Arquitectura de CommerceOps · Microservicio Almacén

Documento técnico de la tarea *Aplicaciones en Contenedores*. Describe la arquitectura de la solución completa y marca qué parte está implementada en esta entrega (**MVP**) y qué parte es diseño para fases posteriores (**ampliación**).

## 1. Justificación del enfoque arquitectónico

> Se adopta una arquitectura de microservicios ligera: el Microservicio Almacén es un servicio FastAPI independiente, expuesto en el puerto 1234 bajo `/almacen`, y Pedidos y Analytics se añaden como servicios separados sin modificarlo. Cada servicio es dueño de sus datos en PostgreSQL y accede con credenciales propias (database-per-service lógico), lo que evita el acoplamiento por datos sin operar varias instancias. Se aplica CQRS ligero: las escrituras van a un modelo relacional normalizado con restricciones de integridad, y las consultas analíticas (más vendidos, tiempo medio de entrega, clientes activos) se sirven desde vistas materializadas con refresco programado. Los cambios de estado de los pedidos se guardan en una tabla de historial de solo inserción, que da trazabilidad y auditoría sin la complejidad de Event Sourcing completo. Toda la solución se empaqueta en contenedores configurados por variables de entorno, de modo que la misma imagen se ejecuta en Docker Compose y en un entorno cloud.

## 2. Alcance

| Requisito | Origen | Alcance | Estado |
| --- | --- | --- | --- |
| Diagrama de solución y justificación (≤10 líneas) | Enunciado, 3 pt | MVP | Este documento |
| API REST CRUD en `/almacen/productos` | Enunciado, 7 pt | MVP | Implementado |
| Documentación Swagger / OpenAPI | Enunciado | MVP | `/almacen/docs` y `/almacen/openapi.json` |
| Validación: precio ≥ 0,01 y stock entero ≥ 0 | Enunciado | MVP | Pydantic + `CHECK` en PostgreSQL |
| `id` generado por el sistema; `categoria` opcional | Enunciado | MVP | UUID v4; `categoria` admite `null` |
| Dockerfile y docker-compose.yml, API en el puerto 1234 | Enunciado | MVP | Implementado |
| Persistencia de datos | Enunciado | MVP | Volumen `datos_almacen` |
| Código `.py` y `requirements` reproducibles | Enunciado | MVP | Versiones fijadas |
| Panel de inventario (Streamlit) | Portfolio | Ampliación | Implementado, solo lectura |
| Pedidos con estados e historial | Contexto del enunciado | Ampliación | Diseño |
| Analítica de ventas, entregas y clientes | Contexto del enunciado | Ampliación | Diseño |

## 3. Arquitectura lógica

```mermaid
flowchart TB
    Usuarios["Usuarios internos y clientes de la API"]

    subgraph Presentacion["Presentación"]
        Frontend["Frontend · Streamlit<br/>Panel de inventario · solo vía API"]
    end

    subgraph Servicios["Servicios FastAPI"]
        Almacen["Microservicio Almacén<br/>/almacen/productos · CRUD<br/>Puerto 1234 · /almacen/docs"]
        Pedidos["Servicio Pedidos<br/>/pedidos · ciclo de vida<br/>Máquina de estados"]
        Analytics["Servicio Analytics<br/>/analytics · solo lectura"]
    end

    subgraph Datos["PostgreSQL 16 · una instancia"]
        BDAlmacen[("almacen<br/>productos<br/>CHECK precio y stock")]
        BDPedidos[("pedidos<br/>clientes, pedidos, líneas<br/>historial_estados")]
        BDAnalytics[("analytics<br/>vistas materializadas")]
    end

    Usuarios -->|"REST directo · Swagger"| Almacen
    Usuarios -->|"HTTP"| Frontend
    Frontend -->|"REST/JSON"| Almacen
    Frontend -.->|"REST/JSON"| Pedidos
    Frontend -.->|"REST/JSON"| Analytics
    Pedidos -.->|"Reserva y devuelve stock"| Almacen
    Almacen -->|"Lectura/escritura"| BDAlmacen
    Pedidos -.->|"Lectura/escritura"| BDPedidos
    Analytics -.->|"Solo lectura"| BDAnalytics
    BDAlmacen -.->|"Refresco programado"| BDAnalytics
    BDPedidos -.->|"Refresco programado"| BDAnalytics

    classDef mvp fill:#dbeafe,stroke:#2563eb,stroke-width:2px,color:#0f172a
    class Almacen,BDAlmacen,Frontend mvp
```

En azul, lo implementado en esta entrega. Las flechas discontinuas son ampliaciones diseñadas, todavía no implementadas.

Principios que se mantienen en todas las fases:

- El frontend nunca accede a la base de datos: todo pasa por las APIs.
- Pedidos solo modifica el stock a través de la API de Almacén; no comparte tablas con él.
- Analytics solo lee vistas materializadas, nunca las tablas operativas.

| Componente | Tecnología | Responsabilidad | Estado |
| --- | --- | --- | --- |
| Microservicio Almacén | Python 3.12, FastAPI 0.115, SQLAlchemy 2.0, Pydantic 2.11, Uvicorn | CRUD de productos y documentación OpenAPI | Implementado |
| Base de datos | PostgreSQL 16 | Persistencia e integridad de los datos | Implementado |
| Frontend | Streamlit 1.52 | KPIs de inventario, stock por categoría y catálogo | Implementado |
| Tests | Pytest 8.3, HTTPX, SQLite temporal | CRUD, validaciones, errores y contrato OpenAPI | Implementado |
| Servicio Pedidos | FastAPI, SQLAlchemy | Pedidos, líneas, estados e historial | Diseño |
| Servicio Analytics | FastAPI, SQL | KPIs de negocio de solo lectura | Diseño |
| Job de refresco | Script Python programado | Refresca las vistas materializadas | Diseño |

## 4. Flujos de datos

### Alta de producto (implementado)

1. El cliente (Swagger UI o cualquier cliente HTTP) envía `POST /almacen/productos` con el JSON del producto.
2. Pydantic valida el cuerpo: `nombre` y `descripcion` no vacíos, `precio` ≥ 0,01 con 2 decimales como máximo, y `stock` entero ≥ 0 en modo estricto (rechaza `"15"` o `1.5`). Si falla, responde 422.
3. SQLAlchemy inserta la fila en `productos` con un UUID generado por el servicio.
4. Las restricciones `CHECK` de PostgreSQL actúan como segunda barrera.
5. La API responde 201 con el producto y la cabecera `Location: /almacen/productos/{id}`.

### Ciclo de vida de un pedido (diseño)

1. Pedidos crea el pedido en estado `pendiente` y copia en cada línea el precio y el nombre del producto.
2. Al confirmar, pide a Almacén que descuente stock con una actualización condicional atómica (`UPDATE … SET stock = stock - :cantidad WHERE id = :id AND stock >= :cantidad`).
3. Si no hay stock suficiente, Almacén responde 409 y el pedido sigue `pendiente`.
4. Cada transición válida actualiza el estado e inserta una fila en `historial_estados` con fecha y hora UTC, en la misma transacción.
5. Cancelar un pedido confirmado devuelve el stock a Almacén (compensación).

Transiciones permitidas: `pendiente → confirmado → enviado → entregado`; `cancelado` solo desde `pendiente` o `confirmado`.

### Analítica (diseño)

1. Un job programado ejecuta `REFRESH MATERIALIZED VIEW CONCURRENTLY` sobre las vistas analíticas.
2. Analytics las expone mediante un usuario de base de datos sin permisos de escritura.
3. El frontend muestra los KPIs junto con la fecha del último refresco.

## 5. Modelo de datos

| Entidad | Ámbito | Atributos | Restricciones y notas | Estado |
| --- | --- | --- | --- | --- |
| `productos` | almacen | `id` UUID PK, `nombre` VARCHAR(150), `descripcion` VARCHAR(1000), `precio` NUMERIC(12,2), `stock` INTEGER, `categoria` VARCHAR(100) | `precio >= 0.01`, `stock >= 0`, todos `NOT NULL` salvo `categoria` | Implementado |
| `clientes` | pedidos | `id`, `nombre`, `email` único, `creado_en` | Base para el KPI de clientes más activos | Diseño |
| `pedidos` | pedidos | `id`, `cliente_id` FK, `estado`, `total`, `creado_en` | `estado` limitado a los 5 valores del enunciado | Diseño |
| `lineas_pedido` | pedidos | `pedido_id` FK, `producto_id`, `nombre_producto`, `cantidad`, `precio_unitario` | `cantidad > 0`; precio y nombre copiados al crear la línea | Diseño |
| `historial_estados` | pedidos | `id`, `pedido_id` FK, `estado_anterior`, `estado_nuevo`, `cambiado_en` | Solo inserción | Diseño |
| Vistas `mv_*` | analytics | Unidades vendidas por producto, ventas por categoría, pedidos entregados por cliente, tiempo medio entre `confirmado` y `entregado` | Índice único por vista para el refresco concurrente | Diseño |

`lineas_pedido.producto_id` no es una clave foránea hacia `productos`: una FK entre servicios los acoplaría e impediría borrar productos. La coherencia se garantiza a través de la API de Almacén y de la copia de datos en cada línea.

## 6. Contrato del Microservicio Almacén

Base: `http://localhost:1234/almacen`. Swagger UI en [`/almacen/docs`](http://localhost:1234/almacen/docs) y contrato OpenAPI en [`/almacen/openapi.json`](http://localhost:1234/almacen/openapi.json). Toda la API, incluida su documentación, cuelga del mismo prefijo `/almacen`.

| Método | Ruta | Operación | Respuestas |
| --- | --- | --- | --- |
| GET | `/almacen/productos` | Listar productos, ordenados por nombre | 200 |
| GET | `/almacen/productos/{id}` | Consultar un producto | 200, 404, 422 (UUID no válido) |
| POST | `/almacen/productos` | Crear un producto | 201 + `Location`, 422 |
| PUT | `/almacen/productos/{id}` | Reemplazar un producto completo | 200, 404, 422 |
| DELETE | `/almacen/productos/{id}` | Eliminar un producto | 204 sin cuerpo, 404 |

```json
{
  "id": "3a9e2e3a-881a-457b-ad16-2e617e48cdca",
  "nombre": "Auriculares Inalámbricos Bluetooth",
  "descripcion": "Auriculares con cancelación de ruido, micrófono integrado y batería de larga duración.",
  "precio": 59.99,
  "stock": 120,
  "categoria": "Electrónica"
}
```

- `PUT` reemplaza el recurso completo: si se omite `categoria`, pasa a `null`.
- `precio` se guarda como `Decimal` / NUMERIC para evitar errores de redondeo, y se serializa como número JSON.
- El cliente nunca envía el `id`: lo genera el servicio.

## 7. Despliegue

### Local con Docker Compose (implementado)

```mermaid
flowchart TB
    Host["Host local<br/>localhost:1234 · localhost:8501"]

    subgraph Compose["Red interna de Docker Compose"]
        Almacen["almacen<br/>FastAPI · 1234:1234"]
        Frontend["frontend<br/>Streamlit · 8501:8501"]
        DB[("db<br/>postgres:16 · sin puerto publicado")]
        Tests["tests<br/>perfil test · SQLite temporal"]
    end

    Volumen[("Volumen datos_almacen")]

    Host --> Almacen
    Host --> Frontend
    Frontend -->|"API_URL=http://almacen:1234"| Almacen
    Almacen -->|"Credenciales por variables de entorno"| DB
    DB --- Volumen

    classDef mvp fill:#dbeafe,stroke:#2563eb,stroke-width:2px,color:#0f172a
    class Almacen,DB mvp
```

| Servicio | Imagen | Puerto | Depende de | Health check |
| --- | --- | --- | --- | --- |
| `db` | `postgres:16` | No publicado | — | `pg_isready -h 127.0.0.1` |
| `almacen` | Dockerfile multi-stage, etapa `runtime` | `1234:1234` | `db` sano | Petición a `/almacen/openapi.json` |
| `frontend` | `python:3.12-slim-bookworm` | `8501:8501` | `almacen` sano | `/_stcore/health` |
| `tests` | Dockerfile multi-stage, etapa `test` | — | — (perfil `test`) | — |

- Las imágenes de la API y del frontend se ejecutan con un usuario sin privilegios (UID 10001).
- Las credenciales de PostgreSQL llegan por variables de entorno y no se versionan.
- Los datos sobreviven a `docker compose down`; solo `docker compose down -v` borra el volumen.

### Objetivo en Azure (ampliación)

| Aspecto | Local (Compose) | Azure |
| --- | --- | --- |
| Construcción | `docker compose build` | Azure Pipelines, una vez por commit |
| Registro de imágenes | Caché local de Docker | Azure Container Registry, tag = SHA del commit |
| Ejecución | Contenedores en una red bridge | Una Container App por servicio |
| Exposición | Puertos publicados en `localhost` | Ingress HTTPS externo (frontend, Almacén) o interno (Pedidos, Analytics) |
| Base de datos | Contenedor `postgres:16` con volumen | Azure Database for PostgreSQL Flexible Server, uno por entorno |
| Secretos | Variables de entorno no versionadas | Key Vault con identidad administrada |
| Logs | `docker compose logs` | Log Analytics y Azure Monitor |

DEV, TST y PRD usarían recursos separados y la misma imagen promocionada entre entornos, con aprobación manual antes de PRD.

## 8. Decisiones arquitectónicas

| ADR | Decisión | Alternativas descartadas | Motivo |
| --- | --- | --- | --- |
| 01 | Microservicios ligeros: Almacén, Pedidos y Analytics independientes | Monolito modular; API Gateway y service mesh | El enunciado pide un microservicio desplegable por sí solo, sin infraestructura extra |
| 02 | Una instancia PostgreSQL, datos y credenciales separados por servicio | Una instancia por servicio; tablas compartidas | Aislamiento con el coste de operar una sola instancia |
| 03 | CQRS ligero con vistas materializadas | Consultas en caliente; data warehouse | Separa la carga analítica de la transaccional sin sobredimensionar |
| 04 | Historial de estados de solo inserción | Event Sourcing completo | Trazabilidad sin reconstruir el estado a partir de eventos |
| 05 | REST síncrono entre Pedidos y Almacén, con compensación | Mensajería (Service Bus, Kafka) | Un único consumidor no justifica un broker |
| 06 | `id` UUID generado por el servidor | Entero autoincremental | No revela el volumen del catálogo; el enunciado admite ambos |
| 07 | Documentación bajo `/almacen/docs` y `/almacen/openapi.json` | `/docs` por defecto de FastAPI | Todo el servicio queda bajo un único prefijo publicable |
| 08 | Configuración por variables de entorno | Valores fijos o imágenes por entorno | La misma imagen sirve en local, TST y PRD |
| 09 | Tests con SQLite temporal en una etapa de imagen separada | Tests solo contra PostgreSQL | Se ejecutan sin levantar la base de datos; PostgreSQL se valida con la prueba manual |

## 9. Calidad, seguridad y operación

| Área | Implementado | Siguiente paso |
| --- | --- | --- |
| Validación | Pydantic estricto + `CHECK` en PostgreSQL | — |
| Tests | 13 tests de CRUD, validaciones, errores y contrato OpenAPI | Tests de integración contra PostgreSQL en CI |
| Esquema de BD | `create_all()` al arrancar | Migraciones Alembic: `create_all()` no altera tablas existentes |
| Credenciales | Fuera del repositorio, por variables de entorno | Usuario de BD propio de la API con permisos mínimos |
| Contenedores | Usuario no root, versiones fijadas, health checks | Escaneo de imágenes en CI |
| Salud | Health check sobre `/almacen/openapi.json` | `/almacen/health` que compruebe la conexión a la BD |
| Observabilidad | Logs de Uvicorn por salida estándar | Logs JSON e integración con Azure Monitor |


