import { OrderStatus } from "../api/orders";

export interface RestaurantRevenue {
  restaurant_id: number;
  restaurant_name: string;
  revenue: number; // Whole Berries
}

export interface TopItem {
  menu_item_id: number;
  name: string;
  quantity: number;
}

export type OrderCounts = Record<OrderStatus, number>;