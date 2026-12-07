import os
from collections.abc import Iterator
from contextlib import asynccontextmanager
from decimal import Decimal
from typing import Annotated
from uuid import UUID, uuid4

from fastapi import Depends, FastAPI, HTTPException, Response, status
from pydantic import BaseModel, ConfigDict, Field, PlainSerializer, StringConstraints
from sqlalchemy import CheckConstraint, Numeric, String, URL, Uuid, create_engine, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column


class Base(DeclarativeBase):
    pass


class Producto(Base):
    __tablename__ = "productos"
    __table_args__ = (
        CheckConstraint("precio >= 0.01", name="precio_minimo"),
        CheckConstraint("stock >= 0", name="stock_no_negativo"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    nombre: Mapped[str] = mapped_column(String(150))
    descripcion: Mapped[str] = mapped_column(String(1000))
    precio: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    stock: Mapped[int]
    categoria: Mapped[str | None] = mapped_column(String(100))


class ProductoEntrada(BaseModel):
    nombre: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=150)]
    descripcion: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]
    precio: Annotated[
        Decimal,
        Field(ge=Decimal("0.01"), max_digits=12, decimal_places=2),
        PlainSerializer(float, return_type=float, when_used="json"),
    ]
    stock: Annotated[int, Field(strict=True, ge=0, le=2_147_483_647)]
    categoria: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)] | None = None


class ProductoSalida(ProductoEntrada):
    model_config = ConfigDict(from_attributes=True)

    id: UUID


def obtener_url_bd() -> str | URL:
    url = os.getenv("DATABASE_URL")
    if url:
        return url
    return URL.create(
        "postgresql+psycopg2",
        username=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"],
        host=os.getenv("DB_HOST", "db"),
        port=5432,
        database=os.environ["POSTGRES_DB"],
    )


engine = create_engine(obtener_url_bd(), pool_pre_ping=True)


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(engine)
    try:
        yield
    finally:
        engine.dispose()


app = FastAPI(
    title="API de Almacén",
    description="Gestión del catálogo de productos de la tienda.",
    version="1.0.0",
    docs_url="/almacen/docs",
    openapi_url="/almacen/openapi.json",
    redoc_url=None,
    lifespan=lifespan,
)


def obtener_sesion() -> Iterator[Session]:
    with Session(engine) as sesion:
        yield sesion


Sesion = Annotated[Session, Depends(obtener_sesion)]
PRODUCTOS = "/almacen/productos"
PRODUCTO = f"{PRODUCTOS}/{{id}}"
NO_ENCONTRADO = {404: {"description": "Producto no encontrado"}}


def buscar_producto(sesion: Session, id: UUID) -> Producto:
    producto = sesion.get(Producto, id)
    if producto is None:
        raise HTTPException(status_code=404, detail="Producto no encontrado")
    return producto


@app.get(PRODUCTOS, summary="Listar productos", response_model=list[ProductoSalida])
def listar_productos(sesion: Sesion):
    return sesion.scalars(select(Producto).order_by(Producto.nombre, Producto.id)).all()


@app.get(PRODUCTO, summary="Consultar un producto", response_model=ProductoSalida, responses=NO_ENCONTRADO)
def consultar_producto(id: UUID, sesion: Sesion):
    return buscar_producto(sesion, id)


@app.post(PRODUCTOS, summary="Crear un producto", response_model=ProductoSalida, status_code=status.HTTP_201_CREATED)
def crear_producto(datos: ProductoEntrada, sesion: Sesion, response: Response):
    producto = Producto(**datos.model_dump())
    sesion.add(producto)
    sesion.flush()
    resultado = ProductoSalida.model_validate(producto)
    sesion.commit()
    response.headers["Location"] = f"{PRODUCTOS}/{resultado.id}"
    return resultado


@app.put(PRODUCTO, summary="Reemplazar un producto", response_model=ProductoSalida, responses=NO_ENCONTRADO)
def actualizar_producto(id: UUID, datos: ProductoEntrada, sesion: Sesion):
    producto = buscar_producto(sesion, id)
    for campo, valor in datos.model_dump().items():
        setattr(producto, campo, valor)
    sesion.flush()
    resultado = ProductoSalida.model_validate(producto)
    sesion.commit()
    return resultado


@app.delete(PRODUCTO, summary="Eliminar un producto", status_code=status.HTTP_204_NO_CONTENT, responses=NO_ENCONTRADO)
def eliminar_producto(id: UUID, sesion: Sesion):
    sesion.delete(buscar_producto(sesion, id))
    sesion.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
