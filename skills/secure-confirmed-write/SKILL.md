---
name: secure-confirmed-write
description: Validates PymePilot administrative and customer write confirmations, idempotency and Google Sheets reconciliation.
---

# Escritura PymePilot con confirmacion

## Usar cuando

Un workflow cree o modifique cliente, proveedor, oferta, cotizacion, pedido o estado comercial en Google Sheets.

## Antes de enviar a Sheets

1. Obtener actor/rol del canal autenticado: Telegram update validado o webhook admin con credencial de servicio.
2. Validar operacion permitida, campos, parametros, version, estado y vigencia en codigo n8n.
3. El primer callback `quote` autoriza solo crear la cotizacion con el snapshot mostrado. El callback `order` es una segunda accion independiente, ligada a esa cotizacion aceptada. No aceptar un `si` libre como autorizacion.
4. Ligar cada token de un solo uso a usuario/chat/sesion, accion, propuesta o cotizacion, version, hash canonico de parametros y expiracion. Si algo cambia, invalidar y pedir aprobacion nueva.
5. Para Streamlit, mostrar un preview emitido por n8n y exigir confirmacion explicita; al commit, n8n verifica `preview_id`, admin session, accion, target/version y hash de parametros. La casilla UI no es autoridad del backend.
6. Crear `operation_id` e idempotency key semantica estable (quote por proposal/version; order por quote); reclamar unique key en PostgreSQL.
7. Releer disponibilidad/precio de Sheets. Si cambio un dato relevante, invalidar propuesta y pedir nueva cotizacion y aprobaciones.
8. Reunir cabecera, detalles e historial en un manifiesto. Enviar todas las filas de una operacion con un solo `spreadsheets.batchUpdate` y un ID/`operation_id` estable por fila.

## Recuperacion

Registrar `pending`, `writing`, `succeeded`, `failed`, `uncertain` o `quarantined` en `operations.state`. Si el resultado de Sheets es ambiguo, buscar todas las filas del manifiesto. Si existe el conjunto completo exactamente una vez, reconciliar exito. Si no aparece ninguna, mantener `uncertain` y pedir conciliacion antes de reintentar; si aparece un conjunto parcial o duplicado, poner en cuarentena (`quarantined`). Nunca repetir `Append` despues de timeout a ciegas.

PostgreSQL no puede hacer commit atomico con Google Sheets. La estrategia reduce duplicados y permite recuperacion, pero no ofrece exactly-once distribuido ni protege contra ediciones manuales.

## Rechazar

- Actor no coincide con propietario de la propuesta.
- Callback expirado, replay, version anterior o payload alterado.
- Estado no permite transicion.
- Cambio concurrente invalida precio, vigencia o disponibilidad.
- No existe confirmacion, spreadsheet configurado o credencial valida.

## Pruebas minimas

Confirmacion `quote`, segunda confirmacion `order`, segunda entrega, accion equivocada, actor/chat/sesion cruzado, version vieja, hash alterado, expiracion, sin confirmacion, fallo antes de escribir, timeout despues de enviar, manifiesto completo/ausente/parcial/duplicado y cambio concurrente.
