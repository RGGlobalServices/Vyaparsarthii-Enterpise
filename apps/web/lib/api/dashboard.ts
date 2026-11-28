import { http, type Money } from "./client";

export interface TopProduct {
  product_id: string;
  name: string;
  quantity: Money;
  /** GST inclusive */
  revenue: Money;
}

export interface LowStockAlert {
  product_id: string;
  name: string;
  stock: Money;
  min_stock: Money;
}

export interface Dashboard {
  from: string;
  to: string;
  total_sales: Money;
  total_purchases: Money;
  total_expenses: Money;
  net_profit: Money;
  /** current value, not per range */
  cash_in_hand: Money;
  /** current value, not per range */
  pending_udhar: Money;
  top_products: TopProduct[];
  low_stock_alerts: LowStockAlert[];
}

export const dashboardApi = {
  today: () => http.get<Dashboard>("/v1/dashboard/today"),
  week: () => http.get<Dashboard>("/v1/dashboard/week"),
  month: () => http.get<Dashboard>("/v1/dashboard/month"),
};
