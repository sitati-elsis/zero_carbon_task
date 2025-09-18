// Simple static server (no external deps)
const http = require('http');
const fs = require('fs');
const path = require('path');

const publicDir = path.join(__dirname, 'public');
const port = process.env.PORT || 5173;

const mime = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.png': 'image/png',
  '.svg': 'image/svg+xml',
};

const server = http.createServer((req, res) => {
  let filePath = path.join(publicDir, req.url === '/' ? 'index.html' : req.url);
  if (filePath.endsWith('/')) filePath = path.join(filePath, 'index.html');

  fs.readFile(filePath, (err, content) => {
    if (err) {
      // SPA fallback
      fs.readFile(path.join(publicDir, 'index.html'), (err2, content2) => {
        if (err2) {
          res.writeHead(404); res.end('Not found');
        } else {
          res.writeHead(200, {'Content-Type': 'text/html; charset=utf-8'});
          res.end(content2);
        }
      });
    } else {
      const ext = path.extname(filePath).toLowerCase();
      res.writeHead(200, {'Content-Type': mime[ext] || 'text/plain'});
      res.end(content);
    }
  });
});

server.listen(port, () => console.log(`Web app listening on http://localhost:${port}`));
