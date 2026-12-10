window.FindBack = window.FindBack || {};

window.FindBack.ChatbotWidget = function ChatbotWidget({ currentUser }) {
  const { useState } = React;
  const { apiRequest } = window.FindBack;

  const [open, setOpen] = useState(typeof window !== "undefined" ? window.innerWidth > 640 : true);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [listening, setListening] = useState(false);

  const startChatVoice = async () => {
    const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRec) return;
    try {
      if (navigator.mediaDevices?.getUserMedia) {
        const s = await navigator.mediaDevices.getUserMedia({ audio: true });
        s.getTracks().forEach((t) => t.stop());
      }
      const rec = new SpeechRec();
      rec.lang = "en-US";
      setListening(true);
      rec.onresult = (ev) => {
        const text = ev.results?.[0]?.[0]?.transcript || "";
        if (text) sendQuery(text);
      };
      rec.onend = () => setListening(false);
      rec.onerror = () => setListening(false);
      rec.start();
    } catch {
      setListening(false);
    }
  };
  const [messages, setMessages] = useState([
    {
      role: "assistant",
      text: "Hi! I'm the FindBack Product Assistant. Ask me about lost or found items across Vehicles, Household, Electronics, Documents, or Accessories.",
      items: []
    }
  ]);

  const sendQuery = async (text, categoryFilter = null) => {
    const q = text.trim();
    if (!q) return;
    setMessages((prev) => [...prev, { role: "user", text: q, items: [] }]);
    setInput("");
    setLoading(true);
    try {
      const res = await apiRequest("/api/chatbot", {
        method: "POST",
        body: JSON.stringify({ message: q, category_filter: categoryFilter })
      }, currentUser);
      setMessages((prev) => [
        ...prev,
        { role: "assistant", text: res.reply, items: res.matched_items || [] }
      ]);
    } catch (err) {
      setMessages((prev) => [
        ...prev,
        { role: "assistant", text: `Error: ${err.message}`, items: [] }
      ]);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="chatbot-dock">
      {!open ? (
        <button className="chatbot-launcher" onClick={() => setOpen(true)}>
          <span className="pulse-dot" />
          FindBack AI Chatbot
        </button>
      ) : (
        <div className="chatbot-panel">
          <div className="chatbot-header">
            <div>
              <div style={{ fontWeight: 700, fontSize: 14 }}>FindBack Product Chatbot</div>
              <div style={{ fontSize: 11, color: "#94a3b8" }}>Live inventory · Vehicles, Household, Electronics &amp; more</div>
            </div>
            <button className="btn btn-dark btn-sm" onClick={() => setOpen(false)}>Minimize</button>
          </div>

          <div className="chatbot-chips">
            <button className="chatbot-chip" onClick={() => sendQuery("Show all categories")}>All Categories</button>
            <button className="chatbot-chip" onClick={() => sendQuery("Show vehicle items", "vehicle")}>Vehicles</button>
            <button className="chatbot-chip" onClick={() => sendQuery("Show household items", "household")}>Household</button>
            <button className="chatbot-chip" onClick={() => sendQuery("Show electronics", "electronics")}>Electronics</button>
            <button className="chatbot-chip" onClick={() => sendQuery("Show documents", "documents")}>Documents</button>
          </div>

          <div className="chatbot-messages">
            {messages.map((m, idx) => (
              <div key={idx} className={`chat-msg ${m.role}`}>
                <div style={{ whiteSpace: "pre-line" }}>{m.text}</div>
                {m.items?.length > 0 && (
                  <div style={{ display: "grid", gap: 6, marginTop: 8 }}>
                    {m.items.map((it) => (
                      <div key={it.id} className="chat-item-pill">
                        <div style={{ display: "flex", justifyContent: "space-between", gap: 6 }}>
                          <strong>{it.report_type.toUpperCase()} · {it.category_group_label}</strong>
                          <span>{it.status}</span>
                        </div>
                        <div>{it.description}</div>
                        <div style={{ color: "#64748b", fontSize: 11 }}>
                          📍 {it.location_name} {it.photo_masked ? "· 🔒 Photo masked" : ""}
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            ))}
            {loading && <div className="chat-msg assistant">Searching product catalog...</div>}
          </div>

          <form
            className="chatbot-input-row"
            onSubmit={(e) => {
              e.preventDefault();
              sendQuery(input);
            }}
          >
            <input
              className="form-control"
              placeholder="Ask about vehicles, household, Sony headphones..."
              value={input}
              onChange={(e) => setInput(e.target.value)}
            />
            <button type="button" className="btn btn-secondary btn-sm" onClick={startChatVoice} title="Speak to chatbot">
              {listening ? "●" : "🎙️"}
            </button>
            <button type="submit" className="btn btn-primary btn-sm" disabled={loading}>
              Send
            </button>
          </form>
        </div>
      )}
    </div>
  );
};
