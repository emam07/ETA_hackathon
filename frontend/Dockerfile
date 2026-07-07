FROM node:20-alpine

WORKDIR /app

# Install deps first for better layer caching.
COPY package.json ./
RUN npm install

COPY . .

EXPOSE 3000

# Vite dev server (Phase 1). For production, swap to `npm run build` + a static
# server / Nginx as noted in the spec.
CMD ["npm", "run", "dev", "--", "--host", "0.0.0.0", "--port", "3000"]
