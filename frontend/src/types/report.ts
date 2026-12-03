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

// Maps all six lifecycle statuses (e.g., pending, preparing, ready, delivering, delivered, cancelled)
export type OrderCounts = Record<string, number>;