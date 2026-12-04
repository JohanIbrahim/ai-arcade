// AI Arcade web app. The browser talks only to this server (port 3100); its server routes
// forward allowed calls to the gateway. Session cookies stay HttpOnly and never reach page scripts.
const securityHeaders = {
  'X-Content-Type-Options': 'nosniff',
  'X-Frame-Options': 'DENY',
  'Referrer-Policy': 'no-referrer',
  'Permissions-Policy': 'camera=(), microphone=(), geolocation=()',
  'Content-Security-Policy':
    "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
    + "connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'",
}

export default defineNuxtConfig({
  compatibilityDate: '2026-12-01',
  ssr: false,
  devtools: { enabled: false },
  telemetry: false,
  devServer: { port: 3100, host: '127.0.0.1' },
  runtimeConfig: {
    gatewayUrl: process.env.NUXT_GATEWAY_URL || 'http://127.0.0.1:8300',
    // Our own proxies (Caddy) whose x-forwarded-for we keep. Empty = trust no client-sent header.
    trustedProxies: process.env.NUXT_TRUSTED_PROXIES || '',
  },
  app: {
    head: {
      title: 'AI Arcade',
      htmlAttrs: { lang: 'en' },
      meta: [
        { name: 'viewport', content: 'width=device-width, initial-scale=1' },
        { name: 'description', content: 'Three AI games: Midnight Mansion, Fridge Wars and Quiz Showdown.' },
      ],
    },
  },
  css: ['~/assets/main.css'],
  routeRules: {
    '/**': { headers: securityHeaders },
    '/api/**': { headers: { ...securityHeaders, 'Cache-Control': 'no-store' } },
  },
  // Ship gzip and brotli copies of the built files; the Node server sends them to browsers that accept them
  // (three.js is about 560 KB raw, about 140 KB gzipped). Same files in start.py, Docker and the Player bundle.
  nitro: { compressPublicAssets: { gzip: true, brotli: true } },
  typescript: { strict: true },
})
