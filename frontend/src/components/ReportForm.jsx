window.FindBack = window.FindBack || {};

window.FindBack.ReportForm = function ReportForm({ currentUser, onCreated }) {
  const { useState, useRef, useEffect } = React;
  const { CAMPUS_PLACES, apiRequest } = window.FindBack;

  const [reportType, setReportType] = useState(currentUser?.role === "finder" ? "found" : "lost");
  const [description, setDescription] = useState("");
  const [category, setCategory] = useState("auto");
  const [colour, setColour] = useState("");
  const [brand, setBrand] = useState("");
  const [marksText, setMarksText] = useState("");
  const [hiddenDetailKey, setHiddenDetailKey] = useState("contents");
  const [hiddenDetailVal, setHiddenDetailVal] = useState("");
  const [locationName, setLocationName] = useState(CAMPUS_PLACES[0].name);
  const [coords, setCoords] = useState({ lat: CAMPUS_PLACES[0].lat, lng: CAMPUS_PLACES[0].lng, x: CAMPUS_PLACES[0].x, y: CAMPUS_PLACES[0].y });
  const [hoursAgoStart, setHoursAgoStart] = useState(3);
  const [hoursAgoEnd, setHoursAgoEnd] = useState(1);
  const [photoBase64, setPhotoBase64] = useState(null);
  const [imageAnalysis, setImageAnalysis] = useState(null);
  const [cameraOpen, setCameraOpen] = useState(false);
  const [micListening, setMicListening] = useState(false);
  const [preview, setPreview] = useState(null);
  const [statusMsg, setStatusMsg] = useState(null);
  const [errorMsg, setErrorMsg] = useState(null);
  const [loading, setLoading] = useState(false);

  const videoRef = useRef(null);
  const streamRef = useRef(null);
  const recognitionRef = useRef(null);

  useEffect(() => {
    return () => {
      if (streamRef.current) {
        streamRef.current.getTracks().forEach((t) => t.stop());
      }
      if (recognitionRef.current) {
        try { recognitionRef.current.stop(); } catch {}
      }
    };
  }, []);

  const analyzeImageData = async (b64Data, currentDesc = description) => {
    try {
      const res = await apiRequest("/api/reports/analyze-image", {
        method: "POST",
        body: JSON.stringify({
          photo_base64: b64Data,
          description: currentDesc,
          report_type: reportType
        })
      }, currentUser);
      setImageAnalysis(res);
      if (!colour && res.dominant_colour) setColour(res.dominant_colour);
      if (category === "auto" && res.suggested_category && res.suggested_category !== "other") {
        setCategory(res.suggested_category);
      }
      if (!brand && res.suggested_brand) setBrand(res.suggested_brand);
    } catch (err) {
      setErrorMsg(err.message);
    }
  };

  const openCamera = async () => {
    setErrorMsg(null);
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      setErrorMsg("Camera API is unavailable in this browser. Please use file upload.");
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment" } });
      streamRef.current = stream;
      setCameraOpen(true);
      setTimeout(() => {
        if (videoRef.current) {
          videoRef.current.srcObject = stream;
          videoRef.current.play().catch(() => {});
        }
      }, 60);
    } catch (err) {
      setErrorMsg(`Camera permission denied or unavailable: ${err.message}`);
    }
  };

  const closeCamera = () => {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
    setCameraOpen(false);
  };

  const captureFromCamera = async () => {
    if (!videoRef.current) return;
    const video = videoRef.current;
    const canvas = document.createElement("canvas");
    canvas.width = video.videoWidth || 640;
    canvas.height = video.videoHeight || 480;
    canvas.getContext("2d").drawImage(video, 0, 0, canvas.width, canvas.height);
    const dataUrl = canvas.toDataURL("image/jpeg", 0.9);
    setPhotoBase64(dataUrl);
    closeCamera();
    await analyzeImageData(dataUrl);
  };

  const toggleMicrophone = async () => {
    setErrorMsg(null);
    if (micListening) {
      if (recognitionRef.current) {
        try { recognitionRef.current.stop(); } catch {}
      }
      setMicListening(false);
      return;
    }
    const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRec) {
      setErrorMsg("Voice dictation (Web Speech API) is not supported in this browser; please type your description.");
      return;
    }
    try {
      if (navigator.mediaDevices?.getUserMedia) {
        const audioStream = await navigator.mediaDevices.getUserMedia({ audio: true });
        audioStream.getTracks().forEach((t) => t.stop());
      }
      const rec = new SpeechRec();
      rec.lang = "en-US";
      rec.interimResults = false;
      rec.maxAlternatives = 1;
      rec.onresult = (event) => {
        const transcript = event.results?.[0]?.[0]?.transcript || "";
        if (transcript) {
          setDescription((prev) => (prev ? `${prev} ${transcript}` : transcript));
        }
      };
      rec.onerror = (ev) => {
        setErrorMsg(`Microphone error: ${ev.error}`);
        setMicListening(false);
      };
      rec.onend = () => setMicListening(false);
      recognitionRef.current = rec;
      setMicListening(true);
      rec.start();
    } catch (err) {
      setErrorMsg(`Microphone permission denied: ${err.message}`);
      setMicListening(false);
    }
  };

  const handlePlaceChange = (name) => {
    setLocationName(name);
    const p = CAMPUS_PLACES.find((c) => c.name === name);
    if (p) setCoords({ lat: p.lat, lng: p.lng, x: p.x, y: p.y });
  };

  const handleMapClick = (e) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const xPct = Math.max(5, Math.min(95, ((e.clientX - rect.left) / rect.width) * 100));
    const yPct = Math.max(10, Math.min(92, ((e.clientY - rect.top) / rect.height) * 100));
    const lat = Number((37.420 + (100 - yPct) * 0.00018).toFixed(5));
    const lng = Number((-122.178 + xPct * 0.00018).toFixed(5));
    setCoords({ lat, lng, x: xPct, y: yPct });
  };

  const handlePhotoUpload = (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = async () => {
      setPhotoBase64(reader.result);
      await analyzeImageData(reader.result);
    };
    reader.readAsDataURL(file);
  };

  const runAiExtraction = async () => {
    setErrorMsg(null);
    if (description.trim().length < 3) {
      setErrorMsg("Enter a short item description first so AI can extract tags.");
      return;
    }
    try {
      const res = await apiRequest("/api/reports/extract", {
        method: "POST",
        body: JSON.stringify({
          report_type: reportType,
          description,
          category: category === "auto" ? null : category,
          colour: colour || null,
          brand: brand || null,
          hidden_details: hiddenDetailVal ? { [hiddenDetailKey]: hiddenDetailVal } : {}
        })
      }, currentUser);
      setPreview(res);
      setCategory(res.category || "other");
      setColour(res.colour || "");
      setBrand(res.brand || "");
      if (res.distinguishing_marks?.length) {
        setMarksText(res.distinguishing_marks.join(", "));
      }
    } catch (err) {
      setErrorMsg(err.message);
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setLoading(true);
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      const now = Date.now();
      const timeStart = new Date(now - Number(hoursAgoStart) * 3600 * 1000).toISOString();
      const timeEnd = new Date(now - Number(hoursAgoEnd) * 3600 * 1000).toISOString();
      const marks = marksText.split(",").map((s) => s.trim()).filter(Boolean);
      const hiddenDetails = hiddenDetailVal.trim() ? { [hiddenDetailKey]: hiddenDetailVal.trim() } : {};

      const res = await apiRequest("/api/reports", {
        method: "POST",
        body: JSON.stringify({
          report_type: reportType,
          reporter_id: currentUser.id,
          description,
          category: category === "auto" ? null : category,
          colour: colour || null,
          brand: brand || null,
          distinguishing_marks: marks,
          hidden_details: hiddenDetails,
          time_start: timeStart,
          time_end: timeEnd,
          location_name: locationName,
          latitude: coords.lat,
          longitude: coords.lng,
          photo_base64: photoBase64
        })
      }, currentUser);

      const wf = res.workflow || {};
      setStatusMsg(
        `Submitted ${reportType} item (${res.item.category}). LangGraph state: ${wf.case_state || "Open"}.` +
        (wf.auto_reported_to_owner ? " Auto-reported to the item Owner via in-app alert & email!" : "") +
        (res.item.pii_redacted ? " Automatic PII blurring applied to photo." : "")
      );
      setDescription("");
      setMarksText("");
      setHiddenDetailVal("");
      setPhotoBase64(null);
      setImageAnalysis(null);
      setPreview(null);
      if (onCreated) onCreated(res);
    } catch (err) {
      setErrorMsg(err.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="grid-2">
      <div className="card">
        <div className="card-header">
          <div>
            <h2 className="card-title">Report Lost or Found Item</h2>
            <p className="muted">AI extracts category, colour, brand & marks—review and correct before submitting.</p>
          </div>
          <span className="badge badge-privacy">Phone numbers never shared</span>
        </div>

        {errorMsg && <div className="alert alert-error">{errorMsg}</div>}
        {statusMsg && <div className="alert alert-success">{statusMsg}</div>}

        <form onSubmit={handleSubmit}>
          <div className="form-group">
            <label>Report Type</label>
            <div style={{ display: "flex", gap: 8 }}>
              <button
                type="button"
                className={`btn btn-sm ${reportType === "lost" ? "btn-primary" : "btn-secondary"}`}
                onClick={() => setReportType("lost")}
              >
                Lost Item (Owner)
              </button>
              <button
                type="button"
                className={`btn btn-sm ${reportType === "found" ? "btn-primary" : "btn-secondary"}`}
                onClick={() => setReportType("found")}
              >
                Found Item (Finder)
              </button>
            </div>
          </div>

          <div className="form-group">
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 5 }}>
              <label htmlFor="desc-input" style={{ marginBottom: 0 }}>Description (Type or Dictate with Mic)</label>
              <button
                type="button"
                className={`btn btn-sm ${micListening ? "btn-rose" : "btn-secondary"}`}
                onClick={toggleMicrophone}
              >
                {micListening ? "● Stop Mic" : "🎙️ Voice Input (Mic)"}
              </button>
            </div>
            <textarea
              id="desc-input"
              className="form-control"
              rows={3}
              placeholder="e.g., Matte black Sony WH-1000XM5 headphones left near cafe with scuff on right earcup"
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              required
            />
          </div>

          <div style={{ marginBottom: 14 }}>
            <button type="button" className="btn btn-secondary btn-sm" onClick={runAiExtraction}>
              Run AI Attribute Extraction
            </button>
          </div>

          {preview && (
            <div className="alert alert-info">
              <strong>Intake Agent Check:</strong>{" "}
              {preview.is_high_value && <span>High-value/sensitive item (requires staff approval). </span>}
              {preview.intake_questions?.length > 0
                ? preview.intake_questions.join(" ")
                : "All key attributes captured."}
            </div>
          )}

          <div className="grid-2" style={{ gap: 10 }}>
            <div className="form-group">
              <label>Category (AI-extracted / editable)</label>
              <select className="form-control" value={category} onChange={(e) => setCategory(e.target.value)}>
                <option value="auto">Auto-detect with AI</option>
                <option value="vehicle">vehicle (bike, scooter, helmet)</option>
                <option value="household">household (umbrella, bottle, mug)</option>
                <option value="headphones">headphones</option>
                <option value="phone">phone</option>
                <option value="laptop">laptop</option>
                <option value="wallet">wallet</option>
                <option value="id_card">id_card</option>
                <option value="backpack">backpack</option>
                <option value="bottle">bottle</option>
                <option value="keys">keys</option>
                <option value="charger">charger</option>
                <option value="watch">watch</option>
                <option value="glasses">glasses</option>
                <option value="other">other</option>
              </select>
            </div>

            <div className="form-group">
              <label>Colour</label>
              <input className="form-control" value={colour} onChange={(e) => setColour(e.target.value)} placeholder="e.g., black, navy" />
            </div>

            <div className="form-group">
              <label>Brand</label>
              <input className="form-control" value={brand} onChange={(e) => setBrand(e.target.value)} placeholder="e.g., Sony, Apple" />
            </div>

            <div className="form-group">
              <label>Distinguishing Marks (comma-separated)</label>
              <input className="form-control" value={marksText} onChange={(e) => setMarksText(e.target.value)} placeholder="scuff on hinge, sticker" />
            </div>
          </div>

          {reportType === "found" && (
            <div className="card" style={{ background: "#f8fafc", marginBottom: 14 }}>
              <div style={{ fontWeight: 700, fontSize: 13, marginBottom: 8 }}>
                Private Verification Detail (Never shown to claimants!)
              </div>
              <div className="grid-2" style={{ gap: 10 }}>
                <div className="form-group" style={{ marginBottom: 0 }}>
                  <label>Detail Type</label>
                  <select className="form-control" value={hiddenDetailKey} onChange={(e) => setHiddenDetailKey(e.target.value)}>
                    <option value="contents">Inside Contents</option>
                    <option value="wallpaper">Lockscreen / Wallpaper</option>
                    <option value="scratches">Hidden Scratch / Dent</option>
                    <option value="stickers">Sticker / Decal</option>
                    <option value="serial_last4">ID / Serial Last 4</option>
                  </select>
                </div>
                <div className="form-group" style={{ marginBottom: 0 }}>
                  <label>Secret Value</label>
                  <input
                    className="form-control"
                    value={hiddenDetailVal}
                    onChange={(e) => setHiddenDetailVal(e.target.value)}
                    placeholder="e.g., green spiral notebook & TI-84"
                  />
                </div>
              </div>
            </div>
          )}

          <div className="grid-2" style={{ gap: 10 }}>
            <div className="form-group">
              <label>Window Start (hours ago)</label>
              <input type="number" min="0" max="720" className="form-control" value={hoursAgoStart} onChange={(e) => setHoursAgoStart(e.target.value)} />
            </div>
            <div className="form-group">
              <label>Window End (hours ago)</label>
              <input type="number" min="0" max="720" className="form-control" value={hoursAgoEnd} onChange={(e) => setHoursAgoEnd(e.target.value)} />
            </div>
          </div>

          <div className="form-group">
            <label>Photo ({reportType === "lost" ? "optional for lost items" : "auto-blurs IDs/cards/faces"})</label>
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginBottom: 8 }}>
              <button type="button" className="btn btn-secondary btn-sm" onClick={cameraOpen ? closeCamera : openCamera}>
                {cameraOpen ? "Close Camera" : "📷 Use Camera"}
              </button>
              {photoBase64 && (
                <button type="button" className="btn btn-secondary btn-sm" onClick={() => analyzeImageData(photoBase64)}>
                  🔍 Re-Analyze Image
                </button>
              )}
            </div>
            {cameraOpen && (
              <div style={{ marginBottom: 10, padding: 10, borderRadius: 10, background: "#1B2A4A", textAlign: "center" }}>
                <video ref={videoRef} playsInline muted style={{ width: "100%", maxHeight: 220, borderRadius: 8 }} />
                <div style={{ marginTop: 8, display: "flex", gap: 8, justifyContent: "center" }}>
                  <button type="button" className="btn btn-primary btn-sm" onClick={captureFromCamera}>
                    Capture Photo
                  </button>
                  <button type="button" className="btn btn-secondary btn-sm" onClick={closeCamera}>
                    Cancel
                  </button>
                </div>
              </div>
            )}
            <input type="file" accept="image/*" capture="environment" className="form-control" onChange={handlePhotoUpload} />
          </div>

          {imageAnalysis && (
            <div className="alert alert-info">
              <div style={{ fontWeight: 700, marginBottom: 6 }}>AI Image Analysis Message</div>
              <div>{imageAnalysis.message}</div>
              {imageAnalysis.redacted_preview_base64 && (
                <img
                  src={imageAnalysis.redacted_preview_base64}
                  alt="Uploaded item preview"
                  className="item-photo"
                  style={{ marginTop: 8, maxHeight: 140 }}
                />
              )}
            </div>
          )}

          <button type="submit" className="btn btn-primary" disabled={loading}>
            {loading ? "Running LangGraph Intake & Matching..." : "Submit Report"}
          </button>
        </form>
      </div>

      <div className="card">
        <div className="card-header">
          <div>
            <h2 className="card-title">Location Pin & Campus Places</h2>
            <p className="muted">Pick a named venue or click anywhere on the campus map to place a pin.</p>
          </div>
        </div>

        <div className="form-group">
          <label>Named Place</label>
          <select className="form-control" value={locationName} onChange={(e) => handlePlaceChange(e.target.value)}>
            {CAMPUS_PLACES.map((p) => (
              <option key={p.name} value={p.name}>{p.name}</option>
            ))}
          </select>
        </div>

        <div className="map-box" onClick={handleMapClick} title="Click to drop location pin">
          <div className="map-grid" />
          {CAMPUS_PLACES.map((p) => (
            <div
              key={p.name}
              style={{
                position: "absolute",
                left: `${p.x}%`,
                top: `${p.y}%`,
                transform: "translate(-50%, -50%)",
                fontSize: 10,
                color: "#334155",
                background: "rgba(255,255,255,0.85)",
                padding: "1px 5px",
                borderRadius: 4,
                border: "1px solid #cbd5e1",
                pointerEvents: "none"
              }}
            >
              {p.name}
            </div>
          ))}
          <div className="map-pin" style={{ left: `${coords.x}%`, top: `${coords.y}%` }}>
            Pin ({coords.lat.toFixed(4)}, {coords.lng.toFixed(4)})
          </div>
        </div>

        <div className="muted">
          Coordinates: <code>{coords.lat}, {coords.lng}</code>
        </div>

        <div style={{ marginTop: 18 }}>
          <h3 style={{ fontSize: 14, marginBottom: 8 }}>Safety & Privacy Guarantees</h3>
          <ul className="muted" style={{ paddingLeft: 18, margin: 0 }}>
            <li>Found item photos & private details stay hidden until ownership passes verification.</li>
            <li>Uploaded ID cards, badges & faces are automatically blurred with Pillow GaussianBlur.</li>
            <li>High-value items, IDs & low-confidence matches require Desk Staff sign-off.</li>
            <li>Claim attempts are capped at 3 and logged in the immutable audit trail.</li>
          </ul>
        </div>
      </div>
    </div>
  );
};
