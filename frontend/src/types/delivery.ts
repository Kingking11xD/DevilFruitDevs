export interface Driver {
  id: number;
  name: string;
  active: boolean;
}

export type DeliveryStatus =
  | "pending"
  | "assigned"
  | "out_for_delivery"
  | "delivered";

export type DeliveryStatusUpdateValue = "out_for_delivery" | "delivered";

export interface Delivery {
  id: number;
  order_id: number;
  driver_id: number | null;
  status: DeliveryStatus;
}

export interface DriverAssignment {
  driver_id: number;
}

export interface DeliveryStatusUpdate {
  status: DeliveryStatusUpdateValue;
}