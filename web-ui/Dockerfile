# Build context: web-ui. `build` type-checks and bundles; `runtime` serves the bundle with nginx.
FROM node:22-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
RUN npm run build

FROM nginx:1.27-alpine AS runtime
ENV OIDC_ORIGIN=http://localhost:18080 \
    INGEST_API_URL=http://ingest-api:8000
COPY nginx/default.conf.template /etc/nginx/templates/default.conf.template
COPY --from=build /app/dist /usr/share/nginx/html
