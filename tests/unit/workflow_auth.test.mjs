import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';

const workflows = [
  ['../../n8n/workflow.json', 'Validar Auth y Contrato Chat', 'PYME_N8N_SERVICE_TOKEN', 'x-pyme-token', { sessionId: 'test-session', chatInput: 'hello' }, 'INVALID_SESSION_ID'],
  ['../../n8n/workflow.json', 'Validar Solicitud Escritura', 'PYME_N8N_SERVICE_TOKEN', 'x-pyme-token', { mode: 'preview', admin_session: 'test-session', action: 'upsert_supplier', target_id: 'test-id', target_version: 1, payload: { nombre: 'Proveedor de prueba', status: 'active' } }, 'INVALID_WRITE_REQUEST'],
  ['../../n8n/workflows/telegram-customer.json', 'Validar Poller y Chat Privado', 'TELEGRAM_INTERNAL_TOKEN', 'x-telegram-internal-token', { bot_id: 'test-bot', update: { update_id: 1, message: { chat: { id: 1, type: 'private' }, from: { id: 2 }, text: 'hello' } } }, 'INVALID_UPDATE'],
];

for (const [path, name, envName, header, body, invalidCode] of workflows) {
  const workflow = JSON.parse(readFileSync(new URL(path, import.meta.url), 'utf8'));
  const node = workflow.nodes.find((entry) => entry.name === name);
  const execute = new Function('$input', '$env', node.parameters.jsCode);

  for (const secret of [undefined, '', '  ']) {
    test(`${name}: missing configuration returns 503`, () => {
      const [result] = execute({ first: () => ({ json: { headers: { [header]: 'presented-test-token' }, body: {} } }) }, { [envName]: secret });
      assert.equal(result.json.httpStatus, 503);
      assert.equal(result.json.valid, false);
      assert.equal(JSON.stringify(result.json).includes('presented-test-token'), false);
    });
  }

  for (const token of [undefined, '', 'wrong-test-token']) {
    test(`${name}: missing or incorrect header returns 401`, () => {
      const headers = token === undefined ? {} : { [header]: token };
      const [result] = execute({ first: () => ({ json: { headers, body } }) }, { [envName]: 'expected-test-token' });
      assert.equal(result.json.httpStatus, 401);
      assert.equal(result.json.valid, false);
      assert.equal(JSON.stringify(result.json).includes('expected-test-token'), false);
      assert.equal(JSON.stringify(result.json).includes('wrong-test-token'), false);
    });
  }

  test(`${name}: valid token accepts a valid request`, () => {
    const [result] = execute({ first: () => ({ json: { headers: { [header]: 'expected-test-token' }, body } }) }, { [envName]: 'expected-test-token' });
    assert.equal(result.json.httpStatus, 200);
    assert.equal(result.json.valid, true);
  });

  test(`${name}: valid token still validates the request`, () => {
    const [result] = execute({ first: () => ({ json: { headers: { [header]: 'expected-test-token' }, body: {} } }) }, { [envName]: 'expected-test-token' });
    assert.equal(result.json.httpStatus, 400);
    assert.equal(result.json.errorCode, invalidCode);
  });

  if (name === 'Validar Poller y Chat Privado') {
    test(`${name}: valid token rejects a non-private chat`, () => {
      const groupBody = { ...body, update: { ...body.update, message: { ...body.update.message, chat: { id: 1, type: 'group' } } } };
      const [result] = execute({ first: () => ({ json: { headers: { [header]: 'expected-test-token' }, body: groupBody } }) }, { [envName]: 'expected-test-token' });
      assert.equal(result.json.httpStatus, 403);
      assert.equal(result.json.errorCode, 'PRIVATE_CHAT_ONLY');
    });

    test(`${name}: preserves COP numeric budgets while redacting Telegram user and chat IDs`, () => {
      const idBody = {
        bot_id: '555000111',
        update: {
          update_id: 2,
          message: {
            chat: { id: 888000222, type: 'private' },
            from: { id: 777000333 },
            text: 'Presupuesto 10000000 COP y 3000000; mi id es 777000333 y chat 888000222 y bot 555000111',
          },
        },
      };
      const [result] = execute({ first: () => ({ json: { headers: { [header]: 'expected-test-token' }, body: idBody } }) }, { [envName]: 'expected-test-token' });
      assert.equal(result.json.valid, true);
      assert.equal(result.json.prompt_text.includes('10000000'), true);
      assert.equal(result.json.prompt_text.includes('3000000'), true);
      assert.equal(result.json.prompt_text.includes('777000333'), false);
      assert.equal(result.json.prompt_text.includes('888000222'), false);
      assert.equal(result.json.prompt_text.includes('555000111'), false);
      assert.equal(result.json.prompt_text.includes('[id-oculto]'), true);
    });
  }
}
