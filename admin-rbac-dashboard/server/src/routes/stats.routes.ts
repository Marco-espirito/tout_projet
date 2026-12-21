import { Router } from "express";
import { prisma } from "../lib/prisma";
import { authenticate, requireAdmin } from "../middleware/auth";

const router = Router();

// 🔒 Stats réservées aux admins
router.use(authenticate, requireAdmin);

// Statuts considérés comme "chiffre d'affaires réalisé"
const REVENUE_STATUSES = ["PAID", "SHIPPED", "DELIVERED"] as const;

function monthKey(d: Date): string {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
}

// GET /api/stats/overview → toutes les données du tableau de bord
router.get("/overview", async (_req, res) => {
  // --- Totaux ---
  const revenueAgg = await prisma.order.aggregate({
    where: { status: { in: [...REVENUE_STATUSES] } },
    _sum: { total: true },
    _count: true,
  });

  const revenueTotal = revenueAgg._sum.total ?? 0;
  const ordersCount = revenueAgg._count;
  const avgBasket = ordersCount > 0 ? Math.round(revenueTotal / ordersCount) : 0;
  const productsCount = await prisma.product.count();

  // --- CA des 6 derniers mois (agrégé en JS pour rester portable) ---
  const since = new Date();
  since.setMonth(since.getMonth() - 5);
  since.setDate(1);
  since.setHours(0, 0, 0, 0);

  const ordersForChart = await prisma.order.findMany({
    where: { status: { in: [...REVENUE_STATUSES] }, createdAt: { gte: since } },
    select: { total: true, createdAt: true },
  });

  // On initialise les 6 mois à 0 pour éviter les trous dans le graphe
  const monthMap = new Map<string, number>();
  for (let i = 0; i < 6; i++) {
    const d = new Date(since);
    d.setMonth(since.getMonth() + i);
    monthMap.set(monthKey(d), 0);
  }
  for (const o of ordersForChart) {
    const key = monthKey(o.createdAt);
    if (monthMap.has(key)) {
      monthMap.set(key, (monthMap.get(key) ?? 0) + o.total);
    }
  }
  const revenueByMonth = Array.from(monthMap.entries()).map(
    ([month, revenue]) => ({ month, revenue })
  );

  // --- Top produits (par CA généré) ---
  const items = await prisma.orderItem.findMany({
    select: {
      quantity: true,
      unitPrice: true,
      product: { select: { name: true } },
    },
  });
  const productMap = new Map<
    string,
    { name: string; sold: number; revenue: number }
  >();
  for (const it of items) {
    const name = it.product.name;
    const entry = productMap.get(name) ?? { name, sold: 0, revenue: 0 };
    entry.sold += it.quantity;
    entry.revenue += it.quantity * it.unitPrice;
    productMap.set(name, entry);
  }
  const topProducts = Array.from(productMap.values())
    .sort((a, b) => b.revenue - a.revenue)
    .slice(0, 5);

  // --- Commandes récentes ---
  const recentOrders = await prisma.order.findMany({
    orderBy: { createdAt: "desc" },
    take: 8,
    select: {
      id: true,
      customer: true,
      total: true,
      status: true,
      createdAt: true,
    },
  });

  // --- Stock faible (<= 10 unités) ---
  const lowStock = await prisma.product.findMany({
    where: { stock: { lte: 10 } },
    orderBy: { stock: "asc" },
    take: 6,
    select: { id: true, name: true, stock: true },
  });

  return res.json({
    revenueTotal,
    ordersCount,
    avgBasket,
    productsCount,
    revenueByMonth,
    topProducts,
    recentOrders,
    lowStock,
  });
});

export default router;
