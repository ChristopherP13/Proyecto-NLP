import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';

const workflow = JSON.parse(readFileSync(new URL('../../n8n/workflow.json', import.meta.url), 'utf8'));
const node = workflow.nodes.find((entry) => entry.name === 'Motor_Comercial_Determinista');
const execute = new Function('query', node.parameters.jsCode);
const base = {
  source_currency: 'COP', unit_cost: '100', quantity: 1, trm_value: null,
  logistics_cop: '0', other_costs_cop: '0', sale_price_before_tax_cop: '200',
  list_price_cop: null, min_margin: '0.2', budget_cop: null,
};
const calculate = (changes) => JSON.parse(execute(JSON.stringify({ ...base, ...changes })));

test('rounds an exact half peso despite binary floating point error', () => {
  const result = calculate({ unit_cost: '1.005', quantity: 100 });
  assert.equal(result.status, 'ok');
  assert.equal(result.costo_total_cop, '101');
});

test('converts USD using exact decimal TRM before rounding', () => {
  const result = calculate({ source_currency: 'USD', unit_cost: '0.125', quantity: 3, trm_value: '4000.04', business_date: '2026-11-27', trm_valid_from: '2026-11-26T00:00:00.000', trm_valid_to: '2026-11-27T00:00:00.000', logistics_cop: '0.485', other_costs_cop: '0' });
  assert.equal(result.status, 'ok');
  assert.equal(result.trm_applied, '4000.04');
  assert.equal(result.costo_adquisicion_cop, '1500');
  assert.equal(result.costo_total_cop, '1501');
});

for (const [business_date, trm_valid_from, trm_valid_to, status] of [
  ['2026-11-26', '2026-11-26T00:00:00.000', '2026-11-27T00:00:00.000', 'ok'],
  ['2026-11-25', '2026-11-26', '2026-11-27', 'insufficient_data'],
  [null, '2026-11-26', '2026-11-27', 'insufficient_data'],
  ['2026-11-27', null, '2026-11-27', 'insufficient_data'],
  ['2026-11-27', '2026-11-26', null, 'insufficient_data'],
  ['2026-02-30', '2026-02-01', '2026-03-01', 'insufficient_data'],
]) {
  test(`checks TRM date interval ${business_date}, ${trm_valid_from}, ${trm_valid_to}`, () => {
    assert.equal(calculate({ source_currency: 'USD', trm_value: '4000', business_date, trm_valid_from, trm_valid_to }).status, status);
  });
}

test('rejects USD TRM outside the quote business date', () => {
  const result = calculate({ source_currency: 'USD', trm_value: '4000', business_date: '2026-11-28', trm_valid_from: '2026-11-26T00:00:00.000', trm_valid_to: '2026-11-27T00:00:00.000' });
  assert.equal(result.status, 'insufficient_data');
  assert.equal(result.costo_total_cop, undefined);
});

test('computes commercial formulas and comparisons from COP values', () => {
  const result = calculate({ unit_cost: '80', quantity: 2, logistics_cop: '10', other_costs_cop: '30', sale_price_before_tax_cop: '300', list_price_cop: '400', budget_cop: '350', min_margin: '0.2' });
  assert.equal(result.status, 'ok');
  assert.equal(result.costo_total_cop, '200');
  assert.equal(result.precio_venta_sin_impuestos_cop, '300');
  assert.equal(result.utilidad_estimada_cop, '100');
  assert.equal(result.margen_estimado, 0.333333);
  assert.equal(result.precio_minimo_cop, '250');
  assert.equal(result.costo_maximo_cop, '280');
  assert.equal(result.descuento_maximo, 0.375);
  assert.equal(result.cumple_margen_minimo, true);
  assert.equal(result.cumple_presupuesto, true);
});

test('retains undefined ratios for zero sale or list price', () => {
  const result = calculate({ sale_price_before_tax_cop: '0', list_price_cop: '0' });
  assert.equal(result.margen_estimado, null);
  assert.equal(result.descuento_maximo, null);
  assert.equal(result.utilidad_estimada_cop, '-100');
});

for (const [field, value] of [
  ['unit_cost', undefined], ['unit_cost', null], ['unit_cost', '-1'], ['unit_cost', 'abc'], ['unit_cost', 1],
  ['logistics_cop', undefined], ['logistics_cop', '-1'], ['other_costs_cop', null], ['other_costs_cop', '-1'],
  ['sale_price_before_tax_cop', undefined], ['sale_price_before_tax_cop', '-1'], ['sale_price_before_tax_cop', 'NaN'],
  ['budget_cop', '-1'], ['budget_cop', ''], ['list_price_cop', '-1'], ['list_price_cop', 'Infinity'],
  ['min_margin', undefined], ['min_margin', '-0.1'], ['min_margin', '1'], ['min_margin', 'NaN'],
  ['quantity', 0], ['quantity', -1], ['quantity', 1.5], ['quantity', '2'],
  ['source_currency', 'EUR'], ['source_currency', null],
]) {
  test(`rejects invalid ${field}: ${String(value)}`, () => {
    const result = calculate({ [field]: value });
    assert.notEqual(result.status, 'ok');
    assert.equal(result.costo_total_cop, undefined);
  });
}

for (const trm of [undefined, null, '0', '-1', 'NaN', 4000]) {
  test(`rejects USD with invalid TRM: ${String(trm)}`, () => {
    const result = calculate({ source_currency: 'USD', trm_value: trm });
    assert.notEqual(result.status, 'ok');
    assert.equal(result.costo_total_cop, undefined);
  });
}
