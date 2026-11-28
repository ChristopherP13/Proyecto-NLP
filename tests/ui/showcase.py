"""Interactive state showcase; run with Streamlit, not as business data."""

from __future__ import annotations

import streamlit as st
from app.components.states import ReadState, read_state

st.set_page_config(page_title="Estados de componentes", layout="wide")
_ = st.title("Estados de componentes")
_ = st.caption("Muestra de componentes; no contiene datos comerciales.")
state: ReadState = st.selectbox(
    "Estado de lectura", ("loading", "empty", "error", "offline", "ready")
)
read_state(state)
_ = st.subheader("Acciones y confirmación")
with st.form("showcase_confirmation"):
    example = st.text_input("Campo de ejemplo")
    confirmed = st.checkbox("Confirmar la operación de ejemplo")
    submitted = st.form_submit_button("Revisar", type="primary")
if submitted:
    if confirmed:
        _ = st.success(f"Ejemplo confirmado: {example}")
    else:
        _ = st.warning("Selecciona la confirmación para completar el ejemplo.")
