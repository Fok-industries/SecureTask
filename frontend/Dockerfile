FROM node:22-alpine AS build
WORKDIR /src
COPY package*.json .
RUN npm ci --no-audit --no-fund
COPY index.html app.jsx .
RUN npm run build
FROM nginx:1.28-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /src/dist /usr/share/nginx/html
