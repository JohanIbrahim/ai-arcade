# Nuxt 4 web app: build the pages and the Nitro server, then run only the built output as user "node".
FROM node:22-alpine AS build
WORKDIR /web
COPY package.json package-lock.json ./
RUN npm ci --ignore-scripts
COPY . .
RUN node node_modules/@nuxt/cli/bin/nuxi.mjs prepare \
    && node node_modules/@nuxt/cli/bin/nuxi.mjs build

FROM node:22-alpine
ENV NODE_ENV=production HOST=0.0.0.0 PORT=3100 NUXT_TELEMETRY_DISABLED=1
WORKDIR /web
COPY --from=build --chown=node:node /web/.output ./.output
USER node
EXPOSE 3100
CMD ["node", ".output/server/index.mjs"]
