window.FindBack = window.FindBack || {};

function App() {
  const { useEffect, useState, useCallback } = React;
  const { apiRequest, LoginView, ReportForm, CasesBoard, AgentsHub, ProductsByCategory, StaffDesk, NotificationsDrawer, DashboardView, ChatbotWidget } = window.FindBack;

  const [tab, setTab] = useState("cases");
  const [selectedCategoryGroup, setSelectedCategoryGroup] = useState("all");
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [users, setUsers] = useState([]);
  const [currentUser, setCurrentUser] = useState(null);
  const [showLogin, setShowLogin] = useState(false);
  const [cases, setCases] = useState([]);
  const [dashboard, setDashboard] = useState(null);
  const [notifications, setNotifications] = useState([]);
  const [emails, setEmails] = useState([]);
  const [auditLogs, setAuditLogs] = useState([]);
  const [error, setError] = useState(null);

  const loadAll = useCallback(async (user) => {
    try {
      const [cList, dash, logs, mailList] = await Promise.all([
        apiRequest("/api/cases", {}, user),
        apiRequest("/api/dashboard", {}, user),
        apiRequest("/api/audit-logs", {}, user),
        apiRequest("/api/emails", {}, user)
      ]);
      setCases(cList);
      setDashboard(dash);
      setAuditLogs(logs);
      setEmails(mailList);
      if (user) {
        const notifs = await apiRequest(`/api/notifications?user_id=${encodeURIComponent(user.id)}`, {}, user);
        setNotifications(notifs);
      }
    } catch (err) {
      setError(err.message);
    }
  }, []);

  useEffect(() => {
    (async () => {
      try {
        const userList = await apiRequest("/api/users");
        setUsers(userList);
        const savedId = sessionStorage.getItem("findback_user_id");
        const defaultUser = userList.find((u) => u.id === savedId) || userList.find((u) => u.role === "owner") || userList[0] || null;
        setCurrentUser(defaultUser);
        await loadAll(defaultUser);
      } catch (err) {
        setError(err.message);
      }
    })();
  }, [loadAll]);

  const handleUserChange = async (userId) => {
    const selected = users.find((u) => u.id === userId) || null;
    setCurrentUser(selected);
    if (selected) sessionStorage.setItem("findback_user_id", selected.id);
    await loadAll(selected);
  };

  const handleLogin = async (user) => {
    setCurrentUser(user);
    sessionStorage.setItem("findback_user_id", user.id);
    setShowLogin(false);
    await loadAll(user);
  };

  if (showLogin) {
    return <LoginView users={users} onLogin={handleLogin} />;
  }

  const unreadCount = notifications.filter((n) => !n.is_read).length;

  const CATEGORY_NAV = [
    { key: "all", label: "All Products" },
    { key: "vehicle", label: "Vehicles & Mobility" },
    { key: "household", label: "Household" },
    { key: "electronics", label: "Electronics" },
    { key: "documents", label: "Documents & IDs" },
    { key: "accessories", label: "Bags & Accessories" },
    { key: "etc", label: "Other / Misc" }
  ];

  const navigateTab = (nextTab) => {
    setTab(nextTab);
    setMobileMenuOpen(false);
  };

  const navigateCategory = (groupKey) => {
    setSelectedCategoryGroup(groupKey);
    setTab("products");
    setMobileMenuOpen(false);
  };

  return (
    <div>
      <a href="#main-content" className="skip-link">Skip to main content</a>
      <header className="topbar">
        <div className="topbar-main">
          <div className="brand">
            <div className="brand-logo-wrap">
              <img src="/static/logo.svg" alt="iam to find it" className="brand-logo-img" />
            </div>
            <div>
              <div className="brand-title">FindBack</div>
              <div className="brand-sub">LangGraph Multi-Agent Lost &amp; Found</div>
            </div>
          </div>

          <button
            type="button"
            className="mobile-menu-btn"
            onClick={() => setMobileMenuOpen((v) => !v)}
            aria-label="Toggle navigation menu"
            aria-expanded={mobileMenuOpen}
          >
            {mobileMenuOpen ? "✕ Close" : "☰ Menu"}
          </button>

          <nav className={`nav-tabs ${mobileMenuOpen ? "open" : ""}`} aria-label="Primary Navigation">
            <button className={`nav-tab ${tab === "cases" ? "active" : ""}`} onClick={() => navigateTab("cases")}>
              Cases ({cases.length})
            </button>
            <button className={`nav-tab ${tab === "agents" ? "active" : ""}`} onClick={() => navigateTab("agents")}>
              AI Agents Hub (5)
            </button>
            <button className={`nav-tab ${tab === "products" ? "active" : ""}`} onClick={() => navigateTab("products")}>
              Products
            </button>
            <button className={`nav-tab ${tab === "report" ? "active" : ""}`} onClick={() => navigateTab("report")}>
              + Report Item
            </button>
            <button className={`nav-tab ${tab === "staff" ? "active" : ""}`} onClick={() => navigateTab("staff")}>
              Staff Desk ({dashboard?.pending_approvals ?? 0})
            </button>
            <button className={`nav-tab ${tab === "notifications" ? "active" : ""}`} onClick={() => navigateTab("notifications")}>
              Alerts ({unreadCount})
            </button>
            <button className={`nav-tab ${tab === "dashboard" ? "active" : ""}`} onClick={() => navigateTab("dashboard")}>
              Dashboard
            </button>
          </nav>

          <div className="role-switcher">
            <span style={{ color: "#D8D2C2" }}>Acting as:</span>
            <select value={currentUser?.id || ""} onChange={(e) => handleUserChange(e.target.value)}>
              {users.map((u) => (
                <option key={u.id} value={u.id}>
                  {u.name} [{u.role}]
                </option>
              ))}
            </select>
            <button type="button" className="btn btn-primary btn-sm" onClick={() => setShowLogin(true)}>
              Login Page
            </button>
          </div>
        </div>

        <div className="category-navbar" aria-label="Product Category Navigation">
          <span className="category-nav-label">Categories:</span>
          {CATEGORY_NAV.map((c) => (
            <button
              key={c.key}
              type="button"
              className={`cat-pill ${tab === "products" && selectedCategoryGroup === c.key ? "active" : ""}`}
              onClick={() => navigateCategory(c.key)}
            >
              {c.label}
            </button>
          ))}
        </div>
      </header>

      <main id="main-content" className="container" tabIndex={-1}>
        <div className="hero-strip">
          <div>
            <div className="hero-pill">
              <span className="pulse-dot" />
              5-Agent LangGraph Pipeline Online
            </div>
            <div style={{ fontSize: 18, fontWeight: 800, marginTop: 6, letterSpacing: "-0.02em" }}>
              Privacy-First Campus &amp; Event Recovery Platform
            </div>
            <div className="muted-light">
              CLIP + Sentence Embeddings · Pre-Verification Photo Masking · Auto PII Blur · One-Time QR/OTP Handover
            </div>
          </div>
          <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
            <button className="btn btn-primary btn-sm" onClick={() => setTab("agents")}>
              Open AI Agents Hub
            </button>
            <button className="btn btn-dark btn-sm" onClick={() => setTab("report")}>
              + Submit Lost / Found
            </button>
          </div>
        </div>

        {error && <div className="alert alert-error">{error}</div>}

        {tab === "cases" && (
          <CasesBoard cases={cases} currentUser={currentUser} onRefresh={() => loadAll(currentUser)} />
        )}
        {tab === "agents" && (
          <AgentsHub cases={cases} currentUser={currentUser} onRefresh={() => loadAll(currentUser)} />
        )}
        {tab === "products" && (
          <ProductsByCategory
            currentUser={currentUser}
            selectedGroup={selectedCategoryGroup}
            onSelectGroup={setSelectedCategoryGroup}
          />
        )}
        {tab === "report" && currentUser && (
          <ReportForm
            currentUser={currentUser}
            onCreated={() => {
              loadAll(currentUser);
            }}
          />
        )}
        {tab === "staff" && (
          <StaffDesk cases={cases} auditLogs={auditLogs} currentUser={currentUser} onRefresh={() => loadAll(currentUser)} />
        )}
        {tab === "notifications" && (
          <NotificationsDrawer
            notifications={notifications}
            emails={emails}
            currentUser={currentUser}
            onRefresh={() => loadAll(currentUser)}
          />
        )}
        {tab === "dashboard" && <DashboardView dashboard={dashboard} />}
      </main>

      <ChatbotWidget currentUser={currentUser} />
    </div>
  );
}

ReactDOM.createRoot(document.getElementById("root")).render(<App />);
