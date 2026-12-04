// src/components/DeliveriesPanel.tsx
import { useEffect, useState, FormEvent } from "react";
import { Delivery, DeliveryStatusUpdateValue, Driver } from "../types/delivery";
import {
  assignDriverToDelivery,
  createDeliveryForOrder,
  fetchDrivers,
  fetchOrderDelivery,
  updateDeliveryStatus,
} from "../api/deliveries";

interface DeliveriesPanelProps {
  token: string;
  isAdmin: boolean;
}

export default function DeliveriesPanel({ token, isAdmin }: DeliveriesPanelProps) {
  const [orderIdInput, setOrderIdInput] = useState("");
  const [activeDelivery, setActiveDelivery] = useState<Delivery | null>(null);
  const [drivers, setDrivers] = useState<Driver[]>([]);
  const [driverError, setDriverError] = useState<string | null>(null);
  const [selectedDriverId, setSelectedDriverId] = useState<string>("");
  const [driverRefresh, setDriverRefresh] = useState(0);
  const [loading, setLoading] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!isAdmin || !token.trim()) {
      setDrivers([]);
      setDriverError(null);
      return;
    }

    let isCurrent = true;

    const loadDrivers = async () => {
      setDriverError(null);
      try {
        const list = await fetchDrivers(token);
        if (!isCurrent) return;
        setDrivers(list);
        const firstActive = list.find((d) => d.active);
        if (firstActive && !selectedDriverId) {
          setSelectedDriverId(String(firstActive.id));
        }
      } catch (err) {
        if (isCurrent) {
          setDrivers([]);
          setDriverError(
            err instanceof Error ? err.message : "Failed to load couriers"
          );
        }
      }
    };

    loadDrivers();

    return () => {
      isCurrent = false;
    };
  }, [isAdmin, token, driverRefresh]);

  const handleLookup = async (e: FormEvent) => {
    e.preventDefault();
    const orderId = Number(orderIdInput);
    if (!orderId || orderId <= 0) return;

    setLoading(true);
    setError(null);
    setMessage(null);
    try {
      const delivery = await fetchOrderDelivery(orderId, token);
      setActiveDelivery(delivery);
    } catch (err) {
      setActiveDelivery(null);
      setError(err instanceof Error ? err.message : "Could not locate snail dispatch");
    } finally {
      setLoading(false);
    }
  };

  const handleCreateDelivery = async () => {
    const orderId = Number(orderIdInput);
    if (!isAdmin || !orderId || orderId <= 0) return;

    setLoading(true);
    setError(null);
    setMessage(null);
    try {
      const created = await createDeliveryForOrder(orderId, token);
      setActiveDelivery(created);
      setMessage(`Pending snail dispatch #${created.id} charted for Order #${orderId}!`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create delivery");
    } finally {
      setLoading(false);
    }
  };

  const handleAssignDriver = async (e: FormEvent) => {
    e.preventDefault();
    if (!isAdmin || !activeDelivery || !selectedDriverId) return;

    setLoading(true);
    setError(null);
    setMessage(null);
    try {
      const updated = await assignDriverToDelivery(
        activeDelivery.id,
        { driver_id: Number(selectedDriverId) },
        token
      );
      setActiveDelivery(updated);
      setMessage(`Courier #${updated.driver_id} assigned to Dispatch #${updated.id}!`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not assign courier");
    } finally {
      setLoading(false);
    }
  };

  const handleStatusUpdate = async (nextStatus: DeliveryStatusUpdateValue) => {
    if (!isAdmin || !activeDelivery) return;

    setLoading(true);
    setError(null);
    setMessage(null);
    try {
      const updated = await updateDeliveryStatus(
        activeDelivery.id,
        { status: nextStatus },
        token
      );
      setActiveDelivery(updated);
      if (nextStatus === "out_for_delivery") {
        setMessage(`Dispatch #${updated.id} is now out for delivery!`);
      } else {
        setMessage(
          `Dispatch #${updated.id} and Order #${updated.order_id} marked as delivered!`
        );
      }
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Could not update delivery status"
      );
    } finally {
      setLoading(false);
    }
  };

  const activeDrivers = drivers.filter((d) => d.active);
  const deliveryStatusLower = activeDelivery?.status.toLowerCase() ?? "";

  const primaryButtonStyle = {
    backgroundColor: "#8b0000",
    color: "#fff",
    border: "2px solid #3e2723",
    borderRadius: "4px",
    padding: "0.7rem 1.25rem",
    cursor: "pointer",
    fontWeight: "bold" as const,
    fontFamily: "inherit",
    boxShadow: "2px 2px 0px #3e2723",
  };

  const adminButtonStyle = {
    backgroundColor: "#3e2723",
    color: "#ffd700",
    border: "2px solid #8b0000",
    borderRadius: "4px",
    padding: "0.7rem 1.25rem",
    cursor: "pointer",
    fontWeight: "bold" as const,
    fontFamily: "inherit",
    boxShadow: "2px 2px 0px rgba(0,0,0,0.4)",
  };

  const completeButtonStyle = {
    backgroundColor: "#2e7d32",
    color: "#fff",
    border: "2px solid #1b5e20",
    borderRadius: "4px",
    padding: "0.7rem 1.25rem",
    cursor: "pointer",
    fontWeight: "bold" as const,
    fontFamily: "inherit",
    boxShadow: "2px 2px 0px rgba(0,0,0,0.35)",
  };

  return (
    <div>
      {/* Order Delivery Lookup & Admin Workflow */}
      <section
        style={{
          border: "3px dashed #8b0000",
          padding: "1.5rem",
          backgroundColor: "#fff8dc",
          borderRadius: "8px",
          marginBottom: isAdmin ? "2rem" : 0,
        }}
      >
        <h2 style={{ marginTop: 0, color: "#8b0000", borderBottom: "2px solid #a67b5b", paddingBottom: "0.5rem" }}>
          🐌 Transponder Snail Dispatch
        </h2>

        <form
          onSubmit={handleLookup}
          style={{ display: "flex", gap: "0.75rem", flexWrap: "wrap", alignItems: "center" }}
        >
          <input
            type="number"
            min={1}
            placeholder="Enter Order ID (e.g. 1)"
            value={orderIdInput}
            onChange={(e) => setOrderIdInput(e.target.value)}
            style={{
              padding: "0.7rem",
              width: 210,
              border: "2px solid #8b0000",
              borderRadius: "4px",
              backgroundColor: "#fff",
              color: "#3e2723",
              fontFamily: "inherit",
              fontSize: "1rem",
            }}
            required
          />
          <button type="submit" disabled={loading} style={primaryButtonStyle}>
            🔍 Track Dispatch
          </button>

          {isAdmin && (
            <button
              type="button"
              onClick={handleCreateDelivery}
              disabled={loading || !orderIdInput}
              style={adminButtonStyle}
            >
              ⚓ Chart Delivery (Admiral)
            </button>
          )}
        </form>

        {error && (
          <p
            style={{
              color: "#c62828",
              fontWeight: "bold",
              backgroundColor: "#ffebee",
              padding: "0.75rem 1rem",
              borderRadius: "4px",
              border: "2px solid #c62828",
              marginTop: "1rem",
              marginBottom: 0,
            }}
          >
            🚨 {error}
          </p>
        )}

        {message && (
          <p
            style={{
              color: "#1b5e20",
              fontWeight: "bold",
              backgroundColor: "#e8f5e9",
              padding: "0.75rem 1rem",
              borderRadius: "4px",
              border: "2px solid #2e7d32",
              marginTop: "1rem",
              marginBottom: 0,
            }}
          >
            ✅ {message}
          </p>
        )}

        {activeDelivery && (
          <div
            style={{
              marginTop: "1.25rem",
              padding: "1.25rem",
              backgroundColor: "#fdf6e3",
              border: "3px solid #3e2723",
              borderRadius: "6px",
              boxShadow: "4px 4px 0px rgba(62,39,35,0.85)",
              color: "#3e2723",
            }}
          >
            <div style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: "0.5rem", marginBottom: "0.75rem" }}>
              <strong style={{ fontSize: "1.2rem", color: "#8b0000" }}>
                Dispatch #{activeDelivery.id} (Order #{activeDelivery.order_id})
              </strong>
              <span
                style={{
                  backgroundColor:
                    deliveryStatusLower === "delivered" ? "#2e7d32" : "#3e2723",
                  color:
                    deliveryStatusLower === "delivered" ? "#fff" : "#ffd700",
                  padding: "0.2rem 0.7rem",
                  borderRadius: "4px",
                  fontWeight: "bold",
                  textTransform: "uppercase",
                  fontSize: "0.85rem",
                  border: "1px solid #ffd700",
                }}
              >
                {activeDelivery.status.replace(/_/g, " ")}
              </span>
            </div>

            <div style={{ fontSize: "1rem", fontWeight: 600 }}>
              Assigned Courier:{" "}
              <span style={{ color: activeDelivery.driver_id ? "#1b5e20" : "#8b0000" }}>
                {activeDelivery.driver_id ? `Courier #${activeDelivery.driver_id}` : "Unassigned"}
              </span>
            </div>

            {/* Step 1: Pending -> Assign Driver */}
            {isAdmin && deliveryStatusLower === "pending" && (
              <div style={{ marginTop: "1rem", paddingTop: "1rem", borderTop: "1px dashed #a67b5b" }}>
                {activeDrivers.length > 0 ? (
                  <form
                    onSubmit={handleAssignDriver}
                    style={{ display: "flex", gap: "0.75rem", flexWrap: "wrap", alignItems: "center" }}
                  >
                    <select
                      value={selectedDriverId}
                      onChange={(e) => setSelectedDriverId(e.target.value)}
                      style={{
                        padding: "0.65rem",
                        border: "2px solid #8b0000",
                        borderRadius: "4px",
                        backgroundColor: "#fff",
                        color: "#3e2723",
                        fontWeight: "bold",
                        fontFamily: "inherit",
                      }}
                    >
                      {activeDrivers.map((driver) => (
                        <option key={driver.id} value={driver.id}>
                          #{driver.id} — {driver.name}
                        </option>
                      ))}
                    </select>
                    <button type="submit" disabled={loading} style={adminButtonStyle}>
                      🏴‍☠️ Assign Courier
                    </button>
                  </form>
                ) : (
                  <p style={{ margin: 0, fontStyle: "italic", color: "#555" }}>
                    No active couriers available at port.
                  </p>
                )}
              </div>
            )}

            {/* Step 2: Assigned -> Dispatch (Out for Delivery) */}
            {isAdmin && deliveryStatusLower === "assigned" && (
              <div style={{ marginTop: "1rem", paddingTop: "1rem", borderTop: "1px dashed #a67b5b" }}>
                <button
                  type="button"
                  disabled={loading}
                  onClick={() => handleStatusUpdate("out_for_delivery")}
                  style={adminButtonStyle}
                >
                  🐌 Dispatch Snail (Out for Delivery)
                </button>
              </div>
            )}

            {/* Step 3: Out for Delivery -> Complete (Delivered) */}
            {isAdmin && deliveryStatusLower === "out_for_delivery" && (
              <div style={{ marginTop: "1rem", paddingTop: "1rem", borderTop: "1px dashed #a67b5b" }}>
                <button
                  type="button"
                  disabled={loading}
                  onClick={() => handleStatusUpdate("delivered")}
                  style={completeButtonStyle}
                >
                  🏁 Complete Delivery (Mark Delivered)
                </button>
              </div>
            )}

            {/* Step 4: Delivered */}
            {deliveryStatusLower === "delivered" && (
              <div
                style={{
                  marginTop: "0.85rem",
                  paddingTop: "0.75rem",
                  borderTop: "1px dashed #a67b5b",
                  color: "#1b5e20",
                  fontWeight: "bold",
                  fontSize: "0.95rem",
                }}
              >
                ✅ Booty delivered! Both dispatch and order are complete.
              </div>
            )}
          </div>
        )}
      </section>

      {/* Admin Driver Roster */}
      {isAdmin && (
        <section
          style={{
            border: "2px solid #a67b5b",
            padding: "1.5rem",
            backgroundColor: "#fdf6e3",
            borderRadius: "8px",
          }}
        >
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", borderBottom: "2px solid #a67b5b", paddingBottom: "0.75rem" }}>
            <h3 style={{ margin: 0, color: "#3e2723", fontSize: "1.3rem" }}>
              ⛵ Fleet Couriers
              {!driverError && ` (${activeDrivers.length} Active / ${drivers.length} Total)`}
            </h3>
            <button
              type="button"
              onClick={() => setDriverRefresh((prev) => prev + 1)}
              disabled={loading}
              style={{
                border: "2px solid #3e2723",
                padding: "0.45rem 0.9rem",
                cursor: "pointer",
                backgroundColor: "#fff8dc",
                borderRadius: "4px",
                fontWeight: "bold",
                color: "#3e2723",
                fontFamily: "inherit",
              }}
            >
              🔄 Refresh Roster
            </button>
          </div>

          {driverError ? (
            <p
              style={{
                color: "#c62828",
                fontWeight: "bold",
                backgroundColor: "#ffebee",
                padding: "0.75rem 1rem",
                borderRadius: "4px",
                border: "2px solid #c62828",
                marginTop: "0.75rem",
                marginBottom: 0,
              }}
            >
              🚨 {driverError}
            </p>
          ) : drivers.length === 0 ? (
            <p style={{ fontStyle: "italic", color: "#3e2723", marginBottom: 0 }}>
              No couriers found in the manifest.
            </p>
          ) : (
            <ul style={{ listStyle: "none", padding: 0, margin: "0.75rem 0 0 0" }}>
              {drivers.map((driver) => (
                <li
                  key={driver.id}
                  style={{
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "center",
                    padding: "0.65rem 0",
                    borderBottom: "1px dashed #a67b5b",
                    color: "#3e2723",
                  }}
                >
                  <span>
                    <strong style={{ color: "#8b0000" }}>#{driver.id}</strong> — <strong>{driver.name}</strong>
                  </span>
                  <span
                    style={{
                      backgroundColor: driver.active ? "#2e7d32" : "#757575",
                      color: "#fff",
                      padding: "0.2rem 0.6rem",
                      borderRadius: "4px",
                      fontSize: "0.85rem",
                      fontWeight: "bold",
                    }}
                  >
                    {driver.active ? "On Duty" : "Off Duty"}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </section>
      )}
    </div>
  );
}