# syntax=docker/dockerfile:1
FROM node:22-alpine AS build
WORKDIR /frontend
COPY package.json package-lock.json ./
RUN --mount=type=cache,target=/root/.npm npm ci
COPY . .
RUN VITE_API_BASE=/api/v1 npm run build

FROM nginx:stable-alpine
COPY nginx.conf /etc/nginx/nginx.conf
COPY --from=build /frontend/dist /usr/share/nginx/html
USER nginx
EXPOSE 8080
HEALTHCHECK --interval=15s --timeout=5s --start-period=15s --retries=5 \
    CMD wget -qO /dev/null http://127.0.0.1:8080/ && wget -qO /dev/null http://127.0.0.1:8080/api/v1/health
ENTRYPOINT []
CMD ["nginx", "-g", "daemon off;"]
