# Browser tests. The base image already has Chromium and its system libraries, pinned to the
# same Playwright version as package.json.
FROM mcr.microsoft.com/playwright:v1.65.2-noble
WORKDIR /e2e
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY playwright.config.ts tsconfig.json ./
COPY tests ./tests
COPY screenshots ./screenshots
# Playwright only strips types when it runs, so check them when the image is built.
RUN npx tsc -p .
ENTRYPOINT ["npx", "playwright", "test"]
