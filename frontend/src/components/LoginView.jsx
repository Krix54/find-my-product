window.FindBack = window.FindBack || {};

window.FindBack.LoginView = function LoginView({ users, onLogin }) {
  const { useState, useEffect } = React;
  const [selectedId, setSelectedId] = useState("");

  useEffect(() => {
    if (!selectedId && users.length > 0) {
      const def = users.find((u) => u.role === "owner") || users[0];
      setSelectedId(def.id);
    }
  }, [users, selectedId]);

  const handleSubmit = (e) => {
    e.preventDefault();
    const user = users.find((u) => u.id === selectedId) || users[0];
    if (user) onLogin(user);
  };

  return (
    <div className="login-shell">
      <div className="login-card">
        <img
          src="/static/logo.svg"
          alt="iam to find it"
          style={{ width: 200, height: "auto", margin: "0 auto 10px", display: "block" }}
        />
        <h1 className="serif-heading" style={{ fontSize: 24, margin: "4px 0 6px" }}>
          FindBack Lost &amp; Found
        </h1>
        <p className="muted" style={{ marginTop: 0, marginBottom: 20 }}>
          Sign in as an Owner, Finder, or Desk Staff member to report, verify, and recover items safely.
        </p>

        <form onSubmit={handleSubmit}>
          <div className="form-group">
            <label htmlFor="login-user-select">Select Account &amp; Role</label>
            <select
              id="login-user-select"
              className="form-control"
              value={selectedId}
              onChange={(e) => setSelectedId(e.target.value)}
            >
              {users.map((u) => (
                <option key={u.id} value={u.id}>
                  {u.name} — {u.role.toUpperCase()} ({u.email})
                </option>
              ))}
            </select>
          </div>

          <button type="submit" className="btn btn-primary" style={{ width: "100%", padding: "11px 16px" }}>
            Sign In to FindBack
          </button>
        </form>

        <div className="muted" style={{ marginTop: 16, fontSize: 12 }}>
          Privacy-protected: phone numbers are never shared and found photos remain hidden until ownership is verified.
        </div>
      </div>
    </div>
  );
};
