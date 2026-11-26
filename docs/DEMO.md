# Guion de demostracion (maximo 10 minutos)

## Requisitos previos de una demo real

- Compose activo con n8n, PostgreSQL, Streamlit y el profile `telegram` con el poller privado; los puertos de interfaz siguen privados.
- Workflow n8n importado y publicado en el entorno local autorizado.
- Credenciales de prueba configuradas en n8n para OpenRouter, Google Sheets y Telegram.
- Sheet con snapshot AdventureWorks trazable y ofertas sinteticas marcadas visiblemente como demo.
- Dos cuentas Telegram de prueba propias para mostrar aislamiento; nunca usar datos personales reales.
- Guardar ejecuciones de n8n con politicas de acceso/retencion acordes y evidencias saneadas.

Si falta cualquiera de los servicios o credenciales, presentar la evidencia local disponible e indicar el caso externo como bloqueado. Un mock, fixture o captura estatica no se describe como integracion real.

## Secuencia y tiempos

| Tiempo | Accion | Evidencia buscada |
|---|---|---|
| 0:00-0:45 | Explicar el problema de una distribuidora y distinguir datos originales, historicos y sinteticos. | Fuente y etiqueta visibles |
| 0:45-1:30 | Mostrar topologia Streamlit -> `http://n8n:5678`, Google Sheets como verdad comercial y PostgreSQL tecnico. | Servicios healthy y limite de red |
| 1:30-3:00 | Cliente A pide bicicleta, accesorios, cantidades y presupuesto; responde una aclaracion si falta una especificacion. | PLN, grounding, `sessionId`, evidencia n8n |
| 3:00-3:45 | Cliente A pregunta por la propuesta en el mismo chat; Cliente B inicia otra consulta. | Memoria dentro de sesion e independencia |
| 3:45-5:00 | Comparar la propuesta con presupuesto, margen, fecha y oferta existente; mostrar alternativa valida o falta de datos. | Resultado determinista, fuente/fecha y TRM aplicable |
| 5:00-5:45 | Mostrar que el texto "si" sin boton no crea una cotizacion. | Ningun efecto comercial y ejecucion observada |
| 5:45-6:45 | Pulsar `Confirmar cotizacion`, revisar la fila y el snapshot. | Cotizacion con version/operationId, sin duplicado |
| 6:45-7:30 | Pulsar `Confirmar pedido`; abrir el pedido desde Streamlit y actualizarlo a `preparing`. | Pedido, auditoria y transicion valida |
| 7:30-8:00 | Consultar el estado desde el mismo cliente Telegram. | El cliente ve solo su estado publico |
| 8:00-9:15 | Descargar cotizacion comercial y reporte interno desde Streamlit. | Publico omite costos; reporte interno conserva TRM/costos/margen |
| 9:15-10:00 | Mostrar metricas y limitaciones. Explicar los resultados medidos y bloqueos restantes. | No confundir metas con resultados |

## Casos de fallo preparados

- Presupuesto insuficiente o oferta vencida: el sistema explica la restriccion sin inventar otra oferta.
- TRM no disponible para fecha requerida: no genera total convertido.
- Callback expirado o de otra cuenta: se rechaza sin escribir.
- Timeout del writer: el resultado queda incierto y se reconcilia por IDs; no se repite `Append` automaticamente.
- Backend caido: Streamlit muestra error en español y no lo presenta como lista vacia.

## Evidencia a capturar cuando se ejecute

- Capturas desktop y movil en luz/oscuridad, estados de carga/error/vacio y una vista poblada real.
- `requestId`, evidencia de grounding y JSON crudo saneado del asistente administrativo.
- Ejecuciones n8n de lectura, rechazo sin confirmacion, cotizacion confirmada y pedido confirmado.
- Filas de Sheets con IDs, `operationId`, estado y fechas; dos sesiones de cliente sin datos cruzados.
- Archivos PDF y renders de todas las paginas para lectura visual.
- Un cronometro con duracion total de demo de diez minutos o menos.
