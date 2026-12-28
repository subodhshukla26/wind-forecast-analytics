import assert from 'node:assert/strict'
import { test } from 'node:test'
import { resolveApiBaseUrl } from '../src/api-config.mjs'
import viteConfig from '../vite.config.mjs'

test('local development and Docker preserve the same-origin proxy', () => {
  assert.equal(resolveApiBaseUrl(undefined), '')
  assert.equal(resolveApiBaseUrl('', { production: true }), '')
  assert.equal(resolveApiBaseUrl('http://localhost:8000/api/'), 'http://localhost:8000')
})

test('backend origins and optional /api suffixes produce one API prefix', () => {
  for (const suffix of ['', '/', '///', '/api', '/api/']) {
    const base = resolveApiBaseUrl(` https://backend.example${suffix} `, { production: true })
    assert.equal(`${base}/api/errors`, 'https://backend.example/api/errors')
  }
})

test('production rejects loopback variants and HTTP', () => {
  for (const url of [
    'http://localhost:8000', 'https://localhost:8000', 'https://LOCALHOST.',
    'https://app.localhost', 'https://127.0.0.1', 'https://127.1',
    'https://2130706433', 'https://0x7f000001', 'https://0.0.0.0',
    'https://[::1]', 'https://[::ffff:127.0.0.1]', 'http://backend.example',
  ]) assert.throws(() => resolveApiBaseUrl(url, { production: true }), /Production/)
})

test('invalid URLs cannot silently fall back or duplicate /api', () => {
  for (const url of [
    'backend.example', '/api', '//backend.example', 'ftp://backend.example',
    'https://user:password@backend.example', 'https://backend.example/api/api',
    'https://backend.example/other', 'https://backend.example?key=value',
    'https://backend.example#fragment',
  ]) assert.throws(() => resolveApiBaseUrl(url))
})

test('Vercel requires an explicit HTTPS backend origin', () => {
  assert.throws(() => resolveApiBaseUrl('', { vercel: true }), /required/)
  assert.throws(() => resolveApiBaseUrl('http://localhost:8000', { vercel: true }), /Production/)
  assert.equal(resolveApiBaseUrl('https://backend.example/api/', { vercel: true }), 'https://backend.example')
})

test('the actual Vite build configuration enforces the URL guard', () => {
  const originalUrl = process.env.VITE_API_BASE_URL
  const originalVercel = process.env.VERCEL
  try {
    process.env.VERCEL = '1'
    process.env.VITE_API_BASE_URL = ''
    assert.throws(() => viteConfig({ command: 'build', mode: 'production' }), /required/)
    process.env.VITE_API_BASE_URL = 'https://localhost:8000'
    assert.throws(() => viteConfig({ command: 'build', mode: 'production' }), /Production/)
    process.env.VITE_API_BASE_URL = 'https://backend.example/api/'
    assert.ok(viteConfig({ command: 'build', mode: 'production' }).plugins.length)
    delete process.env.VERCEL
    process.env.VITE_API_BASE_URL = ''
    assert.ok(viteConfig({ command: 'build', mode: 'production' }).server.proxy['/api'])
  } finally {
    if (originalUrl === undefined) delete process.env.VITE_API_BASE_URL
    else process.env.VITE_API_BASE_URL = originalUrl
    if (originalVercel === undefined) delete process.env.VERCEL
    else process.env.VERCEL = originalVercel
  }
})
