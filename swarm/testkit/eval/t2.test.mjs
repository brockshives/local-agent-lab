import test from 'node:test';
import assert from 'node:assert/strict';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

const { validateContact } = await import(pathToFileURL(path.join(process.env.TARGET, 'src/validate.js')).href);

const good = { name: 'Ada Lovelace', email: 'ada@example.com', phone: '', company: '', message: 'Please call me back.' };

test('example from the ticket', () => {
  const r = validateContact({ name: ' Ada  Lovelace ', email: 'ADA@Example.com', phone: '(402) 555-0134', message: 'Please call me back.' });
  assert.deepEqual(r, {
    valid: true,
    errors: {},
    data: { name: 'Ada Lovelace', email: 'ada@example.com', phone: '+14025550134', company: '', message: 'Please call me back.' },
  });
});

test('never throws on junk input', () => {
  for (const junk of [undefined, null, 42, 'text', []]) {
    const r = validateContact(junk);
    assert.equal(r.valid, false);
    assert.deepEqual(Object.keys(r.errors).sort(), ['email', 'message', 'name']);
    assert.deepEqual(r.data, { name: '', email: '', phone: '', company: '', message: '' });
  }
});

test('non-string fields are treated as empty', () => {
  const r = validateContact({ ...good, name: 12345, phone: 4025550134, company: null });
  assert.equal(r.valid, false);
  assert.deepEqual(Object.keys(r.errors), ['name']);
  assert.equal(r.data.phone, '');
  assert.equal(r.data.company, '');
});

test('name length limits', () => {
  assert.ok(validateContact({ ...good, name: 'A' }).errors.name);
  assert.equal(validateContact({ ...good, name: 'Al' }).valid, true);
  assert.equal(validateContact({ ...good, name: 'x'.repeat(80) }).valid, true);
  assert.ok(validateContact({ ...good, name: 'x'.repeat(81) }).errors.name);
});

test('valid emails', () => {
  for (const email of ['a@b.co', 'first.last@mail.example.org', ' Tech+ops@Sub.Domain.IO ']) {
    const r = validateContact({ ...good, email });
    assert.equal(r.valid, true, email);
    assert.equal(r.data.email, email.trim().toLowerCase());
  }
});

test('invalid emails', () => {
  for (const email of ['', 'a@b', 'a b@c.com', '@x.com', 'a@@b.com', 'a@b.c', 'a@.com', 'a@b..com', 'a@b.com.', 'a@b.c0m', 'plainaddress']) {
    const r = validateContact({ ...good, email });
    assert.ok(r.errors.email, `should reject: "${email}"`);
    assert.equal(r.valid, false);
  }
});

test('phone formats normalize to +1 and ten digits', () => {
  for (const phone of ['(402) 555-0134', '402-555-0134', '402.555.0134', '4025550134', '1-402-555-0134', '+1 402 555 0134', '+14025550134']) {
    const r = validateContact({ ...good, phone });
    assert.equal(r.valid, true, phone);
    assert.equal(r.data.phone, '+14025550134', phone);
  }
});

test('invalid phones', () => {
  for (const phone of ['555-0134', '(102) 555-0134', '402555013x', '402-555-01345', '+44 20 7946 0958', 'call me']) {
    const r = validateContact({ ...good, phone });
    assert.ok(r.errors.phone, `should reject: "${phone}"`);
  }
});

test('empty phone is fine', () => {
  const r = validateContact({ ...good, phone: '   ' });
  assert.equal(r.valid, true);
  assert.equal(r.data.phone, '');
});

test('company and message limits', () => {
  assert.equal(validateContact({ ...good, company: 'c'.repeat(100) }).valid, true);
  assert.ok(validateContact({ ...good, company: 'c'.repeat(101) }).errors.company);
  assert.ok(validateContact({ ...good, message: ' too short ' }).errors.message);
  assert.equal(validateContact({ ...good, message: '1234567890' }).valid, true);
  assert.equal(validateContact({ ...good, message: 'm'.repeat(2000) }).valid, true);
  assert.ok(validateContact({ ...good, message: 'm'.repeat(2001) }).errors.message);
});

test('errors only lists invalid fields and data keeps trimmed input', () => {
  const r = validateContact({ name: '  Bo  ', email: ' NOPE ', phone: ' 12 ', company: ' Acme ', message: ' hi ' });
  assert.deepEqual(Object.keys(r.errors).sort(), ['email', 'message', 'phone']);
  assert.deepEqual(r.data, { name: 'Bo', email: 'nope', phone: '12', company: 'Acme', message: 'hi' });
  for (const msg of Object.values(r.errors)) assert.equal(typeof msg, 'string');
});
