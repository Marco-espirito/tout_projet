export type Role = "ADMIN" | "MEMBER";

export interface User {
  id: string;
  email: string;
  name: string;
  role: Role;
  createdAt?: string;
}

export interface Member extends User {
  createdBy?: { id: string; name: string } | null;
}

export type OrderStatus =
  | "PENDING"
  | "PAID"
  | "SHIPPED"
  | "DELIVERED"
  | "CANCELLED";

export interface StatsOverview {
  revenueTotal: number;
  ordersCount: number;
  avgBasket: number;
  productsCount: number;
  revenueByMonth: { month: string; revenue: number }[];
  topProducts: { name: string; sold: number; revenue: number }[];
  recentOrders: {
    id: string;
    customer: string;
    total: number;
    status: OrderStatus;
    createdAt: string;
  }[];
  lowStock: { id: string; name: string; stock: number }[];
}
