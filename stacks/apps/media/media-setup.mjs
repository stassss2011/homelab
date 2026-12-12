import { randomUUID } from 'node:crypto';
import { readFile, rename, rm, writeFile } from 'node:fs/promises';
import { setTimeout as delay } from 'node:timers/promises';

const jackettHost = 'http://jackett:9117/api/v2.0/indexers/all/results/torznab';
const jackettName = 'Local Jackett';

// JSON parse errors can include fragments of credentials in container logs.
function parseSettings(text, source) {
  try {
    return JSON.parse(text);
  } catch {
    throw new Error(`Invalid JSON from ${source}`);
  }
}

async function post(path, data) {
  const response = await fetch(`http://torrserver:8090${path}`, {
    method: 'POST',
    redirect: 'error',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data),
    signal: AbortSignal.timeout(5000),
  });
  if (!response.ok) throw new Error(`${path} returned HTTP ${response.status}`);
  return response.text();
}

async function connectJackett() {
  const config = parseSettings(await readFile('/jackett/Jackett/ServerConfig.json', 'utf8'), 'Jackett');
  const key = Object.entries(config).find(([name]) => name.toLowerCase() === 'apikey')?.[1];
  if (typeof key !== 'string' || !key) throw new Error('Jackett has not generated an API key');
  const test = parseSettings(await post('/torznab/test', { host: jackettHost, key }), 'Torznab');
  if (!test.success) throw new Error('TorrServer could not validate Jackett Torznab');
  return key;
}

let key;
for (let attempt = 0; attempt < 15; attempt += 1) {
  try {
    key = await connectJackett();
    break;
  } catch (error) {
    if (attempt === 14) throw error;
    await delay(2000);
  }
}

const settings = parseSettings(await post('/settings', { action: 'get' }), 'TorrServer');
const sources = settings.TorznabUrls ?? [];
const managed = sources.find((source) => source.Name === jackettName || source.Host === jackettHost);

if (!settings.EnableTorznabSearch || managed?.Host !== jackettHost || managed?.Key !== key) {
  const source = { Name: jackettName, CatType: 'all', Categories: '', ...managed, Host: jackettHost, Key: key };
  const updatedSources = managed ? sources.map((item) => (item === managed ? source : item)) : [...sources, source];
  await post('/settings', {
    action: 'set',
    sets: { ...settings, EnableTorznabSearch: true, TorznabUrls: updatedSources },
  });
  console.log('Configured TorrServer to search through Jackett.');
} else {
  console.log('TorrServer already uses Jackett.');
}

const homepageKey = '/run/homepage-jackett/key';
if (await readFile(homepageKey, 'utf8') !== key) {
  const temporaryKey = `${homepageKey}.${randomUUID()}`;
  try {
    await writeFile(temporaryKey, key, { mode: 0o600, flag: 'wx' });
    await rename(temporaryKey, homepageKey);
  } finally {
    await rm(temporaryKey, { force: true });
  }
}
