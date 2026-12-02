---
name: commercial-optimization
description: Applies PymePilot's deterministic profitability, supplier ranking and product alternative rules to grounded data.
---

# Optimizacion comercial determinista

## Usar cuando

Se cotice una canasta, se comparen ofertas o se simule un cambio de costo, TRM, presupuesto o preferencia.

## Entrada y procedencia

Consumir `Products`, `Inventory` y `SupplierOffers` normalizados. Cada oferta incluye producto/proveedor, moneda, costo, fuente, fecha de referencia, vigencia y disponibilidad permitida. Excluir ofertas vencidas, proveedores inactivos, moneda desconocida cuando haga falta convertir y cualquier registro sin fuente.

AdventureWorks `ProductVendor` ofrece relaciones y limites MOQ/maximos; no acredita inventario del proveedor. `PurchaseOrderDetail` es historico y su moneda no se infiere. `StandardCost` no es costo de adquisicion. Toda oferta suplementaria debe tener `source=synthetic_demo` y etiqueta visible.

## Orden obligatorio

1. Resolver productos y cantidades; preguntar cuando el producto o restriccion no sea inequívoco.
2. Obtener precio, moneda, disponibilidad, vigencia y limites de cada fila fuente.
3. Convertir solo con la TRM vigente para la fecha requerida y guardar esa instantanea.
4. Calcular con `Decimal`; aplicar redondeo COP `ROUND_HALF_UP` solo al total presentado.
5. Rechazar combinaciones que violen presupuesto, margen, MOQ, stock, fecha o especificaciones obligatorias.
6. Clasificar como viable, viable con alternativa, no viable o informacion insuficiente.
7. Solo despues de aplicar restricciones, puntuar precio/entrega/garantia con pesos documentados que sumen uno.
8. Devolver justificacion y evidencia; construir una proyeccion publica allowlist antes de llamar al agente cliente.

## Invariantes

`utilidad = precio_sin_impuestos - costo_total`; `margen = utilidad / precio_sin_impuestos`; `precio_minimo = costo_total / (1 - margen_minimo)` con `0 <= margen_minimo < 1`; `costo_maximo = presupuesto * (1 - margen_minimo)`. No calcular margen cuando el precio es cero. No sustituir producto ni alterar especificaciones sin aceptacion del cliente.

## Errores conocidos

- No tratar `ProductVendor.MinOrderQty` o `MaxOrderQty` como stock disponible.
- No mostrar USD como COP ni usar una tasa actual para recalcular una cotizacion historica.
- No promediar criterios ni rankings para salvar una oferta que ya incumple una restriccion dura.
- No emitir cifras del modelo: todos los valores monetarios provienen de filas y funciones deterministas.

## Evidencia

Probar limites matematicos, casos de moneda desconocida, oferta expirada, MOQ, faltante de stock, presupuesto y fecha. La evaluacion NLP no reemplaza estas pruebas.
