export interface Driver {
  id: number;
  name: string;
  active: boolean;
}

export interface Delivery {
  id: number;
  order_id: number;
  driver_id: number | null;
  status: string;
}

export interface DriverAssignment {
  driver_id: number;
}

export type DeliveryStatus = "out_for_delivery" | "delivered";

export interface DeliveryStatusUpdate {
  status: DeliveryStatus;
}