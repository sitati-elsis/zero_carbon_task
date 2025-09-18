FROM node:20-alpine
WORKDIR /app
COPY web_app/public ./public
COPY web_app/server.js .
ENV PORT=5173
EXPOSE 5173
CMD ["node", "server.js"]
