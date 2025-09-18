/**
 * Simple static web server for the front-end (no external dependencies).
 *
 * Features
 * --------
 * - Serves files from the ./public directory.
 * - SPA fallback: any 404 is served with public/index.html.
 * - Minimal MIME type mapping for common assets.
 * - Port configurable via the PORT environment variable (defaults to 5173).
 *
 * Usage
 * -----
 *   node server.js
 *
 * Docker
 * ------
 * The Dockerfile for the web service sets WORKDIR to /app and copies
 * /app/public and /app/server.js. The compose service exposes port 5173.
 */

const http = require('http');
const fs = require('fs');
const path = require('path');

/** Absolute path to the static assets directory. */
const publicDir = path.join(__dirname, 'public');

/** Port the HTTP server will bind to. */
const port = process.env.PORT || 5173;

/** Minimal content-type map keyed by file extension. */
const mime = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.png': 'image/png',
  '.svg': 'image/svg+xml',
};

/**
 * Resolve a request URL to a file path within publicDir.
 *
 * Ensures:
 *  - URL-decoding (so %20, etc. are handled)
 *  - Normalization and path traversal guard (stays under publicDir)
 *  - Directory requests map to index.html
 *
 * @param {import('http').IncomingMessage} req
 * @returns {string|null} Absolute file path or null if traversal detected.
 */
function resolveFilePath(req) {
  // Safely parse/normalize the path component.
  const urlPath = decodeURIComponent(new URL(req.url, `http://${req.headers.host}`).pathname);
  let p = path.normalize(path.join(publicDir, urlPath));

  // If path points to a directory, append index.html
  if (p.endsWith(path.sep)) {
    p = path.join(p, 'index.html');
  }

  // Path traversal guard: must stay within publicDir
  if (!p.startsWith(publicDir)) {
    return null;
  }
  return p;
}

/**
 * Determine the Content-Type for a given file path.
 * Falls back to `text/plain` when unknown.
 *
 * @param {string} filePath
 * @returns {string} MIME type
 */
function contentType(filePath) {
  const ext = path.extname(filePath).toLowerCase();
  return mime[ext] || 'text/plain; charset=utf-8';
}

/**
 * HTTP request handler.
 *
 * Serves files from `publicDir`. If a file is not found, returns the SPA
 * fallback `index.html`. If `index.html` is also missing, responds 404.
 *
 * @param {import('http').IncomingMessage} req
 * @param {import('http').ServerResponse} res
 */
function handler(req, res) {
  const filePath = resolveFilePath(req);

  // Block path traversal attempts
  if (!filePath) {
    res.writeHead(403);
    res.end('Forbidden');
    return;
  }

  fs.readFile(filePath, (err, content) => {
    if (err) {
      // SPA fallback
      const fallback = path.join(publicDir, 'index.html');
      fs.readFile(fallback, (err2, content2) => {
        if (err2) {
          res.writeHead(404);
          res.end('Not found');
        } else {
          res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8' });
          res.end(content2);
        }
      });
    } else {
      res.writeHead(200, { 'Content-Type': contentType(filePath) });
      res.end(content);
    }
  });
}

const server = http.createServer(handler);

server.listen(port, () => {
  console.log(`Web app listening on http://localhost:${port}`);
});
