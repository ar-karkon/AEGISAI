# web service for compose.yaml (`web: build: ./web`); Caddy proxies everything except /api/* to web:3000.
FROM node:22-alpine AS deps
WORKDIR /app
COPY package.json package-lock.json ./
# a reachable npm mirror when registry.npmjs.org is not (compose.yaml passes it from .env; docs/DEPLOY.md step 4).
# npm reads NPM_CONFIG_REGISTRY from the environment and, by default (replace-registry-host=npmjs), also fetches
# the lockfile's registry.npmjs.org tarballs from it.
ARG NPM_CONFIG_REGISTRY=https://registry.npmjs.org/
RUN npm ci

FROM node:22-alpine AS build
WORKDIR /app
COPY --from=deps /app/node_modules ./node_modules
COPY . .
ARG NEXT_PUBLIC_API_BASE=/api/v1
ENV NEXT_PUBLIC_API_BASE=$NEXT_PUBLIC_API_BASE NEXT_TELEMETRY_DISABLED=1
RUN npm run build

FROM node:22-alpine AS run
WORKDIR /app
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 PORT=3000 HOSTNAME=0.0.0.0
RUN addgroup -S app && adduser -S app -G app
COPY --from=build --chown=app:app /app/.next/standalone ./
COPY --from=build --chown=app:app /app/.next/static ./.next/static
COPY --from=build --chown=app:app /app/public ./public
USER app
EXPOSE 3000
CMD ["node", "server.js"]
