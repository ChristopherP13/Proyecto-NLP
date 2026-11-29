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

- Dashboard: metricas agrupadas por valor cotizado/confirmado/entregado y filtros definidos.
- CRM: productos, proveedores/ofertas, cotizaciones y pedidos, con paginacion, filtros y detalle grounded.
- Estadisticas: agregados del backend, no contadores simulados.
- Asistente: chat e historial en estado de sesion, sessionId seleccionable y aislamiento al cambiarlo.
- Evidencia: estado, requestId, fuente y JSON crudo saneado para el rol administrador.
- Informes: cotizacion comercial y analisis interno en documentos separados.

## Estados y escrituras

Cada lectura distingue sin datos, cargando, error y falta de configuracion. Un fallo no se presenta como lista vacia. En escritura, primero pedir un preview de n8n y mostrar el resumen exacto; sin confirmacion no hacer request `commit`. El commit envia `preview_id` y credencial server-side. n8n verifica admin session, accion, target/version y hash de parametros. Al enviar, bloquear el boton mientras corre y mostrar el resultado al lado del objeto.

El backend revalida identidad, accion, version, vigencia e idempotencia. Con timeout no informar exito; refrescar estado o indicar resultado incierto y proximo paso.

## Seguridad de salida

Renderizar texto del agente sin HTML libre. Las vistas customer-facing no se sirven desde CRM. Los PDFs comerciales filtran campos privados en n8n antes de enviarlos; ocultarlos visualmente no es control de acceso.

## Pruebas

Probar login ausente/valido, servicio caido, respuesta vacia, error HTTP, escritura sin confirmar (cero request), confirmacion, cambio de sesion, JSON crudo autorizado y PDFs de ambos tipos.
