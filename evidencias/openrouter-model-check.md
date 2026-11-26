# Verificacion del catalogo publico OpenRouter

Fecha: 2026-11-26

Se consulto `GET https://openrouter.ai/api/v1/models` sin credenciales y se inspecciono el catalogo devuelto. El identificador de clase `nvidia/nemotron-3.5-super-vl:free` estaba presente con `context_length=1000000` y parametros `tools`, `tool_choice`, `temperature`, `response_format` y `structured_outputs`.

Resultado: el identificador es candidato disponible para el workflow y declara soporte de herramientas. No se hizo una llamada de chat, no se verifico su calidad ni latencia, y no se afirma que el servicio real funciona sin una credencial OpenRouter configurada.
