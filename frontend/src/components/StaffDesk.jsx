window.FindBack = window.FindBack || {};

window.FindBack.StaffDesk = function StaffDesk({ cases, auditLogs, currentUser, onRefresh }) {
  const { useState } = React;
  const { apiRequest, stateBadgeClass } = window.FindBack;
  const [notes, setNotes] = useState({});
  const [msg, setMsg] = useState(null);

  const pendingCases = cases.filter(
    (c) =>
      c.state === "Escalated" ||
      (c.requires_staff_approval && !c.staff_approved && !["Returned", "Rejected"].includes(c.state))
  );

  const handleDecision = async (caseId, decision) => {
    setMsg(null);
    try {
      await apiRequest(`/api/cases/${caseId}/staff/review`, {
        method: "POST",
        body: JSON.stringify({
          staff_id: currentUser.id,
          decision,
          note: notes[caseId] || `Reviewed by ${currentUser.name}`
        })
      }, currentUser);
      setMsg(`Case ${caseId.slice(0, 8)} ${decision}d by Desk Staff.`);
      onRefresh();
    } catch (err) {
      setMsg(err.message);
    }
  };

  return (
    <div style={{ display: "grid", gap: 20 }}>
      <div className="card">
        <div className="card-header">
          <div>
            <h2 className="card-title">Desk Staff Approval Queue</h2>
            <p className="muted">
              Mandatory staff sign-off for high-value items, ID documents, low-confidence matches, and escalated claims.
            </p>
          </div>
          <span className="badge badge-escalated">{pendingCases.length} Pending</span>
        </div>

        {msg && <div className="alert alert-info">{msg}</div>}
        {currentUser?.role !== "staff" && (
          <div className="alert alert-warn">
            Switch to <strong>Elena Brooks (Desk Staff)</strong> in the top-right role selector to approve or reject cases.
          </div>
        )}

        {pendingCases.length === 0 ? (
          <div className="muted">No cases awaiting staff approval right now.</div>
        ) : (
          <div style={{ display: "grid", gap: 14 }}>
            {pendingCases.map((c) => (
              <div key={c.id} className="card" style={{ background: "#f8fafc" }}>
                <div style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap", gap: 8 }}>
                  <div>
                    <span className={stateBadgeClass(c.state)}>{c.state}</span>{" "}
                    <strong>{c.found_item?.description || c.lost_item?.description || c.id}</strong>
                    <div className="muted" style={{ marginTop: 4 }}>
                      Match score: {Math.round(c.match_score * 100)}% | Attempts: {c.attempt_count} |
                      High value: {c.found_item?.is_high_value ? "Yes" : "No"} |
                      Contains ID: {c.found_item?.contains_id ? "Yes" : "No"}
                    </div>
                  </div>
                  {c.found_item?.photo_url && (
                    <img src={c.found_item.photo_url} alt="Redacted staff preview" style={{ height: 74, borderRadius: 8, border: "1px solid #cbd5e1" }} />
                  )}
                </div>

                {c.found_item?.hidden_details && Object.keys(c.found_item.hidden_details).length > 0 && (
                  <div className="chip-row" style={{ marginTop: 8 }}>
                    {Object.entries(c.found_item.hidden_details).map(([k, v]) => (
                      <span key={k} className="chip">Secret {k}: {String(v)}</span>
                    ))}
                  </div>
                )}

                <div style={{ marginTop: 10, display: "flex", gap: 8, flexWrap: "wrap" }}>
                  <input
                    className="form-control"
                    style={{ maxWidth: 320 }}
                    placeholder="Staff review note (e.g., Checked student ID against roster)"
                    value={notes[c.id] || ""}
                    onChange={(e) => setNotes((p) => ({ ...p, [c.id]: e.target.value }))}
                  />
                  <button
                    className="btn btn-emerald btn-sm"
                    disabled={currentUser?.role !== "staff"}
                    onClick={() => handleDecision(c.id, "approve")}
                  >
                    Approve Claim
                  </button>
                  <button
                    className="btn btn-rose btn-sm"
                    disabled={currentUser?.role !== "staff"}
                    onClick={() => handleDecision(c.id, "reject")}
                  >
                    Reject Claim
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      <div className="card">
        <h2 className="card-title" style={{ marginBottom: 10 }}>Audit Trail (Every Action Logged)</h2>
        <div className="table-wrap">
          <table className="table">
          <thead>
            <tr>
              <th>Action</th>
              <th>Actor Role</th>
              <th>Case</th>
              <th>Details</th>
            </tr>
          </thead>
          <tbody>
            {auditLogs.slice(0, 15).map((a) => (
              <tr key={a.id}>
                <td><strong>{a.action}</strong></td>
                <td>{a.actor_role}</td>
                <td><code>{a.case_id ? a.case_id.slice(0, 8) : "—"}</code></td>
                <td className="muted"><code>{JSON.stringify(a.details)}</code></td>
              </tr>
            ))}
          </tbody>
        </table>
        </div>
      </div>
    </div>
  );
};
