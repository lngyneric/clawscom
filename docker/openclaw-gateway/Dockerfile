FROM node:22-bookworm-slim

RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates && rm -rf /var/lib/apt/lists/*

RUN corepack enable

ARG OPENCLAW_REPO=https://github.com/openclaw/openclaw.git
ARG OPENCLAW_REF=v2026.3.8

RUN git clone "${OPENCLAW_REPO}" /opt/openclaw \
  && cd /opt/openclaw \
  && git checkout "${OPENCLAW_REF}"

WORKDIR /opt/openclaw

RUN pnpm install --frozen-lockfile=false && pnpm build
