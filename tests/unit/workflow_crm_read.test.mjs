import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';

const workflow = JSON.parse(readFileSync(new URL('../../n8n/workflows/admin-crm-read.json', import.meta.url), 'utf8'));
const code = (name) => workflow.nodes.find((node) => node.name === name).parameters.jsCode;
const validate = new Function('$json', '$env', '$execution', code('Validate Read Request'));
const body = { schemaVersion: '1.0', sessionId: 'session', resource: 'products', page: 1, pageSize: 10 };
const env = { PYME_N8N_SERVICE_TOKEN: 'test-token', GOOGLE_SHEETS_SPREADSHEET_ID: 'test-sheet' };
const run = (input = {}) => validate({ body, headers: { 'x-pyme-token': 'test-token' }, ...input }, env, { id: '123' })[0].json;

test('fails closed when configuration is blank', () => {
  for (const key of Object.keys(env)) {
    const result = validate({ body, headers: { 'x-pyme-token': 'test-token' } }, { ...env, [key]: '  ' }, { id: '123' })[0].json;
    assert.equal(result.httpStatus, 503);
  }
});

test('rejects absent or incorrect service token', () => {
  for (const headers of [{}, { 'x-pyme-token': 'incorrect' }]) {
    assert.equal(run({ headers }).httpStatus, 401);
  }
});

test('rejects invalid resources and pagination or oversized search', () => {
  for (const changes of [
    { resource: 'Customers' }, { resource: '__proto__' }, { page: 0 },
    { page: 1.5 }, { pageSize: 0 }, { pageSize: 101 }, { search: 'x'.repeat(201) },
  ]) {
    assert.equal(run({ body: { ...body, ...changes } }).httpStatus, 400);
  }
});

test('maps valid resources to fixed tabs regardless of supplied sheetName', () => {
  for (const [resource, sheetName] of Object.entries({ products: 'Products', suppliers: 'Suppliers', offers: 'SupplierOffers', inventory: 'Inventory', quotes: 'Quotes', quote_details: 'QuoteDetails', orders: 'Orders', order_details: 'OrderDetails', order_history: 'OrderStatusHistory', policies: 'CommercialPolicies', audit: 'Audit' })) {
    const result = run({ body: { ...body, resource, sheetName: 'Customers' } });
    assert.equal(result.httpStatus, 200);
    assert.equal(result.sheetName, sheetName);
  }
});

test('filters rows before paginating and preserves raw values', () => {
  const filter = new Function('$', '$input', code('Filter and Paginate'));
  const request = run({ body: { ...body, resource: 'offers', page: 2, pageSize: 1, search: 'bike', status: 'active' } });
  const rows = [{ name: 'Bike A', offer_status: 'active', unit_cost: 12 }, { name: 'Bike B', offer_status: 'inactive' }, { name: 'BIKE C', offer_status: 'active', unit_cost: 25 }];
  const result = filter(() => ({ first: () => ({ json: request }) }), { all: () => rows.map((json) => ({ json })) })[0].json;
  assert.equal(result.data.total, 2);
  assert.deepEqual(result.data.items, [rows[2]]);
  assert.equal(result.evidence[0].sheet, 'SupplierOffers');
});

test('returns empty page for an empty sheet', () => {
  const filter = new Function('$', '$input', code('Filter and Paginate'));
  const result = filter(() => ({ first: () => ({ json: run() }) }), { all: () => [{ json: {} }] })[0].json;
  assert.equal(result.data.total, 0);
  assert.deepEqual(result.data.items, []);
});
