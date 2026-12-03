import { apiRequest } from "./client";
import { OrderCounts, RestaurantRevenue, TopItem } from "../types/report";

export function fetchRevenueReport(
  token?: string
): Promise<RestaurantRevenue[]> {
  return apiRequest<RestaurantRevenue[]>(
    "/reports/revenue",
    { method: "GET" },
    token
  );
}

export function fetchTopItemsReport(token?: string): Promise<TopItem[]> {
  return apiRequest<TopItem[]>(
    "/reports/top-items",
    { method: "GET" },
    token
  );
}

export function fetchOrderCountsReport(token?: string): Promise<OrderCounts> {
  return apiRequest<OrderCounts>(
    "/reports/order-counts",
    { method: "GET" },
    token
  );
}