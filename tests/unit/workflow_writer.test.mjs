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

test('sheets-writer register_customer creates Customers + Audit and rejects duplicates or mismatched chats', () => {
  const regOp = 'OP-cccccccc-cccc-4ccc-cccc-cccccccccccc';
  const regClaim = claim({
    operation_id: regOp,
    action: 'register_customer',
    target_id: '101',
    actor_key: '101',
    intent_json: {
      version: 1,
      request_id: 'REG-1',
      session_id: 'register:101',
      chat_key: '101',
      payload: { chat_key: '101', display_name: 'Cliente Prueba' },
    },
  });

  const created = build(regClaim, grid({ Customers: [] }));
  assert.deepEqual(created.manifest.tabs, ['Customers', 'Audit']);
  assert.equal(created.manifest.rows.Customers.values[0].customer_id, `CUS-${regOp}`);
  assert.equal(created.manifest.rows.Customers.values[0].telegram_user_id, '101');
  assert.equal(created.manifest.rows.Customers.values[0].telegram_chat_id, '101');
  assert.equal(created.manifest.rows.Customers.values[0].display_name, 'Cliente Prueba');
  assert.equal(created.manifest.rows.Customers.values[0].status, 'active');

  const duplicate = build(regClaim, grid(commercialRows));
  assert.equal(duplicate.outcome, 'failed');

  const mismatched = build(
    claim({
      operation_id: regOp,
      action: 'register_customer',
      target_id: '101',
      actor_key: '101',
      intent_json: {
        version: 1,
        request_id: 'REG-2',
        session_id: 'register:101',
        chat_key: '999',
        payload: { chat_key: '101', display_name: 'Cliente Prueba' },
      },
    }),
    grid({ Customers: [] }),
  );
  assert.equal(mismatched.outcome, 'failed');
});

test('Telegram command parsing strips sensitive identity from prompt_text and extracts PYME_QUOTE_REQUEST_JSON', () => {
  const startReq = run(
    telegram,
    'Validar Poller y Chat Privado',
    {
      headers: { 'x-telegram-internal-token': 'tg-secret' },
      body: {
        bot_id: 'pymebot',
        update: {
          update_id: 501,
          message: {
            text: '/start',
            chat: { id: 778899, type: 'private' },
            from: { id: 778899, first_name: 'Ana', last_name: 'Gomez' },
          },
        },
      },
    },
    {},
    { TELEGRAM_INTERNAL_TOKEN: 'tg-secret' },
  );
  assert.equal(startReq.valid, true);
  assert.equal(startReq.is_start, true);
  assert.equal(startReq.is_nuevo, false);
  assert.equal(startReq.history_command, '');
  assert.equal(startReq.display_name, 'Ana Gomez');
  assert.equal(startReq.prompt_text.includes('Ana'), false);
  assert.equal(startReq.prompt_text.includes('778899'), false);

  const histReq = run(
    telegram,
    'Validar Poller y Chat Privado',
    {
      headers: { 'x-telegram-internal-token': 'tg-secret' },
      body: {
        bot_id: 'pymebot',
        update: {
          update_id: 502,
          message: {
            text: '/cotizaciones',
            chat: { id: 778899, type: 'private' },
            from: { id: 778899, first_name: 'Ana' },
          },
        },
      },
    },
    {},
    { TELEGRAM_INTERNAL_TOKEN: 'tg-secret' },
  );
  assert.equal(histReq.history_command, 'quotes');

  const estadoBare = run(
    telegram,
    'Validar Poller y Chat Privado',
    {
      headers: { 'x-telegram-internal-token': 'tg-secret' },
      body: {
        bot_id: 'pymebot',
        update: { update_id: 503, message: { text: '/estado', chat: { id: 778899, type: 'private' }, from: { id: 778899, first_name: 'Ana' } } },
      },
    },
    {},
    { TELEGRAM_INTERNAL_TOKEN: 'tg-secret' },
  );
  assert.equal(estadoBare.history_command, 'order_status');
  assert.equal(estadoBare.order_id_query, '');

  const estadoArg = run(
    telegram,
    'Validar Poller y Chat Privado',
    {
      headers: { 'x-telegram-internal-token': 'tg-secret' },
      body: {
        bot_id: 'pymebot',
        update: { update_id: 504, message: { text: '/estado ORD-MINE', chat: { id: 778899, type: 'private' }, from: { id: 778899, first_name: 'Ana' } } },
      },
    },
    {},
    { TELEGRAM_INTERNAL_TOKEN: 'tg-secret' },
  );
  assert.equal(estadoArg.history_command, 'order_status');
  assert.equal(estadoArg.order_id_query, 'ORD-MINE');

  const estadoBad = run(
    telegram,
    'Validar Poller y Chat Privado',
    {
      headers: { 'x-telegram-internal-token': 'tg-secret' },
      body: {
        bot_id: 'pymebot',
        update: { update_id: 505, message: { text: '/estado <script>', chat: { id: 778899, type: 'private' }, from: { id: 778899, first_name: 'Ana' } } },
      },
    },
    {},
    { TELEGRAM_INTERNAL_TOKEN: 'tg-secret' },
  );
  assert.equal(estadoBad.history_command, 'order_status');
  assert.equal(estadoBad.order_id_query, '__INVALID__');

  const reqCtx = { actor_key: '101', chat_key: '101', session_id: 'tg:test:101', bot_id: 'test-bot', update_id: 90, requestId: 'REQ-QR-1' };
  const parsedOut = run(
    telegram,
    'Aplicar Allowlist Salida Pública',
    {
      output: 'Estoy consultando las ofertas vigentes.\nPYME_QUOTE_REQUEST_JSON:{"product_id":"AW-749","quantity":2,"budget_cop":"10000000","max_lead_days":5}',
    },
    { 'Validar Poller y Chat Privado': reqCtx },
  );
  assert.equal(parsedOut.has_quote_request, true);
  assert.equal(parsedOut.has_quote_proposal, false);
  assert.equal(parsedOut.publicText.includes('PYME_QUOTE_REQUEST_JSON'), false);
  assert.deepEqual(parsedOut.quote_request, {
    product_id: 'AW-749',
    quantity: 2,
    budget_cop: '10000000',
    max_lead_days: 5,
  });
});

test('Construir Propuesta Determinista emits writer-valid COP/USD snapshots and enforces fail-closed public allowlist', () => {
  const todayBogota = new Intl.DateTimeFormat('sv-SE', { timeZone: 'America/Bogota' }).format(new Date());
  const propHeaders = {
    ...header,
    Products: 'product_id sku nombre_espanol categoria subcategoria status',
    CommercialPolicies: 'policy_id min_margin logistics_cost tax_treatment quote_validity_minutes ranking_weights_json valid_from valid_to',
  };
  const policyRow = {
    policy_id: 'POL-DEMO-01',
    min_margin: '0.20',
    logistics_cost: '35000',
    tax_treatment: 'before_tax',
    quote_validity_minutes: '60',
    ranking_weights_json: '{"price":0.5,"lead_days":0.3,"warranty":0.2}',
    valid_from: '2026-01-01T00:00:00Z',
    valid_to: '2028-12-31T23:59:59Z',
  };
  const baseRows = {
    Customers: [{ customer_id: 'CUS-1', telegram_user_id: '101', telegram_chat_id: '101', display_name: 'Cliente 1', registered_at: '2026-01-01T00:00:00Z', status: 'active' }],
    Products: [
      { product_id: 'AW-749', sku: 'BK-R93R-62', nombre_espanol: 'Road-150 Red, 62', categoria: 'Bicicletas', subcategoria: 'Road Bikes', status: 'historical' },
      { product_id: 'AW-751', sku: 'BK-R93R-48', nombre_espanol: 'Road-150 Red, 48', categoria: 'Bicicletas', subcategoria: 'Road Bikes', status: 'historical' },
      { product_id: 'AW-989', sku: 'BK-M18B-40', nombre_espanol: 'Mountain-500 Black, 40', categoria: 'Bicicletas', subcategoria: 'Mountain Bikes', status: 'historical' },
    ],
    Suppliers: [{ supplier_id: 'SUP-DEMO-01', nombre: 'Proveedor Demo', pais: 'CO', currency_code: 'COP', status: 'active', source: 'synthetic_demo' }],
    SupplierOffers: [
      {
        offer_id: 'OFF-DEMO-001',
        supplier_id: 'SUP-DEMO-01',
        product_id: 'AW-749',
        unit_cost: '1850000',
        source_currency: 'COP',
        offer_status: 'active',
        min_qty: 1,
        max_qty: 20,
        lead_days: 3,
        warranty_months: 12,
        availability: 15,
        availability_source: 'synthetic_demo',
        reference_date: todayBogota,
        valid_from: '2026-01-01',
        valid_to: '2028-12-31',
        source: 'synthetic_demo',
      },
      {
        offer_id: 'OFF-DEMO-004',
        supplier_id: 'SUP-DEMO-01',
        product_id: 'AW-751',
        unit_cost: '45.00',
        source_currency: 'USD',
        offer_status: 'active',
        min_qty: 2,
        max_qty: 40,
        lead_days: 5,
        warranty_months: 12,
        availability: 25,
        availability_source: 'synthetic_demo',
        reference_date: todayBogota,
        valid_from: '2026-01-01',
        valid_to: '2028-12-31',
        source: 'synthetic_demo',
      },
    ],
    CommercialPolicies: [policyRow],
  };

  const makeCtx = (product_id, quantity, budget_cop = null, actor_key = '101') => ({
    chat_key: actor_key,
    actor_key,
    session_id: `tg:test:${actor_key}`,
    bot_id: 'test-bot',
    update_id: 95,
    requestId: 'REQ-PROP-1',
    publicText: '',
    has_quote_request: true,
    quote_request: { product_id, quantity, budget_cop, max_lead_days: null },
    has_quote_proposal: false,
    proposal_id: '',
    callback_token: '',
    token_hash: '',
    source_hash: '',
    expires_at: '',
    snapshot_json: '',
  });

  // 1. COP offer produces writer-valid snapshot and public-only Telegram text
  const copOut = run(
    telegram,
    'Construir Propuesta Determinista',
    {},
    {
      'Aplicar Allowlist Salida Pública': makeCtx('AW-749', 2, '10000000'),
      'Leer Datos Comerciales Propuesta': grid(baseRows, propHeaders),
    },
    { GOOGLE_SHEETS_SPREADSHEET_ID: spreadsheetId },
  );
  assert.equal(copOut.has_quote_proposal, true);
  assert.match(copOut.callback_token, /^tok-q-/);
  for (const secretTerm of ['SUP-DEMO-01', 'OFF-DEMO-001', '1850000', 'internal_cost_total', 'estimated_profit', 'estimated_margin']) {
    assert.equal(copOut.publicText.includes(secretTerm), false);
  }
  const copSnap = JSON.parse(copOut.snapshot_json);
  const copBuilt = build(
    claim({ target_id: copOut.proposal_id, payload_hash: copOut.source_hash, intent_json: { ...claim().intent_json, snapshot: copSnap } }),
    grid(baseRows, propHeaders),
  );
  assert.deepEqual(copBuilt.manifest.tabs, ['Quotes', 'QuoteDetails', 'Audit']);

  // 2. USD offer with valid Socrata TRM produces writer-valid TRM snapshot, and fails closed without TRM
  const trmRow = { valor: '3498.46', vigenciadesde: `${todayBogota}T00:00:00.000`, vigenciahasta: '2028-12-31T00:00:00.000' };
  const usdOut = run(
    telegram,
    'Construir Propuesta Determinista',
    trmRow,
    {
      'Aplicar Allowlist Salida Pública': makeCtx('AW-751', 2, '2000000'),
      'Leer Datos Comerciales Propuesta': grid(baseRows, propHeaders),
    },
    { GOOGLE_SHEETS_SPREADSHEET_ID: spreadsheetId },
  );
  assert.equal(usdOut.has_quote_proposal, true);
  const usdSnap = JSON.parse(usdOut.snapshot_json);
  assert.equal(usdSnap.trm_pair, 'USD/COP');
  assert.equal(usdSnap.trm_value, '3498.46');
  const usdBuilt = build(
    claim({ target_id: usdOut.proposal_id, payload_hash: usdOut.source_hash, intent_json: { ...claim().intent_json, snapshot: usdSnap } }),
    grid(baseRows, propHeaders),
  );
  assert.deepEqual(usdBuilt.manifest.tabs, ['Quotes', 'QuoteDetails', 'Audit']);

  const usdNoTrm = run(
    telegram,
    'Construir Propuesta Determinista',
    { error: 'offline timeout' },
    {
      'Aplicar Allowlist Salida Pública': makeCtx('AW-751', 2, '2000000'),
      'Leer Datos Comerciales Propuesta': grid(baseRows, propHeaders),
    },
    { GOOGLE_SHEETS_SPREADSHEET_ID: spreadsheetId },
  );
  assert.equal(usdNoTrm.has_quote_proposal, false);

  // 3. Product without active offer explains clearly without promising button & leaks no private fields
  const noOfferOut = run(
    telegram,
    'Construir Propuesta Determinista',
    trmRow,
    {
      'Aplicar Allowlist Salida Pública': makeCtx('AW-989', 2, '10000000'),
      'Leer Datos Comerciales Propuesta': grid(baseRows, propHeaders),
    },
    { GOOGLE_SHEETS_SPREADSHEET_ID: spreadsheetId },
  );
  assert.equal(noOfferOut.has_quote_proposal, false);
  assert.match(noOfferOut.publicText, /no tiene una oferta comercial activa/i);
  assert.equal(noOfferOut.publicText.includes('Road-150 Red, 62'), true);
  assert.equal(noOfferOut.publicText.includes('SUP-DEMO-01'), false);
  assert.equal(noOfferOut.publicText.includes('1850000'), false);

  // 4. Unregistered customer asks for /start
  const unregOut = run(
    telegram,
    'Construir Propuesta Determinista',
    trmRow,
    {
      'Aplicar Allowlist Salida Pública': makeCtx('AW-749', 2, '10000000', '999999'),
      'Leer Datos Comerciales Propuesta': grid(baseRows, propHeaders),
    },
    { GOOGLE_SHEETS_SPREADSHEET_ID: spreadsheetId },
  );
  assert.equal(unregOut.has_quote_proposal, false);
  assert.match(unregOut.publicText, /\/start/);

  // 5. Budget exceeded rejects cleanly
  const overBudgetOut = run(
    telegram,
    'Construir Propuesta Determinista',
    trmRow,
    {
      'Aplicar Allowlist Salida Pública': makeCtx('AW-749', 2, '1000000'),
      'Leer Datos Comerciales Propuesta': grid(baseRows, propHeaders),
    },
    { GOOGLE_SHEETS_SPREADSHEET_ID: spreadsheetId },
  );
  assert.equal(overBudgetOut.has_quote_proposal, false);
  assert.match(overBudgetOut.publicText, /supera tu presupuesto/i);
});

test('Formatear Historial Cliente strictly filters by customer ownership and public allowlist fields', () => {
  const histData = grid({
    Customers: [
      { customer_id: 'CUS-101', telegram_user_id: '101', telegram_chat_id: '101', display_name: 'Uno', registered_at: '2026-11-29T00:00:00Z', status: 'active' },
      { customer_id: 'CUS-202', telegram_user_id: '202', telegram_chat_id: '202', display_name: 'Dos', registered_at: '2026-11-29T00:00:00Z', status: 'active' },
    ],
    Quotes: [
      { quote_id: 'QUO-MINE', customer_id: 'CUS-101', status: 'accepted', sale_total: '4668750', internal_cost_total: '3735000', estimated_profit: '933750', estimated_margin: '0.2000', created_at: '2026-11-29T10:00:00Z', valid_until: '2026-11-29T11:00:00Z' },
      { quote_id: 'QUO-OTHER', customer_id: 'CUS-202', status: 'accepted', sale_total: '9999999', internal_cost_total: '7000000', estimated_profit: '2999999', estimated_margin: '0.3000', created_at: '2026-11-29T10:00:00Z', valid_until: '2026-11-29T11:00:00Z' },
    ],
    Orders: [
      { order_id: 'ORD-MINE', quote_id: 'QUO-MINE', customer_id: 'CUS-101', status: 'preparing', total: '4668750', estimated_delivery: '2026-12-02', created_at: '2026-11-29T10:05:00Z', updated_at: '2026-11-29T12:00:00Z' },
      { order_id: 'ORD-OTHER', quote_id: 'QUO-OTHER', customer_id: 'CUS-202', status: 'shipped', total: '9999999', estimated_delivery: '2026-12-05', created_at: '2026-11-29T10:05:00Z', updated_at: '2026-11-29T12:30:00Z' },
    ],
    OrderStatusHistory: [
      { event_id: 'EVT-SECRET-1', order_id: 'ORD-MINE', previous_status: '', new_status: 'confirmed', occurred_at: '2026-11-29T10:05:00Z', actor_id: '101', actor_role: 'customer', operation_id: 'OP-SECRET-1' },
      { event_id: 'EVT-SECRET-2', order_id: 'ORD-MINE', previous_status: 'confirmed', new_status: 'preparing', occurred_at: '2026-11-29T12:00:00Z', actor_id: 'admin:service', actor_role: 'admin', operation_id: 'OP-SECRET-2' },
      { event_id: 'EVT-OTHER-1', order_id: 'ORD-OTHER', previous_status: 'preparing', new_status: 'shipped', occurred_at: '2026-11-29T12:30:00Z', actor_id: 'admin:service', actor_role: 'admin', operation_id: 'OP-OTHER-1' },
    ],
  });

  const qOut = run(
    telegram,
    'Formatear Historial Cliente',
    histData,
    {
      'Validar Poller y Chat Privado': { actor_key: '101', chat_key: '101', session_id: 'tg:b:101', bot_id: 'b', update_id: 1, requestId: 'REQ-H1', history_command: 'quotes', order_id_query: '' },
    },
    { GOOGLE_SHEETS_SPREADSHEET_ID: spreadsheetId },
  );
  assert.equal(qOut.publicText.includes('QUO-MINE'), true);
  assert.equal(qOut.publicText.includes('QUO-OTHER'), false);
  assert.equal(qOut.publicText.includes('3735000'), false);
  assert.equal(qOut.publicText.includes('933750'), false);

  const oOut = run(
    telegram,
    'Formatear Historial Cliente',
    histData,
    {
      'Validar Poller y Chat Privado': { actor_key: '101', chat_key: '101', session_id: 'tg:b:101', bot_id: 'b', update_id: 2, requestId: 'REQ-H2', history_command: 'orders', order_id_query: '' },
    },
    { GOOGLE_SHEETS_SPREADSHEET_ID: spreadsheetId },
  );
  assert.equal(oOut.publicText.includes('ORD-MINE'), true);
  assert.equal(oOut.publicText.includes('ORD-OTHER'), false);

  const sBare = run(
    telegram,
    'Formatear Historial Cliente',
    histData,
    {
      'Validar Poller y Chat Privado': { actor_key: '101', chat_key: '101', session_id: 'tg:b:101', bot_id: 'b', update_id: 3, requestId: 'REQ-H3', history_command: 'order_status', order_id_query: '' },
    },
    { GOOGLE_SHEETS_SPREADSHEET_ID: spreadsheetId },
  );
  assert.equal(sBare.publicText.includes('ORD-MINE'), true);
  assert.equal(sBare.publicText.includes('En preparación'), true);
  assert.equal(sBare.publicText.includes('Confirmado'), true);
  for (const forbidden of ['ORD-OTHER', 'EVT-SECRET', 'admin:service', 'OP-SECRET', 'actor_role']) {
    assert.equal(sBare.publicText.includes(forbidden), false);
  }

  const sExact = run(
    telegram,
    'Formatear Historial Cliente',
    histData,
    {
      'Validar Poller y Chat Privado': { actor_key: '101', chat_key: '101', session_id: 'tg:b:101', bot_id: 'b', update_id: 4, requestId: 'REQ-H4', history_command: 'order_status', order_id_query: 'ORD-MINE' },
    },
    { GOOGLE_SHEETS_SPREADSHEET_ID: spreadsheetId },
  );
  assert.equal(sExact.publicText.includes('ORD-MINE'), true);
  assert.equal(sExact.publicText.includes('En preparación'), true);

  const sCrossCustomer = run(
    telegram,
    'Formatear Historial Cliente',
    histData,
    {
      'Validar Poller y Chat Privado': { actor_key: '101', chat_key: '101', session_id: 'tg:b:101', bot_id: 'b', update_id: 5, requestId: 'REQ-H5', history_command: 'order_status', order_id_query: 'ORD-OTHER' },
    },
    { GOOGLE_SHEETS_SPREADSHEET_ID: spreadsheetId },
  );
  const sMissing = run(
    telegram,
    'Formatear Historial Cliente',
    histData,
    {
      'Validar Poller y Chat Privado': { actor_key: '101', chat_key: '101', session_id: 'tg:b:101', bot_id: 'b', update_id: 6, requestId: 'REQ-H6', history_command: 'order_status', order_id_query: 'ORD-NO-EXISTE' },
    },
    { GOOGLE_SHEETS_SPREADSHEET_ID: spreadsheetId },
  );
  assert.equal(sCrossCustomer.publicText, sMissing.publicText);
  assert.equal(sCrossCustomer.publicText.includes('ORD-OTHER'), false);
  assert.equal(qOut.public_quote_pdf, null);
  assert.equal(oOut.public_quote_pdf, null);
  assert.equal(sBare.public_quote_pdf, null);
  assert.equal(sExact.public_quote_pdf, null);
  assert.equal(sCrossCustomer.public_quote_pdf, null);
});

const PUBLIC_PDF_TOP_KEYS = ['chat_id', 'filename', 'caption', 'quote', 'lines'];
const PUBLIC_PDF_QUOTE_KEYS = [
  'quote_id',
  'status',
  'created_at',
  'business_date',
  'valid_until',
  'currency_code',
  'sale_total',
  'tax_treatment',
  'public_terms',
  'estimated_delivery',
  'source',
];
const PUBLIC_PDF_LINE_KEYS = [
  'product_id',
  'product_name',
  'quantity',
  'sale_unit_price',
  'sale_currency',
  'subtotal',
  'lead_days',
  'source',
];
const FORBIDDEN_PRIVATE_PDF_KEYS = [
  'supplier_id',
  'offer_id',
  'unit_cost',
  'source_unit_cost',
  'internal_unit_cost_cop',
  'internal_cost_total',
  'estimated_profit',
  'estimated_margin',
  'budget',
  'trm_pair',
  'trm_value',
  'trm_valid_from',
  'trm_valid_to',
  'trm_retrieved_at',
  'trm_source',
  'customer_id',
  'source_record_id',
  'notes',
  'session_id',
  'request_id',
  'proposal_id',
  'snapshot_hash',
  'operation_id',
];

const assertStrictPublicPdfContract = (pdf, expectedChatId, expectedQuoteId, forbiddenValues = []) => {
  assert.ok(pdf && typeof pdf === 'object' && !Array.isArray(pdf));
  assert.deepEqual(Object.keys(pdf).sort(), [...PUBLIC_PDF_TOP_KEYS].sort());
  assert.equal(pdf.chat_id, expectedChatId);
  assert.equal(pdf.filename, `cotizacion-${expectedQuoteId}.pdf`);
  assert.equal(pdf.caption, `Cotizacion publica ${expectedQuoteId} (sin datos internos).`);
  assert.deepEqual(Object.keys(pdf.quote).sort(), [...PUBLIC_PDF_QUOTE_KEYS].sort());
  assert.equal(pdf.quote.quote_id, expectedQuoteId);
  assert.equal(typeof pdf.quote.status, 'string');
  assert.equal(typeof pdf.quote.currency_code, 'string');
  assert.equal(typeof pdf.quote.sale_total, 'string');
  assert.ok(Array.isArray(pdf.lines) && pdf.lines.length >= 1);
  for (const line of pdf.lines) {
    assert.deepEqual(Object.keys(line).sort(), [...PUBLIC_PDF_LINE_KEYS].sort());
    assert.equal(typeof line.product_id, 'string');
    assert.equal(typeof line.product_name, 'string');
    assert.equal(Number.isSafeInteger(line.quantity) && line.quantity >= 1, true);
    assert.equal(typeof line.sale_unit_price, 'string');
    assert.equal(typeof line.sale_currency, 'string');
    assert.equal(typeof line.subtotal, 'string');
    assert.equal(Number.isSafeInteger(line.lead_days) && line.lead_days >= 0, true);
  }
  const serialized = JSON.stringify(pdf);
  for (const key of FORBIDDEN_PRIVATE_PDF_KEYS) {
    assert.equal(serialized.includes(`"${key}"`), false, `forbidden key leaked: ${key}`);
  }
  for (const secretVal of forbiddenValues) {
    assert.equal(serialized.includes(secretVal), false, `forbidden value leaked: ${secretVal}`);
  }
};

test('Telegram /pdf command parsing, Sheets URL tabs, and strict public_quote_pdf projection', () => {
  const pdfBare = run(
    telegram,
    'Validar Poller y Chat Privado',
    {
      headers: { 'x-telegram-internal-token': 'tg-secret' },
      body: {
        bot_id: 'pymebot',
        update: { update_id: 601, message: { text: '/pdf', chat: { id: 101, type: 'private' }, from: { id: 101, first_name: 'Uno' } } },
      },
    },
    {},
    { TELEGRAM_INTERNAL_TOKEN: 'tg-secret' },
  );
  assert.equal(pdfBare.history_command, 'quote_pdf');
  assert.equal(pdfBare.quote_id_query, '');

  const pdfExactCmd = run(
    telegram,
    'Validar Poller y Chat Privado',
    {
      headers: { 'x-telegram-internal-token': 'tg-secret' },
      body: {
        bot_id: 'pymebot',
        update: { update_id: 602, message: { text: '/pdf QUO-MINE-2', chat: { id: 101, type: 'private' }, from: { id: 101, first_name: 'Uno' } } },
      },
    },
    {},
    { TELEGRAM_INTERNAL_TOKEN: 'tg-secret' },
  );
  assert.equal(pdfExactCmd.history_command, 'quote_pdf');
  assert.equal(pdfExactCmd.quote_id_query, 'QUO-MINE-2');

  const pdfBadCmd = run(
    telegram,
    'Validar Poller y Chat Privado',
    {
      headers: { 'x-telegram-internal-token': 'tg-secret' },
      body: {
        bot_id: 'pymebot',
        update: { update_id: 603, message: { text: '/pdf <script>alert(1)</script>', chat: { id: 101, type: 'private' }, from: { id: 101, first_name: 'Uno' } } },
      },
    },
    {},
    { TELEGRAM_INTERNAL_TOKEN: 'tg-secret' },
  );
  assert.equal(pdfBadCmd.history_command, 'quote_pdf');
  assert.equal(pdfBadCmd.quote_id_query, '__INVALID__');

  const historyUrlExpr = node(telegram, 'Leer Historial Cliente Sheets').parameters.url;
  const historyUrl = new URL(new Function('$env', `return (${historyUrlExpr.slice(3, -2)})`)({ GOOGLE_SHEETS_SPREADSHEET_ID: spreadsheetId }));
  assert.deepEqual(historyUrl.searchParams.getAll('ranges'), [
    'Customers!A:ZZ',
    'Quotes!A:ZZ',
    'QuoteDetails!A:ZZ',
    'Products!A:ZZ',
    'Orders!A:ZZ',
    'OrderStatusHistory!A:ZZ',
  ]);

  const pdfHeaders = {
    ...header,
    Products: 'product_id sku nombre_espanol categoria subcategoria status',
  };
  const pdfData = grid({
    Customers: [
      { customer_id: 'CUS-101', telegram_user_id: '101', telegram_chat_id: '101', display_name: 'Uno', registered_at: '2026-11-29T00:00:00Z', status: 'active' },
      { customer_id: 'CUS-202', telegram_user_id: '202', telegram_chat_id: '202', display_name: 'Dos', registered_at: '2026-11-29T00:00:00Z', status: 'active' },
    ],
    Products: [
      { product_id: 'AW-749', sku: 'BK-R93R-62', nombre_espanol: 'Road-150 Red, 62', categoria: 'Bicicletas', subcategoria: 'Road Bikes', status: 'historical' },
      { product_id: 'AW-751', sku: 'BK-R93R-48', nombre_espanol: 'Road-150 Red, 48', categoria: 'Bicicletas', subcategoria: 'Road Bikes', status: 'historical' },
    ],
    Quotes: [
      {
        quote_id: 'QUO-MINE-1',
        customer_id: 'CUS-101',
        session_id: 'tg:b:101',
        request_id: 'REQ-Q1',
        proposal_id: 'PROP-Q1',
        version: 1,
        snapshot_hash: 'h1',
        created_at: '2026-11-29T10:00:00Z',
        status: 'accepted',
        budget: '5000000',
        currency_code: 'COP',
        internal_cost_total: '3735000',
        sale_total: '4668750',
        estimated_profit: '933750',
        estimated_margin: '0.2000',
        trm_pair: 'USD/COP',
        trm_value: '3630.89',
        trm_valid_from: '2026-11-29',
        trm_valid_to: '2026-11-30',
        trm_retrieved_at: '2026-11-29T09:50:00Z',
        trm_source: 'https://www.datos.gov.co/resource/32sa-8pi3.json',
        business_date: '2026-11-29',
        valid_until: '2026-11-29T11:00:00Z',
        tax_treatment: 'before_tax',
        notes: 'INTERNAL-SECRET-NOTE-1',
        operation_id: 'OP-MINE-1',
      },
      {
        quote_id: 'QUO-MINE-2',
        customer_id: 'CUS-101',
        created_at: '2026-11-30T10:00:00Z',
        status: 'accepted',
        budget: '2500000',
        currency_code: 'COP',
        internal_cost_total: '1200000',
        sale_total: '1600000',
        estimated_profit: '400000',
        estimated_margin: '0.2500',
        business_date: '2026-11-30',
        valid_until: '2026-11-30T11:00:00Z',
        tax_treatment: 'before_tax',
        notes: 'INTERNAL-SECRET-NOTE-2',
        operation_id: 'OP-MINE-2',
      },
      {
        quote_id: 'QUO-OTHER',
        customer_id: 'CUS-202',
        created_at: '2026-12-01T10:00:00Z',
        status: 'accepted',
        currency_code: 'COP',
        internal_cost_total: '7000000',
        sale_total: '9999999',
        estimated_profit: '2999999',
        estimated_margin: '0.3000',
        business_date: '2026-12-01',
        valid_until: '2026-12-01T11:00:00Z',
        tax_treatment: 'before_tax',
        operation_id: 'OP-OTHER-1',
      },
    ],
    QuoteDetails: [
      {
        quote_id: 'QUO-MINE-1',
        line_id: 'OP-MINE-1:1',
        product_id: 'AW-749',
        supplier_id: 'SUP-PRIV-1',
        offer_id: 'OFF-PRIV-1',
        quantity: 2,
        source_unit_cost: '500',
        source_currency: 'USD',
        internal_unit_cost_cop: '1850000',
        sale_unit_price: '2334375',
        sale_currency: 'COP',
        subtotal: '4668750',
        lead_days: 3,
        source: 'synthetic_demo',
        source_record_id: 'REC-PRIV-1',
        operation_id: 'OP-MINE-1',
      },
      {
        quote_id: 'QUO-MINE-2',
        line_id: 'OP-MINE-2:1',
        product_id: 'AW-751',
        supplier_id: 'SUP-PRIV-2',
        offer_id: 'OFF-PRIV-2',
        quantity: 1,
        source_unit_cost: '1165000',
        source_currency: 'COP',
        internal_unit_cost_cop: '1165000',
        sale_unit_price: '1600000',
        sale_currency: 'COP',
        subtotal: '1600000',
        lead_days: 4,
        source: 'synthetic_demo',
        source_record_id: 'REC-PRIV-2',
        operation_id: 'OP-MINE-2',
      },
      {
        quote_id: 'QUO-OTHER',
        line_id: 'OP-OTHER-1:1',
        product_id: 'AW-749',
        supplier_id: 'SUP-OTHER',
        offer_id: 'OFF-OTHER',
        quantity: 3,
        source_unit_cost: '2000000',
        source_currency: 'COP',
        internal_unit_cost_cop: '2000000',
        sale_unit_price: '3333333',
        sale_currency: 'COP',
        subtotal: '9999999',
        lead_days: 2,
        source: 'business_sheet',
        operation_id: 'OP-OTHER-1',
      },
    ],
    Orders: [
      { order_id: 'ORD-MINE-1', quote_id: 'QUO-MINE-1', customer_id: 'CUS-101', status: 'preparing', total: '4668750', estimated_delivery: '2026-12-02', created_at: '2026-11-29T10:05:00Z' },
    ],
  }, pdfHeaders);

  const forbiddenSecrets = [
    'SUP-PRIV-1', 'SUP-PRIV-2', 'OFF-PRIV-1', 'OFF-PRIV-2', '3735000', '933750', '0.2000',
    '3630.89', '1850000', '1165000', '1200000', '400000', '0.2500', '5000000', '2500000',
    'INTERNAL-SECRET-NOTE-1', 'INTERNAL-SECRET-NOTE-2', 'REC-PRIV-1', 'REC-PRIV-2', 'CUS-101',
    'QUO-OTHER', 'OP-MINE-1', 'OP-MINE-2',
  ];

  const latestPdf = run(
    telegram,
    'Formatear Historial Cliente',
    pdfData,
    {
      'Validar Poller y Chat Privado': { actor_key: '101', chat_key: '101', session_id: 'tg:b:101', bot_id: 'b', update_id: 610, requestId: 'REQ-PDF-1', history_command: 'quote_pdf', quote_id_query: '' },
    },
    { GOOGLE_SHEETS_SPREADSHEET_ID: spreadsheetId },
  );
  assertStrictPublicPdfContract(latestPdf.public_quote_pdf, '101', 'QUO-MINE-2', forbiddenSecrets);
  assert.equal(latestPdf.public_quote_pdf.lines[0].product_name, 'Road-150 Red, 48');
  assert.equal(latestPdf.public_quote_pdf.quote.source, 'synthetic_demo');

  const exactPdf = run(
    telegram,
    'Formatear Historial Cliente',
    pdfData,
    {
      'Validar Poller y Chat Privado': { actor_key: '101', chat_key: '101', session_id: 'tg:b:101', bot_id: 'b', update_id: 611, requestId: 'REQ-PDF-2', history_command: 'quote_pdf', quote_id_query: 'QUO-MINE-1' },
    },
    { GOOGLE_SHEETS_SPREADSHEET_ID: spreadsheetId },
  );
  assertStrictPublicPdfContract(exactPdf.public_quote_pdf, '101', 'QUO-MINE-1', forbiddenSecrets);
  assert.equal(exactPdf.public_quote_pdf.lines[0].product_name, 'Road-150 Red, 62');
  assert.equal(exactPdf.public_quote_pdf.lines[0].quantity, 2);
  assert.equal(exactPdf.public_quote_pdf.quote.estimated_delivery, '2026-12-02');

  const prepPdf = run(telegram, 'Preparar Salida Chat', exactPdf);
  const ingressPdfResp = JSON.parse(expression(
    node(telegram, 'Responder Ingreso Telegram').parameters.responseBody,
    {},
    { 'Preparar Salida Chat': prepPdf },
  ));
  assert.equal(ingressPdfResp.status, 'processed');
  assert.equal(ingressPdfResp.requestId, 'REQ-PDF-2');
  assert.deepEqual(ingressPdfResp.public_quote_pdf, exactPdf.public_quote_pdf);

  const prepNoPdf = run(telegram, 'Preparar Salida Chat', { requestId: 'REQ-CHAT-1', publicText: 'Hola' });
  const ingressNoPdfResp = JSON.parse(expression(
    node(telegram, 'Responder Ingreso Telegram').parameters.responseBody,
    {},
    { 'Preparar Salida Chat': prepNoPdf },
  ));
  assert.deepEqual(ingressNoPdfResp, { status: 'processed', requestId: 'REQ-CHAT-1', public_quote_pdf: null });

  const pdfCross = run(
    telegram,
    'Formatear Historial Cliente',
    pdfData,
    {
      'Validar Poller y Chat Privado': { actor_key: '101', chat_key: '101', session_id: 'tg:b:101', bot_id: 'b', update_id: 612, requestId: 'REQ-PDF-3', history_command: 'quote_pdf', quote_id_query: 'QUO-OTHER' },
    },
    { GOOGLE_SHEETS_SPREADSHEET_ID: spreadsheetId },
  );
  const pdfMissing = run(
    telegram,
    'Formatear Historial Cliente',
    pdfData,
    {
      'Validar Poller y Chat Privado': { actor_key: '101', chat_key: '101', session_id: 'tg:b:101', bot_id: 'b', update_id: 613, requestId: 'REQ-PDF-4', history_command: 'quote_pdf', quote_id_query: 'QUO-NO-EXISTE' },
    },
    { GOOGLE_SHEETS_SPREADSHEET_ID: spreadsheetId },
  );
  assert.equal(pdfCross.public_quote_pdf, null);
  assert.equal(pdfMissing.public_quote_pdf, null);
  assert.equal(pdfCross.publicText, pdfMissing.publicText);
  assert.equal(pdfCross.publicText.includes('QUO-OTHER'), false);
});

test('Telegram confirmation emits public_quote_pdf only for successful quote callbacks and never leaks private fields', () => {
  const req = { actor_key: '101', chat_key: '101', session_id: 'tg:test:101', bot_id: 'test-bot', update_id: 701, requestId: 'REQ-CB-1' };
  const richSnapshot = {
    customer_id: 'CUS-101',
    currency_code: 'COP',
    sale_total: '990000',
    budget: '2000000',
    internal_cost_total: '726178',
    estimated_profit: '263822',
    estimated_margin: '0.2665',
    trm_pair: 'USD/COP',
    trm_value: '3630.89',
    trm_valid_from: '2026-11-28',
    trm_valid_to: '2099-12-31',
    trm_retrieved_at: '2026-11-28T16:15:00Z',
    trm_source: 'https://www.datos.gov.co/resource/32sa-8pi3.json',
    business_date: '2026-11-28',
    valid_until: '2099-12-31T00:00:00Z',
    tax_treatment: 'before_tax',
    estimated_delivery: '2026-12-03',
    notes: 'Oferta sintetica de demostracion (synthetic_demo).',
    lines: [
      {
        product_id: 'AW-751',
        supplier_id: 'SUP-DEMO-01',
        offer_id: 'OFF-DEMO-004',
        quantity: 2,
        source_unit_cost: '100',
        source_currency: 'USD',
        internal_unit_cost_cop: '363089',
        sale_unit_price: '495000',
        sale_currency: 'COP',
        subtotal: '990000',
        lead_days: 5,
        source: 'synthetic_demo',
        source_record_id: 'REC-SECRET-9',
      },
    ],
  };

  const quoteConfirm = run(
    telegram,
    'Formatear Confirmación Pública',
    { operation_id: quoteOp, status: 'succeeded' },
    {
      'Validar Poller y Chat Privado': req,
      'Reservar Operación Comercial': {
        operation_id: quoteOp,
        action: 'quote',
        snapshot_json: richSnapshot,
        created_at: '2026-11-28T16:20:00Z',
      },
    },
  );
  assert.equal(quoteConfirm.confirmed, true);
  assertStrictPublicPdfContract(
    quoteConfirm.public_quote_pdf,
    '101',
    `QUO-${quoteOp}`,
    ['CUS-101', '726178', '263822', '0.2665', '3630.89', '2000000', 'SUP-DEMO-01', 'OFF-DEMO-004', '363089', 'REC-SECRET-9'],
  );
  assert.equal(quoteConfirm.public_quote_pdf.quote.created_at, '2026-11-28T16:20:00Z');
  assert.equal(quoteConfirm.public_quote_pdf.quote.source, 'synthetic_demo');

  const cbRespQuote = JSON.parse(expression(
    node(telegram, 'Responder Callback Procesado').parameters.responseBody,
    {},
    {
      'Validar Poller y Chat Privado': req,
      'Formatear Confirmación Pública': quoteConfirm,
    },
  ));
  assert.equal(cbRespQuote.status, 'callback_confirmed');
  assert.equal(cbRespQuote.requestId, 'REQ-CB-1');
  assert.deepEqual(cbRespQuote.public_quote_pdf, quoteConfirm.public_quote_pdf);

  const orderConfirm = run(
    telegram,
    'Formatear Confirmación Pública',
    { operation_id: orderOp, status: 'succeeded' },
    {
      'Validar Poller y Chat Privado': { ...req, requestId: 'REQ-CB-2' },
      'Reservar Operación Comercial': {
        operation_id: orderOp,
        action: 'order',
        snapshot_json: { ...richSnapshot, quote_id: `QUO-${quoteOp}` },
      },
    },
  );
  assert.equal(orderConfirm.confirmed, true);
  assert.equal(orderConfirm.public_quote_pdf, null);

  const cbRespOrder = JSON.parse(expression(
    node(telegram, 'Responder Callback Procesado').parameters.responseBody,
    {},
    {
      'Validar Poller y Chat Privado': { ...req, requestId: 'REQ-CB-2' },
      'Formatear Confirmación Pública': orderConfirm,
    },
  ));
  assert.deepEqual(cbRespOrder, {
    status: 'callback_confirmed',
    requestId: 'REQ-CB-2',
    public_quote_pdf: null,
  });

  const failedConfirm = run(
    telegram,
    'Formatear Confirmación Pública',
    { operation_id: quoteOp, status: 'uncertain' },
    {
      'Validar Poller y Chat Privado': { ...req, requestId: 'REQ-CB-3' },
      'Reservar Operación Comercial': {
        operation_id: quoteOp,
        action: 'quote',
        snapshot_json: richSnapshot,
      },
    },
  );
  assert.equal(failedConfirm.confirmed, false);
  assert.equal(failedConfirm.public_quote_pdf, null);
});

test('Construir Propuesta Determinista snapshot_json chains cleanly into sheets-writer.json and Formatear Confirmación Pública', () => {
  const todayBogota = new Intl.DateTimeFormat('sv-SE', { timeZone: 'America/Bogota' }).format(new Date());
  const propHeaders = {
    ...header,
    Products: 'product_id sku nombre_espanol categoria subcategoria status',
    CommercialPolicies: 'policy_id min_margin logistics_cost tax_treatment quote_validity_minutes ranking_weights_json valid_from valid_to',
  };
  const chainRows = {
    Customers: [{ customer_id: 'CUS-101', telegram_user_id: '101', telegram_chat_id: '101', display_name: 'Cliente 1', registered_at: '2026-01-01T00:00:00Z', status: 'active' }],
    Products: [
      { product_id: 'AW-749', sku: 'BK-R93R-62', nombre_espanol: 'Road-150 Red, 62', categoria: 'Bicicletas', subcategoria: 'Road Bikes', status: 'historical' },
    ],
    Suppliers: [{ supplier_id: 'SUP-DEMO-01', nombre: 'Proveedor Demo', pais: 'CO', currency_code: 'COP', status: 'active', source: 'synthetic_demo' }],
    SupplierOffers: [
      {
        offer_id: 'OFF-DEMO-001',
        supplier_id: 'SUP-DEMO-01',
        product_id: 'AW-749',
        unit_cost: '1850000',
        source_currency: 'COP',
        offer_status: 'active',
        min_qty: 1,
        max_qty: 20,
        lead_days: 3,
        warranty_months: 12,
        availability: 15,
        availability_source: 'synthetic_demo',
        reference_date: todayBogota,
        valid_from: '2026-01-01',
        valid_to: '2028-12-31',
        source: 'synthetic_demo',
      },
    ],
    CommercialPolicies: [
      {
        policy_id: 'POL-DEMO-01',
        min_margin: '0.20',
        logistics_cost: '35000',
        tax_treatment: 'before_tax',
        quote_validity_minutes: '60',
        ranking_weights_json: '{"price":0.5,"lead_days":0.3,"warranty":0.2}',
        valid_from: '2026-01-01T00:00:00Z',
        valid_to: '2028-12-31T23:59:59Z',
      },
    ],
  };
  const ctx = {
    chat_key: '101',
    actor_key: '101',
    session_id: 'tg:test:101',
    bot_id: 'test-bot',
    update_id: 901,
    requestId: 'REQ-CHAIN-1',
    publicText: '',
    has_quote_request: true,
    quote_request: { product_id: 'AW-749', quantity: 2, budget_cop: '10000000', max_lead_days: null },
    has_quote_proposal: false,
    proposal_id: '',
    callback_token: '',
    token_hash: '',
    source_hash: '',
    expires_at: '',
    snapshot_json: '',
  };

  const propOut = run(
    telegram,
    'Construir Propuesta Determinista',
    {},
    {
      'Aplicar Allowlist Salida Pública': ctx,
      'Leer Datos Comerciales Propuesta': grid(chainRows, propHeaders),
    },
    { GOOGLE_SHEETS_SPREADSHEET_ID: spreadsheetId },
  );
  assert.equal(propOut.has_quote_proposal, true);
  const parsedSnap = JSON.parse(propOut.snapshot_json);

  // 1. Real snapshot_json passes sheets-writer.json without error and builds Quotes/QuoteDetails/Audit rows
  const writerBuilt = build(
    claim({
      operation_id: quoteOp,
      target_id: propOut.proposal_id,
      payload_hash: propOut.source_hash,
      intent_json: { version: 1, request_id: 'REQ-CHAIN-1', session_id: 'tg:test:101', chat_key: '101', snapshot: parsedSnap },
    }),
    grid(chainRows, propHeaders),
  );
  assert.notEqual(writerBuilt.outcome, 'failed');
  assert.equal(writerBuilt.outcome, undefined);
  assert.deepEqual(writerBuilt.manifest.tabs, ['Quotes', 'QuoteDetails', 'Audit']);
  assert.equal(writerBuilt.manifest.rows.Quotes.values.length, 1);
  assert.equal(writerBuilt.manifest.rows.Quotes.values[0].quote_id, `QUO-${quoteOp}`);
  assert.equal(writerBuilt.manifest.rows.Quotes.values[0].sale_total, parsedSnap.sale_total);
  assert.equal(writerBuilt.manifest.rows.Quotes.values[0].operation_id, quoteOp);
  assert.equal(writerBuilt.manifest.rows.QuoteDetails.values.length, 1);
  assert.equal(writerBuilt.manifest.rows.QuoteDetails.values[0].product_id, 'AW-749');
  assert.equal(writerBuilt.manifest.rows.QuoteDetails.values[0].quantity, 2);
  assert.equal(writerBuilt.manifest.rows.QuoteDetails.values[0].operation_id, quoteOp);
  assert.equal(writerBuilt.manifest.rows.Audit.values.length, 1);
  assert.equal(writerBuilt.manifest.rows.Audit.values[0].operation_id, quoteOp);
  assert.equal(writerBuilt.manifest.rows.Audit.values[0].result, 'applied');
  assert.equal(wire(writerBuilt).length, 3);

  // 2. Same real snapshot_json chains into Formatear Confirmación Pública with public_terms, .pdf filename, and zero private fields
  const req = { actor_key: '101', chat_key: '101', session_id: 'tg:test:101', bot_id: 'test-bot', update_id: 902, requestId: 'REQ-CHAIN-CB' };
  const confirmOut = run(
    telegram,
    'Formatear Confirmación Pública',
    { operation_id: quoteOp, status: 'succeeded' },
    {
      'Validar Poller y Chat Privado': req,
      'Reservar Operación Comercial': {
        operation_id: quoteOp,
        action: 'quote',
        snapshot_json: propOut.snapshot_json,
        created_at: '2026-12-01T15:00:00Z',
      },
    },
  );
  assert.equal(confirmOut.confirmed, true);
  assertStrictPublicPdfContract(
    confirmOut.public_quote_pdf,
    '101',
    `QUO-${quoteOp}`,
    ['SUP-DEMO-01', 'OFF-DEMO-001', '1850000', 'CUS-101', parsedSnap.internal_cost_total, parsedSnap.estimated_profit, parsedSnap.estimated_margin, '10000000'],
  );
  assert.equal(confirmOut.public_quote_pdf.filename.endsWith('.pdf'), true);
  assert.equal(
    confirmOut.public_quote_pdf.quote.public_terms,
    'Esta cotizacion no reserva inventario. Sujeta a disponibilidad al confirmar pedido.',
  );
  assert.equal(confirmOut.public_quote_pdf.quote.source, 'synthetic_demo');
  assert.equal(confirmOut.public_quote_pdf.lines[0].product_id, 'AW-749');
  assert.equal(confirmOut.public_quote_pdf.lines[0].product_name, 'AW-749');
});
