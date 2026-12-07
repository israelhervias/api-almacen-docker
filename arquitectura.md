# Arquitectura de la tienda

```mermaid
flowchart LR
    Cliente["Cliente interno"]
    Almacen["Almacén · FastAPI REST<br/>Docker Compose · puerto 1234"]
    Catalogo[("PostgreSQL · catálogo<br/>Volumen persistente")]
    Pedidos["Pedidos · API REST"]
    Historial[("PostgreSQL · pedidos,<br/>líneas e historial")]
    Vistas["Vistas SQL · métricas"]
    Panel["Panel de negocio ? Streamlit"]
    Cliente -->|"CRUD de productos"| Almacen
    Almacen <-->|"Lee y escribe catálogo"| Catalogo
    Cliente -->|"Gestiona pedidos"| Pedidos
    Pedidos -->|"Consulta catálogo"| Almacen
    Pedidos -->|"Registra pedidos y transiciones"| Historial
    Historial --> Vistas -->|"M?tricas de pedidos previstas"| Panel
    Almacen -->|"Cat?logo e inventario"| Panel
    Cliente -->|"Consulta indicadores"| Panel
```

## Justificación

1. Almacén gestiona el catálogo y Pedidos controla el ciclo de vida de cada pedido.
2. PostgreSQL aplica restricciones de integridad y guarda el catálogo en un volumen persistente.
3. Pedidos guarda el estado actual y añade cada transición con fecha y hora UTC en una sola transacción.
4. Cada línea guarda el ID del producto, la cantidad y el precio de compra para conservar el histórico.
5. Las vistas SQL agregan unidades entregadas por producto y cuentan pedidos entregados por cliente.
6. El tiempo medio de entrega se mide entre las transiciones a confirmado y entregado.
7. La entrega implementa Almacén y el diagrama recoge también el diseño de Pedidos y analítica.
