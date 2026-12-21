const fs = require("node:fs");
const path = require("node:path");
const root = path.resolve(__dirname, "..");
const output = path.join(root, "dist");
fs.mkdirSync(output, { recursive: true });
fs.cpSync(path.join(root, "client/dist"), output, { recursive: true });
fs.cpSync(path.join(root, "vente/dist"), path.join(output, "boutique"), { recursive: true });
