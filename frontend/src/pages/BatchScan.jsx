import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Layers, UploadCloud, AlertCircle, XCircle, ArrowRight, Download } from "lucide-react";
import Layout from "../components/Layout";
import StatusBadge from "../components/StatusBadge";
import { uploadBatchScan, fetchCommodityTypes, downloadScansCsv } from "../api/client";

export default function BatchScan() {
  const [files, setFiles] = useState([]);
  const [commodityType, setCommodityType] = useState("");
  const [commodityTypes, setCommodityTypes] = useState([]);
  const [dragActive, setDragActive] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState(null);

  useEffect(() => {
    fetchCommodityTypes().then(setCommodityTypes).catch(() => {});
  }, []);

  const addFiles = useCallback((fileList) => {
    const picked = Array.from(fileList || []).filter((f) => f.type.startsWith("image/"));
    if (picked.length) setFiles((prev) => [...prev, ...picked]);
  }, []);

  function onDrop(e) {
    e.preventDefault();
    setDragActive(false);
    addFiles(e.dataTransfer.files);
  }

  function removeFile(i) {
    setFiles((prev) => prev.filter((_, idx) => idx !== i));
  }

  async function handleSubmit(e) {
    e.preventDefault();
    if (files.length === 0) {
      setError("Add at least one label photo first.");
      return;
    }
    if (files.length > 20) {
      setError("Batches are limited to 20 images at a time — remove a few and try again.");
      return;
    }
    setSubmitting(true);
    setError("");
    setResult(null);
    try {
      const res = await uploadBatchScan(files, commodityType || undefined);
      setResult(res);
      setFiles([]);
    } catch (err) {
      setError(err?.response?.data?.detail || "Could not process this batch. Try again.");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleDownloadCsv() {
    if (!result) return;
    try {
      const blob = await downloadScansCsv({ batch_id: result.batch_id });
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `batch-${result.batch_id}.csv`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.URL.revokeObjectURL(url);
    } catch {
      setError("Could not export this batch as CSV.");
    }
  }

  return (
    <Layout>
      <div className="page-header">
        <div>
          <h1>Batch scan</h1>
          <p className="text-muted">
            Upload every label photo from one inspection sweep at once — each is scanned
            independently, so one bad photo won't hold up the rest.
          </p>
        </div>
        <Link to="/scan" className="btn btn-ghost btn-sm">
          Single scan instead
        </Link>
      </div>

      <form className="card scan-form" onSubmit={handleSubmit}>
        {error && (
          <div className="alert alert-error">
            <AlertCircle size={16} />
            <span>{error}</span>
          </div>
        )}

        <label className="field">
          <span>Commodity type (optional, applied to every image in this batch)</span>
          <select
            className="select"
            value={commodityType}
            onChange={(e) => setCommodityType(e.target.value)}
            style={{ width: "100%" }}
          >
            <option value="">Not specified</option>
            {commodityTypes.map((ct) => (
              <option key={ct.id} value={ct.id}>
                {ct.label}
              </option>
            ))}
          </select>
        </label>

        <div
          className={`dropzone ${dragActive ? "dropzone-active" : ""}`}
          onDragOver={(e) => {
            e.preventDefault();
            setDragActive(true);
          }}
          onDragLeave={() => setDragActive(false)}
          onDrop={onDrop}
          onClick={() => document.getElementById("batch-file-input").click()}
        >
          <span className="dropzone-icon-chip">
            <UploadCloud size={24} strokeWidth={2} />
          </span>
          <p className="dropzone-title">Drag & drop label photos here, or click to browse</p>
          <p className="text-muted text-small">Up to 20 images per batch · JPG, PNG or WEBP</p>
          <input
            id="batch-file-input"
            type="file"
            accept="image/jpeg,image/png,image/webp,image/bmp"
            multiple
            hidden
            onChange={(e) => addFiles(e.target.files)}
          />
        </div>

        {files.length > 0 && (
          <div className="batch-file-list">
            {files.map((f, i) => (
              <div className="batch-file-row" key={`${f.name}-${i}`}>
                <span>{f.name}</span>
                <button type="button" className="btn btn-ghost btn-sm" onClick={() => removeFile(i)}>
                  Remove
                </button>
              </div>
            ))}
            <p className="batch-dropzone-hint">{files.length} image{files.length > 1 ? "s" : ""} queued</p>
          </div>
        )}

        <button className="btn btn-primary btn-block" type="submit" disabled={submitting || files.length === 0}>
          {submitting && <span className="spinner" />}
          {submitting ? `Scanning ${files.length} image${files.length > 1 ? "s" : ""}…` : "Run batch scan"}
        </button>
      </form>

      {result && (
        <div className="card">
          <div className="card-header-row">
            <h2>
              <Layers size={15} style={{ verticalAlign: -2, marginRight: 6 }} />
              Batch results
            </h2>
            <button className="btn btn-ghost btn-sm" onClick={handleDownloadCsv}>
              <Download size={13} /> Export CSV
            </button>
          </div>
          <div className="batch-summary-row">
            <div className="batch-summary-stat">
              <b>{result.total}</b>Total
            </div>
            <div className="batch-summary-stat">
              <b style={{ color: "var(--status-good-text)" }}>{result.succeeded}</b>Succeeded
            </div>
            <div className="batch-summary-stat">
              <b style={{ color: "var(--status-critical-text)" }}>{result.failed}</b>Failed
            </div>
          </div>
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>File</th>
                  <th>Result</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                {result.items.map((item, i) => (
                  <tr key={i}>
                    <td>{item.filename}</td>
                    <td>
                      {item.scan ? (
                        <span style={{ display: "inline-flex", alignItems: "center", gap: 8 }}>
                          <StatusBadge status={item.scan.status} />
                          <span className="text-muted text-small" style={{ fontVariantNumeric: "tabular-nums" }}>
                            {item.scan.compliance_score}
                          </span>
                        </span>
                      ) : (
                        <span className="pill pill-fail" title={item.error}>
                          <XCircle size={12} /> {item.error}
                        </span>
                      )}
                    </td>
                    <td>
                      {item.scan && (
                        <Link to={`/scans/${item.scan.id}`} className="btn btn-ghost btn-sm">
                          View <ArrowRight size={13} />
                        </Link>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </Layout>
  );
}
