// Local single-origin API (ADR 0041): no login, cookies or CSRF nonce.
export async function apiFetch(input: string, init: RequestInit = {}): Promise<Response> {
  return fetch(input, init)
}
