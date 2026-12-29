FROM node:24-bookworm-slim AS build
ENV NEXT_TELEMETRY_DISABLED=1 PARKVISION_STANDALONE=1
WORKDIR /app
COPY apps/web/package.json apps/web/package-lock.json ./
RUN npm ci
COPY apps/web/ ./
RUN CIRCLE_NODE_TOTAL=2 RAYON_NUM_THREADS=1 NODE_OPTIONS=--max-old-space-size=1024 npm run build

FROM node:24-bookworm-slim
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 HOSTNAME=0.0.0.0 PORT=3000
WORKDIR /app
COPY --from=build --chown=node:node /app/.next/standalone ./
COPY --from=build --chown=node:node /app/.next/static ./.next/static
COPY --from=build --chown=node:node /app/public ./public
USER node
EXPOSE 3000
CMD ["node", "server.js"]
