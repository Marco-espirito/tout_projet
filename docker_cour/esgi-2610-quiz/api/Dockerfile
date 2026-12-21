FROM node:24-alpine

WORKDIR /app

COPY package.json yarn.lock ./

RUN apk add --no-cache python3 make gcc g++

RUN yarn --frozen-lockfile

COPY . .

EXPOSE 3000

CMD ["yarn", "dev"]