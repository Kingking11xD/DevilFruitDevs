export interface Driver {
  id: number;
  name: string;
  is_active: boolean;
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