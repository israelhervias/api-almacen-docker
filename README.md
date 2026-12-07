# API de Almacén

Catálogo con FastAPI, SQLAlchemy y PostgreSQL. El [documento de arquitectura](arquitectura.md) incluye el diagrama y la justificación.

## Estructura

- `microservicios/almacen/` contiene la API y sus tests.
- `microservicios/db/` contiene la plantilla de configuraci?n de PostgreSQL.
- `microservicios/frontend/` contiene el panel de Streamlit.

## Arranque

En un entorno nuevo, copia la plantilla y edita `POSTGRES_PASSWORD` en la copia antes del primer arranque.

```powershell
Copy-Item microservicios/db/db.env.example microservicios/db/db.env
```

Git ignora `db.env`. Compose lo usa para configurar PostgreSQL y conectar la API. Si reutilizas un volumen existente, usa las credenciales con las que se inicializ?. Para rotar una contrase?a existente hay que cambiarla tambi?n en PostgreSQL.


```powershell
docker compose up -d --build --wait
docker compose ps
```

Abre [Swagger UI](http://localhost:1234/almacen/docs) o consulta el [contrato OpenAPI](http://localhost:1234/almacen/openapi.json). Compose publica el puerto 1234 y conecta PostgreSQL mediante su red interna. Las credenciales de Compose son para el entorno local de la práctica.

| Método | Ruta | Resultado |
| --- | --- | --- |
| GET | `/almacen/productos` | `200` con un array de productos |
| GET | `/almacen/productos/{id}` | `200` con el producto |
| POST | `/almacen/productos` | `201` con el producto y la cabecera `Location` |
| PUT | `/almacen/productos/{id}` | `200` con el producto actualizado |
| DELETE | `/almacen/productos/{id}` | `204` sin cuerpo |

## Panel de inventario

Abre [Streamlit](http://localhost:8501). El panel muestra productos, unidades en stock, valor del inventario y productos agotados. Puedes filtrar por categor?a y recargar los datos desde la API. Las m?tricas de ventas, clientes y entregas requieren el servicio de Pedidos descrito en la arquitectura.

## Tests de la API

```powershell
docker compose run --build --rm tests
```

Pytest comprueba el CRUD, las validaciones, los errores y la documentaci?n OpenAPI. Cada test utiliza una base SQLite temporal y puede ejecutarse con los servicios apagados. La prueba manual de abajo comprueba tambi?n el flujo con PostgreSQL y el volumen de Docker.

## Prueba manual

En Swagger ejecuta `POST /almacen/productos` con este cuerpo:

```json
{
  "nombre": "Auriculares inalámbricos Bluetooth",
  "descripcion": "Auriculares con cancelación de ruido y micrófono integrado.",
  "precio": 59.99,
  "stock": 120,
  "categoria": "Electrónica"
}
```

1. Guarda el UUID y comprueba que el producto aparece en el listado y en el GET por ID.
2. Ejecuta PUT con el cuerpo completo y cambia el stock a 100. Si omites la categoría, su valor pasa a `null`.
3. Prueba un precio de 0, un precio de 59.999 y un stock de -1. Cada petición debe devolver `422`.
4. Ejecuta `docker compose down` y después `docker compose up -d --wait`. Consulta el mismo UUID y comprueba que conserva el stock actualizado. El volumen `datos_almacen` guarda los datos.
5. Ejecuta DELETE y consulta de nuevo el UUID. La consulta debe devolver `404`.

Para detener los contenedores, usa `docker compose down`.
