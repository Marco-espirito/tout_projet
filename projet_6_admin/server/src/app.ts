import express from "express";
import cors from "cors";
import helmet from "helmet";
import rateLimit from "express-rate-limit";
import cookieParser from "cookie-parser";
import pinoHttp from "pino-http";
import { env } from "./lib/env";
import { logger } from "./lib/logger";
import { errorHandler } from "./middleware/errorHandler";

import authRoutes from "./routes/auth.routes";
import sessionsRoutes from "./routes/sessions.routes";
import twoFactorRoutes from "./routes/twoFactor.routes";
import authEventsRoutes from "./routes/authEvents.routes";
import searchRoutes from "./routes/search.routes";
import inventoryRoutes from "./routes/inventory.routes";
import shopRoutes from "./routes/shop.routes";
import memberRoutes from "./routes/members.routes";
import statsRoutes from "./routes/stats.routes";
import orderRoutes from "./routes/orders.routes";
import productRoutes from "./routes/products.routes";
import purchaseRoutes from "./routes/purchases.routes";
import notificationRoutes from "./routes/notifications.routes";
import auditRoutes from "./routes/audit.routes";

export const app = express();

// Vercel terminates HTTPS at its reverse proxy.
if (process.env.VERCEL) app.set("trust proxy", 1);

// ── HTTP request logging ──────────────────────────────────────────────────────
app.use(
  pinoHttp({
    logger,
    autoLogging: {
      ignore: (req) =>
        req.url === "/api/health" ||
        req.method === "OPTIONS",
    },
    customLogLevel: (_req, res) => {
      if (res.statusCode >= 500) return "error";
      if (res.statusCode >= 400) return "warn";
      return "info";
    },
    serializers: {
      req: (req) => ({ method: req.method, url: req.url }),
      res: (res) => ({ statusCode: res.statusCode }),
    },
  })
);

// ── Sécurité ──────────────────────────────────────────────────────────────────
app.use(helmet());
const corsOrigins = new Set([
  ...[process.env.VERCEL_PROJECT_PRODUCTION_URL, process.env.VERCEL_URL]
    .filter(Boolean).map((host) => `https://${host}`),
  ...env.CORS_ORIGIN.split(",").map((origin) => origin.trim()).filter(Boolean),
  "http://localhost:5173",
  "http://localhost:5174",
  "http://127.0.0.1:5173",
  "http://127.0.0.1:5174",
]);
app.use(cors({
  origin: (origin, callback) => {
    if (!origin || corsOrigins.has(origin)) {
      callback(null, true);
      return;
    }
    callback(new Error("Origine CORS non autorisee"));
  },
  credentials: true,
}));
app.use(cookieParser());
app.use(express.json());

// ── Anti brute-force sur le login ─────────────────────────────────────────────
const authLimiter = rateLimit({
  windowMs: 15 * 60 * 1000,
  max: 20,
  standardHeaders: true,
  legacyHeaders: false,
  message: { error: "Trop de tentatives, réessayez plus tard" },
  // En test, le limiter est désactivé pour ne pas interférer avec les suites
  // qui font de nombreux appels à /login. Le lockout par compte (en DB) reste actif.
  skip: () => env.NODE_ENV === "test",
});

// ── Routes ────────────────────────────────────────────────────────────────────
app.get("/api/health", (_req, res) => res.json({ status: "ok" }));

app.use("/api/auth/login", authLimiter);
app.use("/api/auth", authRoutes);
app.use("/api/auth/sessions", sessionsRoutes);
app.use("/api/auth/2fa", twoFactorRoutes);
app.use("/api/members", memberRoutes);
app.use("/api/stats", statsRoutes);
app.use("/api/orders", orderRoutes);
app.use("/api/products", productRoutes);
app.use("/api/purchases", purchaseRoutes);
app.use("/api/notifications", notificationRoutes);
app.use("/api/audit", auditRoutes);
app.use("/api/auth-events", authEventsRoutes);
app.use("/api/search", searchRoutes);
app.use("/api/inventory", inventoryRoutes);
app.use("/api/shop", shopRoutes);

// ── Gestionnaire d'erreurs centralisé (toujours en dernier) ───────────────────
app.use(errorHandler);
