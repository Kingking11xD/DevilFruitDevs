import { useEffect, useState } from "react";
import { OrderCounts, RestaurantRevenue, TopItem } from "../types/report";
import {
  fetchOrderCountsReport,
  fetchRevenueReport,
  fetchTopItemsReport,
} from "../api/reports";

interface ReportsPanelProps {
  token: string;
}

export default function ReportsPanel({ token }: ReportsPanelProps) {
  const [revenue, setRevenue] = useState<RestaurantRevenue[]>([]);
  const [topItems, setTopItems] = useState<TopItem[]>([]);
  const [orderCounts, setOrderCounts] = useState<OrderCounts>({
    placed: 0,
    preparing: 0,
    ready: 0,
    out_for_delivery: 0,
    delivered: 0,
    cancelled: 0,
  });
  const [refresh, setRefresh] = useState(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!token.trim()) {
      setError("Sign in as Fleet Admiral to inspect treasury reports.");
      return;
    }

    let isCurrent = true;

    const loadReports = async () => {
      setLoading(true);
      setError(null);
      try {
        const [revData, itemsData, countsData] = await Promise.all([
          fetchRevenueReport(token),
          fetchTopItemsReport(token),
          fetchOrderCountsReport(token),
        ]);

        if (isCurrent) {
          setRevenue(revData);
          setTopItems(itemsData);
          setOrderCounts(countsData);
        }
      } catch (err) {
        if (isCurrent) {
          setError(err instanceof Error ? err.message : "Failed to load fleet reports");
        }
      } finally {
        if (isCurrent) {
          setLoading(false);
        }
      }
    };

    loadReports();

    return () => {
      isCurrent = false;
    };
  }, [token, refresh]);

  return (
    <div style={{ color: "#3e2723" }}>
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          borderBottom: "3px dashed #8b0000",
          paddingBottom: "1rem",
          marginBottom: "1.75rem",
          flexWrap: "wrap",
          gap: "1rem",
        }}
      >
        <h2 style={{ margin: 0, color: "#8b0000", fontSize: "1.8rem" }}>
          📊 Fleet Treasury & Reports
        </h2>
        <button
          type="button"
          onClick={() => setRefresh((prev) => prev + 1)}
          disabled={loading}
          style={{
            backgroundColor: "#3e2723",
            color: "#ffd700",
            border: "2px solid #8b0000",
            borderRadius: "4px",
            padding: "0.6rem 1.2rem",
            cursor: "pointer",
            fontWeight: "bold",
            fontFamily: "inherit",
            boxShadow: "2px 2px 0px rgba(0,0,0,0.4)",
          }}
        >
          🔄 Refresh Ledger
        </button>
      </div>

      {loading && (
        <p style={{ textAlign: "center", fontWeight: "bold", fontSize: "1.2rem" }}>
          ⏳ Tallying the Berries...
        </p>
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

      {/* Order Counts Across Lifecycle Statuses */}
      <section
        style={{
          border: "2px solid #a67b5b",
          padding: "1.5rem",
          backgroundColor: "#fff8dc",
          borderRadius: "8px",
          marginBottom: "2rem",
        }}
      >
        <h3 style={{ marginTop: 0, color: "#3e2723", borderBottom: "2px solid #a67b5b", paddingBottom: "0.5rem" }}>
          📜 Order Log Breakdown
        </h3>
        <div
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(auto-fit, minmax(125px, 1fr))",
            gap: "1rem",
          }}
        >
          {Object.entries(orderCounts).map(([status, count]) => (
            <div
              key={status}
              style={{
                backgroundColor: "#fdf6e3",
                border: "2px solid #3e2723",
                borderRadius: "6px",
                padding: "0.85rem 0.5rem",
                textAlign: "center",
                boxShadow: "3px 3px 0px rgba(62,39,35,0.85)",
              }}
            >
              <div style={{ fontSize: "1.6rem", fontWeight: "bold", color: "#8b0000" }}>
                {count}
              </div>
              <div
                style={{
                  fontSize: "0.85rem",
                  fontWeight: "bold",
                  color: "#3e2723",
                  textTransform: "uppercase",
                  marginTop: "0.25rem",
                }}
              >
                {status.replace(/_/g, " ")}
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* Restaurant Revenue in Whole Berries */}
      <section
        style={{
          border: "2px solid #a67b5b",
          padding: "1.5rem",
          backgroundColor: "#fdf6e3",
          borderRadius: "8px",
          marginBottom: "2rem",
        }}
      >
        <h3 style={{ marginTop: 0, color: "#3e2723", borderBottom: "2px solid #a67b5b", paddingBottom: "0.5rem" }}>
          💰 Tavern Bounty Revenue (Delivered Orders)
        </h3>
        {revenue.length === 0 ? (
          <p style={{ fontStyle: "italic", marginBottom: 0 }}>No delivered orders recorded yet.</p>
        ) : (
          <table style={{ width: "100%", borderCollapse: "collapse", textAlign: "left" }}>
            <thead>
              <tr style={{ backgroundColor: "#3e2723", color: "#ffd700" }}>
                <th style={{ padding: "0.65rem 0.75rem" }}>ID</th>
                <th style={{ padding: "0.65rem 0.75rem" }}>Tavern</th>
                <th style={{ padding: "0.65rem 0.75rem", textAlign: "right" }}>Revenue</th>
              </tr>
            </thead>
            <tbody>
              {revenue.map((row) => (
                <tr key={row.restaurant_id} style={{ borderBottom: "1px dashed #a67b5b" }}>
                  <td style={{ padding: "0.65rem 0.75rem", fontWeight: "bold", color: "#8b0000" }}>
                    #{row.restaurant_id}
                  </td>
                  <td style={{ padding: "0.65rem 0.75rem", fontWeight: 600 }}>
                    {row.restaurant_name}
                  </td>
                  <td style={{ padding: "0.65rem 0.75rem", textAlign: "right", fontWeight: "bold", color: "#1b5e20" }}>
                    {row.revenue.toLocaleString()} Berries
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>

      {/* Top Menu Items */}
      <section
        style={{
          border: "2px solid #a67b5b",
          padding: "1.5rem",
          backgroundColor: "#fdf6e3",
          borderRadius: "8px",
        }}
      >
        <h3 style={{ marginTop: 0, color: "#3e2723", borderBottom: "2px solid #a67b5b", paddingBottom: "0.5rem" }}>
          🍖 Most Plundered Grub (Delivered Orders)
        </h3>
        {topItems.length === 0 ? (
          <p style={{ fontStyle: "italic", marginBottom: 0 }}>No delivered items recorded yet.</p>
        ) : (
          <table style={{ width: "100%", borderCollapse: "collapse", textAlign: "left" }}>
            <thead>
              <tr style={{ backgroundColor: "#3e2723", color: "#ffd700" }}>
                <th style={{ padding: "0.65rem 0.75rem" }}>Item ID</th>
                <th style={{ padding: "0.65rem 0.75rem" }}>Dish</th>
                <th style={{ padding: "0.65rem 0.75rem", textAlign: "right" }}>Quantity Sold</th>
              </tr>
            </thead>
            <tbody>
              {topItems.map((item) => (
                <tr key={item.menu_item_id} style={{ borderBottom: "1px dashed #a67b5b" }}>
                  <td style={{ padding: "0.65rem 0.75rem", fontWeight: "bold", color: "#8b0000" }}>
                    #{item.menu_item_id}
                  </td>
                  <td style={{ padding: "0.65rem 0.75rem", fontWeight: 600 }}>
                    {item.name}
                  </td>
                  <td style={{ padding: "0.65rem 0.75rem", textAlign: "right", fontWeight: "bold" }}>
                    {item.quantity}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
    </div>
  );
}