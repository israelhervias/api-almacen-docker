import json
import os
from collections import defaultdict
from decimal import Decimal
from urllib.error import URLError
from urllib.request import urlopen

import streamlit as st


API_URL = os.getenv("API_URL", "http://localhost:1234").rstrip("/")

st.set_page_config(page_title="Inventario del almacén", layout="wide")
st.title("Inventario del almacén")
st.button("Actualizar catálogo")

try:
    with urlopen(f"{API_URL}/almacen/productos", timeout=5) as respuesta:
        productos = json.load(respuesta, parse_float=Decimal)
except (URLError, TimeoutError, ValueError):
    st.error("No se pudo consultar el catálogo. Comprueba que la API está disponible.")
    st.stop()

categorias = sorted({producto["categoria"] for producto in productos if producto["categoria"]})
seleccion = st.multiselect("Categorías", categorias)
if seleccion:
    productos = [producto for producto in productos if producto["categoria"] in seleccion]

unidades = sum(producto["stock"] for producto in productos)
valor = sum(Decimal(producto["precio"]) * producto["stock"] for producto in productos)
sin_stock = sum(producto["stock"] == 0 for producto in productos)

catalogo, existencias, coste, agotados = st.columns(4)
catalogo.metric("Productos", len(productos))
existencias.metric("Unidades en stock", unidades)
coste.metric("Valor de inventario", f"{valor:,.2f}")
agotados.metric("Productos agotados", sin_stock)

if not productos:
    st.info("No hay productos para mostrar.")
    st.stop()

stock_por_categoria = defaultdict(int)
filas = []
for producto in productos:
    categoria = producto["categoria"] or "Sin categoría"
    stock_por_categoria[categoria] += producto["stock"]
    filas.append({
        "Producto": producto["nombre"],
        "Categoría": categoria,
        "Precio": float(producto["precio"]),
        "Stock": producto["stock"],
    })

st.subheader("Stock por categoría")
st.bar_chart(
    [{"Categoría": categoria, "Unidades": stock} for categoria, stock in stock_por_categoria.items()],
    x="Categoría",
    y="Unidades",
)

st.subheader("Catálogo")
st.dataframe(filas, hide_index=True)
