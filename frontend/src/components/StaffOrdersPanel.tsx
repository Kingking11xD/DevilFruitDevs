
import { useEffect, useState } from "react";
import {
  cancelOrder,
  fetchManagedOrders,
  Order,
  updateOrderStatus,
} from "../api/orders";

interface StaffOrdersPanelProps {
  token: string;
  isAdmin: boolean;
}

const NEXT_STATUS_ACTION: Record<
  string,
  { next: "preparing" | "ready"; label: string } | undefined
> = {
  placed: { next: "preparing", label: "🍳 Start Preparing" },
  preparing: { next: "ready", label: "✅ Mark Ready" },
};

export default function StaffOrdersPanel({
  token,
  isAdmin,
}: StaffOrdersPanelProps) {
  const [orders, setOrders] = useState<Order[]>([]);
  const [restaurantFilter, setRestaurantFilter] = useState<string>("all");
  const [loading, setLoading] = useState(false);
  const [busyOrderId, setBusyOrderId] = useState<number | null>(null);
  const [refresh, setRefresh] = useState(0);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!token.trim()) {
      setOrders([]);
      return;
    }

    let isCurrent = true;

    const loadQueue = async () => {
      setLoading(true);
      setError(null);
      try {
        const data = await fetchManagedOrders(token);
        if (isCurrent) setOrders(data);
      } catch (err) {
        if (isCurrent) {
          setError(
            err instanceof Error ? err.message : "Failed to load order queue"
          );
        }
      } finally {
        if (isCurrent) setLoading(false);
      }
    };

    loadQueue();

    return () => {
      isCurrent = false;
    };
  }, [token, refresh]);

  const handleAdvanceStatus = async (
    orderId: number,
    nextStatus: "preparing" | "ready"
  ) => {
    setBusyOrderId(orderId);
    setError(null);
    try {
      const updated = await updateOrderStatus(orderId, nextStatus, token);
      setOrders((prev) =>
        prev.map((o) => (o.id === orderId ? updated : o))
      );
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to update order status"
      );
    } finally {
      setBusyOrderId(null);
    }
  };

  const handleAdminCancel = async (orderId: number) => {
    setBusyOrderId(orderId);
    setError(null);
    try {
      const updated = await cancelOrder(orderId, token);
      setOrders((prev) =>
        prev.map((o) => (o.id === orderId ? updated : o))
      );
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to cancel order"
      );
    } finally {
      setBusyOrderId(null);
    }
  };

  const restaurantOptions = Array.from(
    new Map(
      orders.map((o) => [
        o.restaurant_id,
        o.restaurant_name || `Tavern #${o.restaurant_id}`,
      ])
    ).entries()
  );

  const visibleOrders =
    restaurantFilter === "all"
      ? orders
      : orders.filter((o) => String(o.restaurant_id) === restaurantFilter);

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
        <h2 style={{ margin: 0, color: "#8b0000" }}>🍳 Galley Order Queue</h2>

        <div
          style={{
            display: "flex",
            gap: "0.75rem",
            alignItems: "center",
            flexWrap: "wrap",
          }}
        >
          {restaurantOptions.length > 1 && (
            <select
              value={restaurantFilter}
              onChange={(e) => setRestaurantFilter(e.target.value)}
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
              <option value="all">All Managed Taverns ({orders.length})</option>
              {restaurantOptions.map(([id, name]) => (
                <option key={id} value={String(id)}>
                  #{id} — {name}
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
            🔄 Refresh Queue
          </button>
        </div>
      </div>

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

      {!loading && visibleOrders.length === 0 && (
        <p style={{ fontStyle: "italic" }}>No orders in the management queue.</p>
      )}

      <div style={{ display: "flex", flexDirection: "column", gap: "1.25rem" }}>
        {visibleOrders.map((order) => {
          const itemsList = Array.isArray(order.items)
            ? order.items
            : Object.values(order.items);
          const statusLower = order.status.toLowerCase();
          const nextAction = NEXT_STATUS_ACTION[statusLower];
          const canAdminCancel = isAdmin && statusLower === "placed";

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
                  {order.restaurant_name && (
                    <span style={{ marginLeft: "0.5rem", fontWeight: 700 }}>
                      @ {order.restaurant_name}
                    </span>
                  )}
                  {order.customer_name && (
                    <span style={{ marginLeft: "0.5rem", color: "#555" }}>
                      ({order.customer_name})
                    </span>
                  )}
                  <div style={{ fontSize: "0.85rem", color: "#555", marginTop: "0.2rem" }}>
                    {new Date(order.created_at).toLocaleString()} • 📍{" "}
                    {order.delivery_address}
                  </div>
                </div>

                <span
                  style={{
                    backgroundColor:
                      statusLower === "cancelled" ? "#c62828" : "#3e2723",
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
                      {item.line_total ||
                        (item.unit_price ?? item.price ?? 0) * item.quantity}{" "}
                      Berries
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

                <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap", alignItems: "center" }}>
                  {nextAction && (
                    <button
                      type="button"
                      disabled={busyOrderId === order.id}
                      onClick={() =>
                        handleAdvanceStatus(order.id, nextAction.next)
                      }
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
                      {nextAction.label}
                    </button>
                  )}

                  {canAdminCancel && (
                    <button
                      type="button"
                      disabled={busyOrderId === order.id}
                      onClick={() => handleAdminCancel(order.id)}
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
                      {busyOrderId === order.id
                        ? "Scuttling..."
                        : "✖ Cancel Order"}
                    </button>
                  )}

                  {statusLower === "ready" && (
                    <span style={{ fontSize: "0.9rem", fontStyle: "italic", color: "#00695c", fontWeight: 600 }}>
                      Ready for Snail Delivery dispatch
                    </span>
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