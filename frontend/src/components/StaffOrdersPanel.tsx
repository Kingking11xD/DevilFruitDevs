// src/components/StaffOrdersPanel.tsx
import { useEffect, useState } from "react";
import { apiRequest } from "../api/client";
import { Restaurant } from "../types/restaurant";
import { Order } from "../OrdersApp";

interface StaffOrdersPanelProps {
  token: string;
  restaurants: Restaurant[];
  isAdmin: boolean;
  managedRestaurantIds: number[];
}

const NEXT_STATUS_ACTION: Record<string, { next: string; label: string } | undefined> = {
  placed: { next: "preparing", label: "🍳 Start Preparing" },
  preparing: { next: "ready", label: "✅ Mark Ready" },
  ready: { next: "out_for_delivery", label: "🐌 Send Out for Delivery" },
  out_for_delivery: { next: "delivered", label: "🏁 Mark Delivered" },
};

export default function StaffOrdersPanel({
  token,
  restaurants,
  isAdmin,
  managedRestaurantIds,
}: StaffOrdersPanelProps) {
  const accessibleRestaurants = isAdmin
    ? restaurants
    : restaurants.filter((r) => managedRestaurantIds.includes(r.id));

  const [selectedRestaurantId, setSelectedRestaurantId] = useState<number | null>(
    accessibleRestaurants[0]?.id ?? null
  );
  const [orders, setOrders] = useState<Order[]>([]);
  const [loading, setLoading] = useState(false);
  const [updatingOrderId, setUpdatingOrderId] = useState<number | null>(null);
  const [refresh, setRefresh] = useState(0);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (
      accessibleRestaurants.length > 0 &&
      (selectedRestaurantId === null ||
        !accessibleRestaurants.some((r) => r.id === selectedRestaurantId))
    ) {
      setSelectedRestaurantId(accessibleRestaurants[0].id);
    }
  }, [accessibleRestaurants, selectedRestaurantId]);

  useEffect(() => {
    if (!token.trim() || !selectedRestaurantId) {
      setOrders([]);
      return;
    }

    let isCurrent = true;

    const loadOrders = async () => {
      setLoading(true);
      setError(null);
      try {
        const data = await apiRequest<Order[]>(
          `/restaurants/${selectedRestaurantId}/orders`,
          { method: "GET" },
          token
        );
        if (isCurrent) setOrders(data);
      } catch (err) {
        if (isCurrent) {
          setError(err instanceof Error ? err.message : "Failed to load tavern orders");
        }
      } finally {
        if (isCurrent) setLoading(false);
      }
    };

    loadOrders();

    return () => {
      isCurrent = false;
    };
  }, [token, selectedRestaurantId, refresh]);

  const handleStatusChange = async (orderId: number, status: string) => {
    if (!selectedRestaurantId) return;
    setUpdatingOrderId(orderId);
    setError(null);
    try {
      const updated = await apiRequest<Order>(
        `/restaurants/${selectedRestaurantId}/orders/${orderId}/status`,
        {
          method: "PATCH",
          body: JSON.stringify({ status }),
        },
        token
      );
      setOrders((prev) => prev.map((o) => (o.id === orderId ? updated : o)));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update order status");
    } finally {
      setUpdatingOrderId(null);
    }
  };

  return (
    <div style={{ color: "#3e2723" }}>
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          borderBottom: "3px dashed #8b0000",
          paddingBottom: "1rem",
          marginBottom: "1.5rem",
          flexWrap: "wrap",
          gap: "1rem",
        }}
      >
        <h2 style={{ margin: 0, color: "#8b0000" }}>🍳 Galley Order Board</h2>

        <div style={{ display: "flex", gap: "0.75rem", alignItems: "center", flexWrap: "wrap" }}>
          {accessibleRestaurants.length > 0 && (
            <select
              value={selectedRestaurantId ?? ""}
              onChange={(e) => setSelectedRestaurantId(Number(e.target.value))}
              style={{
                padding: "0.6rem",
                border: "2px solid #8b0000",
                borderRadius: "4px",
                backgroundColor: "#fff",
                color: "#3e2723",
                fontWeight: "bold",
                fontFamily: "inherit",
              }}
            >
              {accessibleRestaurants.map((r) => (
                <option key={r.id} value={r.id}>
                  #{r.id} — {r.name}
                </option>
              ))}
            </select>
          )}

          <button
            type="button"
            onClick={() => setRefresh((prev) => prev + 1)}
            disabled={loading}
            style={{
              backgroundColor: "#3e2723",
              color: "#ffd700",
              border: "2px solid #8b0000",
              borderRadius: "4px",
              padding: "0.6rem 1.1rem",
              cursor: "pointer",
              fontWeight: "bold",
              fontFamily: "inherit",
            }}
          >
            🔄 Refresh Orders
          </button>
        </div>
      </div>

      {accessibleRestaurants.length === 0 && (
        <p style={{ fontStyle: "italic" }}>No taverns assigned to your account.</p>
      )}

      {error && (
        <p
          style={{
            color: "#c62828",
            fontWeight: "bold",
            backgroundColor: "#ffebee",
            padding: "0.85rem 1rem",
            borderRadius: "4px",
            border: "2px solid #c62828",
          }}
        >
          🚨 {error}
        </p>
      )}

      {loading && <p style={{ fontWeight: "bold" }}>⏳ Checking galley orders...</p>}

      {!loading && accessibleRestaurants.length > 0 && orders.length === 0 && (
        <p style={{ fontStyle: "italic" }}>No orders placed at this tavern yet.</p>
      )}

      <div style={{ display: "flex", flexDirection: "column", gap: "1.25rem" }}>
        {orders.map((order) => {
          const itemsList = Array.isArray(order.items)
            ? order.items
            : Object.values(order.items);
          const action = NEXT_STATUS_ACTION[order.status];
          const canCancel = ["placed", "preparing", "ready"].includes(order.status);

          return (
            <div
              key={order.id}
              style={{
                backgroundColor: "#fdf6e3",
                border: "3px solid #3e2723",
                borderRadius: "8px",
                padding: "1.25rem",
                boxShadow: "4px 4px 0px rgba(62,39,35,0.85)",
              }}
            >
              <div
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "center",
                  flexWrap: "wrap",
                  gap: "0.75rem",
                  borderBottom: "1px dashed #a67b5b",
                  paddingBottom: "0.75rem",
                  marginBottom: "0.75rem",
                }}
              >
                <div>
                  <strong style={{ fontSize: "1.15rem", color: "#8b0000" }}>
                    Order #{order.id}
                  </strong>
                  {order.customer_name && (
                    <span style={{ marginLeft: "0.5rem", fontWeight: 600 }}>
                      — {order.customer_name}
                    </span>
                  )}
                  <div style={{ fontSize: "0.85rem", color: "#555" }}>
                    {new Date(order.created_at).toLocaleString()} • 📍 {order.delivery_address}
                  </div>
                </div>

                <span
                  style={{
                    backgroundColor: order.status === "cancelled" ? "#c62828" : "#3e2723",
                    color: "#ffd700",
                    padding: "0.25rem 0.75rem",
                    borderRadius: "4px",
                    fontWeight: "bold",
                    textTransform: "uppercase",
                    fontSize: "0.85rem",
                    border: "1px solid #ffd700",
                  }}
                >
                  {order.status.replace(/_/g, " ")}
                </span>
              </div>

              <ul style={{ listStyle: "none", padding: 0, margin: "0 0 1rem 0" }}>
                {itemsList.map((item) => (
                  <li
                    key={item.menu_item_id}
                    style={{
                      display: "flex",
                      justifyContent: "space-between",
                      padding: "0.35rem 0",
                    }}
                  >
                    <span>
                      <strong>{item.quantity}x</strong> {item.name}
                    </span>
                    <span>
                      {item.line_total || (item.unit_price ?? item.price ?? 0) * item.quantity} Berries
                    </span>
                  </li>
                ))}
              </ul>

              <div
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "center",
                  flexWrap: "wrap",
                  gap: "0.75rem",
                  borderTop: "1px solid #a67b5b",
                  paddingTop: "0.75rem",
                }}
              >
                <strong style={{ color: "#8b0000", fontSize: "1.1rem" }}>
                  Total: {order.total} Berries
                </strong>

                <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
                  {action && (
                    <button
                      type="button"
                      disabled={updatingOrderId === order.id}
                      onClick={() => handleStatusChange(order.id, action.next)}
                      style={{
                        backgroundColor: "#2e7d32",
                        color: "#fff",
                        border: "2px solid #1b5e20",
                        borderRadius: "4px",
                        padding: "0.5rem 1rem",
                        cursor: "pointer",
                        fontWeight: "bold",
                        fontFamily: "inherit",
                      }}
                    >
                      {action.label}
                    </button>
                  )}

                  {canCancel && (
                    <button
                      type="button"
                      disabled={updatingOrderId === order.id}
                      onClick={() => handleStatusChange(order.id, "cancelled")}
                      style={{
                        backgroundColor: "#8b0000",
                        color: "#fff",
                        border: "2px solid #3e2723",
                        borderRadius: "4px",
                        padding: "0.5rem 1rem",
                        cursor: "pointer",
                        fontWeight: "bold",
                        fontFamily: "inherit",
                      }}
                    >
                      ✖ Cancel Order
                    </button>
                  )}
                </div>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}