import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { isIPv4 } from 'node:net';
import { setTimeout as delay } from 'node:timers/promises';

const { HAOS_LAB_ADMIN_USER: username, HAOS_LAB_ADMIN_PASSWORD: password } = process.env;
const [base, publicAddress, edgeIp, proxyIp] = process.argv.slice(2);
assert(username && password, 'Set the HAOS lab owner credentials in .env');
assert(isIPv4(edgeIp) && isIPv4(proxyIp), 'Supply the edge and trusted proxy IPv4 addresses');
const clientId = new URL('/', base).href;
const publicUrl = new URL('/', publicAddress);
assert.equal(publicUrl.protocol, 'https:');

async function request(path, { body, token } = {}) {
  const headers = {};
  if (token) headers.Authorization = `Bearer ${token}`;
  if (body && !(body instanceof URLSearchParams)) {
    headers['Content-Type'] = 'application/json';
    body = JSON.stringify(body);
  }
  const response = await fetch(new URL(path, clientId), {
    method: body ? 'POST' : 'GET', headers, body, signal: AbortSignal.timeout(8000),
  });
  if (path === '/api/onboarding' && response.status === 404) return [];
  assert(response.ok, `${path} returned HTTP ${response.status}`);
  if (body?.get?.('action') === 'revoke') return;
  return response.json();
}

async function access() {
  const steps = await request('/api/onboarding');
  const pending = new Set(steps.filter((step) => !step.done).map((step) => step.step));
  let code;
  if (pending.has('user')) {
    const owner = await request('/api/onboarding/users', {
      body: { name: 'Homelab', username, password, client_id: clientId, language: 'en' },
    });
    code = owner.auth_code;
  } else {
    const flow = await request('/auth/login_flow', {
      body: { client_id: clientId, redirect_uri: clientId, handler: ['homeassistant', null] },
    });
    const login = await request(`/auth/login_flow/${flow.flow_id}`, {
      body: { client_id: clientId, username, password },
    });
    code = login.result;
  }
  assert(code, 'Home Assistant did not return an authorization code');
  const tokens = await request('/auth/token', {
    body: new URLSearchParams({ grant_type: 'authorization_code', code, client_id: clientId }),
  });
  for (const step of ['core_config', 'analytics', 'integration']) {
    if (pending.has(step)) {
      await request(`/api/onboarding/${step}`, {
        body: step === 'integration' ? { client_id: clientId, redirect_uri: clientId } : {},
        token: tokens.access_token,
      });
    }
  }
  return tokens;
}

async function websocket(token) {
  const url = new URL('/api/websocket', clientId);
  url.protocol = 'ws:';
  const socket = new WebSocket(url);
  let id = 0;
  function receive(matches) {
    return new Promise((resolve, reject) => {
      const timeout = AbortSignal.timeout(8000);
      timeout.addEventListener('abort', () => reject(new Error('No response from Home Assistant WebSocket')));
      function onMessage(event) {
        const reply = JSON.parse(event.data);
        if (matches(reply)) {
          socket.removeEventListener('message', onMessage);
          resolve(reply);
        }
      }
      socket.addEventListener('message', onMessage, { signal: timeout });
    });
  }
  try {
    await receive((reply) => reply.type === 'auth_required');
    const auth = receive((reply) => ['auth_ok', 'auth_invalid'].includes(reply.type));
    socket.send(JSON.stringify({ type: 'auth', access_token: token }));
    assert.equal((await auth).type, 'auth_ok');
  } catch (error) {
    socket.close();
    throw error;
  }
  return {
    close: () => socket.close(),
    async call(type, fields = {}) {
      id += 1;
      const response = receive((reply) => reply.id === id);
      socket.send(JSON.stringify({ id, type, ...fields }));
      const reply = await response;
      assert(reply.success, `${type}: ${reply.error?.code}`);
      return reply.result;
    },
  };
}

const tokens = await access();
let connection;
let changed = false;
try {
  connection = await websocket(tokens.access_token);
  let core = await connection.call('get_config');
  for (let attempt = 0; attempt < 30 && core.state !== 'RUNNING'; attempt += 1) {
    await delay(2000);
    core = await connection.call('get_config');
  }
  assert.equal(core.state, 'RUNNING', 'Home Assistant did not finish starting');
  if (core.time_zone !== 'Europe/Kyiv') {
    await connection.call('config/core/update', { time_zone: 'Europe/Kyiv' });
    changed = true;
  }
  const config = await connection.call('http/config');
  const trustMatches = (settings) => settings?.use_x_forwarded_for &&
    settings.trusted_proxies?.length === 1 &&
    settings.trusted_proxies[0].replace(/\/32$/, '') === proxyIp;
  if (!trustMatches(config.stable) && (config.pending?.error || !trustMatches(config.pending))) {
    const { created_at, error, error_message, ...settings } = config.stable ?? config.default;
    await connection.call('http/config/configure', {
      config: { ...settings, use_x_forwarded_for: true, trusted_proxies: [proxyIp] },
    });
    changed = true;
  }
  connection.close();

  let proxied = false;
  for (let attempt = 0; attempt < 45 && !proxied; attempt += 1) {
    const probe = spawnSync('curl', [
      '--fail', '--silent', '--max-time', '4', '--noproxy', '*',
      '--resolve', `${publicUrl.hostname}:443:${edgeIp}`, '--header', '@-',
      new URL('/api/', publicUrl).href,
    ], { input: `Authorization: Bearer ${tokens.access_token}\n`, encoding: 'utf8' });
    proxied = probe.status === 0 && JSON.parse(probe.stdout).message === 'API running.';
    if (!proxied) await delay(2000);
  }
  assert(proxied, 'Home Assistant did not answer an authenticated request through trusted HTTPS');

  connection = await websocket(tokens.access_token);
  const verified = await connection.call('http/config');
  if (verified.active_config_type === 'pending' && trustMatches(verified.pending)) {
    await connection.call('http/config/promote');
    changed = true;
  } else {
    assert(trustMatches(verified.stable), 'Verified HTTPS but the requested trusted proxy did not take effect');
  }
  console.log(changed ? 'changed' : 'ok');
} finally {
  connection?.close();
  await request('/auth/token', { body: new URLSearchParams({ action: 'revoke', token: tokens.refresh_token }) });
}
