// Vercel invokes Express directly; the local server keeps its own listener.
module.exports = require("../server/dist/app").app;
