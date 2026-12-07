# API de Almacén

Catálogo con FastAPI, SQLAlchemy y PostgreSQL. El [documento de arquitectura](arquitectura.md) incluye el diagrama y la justificación.

## Arranque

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
