# PymePilot AI: especificacion del producto

## Problema

Una distribuidora colombiana de bicicletas, repuestos y accesorios recibe solicitudes comerciales informales. El personal debe interpretar productos y cantidades, consultar datos, revisar disponibilidad y proveedores, convertir monedas, calcular rentabilidad y responder al cliente. La operación manual demora las respuestas y puede producir cotizaciones inviables o afirmaciones sin respaldo.

AdventureWorks OLTP aporta un catálogo histórico de una empresa de fabricación, no una lista de ofertas actuales para una pyme. Los valores importados conservarán su procedencia. Las ofertas que se agreguen para la demostración serán sintéticas y estarán identificadas como tales en todos los documentos y vistas.

## Objetivo

Construir y demostrar un sistema agéntico con dos interfaces separadas, Telegram para clientes y Streamlit para administradores. n8n coordina el razonamiento, la consulta, la persistencia y las reglas de acceso. Google Sheets conserva los datos empresariales; PostgreSQL se limita al estado técnico que requiere unicidad, sesiones, propuestas pendientes e idempotencia.

## Usuarios

- **Cliente:** conversa por Telegram, solicita una cotización y consulta sus propios pedidos.
- **Administrador:** opera el CRM Streamlit con control completo sobre todos los pedidos, ofertas, proveedores, costos, rentabilidad, evidencia interna y gestión de cuentas internas.
- **Operador comercial / Consulta:** roles internos adicionales en Streamlit con alcance acotado (el operador consulta catálogo, ofertas públicas, cotizaciones y pedidos sin ver costos ni rentabilidad ni administrar usuarios; el rol consulta solo accede a catálogo, inventario y políticas).
- **Operador del proyecto:** configura credenciales y publica workflows durante la demostración.

El MVP soporta múltiples usuarios internos de una sola empresa con credenciales `scrypt` almacenadas localmente fuera del repositorio (`.env` / almacén local con permisos `0o600`). Las acciones críticas de administración (crear, editar o eliminar usuarios y aprobaciones críticas) exigen re-verificación de la contraseña del Administrador activo. No ofrece autenticación multiempresa ni atiende clientes finales desde Streamlit.

## Alcance funcional

1. Recibir solicitudes comerciales en español, clasificar intención y extraer productos, cantidades, presupuesto, fecha límite y preferencias. Si faltan datos o la expresión es ambigua, preguntar antes de proponer.
2. Consultar el catálogo y la disponibilidad en Google Sheets. Solo afirmar hechos que tengan evidencia recuperada; distinguir dato original, derivado, histórico y sintético.
3. Usar el LLM para interpretar lenguaje y seleccionar herramientas. Ejecutar conversiones, restricciones, puntajes y cálculos financieros en código determinista.
4. Evaluar productos y ofertas vigentes de proveedores activos bajo presupuesto, margen, cantidades, disponibilidad, fecha, especificaciones y límites de pedido. Presentar una alternativa solo si proviene de filas verificadas y cumple las restricciones obligatorias.
5. Utilizar TRM oficial aplicable a la fecha de cotización cuando una oferta requiera conversión. Guardar valor, periodo de vigencia, fuente y fecha de consulta en la cotización confirmada. Si no hay TRM válida, no producir un total convertido.
6. Guardar una propuesta como estado técnico pendiente. El botón `Confirmar cotización` crea una fila comercial `Quotes` con el snapshot exacto presentado: productos, cantidades, total, moneda, condiciones públicas, entrega estimada y versión. Un callback válido del mismo cliente, chat, sesión, propuesta, acción y vigencia permite esta escritura.
7. Crear un pedido solo después de una segunda confirmación específica `Confirmar pedido`, asociada a la cotización aceptada y al snapshot confirmado. No escribir el pedido como efecto colateral de la primera confirmación. Un mensaje genérico como "sí" nunca autoriza una escritura.
8. Asociar toda conversación de Telegram a la identidad confiable del update. `/start` registra los datos mínimos; `/nuevo` crea sesión sin borrar el historial empresarial e invalida las propuestas pendientes de la sesión anterior. Un cliente solo puede leer sus cotizaciones y pedidos.
9. Exponer por Telegram solo campos comerciales autorizados: producto, cantidad, precio de venta, condiciones públicas, fechas estimadas, código y estado. Costos, proveedores privados, margen, utilidad, políticas y datos de otros clientes quedan fuera del contexto y de la respuesta pública.
10. Dar al administrador un CRM en español con dashboard, productos/ofertas, proveedores, cotizaciones, pedidos, cambios de estado, estadísticas, asistente con memoria y panel de evidencia.
11. Toda escritura administrativa necesita formulario, vista previa y confirmación explícita en Streamlit. El backend valida rol, parámetros, estado, versión, vigencia e idempotencia antes de escribir.
12. Generar documentos distintos: cotización comercial sin datos privados e informe interno con costos, proveedor, TRM, utilidad, margen, restricciones y alternativas evaluadas.
13. Mantener auditoría de operaciones, evidencias de grounding y una matriz que asocie requisitos con implementación, prueba y resultado.

## Exclusiones

Facturación electrónica, pagos, compras reales, banca, contabilidad completa, fabricación, WhatsApp, multiempresa, entrenamiento de modelos, integración productiva de ERP y precios comerciales actuales no verificados.

## Contrato HTTP mínimo

Toda entrada administrativa enviada a n8n incluye un `sessionId` estable y `chatInput`. La respuesta compatible incluye `output`. Los contratos versionados agregan estado, identificador de solicitud, datos permitidos, evidencia y si se requiere confirmación. Los contratos de cliente y administrador tienen esquemas y listas de campos distintas.

Ejemplo de chat administrativo:

```json
{
  "sessionId": "admin-001",
  "chatInput": "Compara las ofertas vigentes para bicicletas de montaña"
}
```

Respuesta mínima:

```json
{
  "output": "No hay una oferta verificable para ese producto.",
  "status": "insufficient_data",
  "requestId": "REQ-001",
  "data": {},
  "evidence": [],
  "requiresConfirmation": false
}
```

Los endpoints de consulta, escritura y Telegram son independientes y versionados. La URL de producción de n8n usa `/webhook/`; `/webhook-test/` se reserva para escucha de prueba.

## Requisitos no funcionales

- n8n y Streamlit corren en el mismo Compose y se comunican por `http://n8n:5678`, no por una URL pública.
- El modelo de cada agente se configura a temperatura cero. Las sesiones tienen identificadores estables y contextos aislados.
- Google Sheets es la fuente de verdad comercial. PostgreSQL guarda exclusivamente estado técnico necesario para sesiones, deduplicación, propuestas pendientes, idempotencia y recuperación de operaciones.
- Un fallo parcial entre PostgreSQL y Sheets nunca se describe como transacción atómica. Cada operación de Sheets se puede reconciliar por un `operation_id` persistido en la fila.
- Ningún secreto, credencial, token ni dato personal real se incluye en Git, fixtures o logs.
- Los callbacks de cotización y de pedido son acciones separadas; cada uno se liga a usuario/chat/sesión, acción, entidad, versión, snapshot canónico y expiración, y se consume una sola vez.
- Cabecera, detalles e historial de una mutación se envían en una sola solicitud batch de Sheets. La atomicidad del batch aplica dentro de Sheets; no incluye la transacción PostgreSQL. Resultados inciertos se concilian por el manifiesto completo antes de notificar.
- La identidad Telegram no se incluye en el prompt. La salida pública se proyecta por allowlist antes del LLM y se vuelve a proyectar antes de entregarse al cliente.
- Los workflows de Telegram no persisten cuerpos de ejecución con identidad de updates; se guarda solo metadata técnica mínima. La ejecución administrativa es privada, saneada y podada en un máximo de siete días.
- Las pantallas muestran estados vacío, cargando, error y falta de configuración en español, sin presentar errores como datos vacíos.
- Dinero se calcula con `Decimal` y una política documentada de redondeo. Utilidad y margen son estimaciones comerciales, no utilidad neta contable.
- Datos públicos de cliente y datos administrativos usan proyecciones allowlist independientes.
- El workflow se observa mediante ejecuciones n8n y eventos de auditoría con identificadores correlacionables, sin guardar secretos en la evidencia.
- La identidad y el chat ID de Telegram no se envían al modelo. El agente público recibe solo el mensaje necesario y herramientas que devuelven una proyección allowlist; antes de responder se aplica de nuevo esa proyección.
- Cabecera, detalles, historial y auditoría de cada operación se envían juntos en una solicitud batch de Google Sheets con IDs estables. El registro técnico conserva el manifiesto esperado para reconciliar un resultado incierto.

## Historias y criterios de aceptación

| ID | Historia | Criterio observable |
|---|---|---|
| US-01 | Como cliente, describo una compra en lenguaje natural. | El sistema extrae restricciones conocidas, pregunta por cada dato imprescindible ausente y no inventa productos. |
| US-02 | Como cliente, pido una alternativa. | Cada alternativa cita producto y oferta existentes, cumple presupuesto y política o declara que no hay una viable. |
| US-03 | Como cliente, confirmo una propuesta como cotización. | Un callback de acción `quote`, del mismo usuario/chat, ligado a la versión y snapshot no expirados, crea una cotización aceptada una sola vez. |
| US-04 | Como cliente, confirmo la cotización como pedido. | Un segundo callback `order` para esa cotización aceptada y su snapshot crea el pedido enlazado; el callback de cotización no basta. |
| US-05 | Como cliente, consulto un pedido. | Solo aparecen pedidos propios y estados permitidos para el cliente. |
| US-06 | Como administrador, consulto el negocio. | El CRM lee datos reales del backend y distingue valores cotizados, confirmados y entregados. |
| US-07 | Como administrador, modifico proveedor u oferta. | Sin confirmar no se envía solicitud; el backend vuelve a validar política e identidad antes de modificar Sheets. |
| US-08 | Como administrador, cambio un estado de pedido. | Solo se aceptan transiciones definidas; la auditoría conserva estado anterior, nuevo, actor y fecha. |
| US-09 | Como administrador, pregunto sobre rentabilidad. | La respuesta incluye grounding y JSON crudo de la ejecución; sus datos privados no pueden entrar al canal de Telegram. |
| US-10 | Como administrador, genero documentos. | La cotización omite todo dato interno; el informe interno identifica costos, TRM, fuentes y supuestos. |
| US-11 | Como equipo, repetimos una entrega o actualización. | Una clave idempotente por acción/entidad evita repetir la cotización o pedido; un resultado incierto se reconcilia contra el manifiesto completo antes de responder. |
| US-12 | Como docente, ejecuto una demostración reproducible. | El repositorio incluye Compose, workflows JSON, SDD, skills, pruebas, matriz y presentación de hasta diez diapositivas. |

## Pruebas y métricas

El conjunto de evaluación contiene al menos 50 solicitudes etiquetadas antes de ejecutar la evaluación. El reporte separa exactitud de intención, F1 de entidades, exactitud de cantidad/presupuesto, cálculos, restricciones, autorización, aislamiento, persistencia y documentos. Los porcentajes objetivo de la guía del proyecto son metas; solo se publican resultados medidos con su método y origen. Pruebas con mocks, unitarias, integración externa y end-to-end se reportan por separado.

## Definición de terminado

Una funcionalidad se marca completa solo con una prueba que pueda fallar ante una regresión y evidencia reciente del comportamiento observable. El JSON de workflow debe parsear y ser importable con la versión fijada. La interfaz se valida en el navegador y cada PDF se renderiza para inspeccionar todas sus páginas. Las integraciones que dependan de Docker, OpenRouter, Google Sheets o Telegram se identifican como bloqueadas si el entorno o las credenciales no están disponibles; el código y los mocks nunca se reportan como prueba de integración real.
