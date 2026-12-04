// Any /api path without its own route: a plain JSON 404, never the page HTML and never forwarded.
export default defineEventHandler((event) => problem(event, 404, 'Not found.', 'not_found'))
