// Browser-session CSRF nonce stays in memory; the authentication cookie is HttpOnly.
let csrf: string | null = null
export function setCSRF(value: string | null) { csrf = value }

export async function apiFetch(input: string, init: RequestInit = {}): Promise<Response> {
  const headers = new Headers(init.headers)
  if (csrf && init.method && !['GET', 'HEAD', 'OPTIONS'].includes(init.method.toUpperCase())) {
    headers.set('X-RouteRide-CSRF', csrf)
  }
  // Preserve simple header objects in the ordinary local development path.
  const response = await fetch(input, { ...init, ...(csrf ? { headers } : {}) })
  if (response.status === 401 && input !== '/api/v1/access/login') {
    setCSRF(null)
    window.dispatchEvent(new Event('routeride-access-lost'))
  }
  if (response.status === 409) window.dispatchEvent(new Event('routeride-control-check'))
  return response
}
