/** Resolve an API origin. Endpoint paths already include /api. */
export function resolveApiBaseUrl(value, { production = false, vercel = false } = {}) {
  const input = value?.trim().replace(/\/+$/, '') || ''
  if (!input) {
    if (vercel) throw new Error('VITE_API_BASE_URL is required for Vercel deployments.')
    return '' // Vite locally; Nginx in Docker.
  }

  let url
  try {
    url = new URL(input)
  } catch {
    throw new Error('VITE_API_BASE_URL must be an absolute HTTP(S) backend URL.')
  }
  if (!['http:', 'https:'].includes(url.protocol) || url.username || url.password || url.search || url.hash) {
    throw new Error('VITE_API_BASE_URL must be an HTTP(S) origin without credentials, query parameters or fragments.')
  }
  if (!['', '/', '/api'].includes(url.pathname)) {
    throw new Error('VITE_API_BASE_URL must contain only the backend origin (an optional /api suffix is supported).')
  }

  const hostname = url.hostname.toLowerCase().replace(/\.$/, '').replace(/^\[|\]$/g, '')
  const loopback = hostname === 'localhost' || hostname.endsWith('.localhost') ||
    hostname === '::1' || hostname === '0.0.0.0' || hostname.startsWith('127.') ||
    hostname.startsWith('::ffff:127.') || /^::ffff:7f[0-9a-f]{2}:/.test(hostname)
  if ((production || vercel) && (loopback || url.protocol !== 'https:')) {
    throw new Error('Production VITE_API_BASE_URL must use HTTPS and must not point to localhost or a loopback address.')
  }
  return url.origin
}
