import { useEffect, useState } from "react";

const API = "http://localhost:8000";

export default function App() {
  const [pos, setPos] = useState([]);
  const [files, setFiles] = useState([]);
  const [emailId, setEmailId] = useState("");
  const [uploading, setUploading] = useState(false);
  const [message, setMessage] = useState("");

  // HITL Modal State
  const [selectedId, setSelectedId] = useState(null);
  const [pdfVersion, setPdfVersion] = useState("");
  const [jsonText, setJsonText] = useState("");
  const [modalError, setModalError] = useState("");

  const fetchPos = async () => {
    try {
      const res = await fetch(`${API}/pos`);
      const data = await res.json();
      setPos(data);
    } catch (err) {
      console.error("Failed to fetch POs:", err);
    }
  };

  useEffect(() => {
    fetchPos();
    const timer = setInterval(fetchPos, 4000);
    return () => clearInterval(timer);
  }, []);

  const handleUpload = async (e) => {
    e.preventDefault();
    if (!files.length) return;
    setUploading(true);
    setMessage("");

    const formData = new FormData();
    for (const f of files) formData.append("files", f);
    if (emailId.trim()) formData.append("email_id", emailId.trim());

    try {
      const res = await fetch(`${API}/ingest`, { method: "POST", body: formData });
      const data = await res.json();
      setMessage(
        `Batch ${data.email_id}: Queued ${data.queued_for_ai.length}, Blocked Duplicates ${data.blocked_duplicates.length}`
      );
      setFiles([]);
      setEmailId("");
      fetchPos();
    } catch (err) {
      setMessage("Upload failed. Is FastAPI running on port 8000?");
    } finally {
      setUploading(false);
    }
  };

  const openReviewModal = async (poId) => {
    setModalError("");
    const res = await fetch(`${API}/pos/${poId}`);
    const d = await res.json();

    // Shape payload to match ExtractedPO schema
    const editablePayload = {
      po_number: d.po_number || "",
      vendor_name: d.buyer?.name || "Unknown Vendor",
      tender_number: d.tender_number || "",
      tender_category: d.tender_category || "UPS",
      buyer: d.buyer || { name: "", department: "", address1: "", district: "", state: "Tamil Nadu", pincode: "600001" },
      consignee: d.consignee || { name: "", department: "", address1: "", district: "", state: "Tamil Nadu", pincode: "600001" },
      items: d.items || [{ item_code: "", description: "", quantity: 1, unit_price: 0, line_total: 0 }],
      basic_price: d.basic_price || 0,
      gst: d.gst || 0,
      grand_total: d.grand_total || 0,
      confidence_score: 1.0,
    };

    setSelectedId(poId);
    setPdfVersion(`${d.email_id || ""}-${Date.now()}`);
    setJsonText(JSON.stringify(editablePayload, null, 2));
  };

  const submitReview = async () => {
    setModalError("");
    try {
      const parsed = JSON.parse(jsonText);
      const res = await fetch(`${API}/pos/${selectedId}/review`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(parsed),
      });
      const data = await res.json();
      if (!res.ok) {
        setModalError(JSON.stringify(data.detail, null, 2));
        return;
      }
      setMessage(data.message);
      setSelectedId(null);
      fetchPos();
    } catch (err) {
      setModalError("Invalid JSON syntax: " + err.message);
    }
  };

  const statusColor = (s) => {
    if (s === "SUCCESS") return "#16a34a";
    if (s === "PENDING") return "#d97706";
    return "#dc2626";
  };

  return (
    <div style={{ maxWidth: 1050, margin: "30px auto", fontFamily: "system-ui, sans-serif", padding: "0 16px" }}>
      <h1>PO Auto-Heal — HITL Portal</h1>

      {/* Upload Bar */}
      <form onSubmit={handleUpload} style={{ display: "flex", gap: 10, alignItems: "center", marginBottom: 16, padding: 14, background: "#f3f4f6", borderRadius: 8 }}>
        <input type="file" accept=".pdf" multiple onChange={(e) => setFiles(Array.from(e.target.files))} />
        <input
          type="text"
          placeholder="Optional Batch / Email ID"
          value={emailId}
          onChange={(e) => setEmailId(e.target.value)}
          style={{ padding: 6, borderRadius: 4, border: "1px solid #ccc" }}
        />
        <button type="submit" disabled={uploading || !files.length} style={{ padding: "7px 14px", cursor: "pointer" }}>
          {uploading ? "Uploading..." : "Upload PO(s)"}
        </button>
        <button type="button" onClick={fetchPos} style={{ padding: "7px 14px", marginLeft: "auto", cursor: "pointer" }}>
          Refresh
        </button>
      </form>

      {message && <p style={{ padding: 10, background: "#e0f2fe", borderRadius: 6 }}>{message}</p>}

      {/* PO Table */}
      <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 14 }}>
        <thead>
          <tr style={{ background: "#f9fafb", textAlign: "left" }}>
            <th style={{ padding: 10, borderBottom: "1px solid #ddd" }}>ID</th>
            <th style={{ padding: 10, borderBottom: "1px solid #ddd" }}>Batch</th>
            <th style={{ padding: 10, borderBottom: "1px solid #ddd" }}>PO Number</th>
            <th style={{ padding: 10, borderBottom: "1px solid #ddd" }}>Category</th>
            <th style={{ padding: 10, borderBottom: "1px solid #ddd" }}>Grand Total</th>
            <th style={{ padding: 10, borderBottom: "1px solid #ddd" }}>Conf.</th>
            <th style={{ padding: 10, borderBottom: "1px solid #ddd" }}>Status</th>
            <th style={{ padding: 10, borderBottom: "1px solid #ddd" }}>Action</th>
          </tr>
        </thead>
        <tbody>
          {pos.map((p) => (
            <tr key={p.id} style={{ borderBottom: "1px solid #eee" }}>
              <td style={{ padding: 10 }}>{p.id}</td>
              <td style={{ padding: 10 }}>{p.email_id}</td>
              <td style={{ padding: 10 }}>{p.po_number || "—"}</td>
              <td style={{ padding: 10 }}>{p.tender_category || "—"}</td>
              <td style={{ padding: 10 }}>₹{(p.grand_total || 0).toLocaleString("en-IN")}</td>
              <td style={{ padding: 10 }}>{p.confidence_score ? `${(p.confidence_score * 100).toFixed(0)}%` : "—"}</td>
              <td style={{ padding: 10, fontWeight: "bold", color: statusColor(p.status) }}>
                {p.status}
                {p.error_reason && <div style={{ fontSize: 11, fontWeight: "normal", color: "#666" }}>{p.error_reason}</div>}
              </td>
              <td style={{ padding: 10 }}>
                <button onClick={() => openReviewModal(p.id)} style={{ padding: "4px 10px", cursor: "pointer" }}>
                  Review / Edit
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>

      {/* HITL JSON Review Modal */}
      {selectedId && (
        <div style={{ position: "fixed", inset: 0, background: "rgba(0,0,0,0.5)", display: "flex", alignItems: "center", justifyContent: "center" }}>
          <div style={{ background: "#fff", padding: 20, borderRadius: 8, width: "92vw", maxWidth: 1150, maxHeight: "90vh", overflowY: "auto" }}>
            <h3>Review & Approve PO #{selectedId} (Saves to VendorMemory)</h3>
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 16 }}>
              <iframe
                key={`${selectedId}-${pdfVersion}`}
                src={`${API}/pos/${selectedId}/pdf?v=${encodeURIComponent(pdfVersion)}`}
                title="PO PDF Preview"
                style={{ width: "100%", height: 500, border: "1px solid #ddd", borderRadius: 6 }}
              />
              <textarea
                rows={20}
                value={jsonText}
                onChange={(e) => setJsonText(e.target.value)}
                style={{ width: "100%", height: 500, fontFamily: "monospace", fontSize: 13, padding: 8, boxSizing: "border-box" }}
              />
            </div>
            {modalError && <pre style={{ color: "#dc2626", fontSize: 12, whiteSpace: "pre-wrap" }}>{modalError}</pre>}
            <div style={{ display: "flex", gap: 10, justifyContent: "flex-end", marginTop: 12 }}>
              <button onClick={() => setSelectedId(null)} style={{ padding: "6px 14px" }}>Cancel</button>
              <button onClick={submitReview} style={{ padding: "6px 14px", background: "#16a34a", color: "#fff", border: "none", borderRadius: 4, cursor: "pointer" }}>
                Approve & Teach AI
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}