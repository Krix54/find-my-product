window.FindBack = window.FindBack || {};

window.FindBack.AgentsHub = function AgentsHub({ cases, currentUser, onRefresh }) {
  const { useEffect, useState } = React;
  const { apiRequest } = window.FindBack;

  const [roster, setRoster] = useState(null);
  const [selectedCaseId, setSelectedCaseId] = useState(cases[0]?.id || "");
  const [intakeDesc, setIntakeDesc] = useState("Lost matte black Sony WH-1000XM5 headphones with small scuff near Student Union");
  const [intakeType, setIntakeType] = useState("lost");
  const [consoleOut, setConsoleOut] = useState(null);
  const [runningAgent, setRunningAgent] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    apiRequest("/api/agents/roster", {}, currentUser)
      .then(setRoster)
      .catch((err) => setError(err.message));
  }, [currentUser, cases.length]);

  useEffect(() => {
    if (!selectedCaseId && cases.length > 0) {
      setSelectedCaseId(cases[0].id);
    }
  }, [cases, selectedCaseId]);

  const invokeAgent = async (agentId, extra = {}) => {
    setRunningAgent(agentId);
    setError(null);
    try {
      const res = await apiRequest("/api/agents/invoke", {
        method: "POST",
        body: JSON.stringify({
          agent: agentId,
          case_id: selectedCaseId || null,
          actor_id: currentUser?.id || "user-staff-elena",
          actor_role: currentUser?.role || "staff",
          ...extra
        })
      }, currentUser);
      setConsoleOut(res);
      if (onRefresh) onRefresh();
    } catch (err) {
      setError(err.message);
    } finally {
      setRunningAgent(null);
    }
  };

  const selectedCase = cases.find((c) => c.id === selectedCaseId);

  return (
    <div style={{ display: "grid", gap: 20 }}>
      <div className="card-dark">
        <div className="card-header">
          <div>
            <div className="hero-pill" style={{ marginBottom: 8 }}>
              <span className="pulse-dot" />
              LangGraph StateGraph Live
            </div>
            <h2 className="card-title" style={{ fontSize: 20, color: "#fff" }}>
              AI Agents Command Center
            </h2>
            <p className="muted-light" style={{ margin: "4px 0 0" }}>
              Directly inspect, trigger, and audit all 5 specialized FindBack agents or re-run the full LangGraph orchestrator on any case.
            </p>
          </div>
          {roster && (
            <div style={{ textAlign: "right" }}>
              <div style={{ fontSize: 22, fontWeight: 800, color: "#a5b4fc" }}>{roster.agents.length} Active Agents</div>
              <div className="muted-light">{roster.stats.audit_events} audit events logged</div>
            </div>
          )}
        </div>

        <div className="pipeline-flow">
          {(roster?.topology?.nodes || ["START", "intake", "matching", "case_sync", "notify", "verification", "recovery", "END"]).map((node, idx, arr) => (
            <React.Fragment key={node}>
              <span className={`pipeline-node ${selectedCase?.workflow_trace?.some((t) => t.toLowerCase().includes(node.toLowerCase())) ? "active" : ""}`}>
                {node}
              </span>
              {idx < arr.length - 1 && <span className="pipeline-arrow">→</span>}
            </React.Fragment>
          ))}
        </div>

        <div className="grid-2" style={{ gap: 14, alignItems: "end" }}>
          <div className="form-group" style={{ marginBottom: 0 }}>
            <label style={{ color: "#cbd5e1" }}>Target Case for Agent Execution</label>
            <select
              className="form-control"
              style={{ background: "#0f172a", color: "#fff", borderColor: "#334155" }}
              value={selectedCaseId}
              onChange={(e) => setSelectedCaseId(e.target.value)}
            >
              {cases.map((c) => (
                <option key={c.id} value={c.id}>
                  [{c.state}] {c.lost_item?.description?.slice(0, 52) || c.id}
                </option>
              ))}
            </select>
          </div>

          <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
            <button
              className="btn btn-primary"
              disabled={!selectedCaseId || runningAgent === "orchestrator"}
              onClick={() => invokeAgent("orchestrator")}
            >
              {runningAgent === "orchestrator" ? "Running LangGraph..." : "Re-run Full LangGraph Orchestrator"}
            </button>
            <button
              className="btn btn-dark"
              disabled={!selectedCaseId || runningAgent === "matching"}
              onClick={() => invokeAgent("matching")}
            >
              {runningAgent === "matching" ? "Scoring..." : "Run Matching Agent"}
            </button>
          </div>
        </div>
      </div>

      {error && <div className="alert alert-error">{error}</div>}

      <div className="grid-3">
        {(roster?.agents || []).map((ag) => (
          <div key={ag.id} className="card" style={{ display: "flex", flexDirection: "column", justifyContent: "space-between" }}>
            <div>
              <div className="card-header" style={{ marginBottom: 8 }}>
                <div>
                  <span className="badge badge-match" style={{ marginBottom: 6 }}>Agent {ag.step}</span>
                  <h3 className="card-title">{ag.name}</h3>
                </div>
                <span className="badge badge-approved">● {ag.status}</span>
              </div>
              <div style={{ fontSize: 12, fontWeight: 700, color: "#4f46e5", marginBottom: 6 }}>{ag.role}</div>
              <p className="muted" style={{ marginTop: 0 }}>{ag.description}</p>
              <div className="chip-row" style={{ marginBottom: 12 }}>
                <span className="chip">Provider: {ag.provider}</span>
                <span className="chip">Runs: {ag.invocations}</span>
              </div>
            </div>

            <div style={{ borderTop: "1px solid #e2e8f0", paddingTop: 12 }}>
              {ag.id === "intake" && (
                <div style={{ display: "grid", gap: 8 }}>
                  <input
                    className="form-control"
                    style={{ fontSize: 12, padding: "7px 9px" }}
                    value={intakeDesc}
                    onChange={(e) => setIntakeDesc(e.target.value)}
                    placeholder="Test description for Intake Agent..."
                  />
                  <div style={{ display: "flex", gap: 6 }}>
                    <select
                      className="form-control"
                      style={{ fontSize: 12, padding: "6px 8px", maxWidth: 110 }}
                      value={intakeType}
                      onChange={(e) => setIntakeType(e.target.value)}
                    >
                      <option value="lost">lost</option>
                      <option value="found">found</option>
                    </select>
                    <button
                      className="btn btn-primary btn-sm"
                      style={{ flex: 1 }}
                      disabled={runningAgent === "intake"}
                      onClick={() => invokeAgent("intake", { description: intakeDesc, report_type: intakeType })}
                    >
                      {runningAgent === "intake" ? "Running..." : "Invoke Intake Agent"}
                    </button>
                  </div>
                </div>
              )}

              {ag.id === "matching" && (
                <button
                  className="btn btn-primary btn-sm"
                  style={{ width: "100%" }}
                  disabled={!selectedCaseId || runningAgent === "matching"}
                  onClick={() => invokeAgent("matching")}
                >
                  {runningAgent === "matching" ? "Computing..." : "Score Opposite Matches"}
                </button>
              )}

              {ag.id === "verification" && (
                <button
                  className="btn btn-primary btn-sm"
                  style={{ width: "100%" }}
                  disabled={!selectedCaseId || runningAgent === "verification"}
                  onClick={() => invokeAgent("verification")}
                >
                  {runningAgent === "verification" ? "Generating..." : "Generate Challenge Questions"}
                </button>
              )}

              {ag.id === "notification" && (
                <button
                  className="btn btn-primary btn-sm"
                  style={{ width: "100%" }}
                  disabled={!selectedCaseId || runningAgent === "notification"}
                  onClick={() => invokeAgent("notification", { event: "possible_match" })}
                >
                  {runningAgent === "notification" ? "Dispatching..." : "Dispatch In-App + Email Alert"}
                </button>
              )}

              {ag.id === "recovery" && (
                <button
                  className="btn btn-emerald btn-sm"
                  style={{ width: "100%" }}
                  disabled={!selectedCaseId || runningAgent === "recovery"}
                  onClick={() => invokeAgent("recovery")}
                >
                  {runningAgent === "recovery" ? "Scheduling..." : "Issue Pickup QR & OTP"}
                </button>
              )}
            </div>
          </div>
        ))}
      </div>

      <div className="card-dark">
        <div className="card-header" style={{ marginBottom: 10 }}>
          <div>
            <h3 className="card-title" style={{ color: "#fff" }}>Live Agent Execution Output</h3>
            <p className="muted-light" style={{ margin: 0 }}>Structured payload returned by the last invoked agent.</p>
          </div>
          {consoleOut && <span className="badge badge-approved">{consoleOut.agent} · {consoleOut.status}</span>}
        </div>
        <div className="json-console">
          {consoleOut
            ? JSON.stringify(consoleOut, null, 2)
            : "// Click any agent button above to invoke it directly and inspect its live output."}
        </div>
      </div>
    </div>
  );
};
