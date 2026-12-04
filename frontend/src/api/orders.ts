import { apiRequest } from "./client";

export type OrderStatus =
  | "placed"
  | "preparing"
  | "ready"
  | "out_for_delivery"
  | "delivered"
  | "cancelled";

export interface OrderItem {
  menu_item_id: number;
  name: string;
  unit_price: number;
  quantity: number;
  line_total: number;
}

export interface Order {
  id: number;
  customer_id: number;
  customer_name: string;
  restaurant_id: number;
  restaurant_name: string;
  source_cart_id: number;
  status: OrderStatus;
  items: OrderItem[];
  subtotal: number;
  total: number;
  delivery_address: string;
  created_at: string;
}

export function fetchMyOrders(token: string): Promise<Order[]> {
  return apiRequest<Order[]>("/orders", { method: "GET" }, token);
}

export function fetchManagedOrders(token: string): Promise<Order[]> {
  return apiRequest<Order[]>("/management/orders", { method: "GET" }, token);
}

export function updateOrderStatus(
  orderId: number,
  status: "preparing" | "ready",
  token: string
): Promise<Order> {
  return apiRequest<Order>(
    `/orders/${orderId}/status`,
    {
      method: "PATCH",
      body: JSON.stringify({ status }),
    },
    token
  );
}

export function cancelOrder(orderId: number, token: string): Promise<Order> {
  return apiRequest<Order>(
    `/orders/${orderId}/cancel`,
    { method: "POST" },
    token
  );
}