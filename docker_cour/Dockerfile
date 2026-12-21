FROM node:20-alpine
WORKDIR /app

COPY package.json yarn.lock* ./
RUN npm install --legacy-peer-depsCOPY . .
EXPOSE 3000
CMD ["yarn", "dev"]
