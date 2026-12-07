from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine

import app

PRODUCTOS = "/almacen/productos"
PRODUCTO = {
    "nombre": "Teclado",
    "descripcion": "Teclado USB",
    "precio": 49.99,
    "stock": 15,
    "categoria": "Informatica",
}


@pytest.fixture
def cliente(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'test.db'}")
    monkeypatch.setattr(app, "engine", engine)
    with TestClient(app.app) as cliente:
        yield cliente


def test_crud(cliente):
    assert cliente.get(PRODUCTOS).json() == []

    creado = cliente.post(PRODUCTOS, json=PRODUCTO)
    assert creado.status_code == 201
    producto_id = str(UUID(creado.json()["id"]))
    ruta = f"{PRODUCTOS}/{producto_id}"
    assert creado.headers["Location"] == ruta
    esperado = {**PRODUCTO, "id": producto_id}
    assert creado.json() == esperado
    assert cliente.get(ruta).json() == esperado
    assert cliente.get(PRODUCTOS).json() == [esperado]

    cambios = {**PRODUCTO, "stock": 0}
    del cambios["categoria"]
    actualizado = cliente.put(ruta, json=cambios)
    assert actualizado.status_code == 200
    assert actualizado.json() == {**cambios, "id": producto_id, "categoria": None}
    assert cliente.get(ruta).json() == actualizado.json()

    eliminado = cliente.delete(ruta)
    assert eliminado.status_code == 204
    assert eliminado.content == b""
    assert cliente.get(ruta).status_code == 404
    assert cliente.get(PRODUCTOS).json() == []


@pytest.mark.parametrize("campo, valor", [
    ("nombre", " "),
    ("descripcion", ""),
    ("precio", 0),
    ("precio", 1.001),
    ("stock", -1),
    ("stock", "15"),
    ("stock", 1.5),
    ("categoria", " "),
])
def test_rechaza_datos_invalidos(cliente, campo, valor):
    datos = {**PRODUCTO, campo: valor}
    assert cliente.post(PRODUCTOS, json=datos).status_code == 422
    assert cliente.get(PRODUCTOS).json() == []


def test_rechaza_actualizacion_invalida(cliente):
    creado = cliente.post(PRODUCTOS, json=PRODUCTO)
    ruta = creado.headers["Location"]
    datos = {**PRODUCTO, "precio": 0}
    assert cliente.put(ruta, json=datos).status_code == 422
    assert cliente.get(ruta).json() == creado.json()


def test_producto_inexistente(cliente):
    ruta = f"{PRODUCTOS}/{uuid4()}"
    assert cliente.get(ruta).status_code == 404
    assert cliente.put(ruta, json=PRODUCTO).status_code == 404
    assert cliente.delete(ruta).status_code == 404


def test_uuid_invalido(cliente):
    assert cliente.get(f"{PRODUCTOS}/invalido").status_code == 422


def test_documentacion(cliente):
    assert cliente.get("/almacen/docs").status_code == 200
    contrato = cliente.get("/almacen/openapi.json")
    assert contrato.status_code == 200
    rutas = contrato.json()["paths"]
    assert set(rutas[PRODUCTOS]) == {"get", "post"}
    assert set(rutas[f"{PRODUCTOS}/{{id}}"]) == {"get", "put", "delete"}
