---
name: streamlit-crm
description: Builds PymePilot's Spanish admin CRM as a thin Streamlit client of n8n.
---

# CRM Streamlit PymePilot

## Limite de responsabilidades

Streamlit autentica usuarios internos por rol (`admin`, `operator`, `viewer`) contra hashes `scrypt` locales fuera de Git, recoge formularios, presenta respuestas legibles para negocio (sin exponer JSON crudo por defecto) y genera PDFs autorizados. No consulta ni modifica Google Sheets/PostgreSQL comercial directamente y no duplica reglas financieras o transiciones que pertenecen a n8n.

Solo el rol `admin` gestiona usuarios locales (crear, editar y eliminar con confirmación y re-verificación de su contraseña de Administrador), visualiza costos/margen/utilidad/proveedores y administra cambios críticos de pedidos; `operator` y `viewer` reciben vistas filtradas sin campos de costos ni rentabilidad.

URL de backend en Compose: `http://n8n:5678/webhook/v1/admin/...`. No usar `localhost` dentro del contenedor ni URLs publicas de Codespaces. La credencial admin viaja server-side desde secreto local a n8n; nunca al navegador ni a JSON crudo.

## Pantallas

- `Dashboard` (`app/pages/dashboard.py`): metricas agrupadas por valor cotizado/confirmado/entregado, resumen de catalogo y filtros por periodo/moneda/fuente con ocultamiento financiero fuera de `admin`.
- `Registros` (`app/pages/records.py`): consulta paginada, filtros y ficha detallada sin JSON crudo sobre los recursos autorizados por rol (`products`, `suppliers`, `offers`, `inventory`, `quotes`, `quote_details`, `orders`, `order_details`, `order_history`, `policies`, `audit`), mas descarga de cotizacion PDF publica e informe interno (solo `admin`).
- `Estadisticas` (`app/pages/statistics.py`): agregados por periodo y distribucion de catalogo/ofertas del backend, no contadores simulados.
- `Asistente` (`app/pages/assistant.py`, solo `admin`): chat e historial en estado de sesion, `sessionId` seleccionable/rotable, `requestId` y expander con JSON crudo saneado.
- `Operaciones` (`app/pages/operations.py`, `admin`/`operator`): formularios de escritura confirmada paso a paso (`update_order_status`, `upsert_supplier`, `upsert_offer` y baja logica `cancelled`/`inactive`) con verificacion local de contraseña Admin para operaciones criticas.
- `Usuarios` (`app/pages/users.py`, solo `admin`): alta, edicion, activacion/baja y restablecimiento de usuarios internos locales.

## Estados y escrituras

Cada lectura distingue sin datos, cargando, error y falta de configuracion. Un fallo no se presenta como lista vacia. En escritura, primero pedir un preview de n8n y mostrar el resumen exacto; sin confirmacion no hacer request `commit`. El commit envia `preview_id`, `confirmed: true`, los parametros exactos de la vista previa (`admin_session`, `action`, `target_id`, `target_version`, `payload`) y `X-Pyme-Token` server-side. n8n verifica admin session, accion, target/version y hash de parametros. Al enviar, bloquear el boton mientras corre y mostrar el resultado al lado del objeto.

El backend revalida identidad, accion, version, vigencia e idempotencia. Con timeout no informar exito; refrescar estado o indicar resultado incierto y proximo paso.

## Seguridad de salida

Renderizar texto del agente sin HTML libre. Las vistas customer-facing no se sirven desde CRM. La descarga del informe interno se restringe al rol `admin` en Streamlit, y `customer_quote_pdf` (`app/services/reports.py`) aplica allowlist estricta (`PUBLIC_QUOTE_FIELDS` / `PUBLIC_LINE_FIELDS`) excluyendo costos, proveedor, margen y TRM interna; ocultar campos visualmente nunca sustituye el control de acceso.

## Pruebas

Probar login ausente/valido, servicio caido, respuesta vacia, error HTTP, escritura sin confirmar (cero request), confirmacion, cambio de sesion, JSON crudo autorizado y PDFs de ambos tipos.
