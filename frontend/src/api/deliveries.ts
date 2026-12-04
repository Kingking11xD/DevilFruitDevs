import { apiRequest } from "./client";
import {
  Delivery,
  DeliveryStatusUpdate,
  Driver,
  DriverAssignment,
} from "../types/delivery";

export function createDeliveryForOrder(
  orderId: number,
  token?: string
): Promise<Delivery> {
  return apiRequest<Delivery>(
    `/orders/${orderId}/delivery`,
    { method: "POST" },
    token
  );
}

export function fetchOrderDelivery(
  orderId: number,
  token?: string
): Promise<Delivery> {
  return apiRequest<Delivery>(
    `/orders/${orderId}/delivery`,
    { method: "GET" },
    token
  );
}

export function fetchDrivers(token?: string): Promise<Driver[]> {
  return apiRequest<Driver[]>("/drivers", { method: "GET" }, token);
}

export function assignDriverToDelivery(
  deliveryId: number,
  payload: DriverAssignment,
  token?: string
): Promise<Delivery> {
  return apiRequest<Delivery>(
    `/deliveries/${deliveryId}/driver`,
    {
      method: "PATCH",
      body: JSON.stringify(payload),
    },
    token
  );
}

export function updateDeliveryStatus(
  deliveryId: number,
  payload: DeliveryStatusUpdate,
  token?: string
): Promise<Delivery> {
  return apiRequest<Delivery>(
    `/deliveries/${deliveryId}/status`,
    {
      method: "PATCH",
      body: JSON.stringify(payload),
    },
    token
  );
}