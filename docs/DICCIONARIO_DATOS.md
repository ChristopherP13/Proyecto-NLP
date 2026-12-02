# Diccionario de datos

## Convenciones de procedencia

| Etiqueta | Significado | Presentacion permitida |
|---|---|---|
| `adventureworks_original` | Campo/celda de una tabla original del snapshot indicado | Historico del dataset; nunca oferta vigente por defecto |
| `adventureworks_derived` | Join, filtro, conversion de tipos, etiqueta o agregado con linaje a IDs originales | Derivado e historico; declarar expresion/fecha de proceso |
| `synthetic_demo` | Registro creado solo para demostrar una oferta/politica que AdventureWorks no cubre | Siempre rotulado sintetico; no presentar como cotizacion real |
| `external_verified` | Dato recuperado de una fuente externa para una fecha, como TRM | Guardar fuente, timestamp, vigencia y valor usado |
| `business_sheet` | Registro comercial autorizado guardado en Google Sheets | Fuente de verdad empresarial del prototipo |

Las tablas maestras/ofertas en Sheets conservan `source` (y `source_record_id` cuando aplique), mientras `source_version` y `loaded_at` / fecha de extracción se preservan en los manifiestos de procedencia ETL (`evidencias/etl-provenance.json`, `synthetic-manifest.json`). No llenar un campo de moneda, garantia, pais o disponibilidad a partir de una suposicion.

## AdventureWorks OLTP: tablas originales relevantes

| Tabla | Clave/campos relevantes | Uso en PymePilot | Limites de interpretacion |
|---|---|---|---|
| `Production.Product` | `ProductID`, `ProductNumber`, `Name`, `ProductSubcategoryID`, `ProductModelID`, `StandardCost`, `ListPrice`, fechas de venta | Catalogo descriptivo y filtrado por categoria/subcategoria | `StandardCost` no es costo de adquisicion real. Precios son historicos. No asumir codigo de moneda si el campo no existe. |
| `Production.ProductCategory` | `ProductCategoryID`, `Name` | Categoria original | Etiquetas en español son campos derivados, no originales. |
| `Production.ProductSubcategory` | `ProductSubcategoryID`, `ProductCategoryID`, `Name` | Subcategoria original y filtro de bicicletas | Conservar ambos IDs para integridad. |
| `Production.ProductInventory` | `ProductID`, `LocationID`, `Shelf`, `Bin`, `Quantity` | Inventario propio historico del dataset | No es inventario de proveedor ni stock actual de la distribuidora. |
| `Purchasing.Vendor` | `BusinessEntityID`, `AccountNumber`, `Name`, `CreditRating`, `PreferredVendorStatus`, `ActiveFlag` | Maestro de proveedores original para analisis historico | Contacto/pais solo si se deriva de una relacion verificada o se etiqueta sintetico. |
| `Purchasing.ProductVendor` | `ProductID`, `BusinessEntityID`, `AverageLeadTime`, `StandardPrice`, `LastReceiptCost`, `MinOrderQty`, `MaxOrderQty`, `OnOrderQty`, `UnitMeasureCode` | Relacion proveedor-producto, lead time y restricciones | Min/max son limites de pedido, no inventario disponible. Importes no tienen codigo de moneda por fila en la tabla. |
| `Purchasing.PurchaseOrderHeader` | `PurchaseOrderID`, `VendorID`, `OrderDate`, `ShipDate`, estado | Cabecera historica de compra y proveedor del pedido | La relacion VendorID del detalle se obtiene desde esta tabla. No equivale a una oferta actual. |
| `Purchasing.PurchaseOrderDetail` | `PurchaseOrderID`, `PurchaseOrderDetailID`, `DueDate`, `OrderQty`, `ProductID`, `UnitPrice`, `LineTotal`, `ReceivedQty`, `RejectedQty`, `StockedQty` | Historial de compra y cantidades recibidas | El detalle no contiene `VendorID` ni moneda por fila; enlazar cabecera y conservar la limitacion. |
| `Sales.SalesOrderHeader` | `SalesOrderID`, `OrderDate`, `Status`, `CurrencyRateID`, importes | Contexto de moneda/fecha para lineas de venta | No transferir moneda a otras tablas sin relacion explicita. |
| `Sales.SalesOrderDetail` | `SalesOrderID`, `SalesOrderDetailID`, `ProductID`, `OrderQty`, `UnitPrice`, `LineTotal` | Analisis historico de ventas | No representa ventas vigentes de PymePilot. |
| `Sales.Currency` / `Sales.CurrencyRate` | Codigo, nombre, tasa, moneda base, fechas | Validar relaciones de moneda donde existan | No completar monedas ausentes en compras a partir de una tasa no relacionada. |

### Relacion de compra importante

`ProductVendor` identifica una relacion proveedor-producto mediante `(ProductID, BusinessEntityID)`. `PurchaseOrderDetail` referencia producto y orden; `VendorID` se encuentra en `PurchaseOrderHeader`. AdventureWorks no establece por esa razon que cada detalle de compra deba coincidir con una fila `ProductVendor`. El ETL reporta coincidencias/no coincidencias y nunca convierte `OrderQty`/`OnOrderQty` en disponibilidad de proveedor.

## Modelo de negocio en Google Sheets

Sheets conserva las siguientes tabs. Cada tab tiene una fila de encabezado, IDs estables y fechas ISO 8601 UTC. Columnas con prefijo interno no se incluyen en respuestas publicas.

| Tab | Campos y tipos | Origen/uso |
|---|---|---|
| `Products` | `product_id:string`, `sku:string`, `nombre_original:string`, `nombre_espanol:string|null`, `categoria:string`, `subcategoria:string|null`, `marca:string|null`, `descripcion:string|null`, `especificaciones_json:string`, `reference_cost:decimal|null`, `reference_price:decimal|null`, `currency_code:string|null`, `status:enum`, `source:string`, `source_record_id:string` | Nombre/categoria original preservados; localizacion es derivada. `reference_cost` no se usa como costo de compra sin fuente comprobada. |
| `Suppliers` | `supplier_id:string`, `nombre:string`, `pais:string|null`, `currency_code:string|null`, `status:enum`, `contacto:string|null`, `contact_source:string|null`, `condiciones_json:string`, `source:string`, `source_record_id:string|null` | Fuente AdventureWorks o complemento sintetico. Contacto de demostracion nunca es una persona real. |
| `SupplierOffers` | `offer_id:string`, `supplier_id:string`, `product_id:string`, `unit_cost:decimal`, `source_currency:string`, `offer_status:enum`, `min_qty:int`, `max_qty:int|null`, `lead_days:int|null`, `warranty_months:int|null`, `availability:int|null`, `availability_source:string|null`, `reference_date:date`, `valid_from:date`, `valid_to:date`, `source:string`, `source_record_id:string|null` | Oferta solo es elegible si `offer_status=active` y está vigente. `availability_source` distingue dato verificado, inventario propio y dato sintético. Moneda sin fuente comprobable es nula y no se convierte. |
| `Inventory` | `product_id:string`, `quantity:int`, `location:string|null`, `status:enum`, `updated_at:datetime`, `source:string` | Inventario propio de negocio; no confundirlo con stock proveedor. |
| `Customers` | `customer_id:string`, `telegram_user_id:string`, `telegram_chat_id:string`, `display_name:string`, `registered_at:datetime`, `status:enum` | Solo identidad minima de Telegram; no almacenar telefono/email salvo requerimiento y autorizacion aparte. |
| `Quotes` | `quote_id:string`, `customer_id:string`, `session_id:string`, `request_id:string`, `proposal_id:string`, `version:int`, `snapshot_hash:string`, `created_at:datetime`, `status:enum`, `budget:decimal|null`, `currency_code:string`, `internal_cost_total:decimal|null`, `sale_total:decimal`, `estimated_profit:decimal|null`, `estimated_margin:decimal|null`, `trm_pair:string|null`, `trm_value:decimal|null`, `trm_valid_from:date|null`, `trm_valid_to:date|null`, `trm_retrieved_at:datetime|null`, `trm_source:string|null`, `business_date:date`, `valid_until:datetime`, `tax_treatment:string`, `notes:string|null`, `operation_id:string` | Se escribe tras el primer callback válido. `accepted` significa que el cliente aceptó esa cotización; pedido requiere una segunda acción. Campos financieros solo se sirven al rol admin. Totales antes de impuestos se rotulan como tales. |
| `QuoteDetails` | `quote_id:string`, `line_id:string`, `product_id:string`, `supplier_id:string|null`, `offer_id:string|null`, `quantity:int`, `source_unit_cost:decimal|null`, `source_currency:string|null`, `internal_unit_cost_cop:decimal|null`, `sale_unit_price:decimal`, `sale_currency:string`, `subtotal:decimal`, `lead_days:int|null`, `source:string`, `source_record_id:string|null`, `operation_id:string` | Conserva la instantánea exacta usada al cotizar; moneda de compra y moneda de venta no se colapsan en un único campo. Oferta sintética se identifica por fuente. |
| `Orders` | `order_id:string`, `quote_id:string`, `customer_id:string`, `created_at:datetime`, `status:enum`, `total:decimal`, `currency_code:string`, `estimated_delivery:date|null`, `updated_at:datetime`, `operation_id:string` | Se crea despues de confirmacion especifica de cliente. Estado actual derivado del historial. |
| `OrderDetails` | `order_id:string`, `line_id:string`, `product_id:string`, `supplier_id:string|null`, `quantity:int`, `sale_unit_price:decimal`, `subtotal:decimal`, `currency_code:string`, `operation_id:string` | Snapshot comercial del pedido. |
| `OrderStatusHistory` | `event_id:string`, `order_id:string`, `previous_status:string`, `new_status:string`, `occurred_at:datetime`, `actor_id:string`, `actor_role:string`, `operation_id:string` | Cada transicion valida es append-only y auditable. |
| `CommercialPolicies` | `policy_id:string`, `min_margin:decimal`, `discount_limit:decimal|null`, `logistics_cost:decimal`, `currency_code:string`, `tax_treatment:string`, `quote_validity_minutes:int`, `ranking_weights_json:string`, `availability_rule:string`, `valid_from:datetime`, `valid_to:datetime|null`, `source:string` | Configuracion explicita. Valores sinteticos llevan `source=synthetic_demo`; no se infiere impuesto real. |
| `Audit` | `operation_id:string`, `actor_id:string`, `actor_role:string`, `channel:string`, `operation:string`, `occurred_at:datetime`, `result:string`, `record_id:string|null`, `request_id:string` | Metadatos minimos. No guardar prompt, credencial o respuesta privada completa. |

## Estado tecnico en PostgreSQL

PostgreSQL contiene claves tecnicas de update, sesiones, propuestas pendientes, operaciones, leases y resultado de reconciliacion. No contiene cotizaciones/pedidos confirmados como autoridad empresarial. Los snapshots de propuestas pendientes expiran; limpiar tokens y datos de contexto segun plazo documentado.

| Entidad | Campos principales | Restriccion |
|---|---|---|
| `telegram_updates` | `bot_id`, `update_id`, `status`, `attempts`, `received_at`, `finished_at`, `request_id`, `lease_until` | Clave única `(bot_id, update_id)`; un lease expirado permite reanudar un update sin procesarlo dos veces. |
| `sessions` | `session_id`, `channel`, `actor_key`, `created_at`, `closed_at` | `session_id` unico; actor derivado de canal autenticado. |
| `pending_proposals` | `proposal_id`, `actor_key`, `chat_key`, `session_id`, `version`, `action`, `expires_at`, `state`, `source_hash`, `snapshot_json`, `token_hash`, `consumed_at`, `operation_id`, `confirmation_hash` | Token de un uso ligado a actor/chat/sesión/acción/version/snapshot; estado terminal no vuelve a pendiente. `/nuevo` invalida pendientes de sesión previa. |
| `admin_write_previews` | `preview_id`, `admin_session`, `action`, `target_id`, `target_version`, `payload_hash`, `expires_at`, `state`, `payload_json`, `actor_key`, `operation_id` | La confirmación del CRM solo autoriza los parámetros, actor, sesión y versión que el backend mostró. |
| `operations` | `operation_id`, `idempotency_key`, `actor_key`, `action`, `target_id`, `payload_hash`, `expected_manifest_json`, `state`, `attempts`, `intent_json`, `reconciled`, timestamps | `idempotency_key` única por acción/entidad; un reintento incierto requiere reconciliar todas las filas del manifiesto. |
| `writer_lease` | `lease_name`, `holder_operation_id`, `lease_until`, `claim_token` | Fila única `sheets_writer` con fencing por `claim_token` para serializar escrituras a Google Sheets. |
| `trm_cache` | `business_date`, `currency_pair`, `trm_value`, `unit`, `valid_from`, `valid_to`, `source`, `retrieved_at`, `expires_at` | Clave primaria `(business_date, currency_pair)`; TTL acotado por `valid_to` en `America/Bogota`. |

## Estados y formulas

- Cotizacion: `proposal_pending` (solo tecnico), `quoted`, `accepted`, `rejected`, `expired`, `superseded`.
- Pedido: `confirmed`, `preparing`, `awaiting_supply`, `ready_to_ship`, `shipped`, `delivered`, `cancelled`.
- Dinero: `Decimal`, codigo ISO explicito. Redondeo COP `ROUND_HALF_UP` al total mostrado. `None` significa sin dato, no cero.
- `estimated_profit = sale_total_before_tax - internal_cost_total`.
- `estimated_margin = estimated_profit / sale_total_before_tax`, solo si precio positivo.
- `price_floor = total_cost / (1 - minimum_margin)`, solo si `0 <= minimum_margin < 1`.
- `max_cost = customer_budget * (1 - minimum_margin)`.
- TRM conserva par, valor, periodo aplicable y `trm_retrieved_at`; no recalcular históricamente con la TRM nueva.
- Impuestos: usar `tax_treatment` explicito. Si el prototipo no modela impuesto, rotular cotizacion como valor antes de impuestos.
- Confirmación de cotización crea `Quotes` + `QuoteDetails`; confirmación posterior crea `Orders`, `OrderDetails`, `OrderStatusHistory` y `Audit`. Cada fila del mismo grupo lleva `operation_id`.
- Enviar el grupo mediante una única solicitud `spreadsheets.batchUpdate`, cuya batch API aplica sus Requests de forma atómica dentro de Sheets. PostgreSQL no comparte ese commit; un timeout requiere reconciliar todos los IDs del manifiesto antes de repetir.

## Proyeccion publica de Telegram

Allowlist de propuesta comercial (`PublicQuoteProjection` en `app/services/optimizer.py`): `product_id`, `product_name`, `quantity`, `sale_unit_price`, `total`, `currency_code`, `availability_public`, `estimated_lead_days`, `warranty_months`, `is_alternative`, `tax_treatment`, `source_label`; y en consultas/confirmaciones de Telegram (`/cotizaciones`, `/pedidos`, `/estado`): `quote_id`, `order_id`, `status`, `estimated_delivery`, `valid_until`, `public_terms`. No incluir `supplier_id`, `offer_id`, `source_unit_cost`, `internal_unit_cost_cop`, `internal_cost_total`, `estimated_profit`, `estimated_margin`, politica interna, `source_record_id` privado ni campos de otros clientes.
