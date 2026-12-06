import { ref } from 'vue'

export const unauthorized = ref(false)

async function req(method: string, url: string, body?: unknown): Promise<any> {
  const r = await fetch(url, {
    method,
    headers: body !== undefined ? { 'Content-Type': 'application/json' } : undefined,
    body: body !== undefined ? JSON.stringify(body) : undefined,
  })
  if (r.status === 401) unauthorized.value = true
  if (!r.ok) throw new Error(`${method} ${url} -> ${r.status}: ${await r.text()}`)
  return r.json()
}

export const get = (url: string) => req('GET', url)
export const post = (url: string, body: unknown) => req('POST', url, body)
export const put = (url: string, body: unknown) => req('PUT', url, body)
export const del = (url: string) => req('DELETE', url)
