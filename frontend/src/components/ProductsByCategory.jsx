window.FindBack = window.FindBack || {};

window.FindBack.ProductsByCategory = function ProductsByCategory({ currentUser, selectedGroup = "all", onSelectGroup }) {
  const { useEffect, useState } = React;
  const { apiRequest } = window.FindBack;

  const [data, setData] = useState(null);
  const [localGroup, setLocalGroup] = useState(selectedGroup);
  const [error, setError] = useState(null);

  useEffect(() => {
    setLocalGroup(selectedGroup || "all");
  }, [selectedGroup]);

  const activeGroup = onSelectGroup ? selectedGroup : localGroup;
  const setActiveGroup = (grp) => {
    if (onSelectGroup) onSelectGroup(grp);
    else setLocalGroup(grp);
  };

  useEffect(() => {
    apiRequest("/api/products/by-category", {}, currentUser)
      .then(setData)
      .catch((err) => setError(err.message));
  }, [currentUser]);

  if (error) return <div className="alert alert-error">{error}</div>;
  if (!data) return <div className="card muted">Loading categorized products...</div>;

  const visibleGroups = activeGroup === "all"
    ? data.groups
    : data.groups.filter((g) => g.key === activeGroup);

  return (
    <div style={{ display: "grid", gap: 18 }}>
      <div className="card">
        <div className="card-header" style={{ marginBottom: 10 }}>
          <div>
            <h2 className="card-title">Products Divided by Category</h2>
            <p className="muted">
              All {data.total_items} lost &amp; found items grouped into Vehicles, Household, Electronics, Documents, Accessories &amp; Other.
            </p>
          </div>
          <span className="badge badge-privacy">Found photos masked pre-verification</span>
        </div>

        <div className="chip-row">
          <button
            className={`btn btn-sm ${activeGroup === "all" ? "btn-primary" : "btn-secondary"}`}
            onClick={() => setActiveGroup("all")}
          >
            All ({data.total_items})
          </button>
          {data.groups.map((g) => (
            <button
              key={g.key}
              className={`btn btn-sm ${activeGroup === g.key ? "btn-primary" : "btn-secondary"}`}
              onClick={() => setActiveGroup(g.key)}
            >
              {g.label} ({g.count})
            </button>
          ))}
        </div>
      </div>

      {visibleGroups.map((grp) => (
        <div key={grp.key} className="card">
          <div className="card-header">
            <h3 className="card-title">{grp.label}</h3>
            <span className="badge badge-match">{grp.count} item(s)</span>
          </div>
          {grp.items.length === 0 ? (
            <div className="muted">No items currently in {grp.label}.</div>
          ) : (
            <div className="grid-3">
              {grp.items.map((it) => (
                <div
                  key={it.id}
                  style={{
                    background: "#f8fafc",
                    border: "1px solid #e2e8f0",
                    borderRadius: 12,
                    padding: 14,
                    display: "flex",
                    flexDirection: "column",
                    justifyContent: "space-between",
                    gap: 8
                  }}
                >
                  <div>
                    <div style={{ display: "flex", justifyContent: "space-between", gap: 6, marginBottom: 6 }}>
                      <span className={`badge ${it.report_type === "lost" ? "badge-verifying" : "badge-approved"}`}>
                        {it.report_type.toUpperCase()}
                      </span>
                      <span className="chip">{it.category}</span>
                    </div>
                    <div style={{ fontWeight: 700, fontSize: 14, marginBottom: 4 }}>
                      {[it.colour, it.brand, it.category].filter(Boolean).join(" ")}
                    </div>
                    <div className="muted" style={{ fontSize: 13 }}>{it.description}</div>
                  </div>

                  <div>
                    {it.photo_masked ? (
                      <div className="masked-photo" style={{ padding: 10, fontSize: 11 }}>
                        Photo masked until verified
                      </div>
                    ) : it.photo_url ? (
                      <img src={it.photo_url} alt={it.category} className="item-photo" style={{ maxHeight: 110, width: "100%" }} />
                    ) : null}
                    <div className="muted" style={{ fontSize: 12, marginTop: 6 }}>
                      📍 {it.location_name} · Status: <strong>{it.status}</strong>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      ))}
    </div>
  );
};
