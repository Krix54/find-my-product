window.FindBack = window.FindBack || {};

window.FindBack.CasesBoard = function CasesBoard({ cases, currentUser, onRefresh }) {
  const { useState } = React;
  const { apiRequest, stateBadgeClass } = window.FindBack;

  const [answersByCase, setAnswersByCase] = useState({});
  const [feedback, setFeedback] = useState({});
  const [pickupLocation, setPickupLocation] = useState("Main Campus Lost & Found Desk (Student Center Room 102)");
  const [otpInputs, setOtpInputs] = useState({});

  const LIFECYCLE_STEPS = ["Open", "Possible match", "Verifying", "Approved", "Pickup scheduled", "Returned"];

  const renderStepper = (state) => {
    const isRejected = state === "Rejected";
    const isEscalated = state === "Escalated";
    const activeIdx = isEscalated ? 2 : isRejected ? 2 : Math.max(0, LIFECYCLE_STEPS.indexOf(state));

    return (
      <div className="stepper">
        {LIFECYCLE_STEPS.map((step, idx) => {
          const isDone = !isRejected && idx < activeIdx;
          const isCurr = idx === activeIdx;
          const cls = isRejected && isCurr ? "alert" : isCurr ? "current" : isDone ? "done" : "";
          const label = isEscalated && isCurr ? "Escalated (Staff)" : isRejected && isCurr ? "Rejected" : step;
          return (
            <React.Fragment key={step}>
              <div className={`step-node ${cls}`}>
                <span className="step-dot" />
                <span>{label}</span>
              </div>
              {idx < LIFECYCLE_STEPS.length - 1 && <div className="step-sep" />}
            </React.Fragment>
          );
        })}
      </div>
    );
  };

  const setCaseFeedback = (caseId, msg, isError = false) => {
    setFeedback((prev) => ({ ...prev, [caseId]: { msg, isError } }));
  };

  const handleStartVerification = async (caseId) => {
    try {
      await apiRequest(`/api/cases/${caseId}/verify/start`, { method: "POST" }, currentUser);
      setCaseFeedback(caseId, "Verification questions generated from private item details.");
      onRefresh();
    } catch (err) {
      setCaseFeedback(caseId, err.message, true);
    }
  };

  const handleAnswerChange = (caseId, qid, val) => {
    setAnswersByCase((prev) => ({
      ...prev,
      [caseId]: { ...(prev[caseId] || {}), [qid]: val }
    }));
  };

  const handleSubmitVerification = async (c) => {
    const latestSession = c.verification_sessions?.[c.verification_sessions.length - 1];
    if (!latestSession) return;
    const ansMap = answersByCase[c.id] || {};
    const answers = latestSession.questions.map((q) => ({ id: q.id, answer: ansMap[q.id] || "" }));
    try {
      const res = await apiRequest(`/api/cases/${c.id}/verify/submit`, {
        method: "POST",
        body: JSON.stringify({ claimant_id: currentUser.id, answers })
      }, currentUser);
      const ev = res.evaluation;
      setCaseFeedback(
        c.id,
        `Score ${(ev.score * 100).toFixed(0)}%: ${ev.reasoning} Case is now '${res.case.state}'.`,
        !ev.passed
      );
      onRefresh();
    } catch (err) {
      setCaseFeedback(c.id, err.message, true);
    }
  };

  const handleSchedulePickup = async (caseId) => {
    try {
      await apiRequest(`/api/cases/${caseId}/handover/schedule`, {
        method: "POST",
        body: JSON.stringify({ actor_id: currentUser.id, pickup_location: pickupLocation })
      }, currentUser);
      setCaseFeedback(caseId, "Pickup scheduled and one-time QR + OTP issued!");
      onRefresh();
    } catch (err) {
      setCaseFeedback(caseId, err.message, true);
    }
  };

  const handleConfirmHandover = async (c) => {
    try {
      const otp = otpInputs[c.id] || "";
      await apiRequest(`/api/cases/${c.id}/handover/confirm`, {
        method: "POST",
        body: JSON.stringify({
          staff_id: currentUser.id,
          otp_code: otp || null,
          qr_token: !otp && c.handover?.qr_token ? c.handover.qr_token : null
        })
      }, currentUser);
      setCaseFeedback(c.id, "Handover confirmed! Case closed as Returned.");
      onRefresh();
    } catch (err) {
      setCaseFeedback(c.id, err.message, true);
    }
  };

  return (
    <div style={{ display: "grid", gap: 18 }}>
      {cases.length === 0 && (
        <div className="card muted">No cases recorded yet. Submit a lost or found report to start matching.</div>
      )}

      {cases.map((c) => {
        const latestSession = c.verification_sessions?.[c.verification_sessions.length - 1];
        const activeQuestions = latestSession && (!latestSession.answers || latestSession.answers.length === 0)
          ? latestSession.questions
          : null;
        const fb = feedback[c.id];

        return (
          <div key={c.id} className="card">
            <div className="card-header" style={{ marginBottom: 4 }}>
              <div>
                <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                  <span className={stateBadgeClass(c.state)}>{c.state}</span>
                  <strong style={{ fontSize: 16 }}>
                    {c.lost_item ? `${c.lost_item.colour} ${c.lost_item.brand} ${c.lost_item.category}`.trim() : `Case ${c.id.slice(0, 8)}`}
                  </strong>
                  {c.requires_staff_approval && (
                    <span className="badge badge-escalated">Staff Approval Gate</span>
                  )}
                  <span className="muted">Attempts: {c.attempt_count}/{c.max_attempts}</span>
                </div>
                <div className="muted" style={{ marginTop: 4 }}>
                  Case ID: <code>{c.id}</code> | Match confidence: <strong>{Math.round(c.match_score * 100)}%</strong>
                  {c.distance_meters != null && ` | Distance: ${c.distance_meters}m`}
                </div>
              </div>
              <div className="chip-row">
                {(c.workflow_trace || []).slice(-3).map((step, idx) => (
                  <span key={idx} className="chip">{step}</span>
                ))}
              </div>
            </div>

            {renderStepper(c.state)}

            {fb && (
              <div className={`alert ${fb.isError ? "alert-error" : "alert-info"}`}>{fb.msg}</div>
            )}

            <div className="grid-2">
              <div style={{ background: "#f8fafc", padding: 14, borderRadius: 10, border: "1px solid #e2e8f0" }}>
                <div style={{ fontWeight: 700, fontSize: 13, marginBottom: 6 }}>Lost Report ({c.owner_name || "Owner"})</div>
                {c.lost_item ? (
                  <>
                    <div style={{ fontSize: 14 }}>{c.lost_item.description}</div>
                    <div className="muted" style={{ marginTop: 6 }}>
                      Location: {c.lost_item.location_name} | Category: {c.lost_item.category}
                    </div>
                  </>
                ) : <div className="muted">Pending owner link</div>}
              </div>

              <div style={{ background: "#f8fafc", padding: 14, borderRadius: 10, border: "1px solid #e2e8f0" }}>
                <div style={{ fontWeight: 700, fontSize: 13, marginBottom: 6 }}>
                  Found Submission ({c.finder_name || "Unmatched"})
                </div>
                {c.found_item ? (
                  <>
                    <div style={{ fontSize: 14 }}>{c.found_item.description}</div>
                    <div className="muted" style={{ marginTop: 6, marginBottom: 8 }}>
                      Location: {c.found_item.location_name} | PII Redacted: {c.found_item.pii_redacted ? "Yes" : "No"}
                    </div>
                    {c.found_item.photo_masked ? (
                      <div className="masked-photo">
                        Found item photo & hidden details are <strong>masked</strong> until ownership verification succeeds.
                      </div>
                    ) : c.found_item.photo_url ? (
                      <img src={c.found_item.photo_url} alt="Found item redacted preview" className="item-photo" />
                    ) : null}
                  </>
                ) : (
                  <div className="muted">No matching found submission yet.</div>
                )}
              </div>
            </div>

            {c.match_reasons?.length > 0 && (
              <div className="chip-row" style={{ marginTop: 10 }}>
                {c.match_reasons.map((r, i) => <span key={i} className="chip">{r}</span>)}
              </div>
            )}

            <div style={{ marginTop: 14, display: "flex", gap: 10, flexWrap: "wrap", alignItems: "center" }}>
              {c.found_item && ["Possible match", "Verifying"].includes(c.state) && !activeQuestions && c.attempt_count < c.max_attempts && (
                <button className="btn btn-primary btn-sm" onClick={() => handleStartVerification(c.id)}>
                  {c.attempt_count > 0 ? "Retry Verification Questions" : "Start Ownership Verification"}
                </button>
              )}

              {c.state === "Approved" && (
                <>
                  <input
                    className="form-control"
                    style={{ maxWidth: 340 }}
                    value={pickupLocation}
                    onChange={(e) => setPickupLocation(e.target.value)}
                  />
                  <button className="btn btn-emerald btn-sm" onClick={() => handleSchedulePickup(c.id)}>
                    Schedule Pickup & Issue QR/OTP
                  </button>
                </>
              )}
            </div>

            {activeQuestions && (
              <div className="card" style={{ marginTop: 12, background: "#fffbeb", borderColor: "#fde68a" }}>
                <div style={{ fontWeight: 700, marginBottom: 8 }}>
                  Verification Challenge (Attempt {c.attempt_count + 1} of {c.max_attempts})
                </div>
                {activeQuestions.map((q) => (
                  <div className="form-group" key={q.id}>
                    <label>{q.prompt}</label>
                    <input
                      className="form-control"
                      placeholder="Enter your answer..."
                      value={(answersByCase[c.id] || {})[q.id] || ""}
                      onChange={(e) => handleAnswerChange(c.id, q.id, e.target.value)}
                    />
                  </div>
                ))}
                <button className="btn btn-primary btn-sm" onClick={() => handleSubmitVerification(c)}>
                  Submit Verification Answers
                </button>
              </div>
            )}

            {c.handover && (
              <div className="qr-box" style={{ marginTop: 14 }}>
                {c.handover.qr_svg && (
                  <div dangerouslySetInnerHTML={{ __html: c.handover.qr_svg }} />
                )}
                <div>
                  <div style={{ fontWeight: 700, fontSize: 14 }}>
                    Pickup Ticket ({c.handover.used ? "Redeemed" : "Active One-Time Pass"})
                  </div>
                  <div className="muted">Desk: {c.handover.pickup_location}</div>
                  <div style={{ marginTop: 6 }}>
                    One-time OTP: <strong style={{ fontSize: 18, letterSpacing: 2 }}>{c.handover.otp_preview}</strong>
                  </div>
                  {c.handover.qr_token && (
                    <div className="muted">QR Token: <code>{c.handover.qr_token}</code></div>
                  )}

                  {!c.handover.used && currentUser?.role === "staff" && (
                    <div style={{ marginTop: 10, display: "flex", gap: 8, alignItems: "center" }}>
                      <input
                        className="form-control"
                        style={{ width: 150 }}
                        placeholder="Enter 6-digit OTP"
                        value={otpInputs[c.id] || ""}
                        onChange={(e) => setOtpInputs((p) => ({ ...p, [c.id]: e.target.value }))}
                      />
                      <button className="btn btn-emerald btn-sm" onClick={() => handleConfirmHandover(c)}>
                        Confirm Handover
                      </button>
                    </div>
                  )}
                </div>
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
};
