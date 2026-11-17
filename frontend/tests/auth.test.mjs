import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';
import vm from 'node:vm';
import { NextRequest, NextResponse } from 'next/server.js';
import ts from 'typescript';

const directory = path.dirname(fileURLToPath(import.meta.url));

function loadModule(file, dependencies, globals = {}) {
  const source = fs.readFileSync(path.join(directory, '..', file), 'utf8');
  const { outputText } = ts.transpileModule(source, {
    compilerOptions: { module: ts.ModuleKind.CommonJS },
  });
  const exports = {};
  vm.runInNewContext(outputText, {
    exports,
    require(name) {
      assert.ok(name in dependencies, `Unexpected dependency: ${name}`);
      return dependencies[name];
    },
    ...globals,
  });
  return exports;
}

function loadAuth(fetch, token = 'session-token') {
  return loadModule(
    'lib/auth.ts',
    {
      'server-only': {},
      'next/headers': {
        cookies: async () => ({
          get: () => (token ? { value: token } : undefined),
        }),
      },
      react: { cache: (fn) => fn },
    },
    { fetch, process: { env: { API_URL: 'https://api.example.com' } } }
  );
}

test('missing session does not call the API', async () => {
  const { getCurrentUser } = loadAuth(
    () => assert.fail('Unexpected fetch'),
    null
  );
  assert.equal(await getCurrentUser(), null);
});

test('valid session forwards the cookie and returns the user', async () => {
  const user = { id: 'user-id', permissions: ['profile:read'] };
  const { getCurrentUser } = loadAuth(async (url, options) => {
    assert.equal(url, 'https://api.example.com/auth/me');
    assert.equal(options.headers.cookie, 'access_token=session-token');
    assert.equal(options.cache, 'no-store');
    return Response.json(user);
  });
  assert.deepEqual(await getCurrentUser(), user);
});

test('only an unauthorized response invalidates the session', async () => {
  const { getCurrentUser } = loadAuth(
    async () => new Response(null, { status: 401 })
  );
  assert.equal(await getCurrentUser(), null);
});

for (const status of [403, 429, 500, 502, 503]) {
  test(`HTTP ${status} is surfaced instead of expiring the session`, async () => {
    const { getCurrentUser } = loadAuth(
      async () => new Response(null, { status })
    );
    await assert.rejects(getCurrentUser, new RegExp(String(status)));
  });
}

test('network failure is surfaced instead of expiring the session', async () => {
  const failure = new TypeError('fetch failed');
  const { getCurrentUser } = loadAuth(async () => {
    throw failure;
  });
  await assert.rejects(getCurrentUser, (error) => error === failure);
});

function loadProxy(validSession) {
  let verifications = 0;
  const { proxy } = loadModule(
    'proxy.ts',
    {
      jose: {
        jwtVerify: async () => {
          verifications++;
          if (!validSession) throw new Error('Invalid JWT');
        },
      },
      'next/server': { NextResponse },
    },
    {
      process: { env: { JWT_SECRET_KEY: 'test-secret' } },
      TextEncoder,
      URL,
      console,
    }
  );
  return { proxy, verifications: () => verifications };
}

test('expired-session login clears the cookie in the document response', async () => {
  const { proxy, verifications } = loadProxy(true);
  const response = await proxy(
    new NextRequest('https://app.example.com/login?session=expired', {
      headers: { cookie: 'access_token=old-session' },
    })
  );
  assert.equal(response.status, 200);
  assert.equal(response.cookies.get('access_token').value, '');
  assert.equal(response.cookies.get('access_token').expires.getTime(), 0);
  assert.equal(response.headers.get('location'), null);
  assert.equal(verifications(), 0);
});

test('valid session still redirects a normal login visit home', async () => {
  const { proxy } = loadProxy(true);
  const response = await proxy(
    new NextRequest('https://app.example.com/login', {
      headers: { cookie: 'access_token=valid-session' },
    })
  );
  assert.equal(
    response.headers.get('location'),
    'https://app.example.com/home'
  );
  assert.equal(response.cookies.get('access_token'), undefined);
});

test('invalid session is still rejected and cleared on protected routes', async () => {
  const { proxy } = loadProxy(false);
  const response = await proxy(
    new NextRequest('https://app.example.com/home', {
      headers: { cookie: 'access_token=invalid-session' },
    })
  );
  assert.equal(
    response.headers.get('location'),
    'https://app.example.com/login'
  );
  assert.equal(response.cookies.get('access_token').value, '');
});
