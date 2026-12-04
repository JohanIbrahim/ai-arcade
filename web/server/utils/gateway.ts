import type { H3Event } from 'h3'

// Forwards one call from the page to the gateway.
// - Cookie goes up and every Set-Cookie comes back, so HttpOnly session cookies work.
// - x-forwarded-for: a client-sent value is kept only when the peer is one of our own proxies
//   (NUXT_TRUSTED_PROXIES, e.g. Caddy); otherwise it is dropped, so nobody can fake an address.
//   The peer address is always appended. The gateway trusts the chain only from Nuxt.
// - Status codes and the {message, code, retry_after} error shape pass through unchanged.
const MAX_BODY_BYTES = 16 * 1024
const REQUEST_ID = /^[A-Za-z0-9_-]{1,64}$/
const PASS_BACK = ['retry-after', 'x-request-id', 'cache-control']

export const GAMES = ['mystery', 'kitchen', 'quiz']

export function isGame(name: string): boolean {
  return GAMES.includes(name)
}

function ipv4(value: string): number | null {
  const parts = value.replace(/^::ffff:/, '').split('.')
  if (parts.length !== 4 || parts.some((part) => !/^\d{1,3}$/.test(part) || Number(part) > 255)) return null
  return parts.reduce((total, part) => total * 256 + Number(part), 0)
}

export function trustedPeer(peer: string, list: string): boolean {
  if (!peer) return false
  return list.split(',').map((entry) => entry.trim()).filter(Boolean).some((entry) => {
    if (entry === peer || `::ffff:${entry}` === peer) return true
    const [network, bits] = entry.split('/')
    const base = ipv4(network)
    const address = ipv4(peer)
    if (bits === undefined || base === null || address === null) return false
    const size = Number(bits)
    if (!(size >= 0 && size <= 32)) return false
    const mask = size === 0 ? 0 : (~0 << (32 - size)) >>> 0
    return ((base & mask) >>> 0) === ((address & mask) >>> 0)
  })
}

export function problem(event: H3Event, status: number, message: string, code: string) {
  setResponseStatus(event, status)
  return { message, code }
}

function upstreamHeaders(event: H3Event, accept?: string): Record<string, string> {
  const incoming = getRequestHeaders(event)
  const headers: Record<string, string> = { accept: accept || 'application/json' }
  if (incoming.cookie) headers.cookie = incoming.cookie
  const peer = getRequestIP(event) || ''
  const viaProxy = trustedPeer(peer, String(useRuntimeConfig(event).trustedProxies || ''))
  const chain = [viaProxy ? incoming['x-forwarded-for'] : '', peer].filter(Boolean).join(', ')
  if (chain) headers['x-forwarded-for'] = chain
  headers['x-forwarded-proto'] = getRequestProtocol(event, { xForwardedProto: viaProxy })
  const requestId = incoming['x-request-id']
  if (requestId && REQUEST_ID.test(requestId)) headers['x-request-id'] = requestId
  if (incoming['x-run-number'] && /^\d{1,6}$/.test(incoming['x-run-number'])) {
    headers['x-run-number'] = incoming['x-run-number']
  }
  return headers
}

async function readBody(event: H3Event): Promise<string | undefined> {
  const method = event.method.toUpperCase()
  if (method === 'GET' || method === 'HEAD') return undefined
  const raw = await readRawBody(event, 'utf8')
  if (raw && Buffer.byteLength(raw, 'utf8') > MAX_BODY_BYTES) {
    throw createError({ statusCode: 413, data: { message: 'That request is too large.', code: 'too_large' } })
  }
  return raw || '{}'
}

export async function forward(event: H3Event, path: string, options: { stream?: boolean } = {}) {
  const { gatewayUrl } = useRuntimeConfig(event)
  let body: string | undefined
  try {
    body = await readBody(event)
  } catch (error: any) {
    return problem(event, 413, 'That request is too large.', 'too_large')
  }
  const headers = upstreamHeaders(event, options.stream ? 'text/event-stream' : undefined)
  if (body !== undefined) headers['content-type'] = 'application/json'
  let reply: Response
  try {
    reply = await fetch(new URL(path, gatewayUrl), {
      method: event.method,
      headers,
      body,
      redirect: 'manual',
      signal: AbortSignal.timeout(options.stream ? 180_000 : 120_000),
    })
  } catch {
    return problem(event, 503, 'The arcade server is not reachable. Try again in a minute.', 'gateway_unavailable')
  }
  for (const cookie of reply.headers.getSetCookie()) appendResponseHeader(event, 'set-cookie', cookie)
  for (const name of PASS_BACK) {
    const value = reply.headers.get(name)
    if (value) setResponseHeader(event, name, value)
  }
  setResponseHeader(event, 'cache-control', 'no-store')
  setResponseStatus(event, reply.status)
  const type = reply.headers.get('content-type') || ''
  if (options.stream && reply.ok && type.startsWith('text/event-stream') && reply.body) {
    setResponseHeader(event, 'content-type', 'text/event-stream')
    setResponseHeader(event, 'x-accel-buffering', 'no')
    return sendStream(event, reply.body)
  }
  const text = await reply.text()
  try {
    return text ? JSON.parse(text) : {}
  } catch {
    return reply.ok ? {} : { message: 'Something went wrong. Try again.', code: 'bad_gateway' }
  }
}
