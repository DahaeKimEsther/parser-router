# 화면(web/)을 빌드해 nginx로 내보낸다. 빌드 컨텍스트는 저장소 루트다(docker/Dockerfile과 같다).
FROM node:22-alpine AS build
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web/ ./
RUN npm run build

FROM nginx:1.27-alpine
# 접속 기록의 시각을 KST로 찍으려면 시간대 데이터가 필요하다(TZ=Asia/Seoul은 compose가 넣는다).
RUN apk add --no-cache tzdata
COPY docker/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /web/dist /usr/share/nginx/html
EXPOSE 80
