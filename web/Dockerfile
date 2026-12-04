FROM node:24-bookworm-slim

WORKDIR /app

COPY package*.json ./
RUN npm ci --no-audit --no-fund

COPY . .

CMD ["npm", "start", "--", "--host", "0.0.0.0", "--port", "4200"]
