import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';
import test from 'node:test';

const load = (path) => JSON.parse(readFileSync(new URL(`../../n8n/${path}`, import.meta.url), 'utf8'));
const admin = load('workflow.json');
const writer = load('workflows/sheets-writer.json');
const telegram = load('workflows/telegram-customer.json');
const node = (workflow, name) => workflow.nodes.find((entry) => entry.name === name);
const refs = (outputs) => (name) => ({ first: () => ({ json: outputs[name] }), item: { json: outputs[name] } });
const run = (workflow, name, json, outputs = {}, env = {}) => new Function('$input', '$', '$env', node(workflow, name).parameters.jsCode)(
  { first: () => ({ json }), all: () => [{ json }] }, refs(outputs), env,
)[0].json;
const expression = (source, json, outputs) => new Function('$json', '$', `return (${source.slice(3, -2)})`)(json, refs(outputs));

test('an authenticated admin cannot forward arbitrary Sheets requests', () => {
  const batch_requests = [{ addSheet: { properties: { title: 'NotAnAuthorizedTab' } } }];
  const req = run(admin, 'Validar Solicitud Escritura', {
    headers: { 'x-pyme-token': 'offline-service-token' },
    body: { mode: 'commit', confirmed: true, admin_session: 'admin-test', preview_id: 'PRV-aaaaaaaa-aaaa-4aaa-aaaa-aaaaaaaaaaaa', action: 'update_order_status', target_id: 'ORD-test', target_version: 1, payload: { previous_status: 'confirmed', new_status: 'preparing', batch_requests } },
  }, {}, { PYME_N8N_SERVICE_TOKEN: 'offline-service-token' });
  let sent;
  if (req.valid) {
    const commit = run(admin, 'Evaluar Commit y Expiración', {
      preview_id: req.preview_id, action: req.action, target_id: req.target_id, target_version: req.target_version,
      state: 'pending', expires_at: '2999-01-01', payload_hash: createHash('sha256').update(req.canonicalPayload).digest('hex'),
    }, { 'Validar Solicitud Escritura': req });
    const input = run(writer, 'Validar Manifiesto Operación', commit);
    if (input.valid) sent = JSON.parse(expression(node(writer, 'Ejecutar Batch Google Sheets').parameters.jsonBody, input, { 'Validar Manifiesto Operación': input })).requests;
  }
  assert.equal(sent, undefined);
  assert.equal(req.valid, false);
});

test('Telegram does not confirm when the writer returns an error', () => {
  const cb = { action: 'quote', proposal_id: 'PROP-test', chat_key: '101', operation_id: 'OP-test' };
  const result = run(telegram, 'Formatear Confirmación Pública', { status: 'error', errorCode: 'INVALID_WRITER_MANIFEST' }, {
    'Validar Acción y Snapshot': cb, 'Reservar Operación Comercial': cb, 'Validar Poller y Chat Privado': cb,
  });
  assert.doesNotMatch(result.publicText, /Cotizacion confirmada|Pedido confirmado/);
  assert.equal(result.confirmed, false);
});

const spreadsheetId = 'offline-sheet';
const quoteOp = 'OP-aaaaaaaa-aaaa-4aaa-aaaa-aaaaaaaaaaaa';
const orderOp = 'OP-bbbbbbbb-bbbb-4bbb-bbbb-bbbbbbbbbbbb';
const header = {
  Quotes: 'quote_id customer_id session_id request_id proposal_id version snapshot_hash created_at status budget currency_code internal_cost_total sale_total estimated_profit estimated_margin trm_pair trm_value trm_valid_from trm_valid_to trm_retrieved_at trm_source business_date valid_until tax_treatment notes operation_id',
  QuoteDetails: 'quote_id line_id product_id supplier_id offer_id quantity source_unit_cost source_currency internal_unit_cost_cop sale_unit_price sale_currency subtotal lead_days source source_record_id operation_id',
  Orders: 'order_id quote_id customer_id created_at status total currency_code estimated_delivery updated_at operation_id',
  OrderDetails: 'order_id line_id product_id supplier_id quantity sale_unit_price subtotal currency_code operation_id',
  OrderStatusHistory: 'event_id order_id previous_status new_status occurred_at actor_id actor_role operation_id',
  Audit: 'operation_id actor_id actor_role channel operation occurred_at result record_id request_id',
  Suppliers: 'supplier_id nombre pais currency_code status contacto contact_source condiciones_json source source_record_id',
  SupplierOffers: 'offer_id supplier_id product_id unit_cost source_currency offer_status min_qty max_qty lead_days warranty_months availability availability_source reference_date valid_from valid_to source source_record_id',
  Customers: 'customer_id telegram_user_id telegram_chat_id display_name registered_at status',
  Products: 'product_id sku status',
};
const cell = (value) => value == null ? {} : { userEnteredValue: typeof value === 'number' ? { numberValue: value } : { stringValue: value } };
const grid = (records = {}, headers = header) => ({
  spreadsheetId,
  sheets: Object.entries(headers).map(([title, fields], index) => {
    const columns = fields.split(' ');
    const rowData = [{ values: columns.map(cell) }, ...(records[title] ?? []).map((row) => ({ values: columns.map((key) => cell(row[key])) }))];
    return { properties: { title, sheetId: 10 + index }, data: [{ rowData }] };
  }),
});
const offer = { offer_id: 'OFR-1', product_id: 'PRD-1', supplier_id: 'SUP-1', unit_cost: '15', source_currency: 'COP', source: 'business_sheet', availability_source: 'business_sheet', lead_days: 2, min_qty: 1, availability: 4, offer_status: 'active', valid_from: '2000-01-01', valid_to: '2099-12-31' };
const commercialRows = {
  Customers: [{ customer_id: 'CUS-1', status: 'active', telegram_user_id: '101', telegram_chat_id: '101' }],
  Suppliers: [{ supplier_id: 'SUP-1', status: 'active' }],
  SupplierOffers: [offer],
  Products: [{ product_id: 'PRD-1', status: 'active' }],
};
const snapshot = {
  customer_id: 'CUS-1', currency_code: 'COP', sale_total: '50', business_date: '2000-01-01', valid_until: '2099-12-31T00:00:00Z', tax_treatment: 'before_tax',
  lines: [{ product_id: 'PRD-1', supplier_id: 'SUP-1', offer_id: 'OFR-1', quantity: 2, source_unit_cost: '15', source_currency: 'COP', sale_unit_price: '25', sale_currency: 'COP', subtotal: '50', lead_days: 2, source: 'business_sheet' }],
};
const claim = (overrides = {}) => ({
  operation_id: quoteOp, target_id: 'PROP-1', actor_key: '101', action: 'quote', payload_hash: 'a'.repeat(64), route: 'send', claim_token: 'dddddddd-dddd-4ddd-dddd-dddddddddddd',
  intent_json: { version: 1, request_id: 'REQ-1', session_id: 'tg:fixture:101', chat_key: '101', snapshot }, ...overrides,
});
const resolve = (op, id = op.operation_id) => run(writer, 'Resolver Operación Persistida', { claim: op }, { 'Validar Manifiesto Operación': { operation_id: id } });
const build = (op, response = grid(commercialRows)) => {
  const resolved = { 'Resolver Operación Persistida': resolve(op) };
  const sheets = run(writer, 'Resolver Encabezados Sheets', response, resolved, { GOOGLE_SHEETS_SPREADSHEET_ID: spreadsheetId });
  return run(writer, 'Construir o Conciliar Manifiesto', sheets, resolved);
};
const storedRows = (manifest) => Object.fromEntries(Object.entries(manifest.rows).map(([tab, spec]) => [tab, spec.values]));
const wire = (batch) => JSON.parse(expression(node(writer, 'Ejecutar Batch Google Sheets').parameters.jsonBody, {}, { 'Construir o Conciliar Manifiesto': batch })).requests;

test('writer accepts one opaque operation ID and rejects write controls and unknown actions', () => {
  assert.deepEqual(run(writer, 'Validar Manifiesto Operación', { operation_id: quoteOp }), { operation_id: quoteOp });
  for (const fields of [{ batch_requests: [] }, { tabs: ['Inventory'] }, { range: 'Orders!A1' }, { manifest: {} }]) {
    assert.equal(run(writer, 'Validar Manifiesto Operación', { operation_id: quoteOp, ...fields }).operation_id, null);
  }
  assert.equal(resolve(claim({ action: 'rename_sheet' })).outcome, 'failed');
});

test('spreadsheet reconciliation reads full A1 ranges for the fixed manifest tabs', () => {
  const source = node(writer, 'Leer Metadata y Filas Sheets').parameters.url;
  const buildUrl = new Function('$json', '$env', `return (${source.slice(3, -2)})`);
  const url = new URL(
    buildUrl({ readTabs: ['Quotes', 'QuoteDetails', 'Audit'] }, {
      GOOGLE_SHEETS_SPREADSHEET_ID: spreadsheetId,
    }),
  );

  assert.deepEqual(url.searchParams.getAll('ranges'), [
    'Quotes!A:ZZ',
    'QuoteDetails!A:ZZ',
    'Audit!A:ZZ',
  ]);
});

test('quote and order build distinct atomic batches with stable IDs and audited effects', () => {
  const quote = build(claim());
  const quoteId = `QUO-${quoteOp}`;
  assert.deepEqual(quote.manifest.tabs, ['Quotes', 'QuoteDetails', 'Audit']);
  assert.deepEqual(wire(quote).map((req) => req.appendCells.sheetId), [10, 11, 15]);
  assert.equal(quote.manifest.rows.Quotes.values[0].quote_id, quoteId);
  assert.equal(quote.manifest.rows.QuoteDetails.values[0].operation_id, quoteOp);

  const order = build(claim({ operation_id: orderOp, action: 'order', target_id: quoteId, intent_json: {
    ...claim().intent_json, snapshot: { ...snapshot, quote_id: quoteId }, accepted_quote_manifest: quote.manifest,
  } }), grid({ ...commercialRows, ...storedRows(quote.manifest) }));
  assert.deepEqual(order.manifest.tabs, ['Orders', 'OrderDetails', 'OrderStatusHistory', 'Audit']);
  assert.deepEqual(wire(order).map((req) => req.appendCells.sheetId), [12, 13, 14, 15]);
  assert.equal(order.manifest.rows.Orders.values[0].quote_id, quoteId);
  assert.equal(order.manifest.rows.Orders.values[0].order_id, `ORD-${orderOp}`);
  assert.equal(order.manifest.rows.OrderStatusHistory.values[0].new_status, 'confirmed');
  assert.equal(order.manifest.rows.OrderDetails.values[0].operation_id, orderOp);
});

test('customer sends nothing for unrecognized fields, missing headers, stale offers or missing accepted quote', () => {
  const badSnapshot = { ...snapshot, lines: [{ ...snapshot.lines[0], range: 'Inventory' }] };
  assert.equal(build(claim({ intent_json: { ...claim().intent_json, snapshot: badSnapshot } })).outcome, 'failed');
  assert.equal(build(claim(), grid(commercialRows, { ...header, QuoteDetails: header.QuoteDetails.replace(' operation_id', '') })).outcome, 'pending');
  assert.equal(build(claim(), grid({ ...commercialRows, SupplierOffers: [{ ...offer, availability: 1 }] })).outcome, 'failed');
  const quoteId = `QUO-${quoteOp}`;
  const quote = build(claim());
  const order = claim({ operation_id: orderOp, action: 'order', target_id: quoteId, intent_json: {
    ...claim().intent_json, snapshot: { ...snapshot, quote_id: quoteId }, accepted_quote_manifest: quote.manifest,
  } });
  assert.equal(build(order).outcome, 'failed');
});

test('admin status changes resolve the current row and headers and preserve the creation operation ID', () => {
  const change = claim({ operation_id: orderOp, target_id: 'ORD-1', action: 'update_order_status', actor_key: 'admin:service', intent_json: {
    version: 1, request_id: 'REQ-1', session_id: 'admin-1', payload: { previous_status: 'confirmed', new_status: 'preparing' },
  } });
  const reordered = { ...header, Orders: `status ${header.Orders.replace(' status', '')}` };
  const result = build(change, grid({ Orders: [{ order_id: 'ORD-1', status: 'confirmed', operation_id: quoteOp }] }, reordered));
  assert.deepEqual(wire(result).filter((req) => req.updateCells).map((req) => req.updateCells.start), [
    { sheetId: 12, rowIndex: 1, columnIndex: 0 }, { sheetId: 12, rowIndex: 1, columnIndex: 8 },
  ]);
  assert.equal(result.manifest.rows.OrderStatusHistory.values[0].actor_role, 'admin');
  assert.equal(build(change, grid({ Orders: [{ order_id: 'ORD-1', status: 'shipped', operation_id: quoteOp }] })).outcome, 'failed');
});

test('supplier fields are literal data and independent of tab and formula controls', () => {
  const supplier = claim({ action: 'upsert_supplier', target_id: 'SUP-2', actor_key: 'admin:service', intent_json: {
    version: 1, request_id: 'REQ-1', session_id: 'admin-1', payload: { nombre: '=literal', status: 'active' },
  } });
  const [request] = wire(build(supplier));
  assert.deepEqual(request.appendCells.rows[0].values[1], { userEnteredValue: { stringValue: '=literal' } });
  const extra = { ...supplier.intent_json, payload: { ...supplier.intent_json.payload, formulaValue: '=literal' } };
  assert.equal(build({ ...supplier, intent_json: extra }).outcome, 'failed');
});

test('read-only reconciliation requires every manifest row exactly once', () => {
  const batch = build(claim());
  const replay = claim({ route: 'reconcile', expected_manifest_json: batch.manifest });
  const full = storedRows(batch.manifest);
  const cases = [
    [full, 'reconciled_succeeded'], [{}, 'uncertain'], [{ Audit: full.Audit }, 'quarantined'],
    [{ ...full, QuoteDetails: [...full.QuoteDetails, ...full.QuoteDetails] }, 'quarantined'],
    [{ ...full, Quotes: [{ ...full.Quotes[0], sale_total: '999' }] }, 'quarantined'],
  ];
  for (const [rows, outcome] of cases) {
    const res = build(replay, grid(rows));
    assert.equal(res.outcome, outcome);
    assert.equal(res.requests, undefined);
  }
  assert.equal(build({ ...replay, expected_manifest_json: { ...batch.manifest, tabs: ['Inventory'] } }, grid(full)).outcome, 'quarantined');
});

test('writer only records success for a verified batch receipt and reports the durable outcome', () => {
  const batch = build(claim());
  const refs = { 'Construir o Conciliar Manifiesto': batch };
  const receipt = { spreadsheetId, replies: [{}, {}, {}] };
  for (const [response, expected] of [[receipt, 'succeeded'], [{ ...receipt, replies: [{}] }, 'uncertain'], [{ error: 'offline timeout' }, 'uncertain']]) {
    assert.equal(run(writer, 'Verificar Respuesta Batch', response, refs).outcome, expected);
  }
  assert.equal(run(writer, 'Responder Resultado Escritor', { error: 'offline DB failure' }, { 'Validar Manifiesto Operación': { operation_id: quoteOp } }).status, 'error');
  const persisted = resolve({ status: 'succeeded' }, quoteOp);
  assert.deepEqual(persisted, { operation_id: quoteOp, status: 'succeeded' });
});

test('callers hand off only the operation ID and require a matching successful writer result', () => {
  const reserved = { operation_id: orderOp, action: 'order' };
  const req = { chat_key: '101', requestId: 'REQ-1' };
  const cb = run(telegram, 'Validar Acción y Snapshot', reserved, { 'Validar Poller y Chat Privado': req });
  const commit = run(admin, 'Evaluar Commit y Expiración', reserved, { 'Validar Solicitud Escritura': req });
  assert.deepEqual(cb, { operation_id: orderOp });
  assert.deepEqual(commit, cb);
  for (const [writerResult, success] of [
    [{ operation_id: orderOp, status: 'succeeded' }, true], [{ operation_id: orderOp, status: 'reconciled_succeeded' }, true],
    [{ operation_id: quoteOp, status: 'succeeded' }, false], [{ operation_id: orderOp, status: 'uncertain' }, false],
    [{ operation_id: orderOp, status: 'confirmed' }, false], [{}, false],
  ]) {
    const tg = run(telegram, 'Formatear Confirmación Pública', writerResult, { 'Validar Poller y Chat Privado': req, 'Reservar Operación Comercial': reserved });
    const result = run(admin, 'Formatear Respuesta Commit', writerResult, { 'Validar Solicitud Escritura': req, 'Evaluar Commit y Expiración': commit });
    assert.equal(tg.confirmed, success);
    assert.equal(tg.issue_order_proposal, false);
    assert.equal(result.status === 'confirmed', success);
  }
});

test('Telegram quote proposal producer emits opaque token and separate post-quote order button', () => {
  const req = { actor_key: '101', chat_key: '101', session_id: 'tg:test:101', bot_id: 'test-bot', update_id: 77, requestId: 'REQ-TG-1' };
  const freeYes = run(telegram, 'Aplicar Allowlist Salida Pública', { output: 'si, confirmo el pedido' }, { 'Validar Poller y Chat Privado': req });
  assert.equal(freeYes.has_quote_proposal, false);
  assert.equal(freeYes.callback_token, '');

  const structured = `Cotizacion lista para confirmacion.\nPYME_PROPOSAL_JSON:${JSON.stringify(snapshot)}`;
  const quoteOut = run(telegram, 'Aplicar Allowlist Salida Pública', { output: structured }, { 'Validar Poller y Chat Privado': req });
  assert.equal(quoteOut.has_quote_proposal, true);
  assert.equal(quoteOut.publicText.includes('PYME_PROPOSAL_JSON'), false);
  assert.match(quoteOut.callback_token, /^tok-q-/);
  assert.equal(quoteOut.token_hash, createHash('sha256').update(quoteOut.callback_token).digest('hex'));
  assert.equal(quoteOut.source_hash, createHash('sha256').update(quoteOut.snapshot_json).digest('hex'));

  const quoteConfirmed = run(
    telegram,
    'Formatear Confirmación Pública',
    { operation_id: quoteOp, status: 'succeeded' },
    { 'Validar Poller y Chat Privado': { ...req, chat_key: '101' }, 'Reservar Operación Comercial': { operation_id: quoteOp, action: 'quote' } },
  );
  assert.equal(quoteConfirmed.confirmed, true);
  assert.equal(quoteConfirmed.issue_order_proposal, true);
  assert.equal(quoteConfirmed.operation_id, quoteOp);
  assert.match(quoteConfirmed.order_callback_token, /^tok-o-/);
  assert.notEqual(quoteConfirmed.order_callback_token, quoteOut.callback_token);
  assert.equal(quoteConfirmed.order_token_hash, createHash('sha256').update(quoteConfirmed.order_callback_token).digest('hex'));
});

test('USD quote persists full TRM evidence into Quotes and rejects missing or expired TRM', () => {
  const todayBogota = new Intl.DateTimeFormat('sv-SE', { timeZone: 'America/Bogota' }).format(new Date());
  const usdOffer = { ...offer, offer_id: 'OFR-USD-1', unit_cost: '100', source_currency: 'USD' };
  const usdRows = { ...commercialRows, SupplierOffers: [usdOffer] };
  const usdSnapshot = {
    customer_id: 'CUS-1',
    currency_code: 'COP',
    internal_cost_total: '726178',
    sale_total: '990000',
    estimated_profit: '263822',
    estimated_margin: '0.2665',
    trm_pair: 'USD/COP',
    trm_value: '3630.89',
    trm_valid_from: todayBogota,
    trm_valid_to: '2099-12-31',
    trm_retrieved_at: '2026-11-28T16:15:00Z',
    trm_source: 'https://www.datos.gov.co/resource/32sa-8pi3.json',
    business_date: todayBogota,
    valid_until: '2099-12-31T00:00:00Z',
    tax_treatment: 'before_tax',
    lines: [{
      product_id: 'PRD-1',
      supplier_id: 'SUP-1',
      offer_id: 'OFR-USD-1',
      quantity: 2,
      source_unit_cost: '100',
      source_currency: 'USD',
      internal_unit_cost_cop: '363089',
      sale_unit_price: '495000',
      sale_currency: 'COP',
      subtotal: '990000',
      lead_days: 2,
      source: 'business_sheet',
    }],
  };

  const accepted = build(
    claim({ intent_json: { ...claim().intent_json, snapshot: usdSnapshot } }),
    grid(usdRows),
  );
  const storedQuote = accepted.manifest.rows.Quotes.values[0];
  assert.equal(storedQuote.trm_pair, 'USD/COP');
  assert.equal(storedQuote.trm_value, '3630.89');
  assert.equal(storedQuote.trm_valid_from, todayBogota);
  assert.equal(storedQuote.trm_valid_to, '2099-12-31');
  assert.equal(storedQuote.trm_retrieved_at, '2026-11-28T16:15:00Z');
  assert.equal(storedQuote.trm_source, 'https://www.datos.gov.co/resource/32sa-8pi3.json');
  assert.equal(storedQuote.business_date, todayBogota);

  const missingTrm = { ...usdSnapshot, trm_value: null, trm_pair: null };
  assert.equal(
    build(claim({ intent_json: { ...claim().intent_json, snapshot: missingTrm } }), grid(usdRows)).outcome,
    'failed',
  );
  const expiredTrm = { ...usdSnapshot, trm_valid_to: '2000-01-02' };
  assert.equal(
    build(claim({ intent_json: { ...claim().intent_json, snapshot: expiredTrm } }), grid(usdRows)).outcome,
    'failed',
  );
});

test('Telegram public formatter converts Markdown tables and headings cleanly while stripping raw HTML', () => {
  const req = { actor_key: '101', chat_key: '101', session_id: 'tg:test:101', bot_id: 'test-bot', update_id: 88, requestId: 'REQ-FMT-1' };
  const rawModelOutput = [
    '## Detalle de cotizacion <script>alert(1)</script>',
    '',
    '| Concepto | Valor |',
    '|---|---|',
    '| **Producto** | `Mountain-500 Black` |',
    '| **Presupuesto** | 10000000 COP |',
    '',
    '---',
    '- **Estado:** lista',
  ].join('\n');

  const out = run(
    telegram,
    'Aplicar Allowlist Salida Pública',
    { output: rawModelOutput },
    { 'Validar Poller y Chat Privado': req },
  );

  assert.equal(out.publicText.includes('<script>'), false);
  assert.equal(out.publicText.includes('|---|'), false);
  assert.equal(out.publicText.includes('##'), false);
  assert.equal(out.publicText.includes('---'), false);
  assert.equal(out.publicText.includes('**'), false);
  assert.equal(out.publicText.includes('`'), false);
  assert.equal(out.publicText.includes('<b>Detalle de cotizacion scriptalert(1)/script</b>'), true);
  assert.equal(out.publicText.includes('• <b>Producto</b>: Mountain-500 Black'), true);
  assert.equal(out.publicText.includes('• <b>Presupuesto</b>: 10000000 COP'), true);
  assert.equal(out.publicText.includes('• <b>Estado:</b> lista'), true);
});
