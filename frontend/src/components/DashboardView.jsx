window.FindBack = window.FindBack || {};

window.FindBack.DashboardView = function DashboardView({ dashboard }) {
  if (!dashboard) return <div className="card muted">Loading dashboard analytics...</div>;

  const maxLoc = Math.max(1, ...(dashboard.common_loss_locations || []).map((l) => l.count));

  return (
    <div>
      <div className="grid-4">
        <div className="card">
          <div className="kpi-label">Open Cases</div>
          <div className="kpi-value" style={{ color: "#4f46e5" }}>{dashboard.open_cases}</div>
          <div className="muted">Active across all stages</div>
        </div>
        <div className="card">
          <div className="kpi-label">Pending Approvals</div>
          <div className="kpi-value" style={{ color: "#d97706" }}>{dashboard.pending_approvals}</div>
          <div className="muted">High-value, IDs & low-confidence</div>
        </div>
        <div className="card">
          <div className="kpi-label">Recovery Rate</div>
          <div className="kpi-value" style={{ color: "#059669" }}>{dashboard.recovery_rate_percent}%</div>
          <div className="muted">{dashboard.returned_count} of {dashboard.total_cases} returned</div>
        </div>
        <div className="card">
          <div className="kpi-label">Avg Return Time</div>
          <div className="kpi-value" style={{ color: "#0284c7" }}>{dashboard.avg_return_time_hours}h</div>
          <div className="muted">Report to desk handover</div>
        </div>
      </div>

      <div className="grid-2">
        <div className="card">
          <h2 className="card-title" style={{ marginBottom: 12 }}>Common Loss Locations</h2>
          {(dashboard.common_loss_locations || []).map((loc) => (
            <div className="bar-row" key={loc.location_name}>
              <div style={{ display: "flex", justifyContent: "space-between", fontSize: 13 }}>
                <span><strong>{loc.location_name}</strong></span>
                <span className="muted">{loc.count} reports</span>
              </div>
              <div className="bar-track">
                <div className="bar-fill" style={{ width: `${(loc.count / maxLoc) * 100}%` }} />
              </div>
            </div>
          ))}
        </div>

        <div className="card">
          <h2 className="card-title" style={{ marginBottom: 12 }}>Case State Breakdown</h2>
          <div style={{ display: "grid", gap: 8 }}>
            {Object.entries(dashboard.state_breakdown || {}).map(([state, count]) => (
              <div key={state} style={{ display: "flex", justifyContent: "space-between", padding: "6px 10px", background: "#f8fafc", borderRadius: 8 }}>
                <span>{state}</span>
                <strong>{count}</strong>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
};
