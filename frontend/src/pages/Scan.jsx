import { useCallback, useEffect, useState } from "react";
import { useNavigate, Link } from "react-router-dom";
import { UploadCloud, AlertCircle, Layers } from "lucide-react";
import Layout from "../components/Layout";
import { uploadScan, fetchCommodityTypes } from "../api/client";

const SCAN_STAGES = [
  "Uploading image…",
  "Reading label text…",
  "Checking declarations…",
  "Scoring compliance…",
];

export default function Scan() {
  const navigate = useNavigate();
  const [file, setFile] = useState(null);
  const [preview, setPreview] = useState(null);
  const [productName, setProductName] = useState("");
  const [commodityType, setCommodityType] = useState("");
  const [commodityTypes, setCommodityTypes] = useState([]);
  const [dragActive, setDragActive] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [stageIndex, setStageIndex] = useState(0);
  const [error, setError] = useState("");

  useEffect(() => {
    fetchCommodityTypes()
      .then(setCommodityTypes)
      .catch(() => {
        /* selector just stays empty — commodity-type checks are opportunistic, not required */
      });
  }, []);

  useEffect(() => {
    if (!submitting) {
      setStageIndex(0);
      return;
    }
    const id = setInterval(() => {
      setStageIndex((i) => Math.min(i + 1, SCAN_STAGES.length - 1));
    }, 1500);
    return () => clearInterval(id);
  }, [submitting]);

  const handleFile = useCallback((f) => {
    if (!f) return;
    setFile(f);
    setPreview(URL.createObjectURL(f));
    setError("");
  }, []);

  function onDrop(e) {
    e.preventDefault();
    setDragActive(false);
    const f = e.dataTransfer.files?.[0];
    handleFile(f);
  }

  async function handleSubmit(e) {
    e.preventDefault();
    if (!file) {
      setError("Please choose or drop a label image first.");
      return;
    }
    setSubmitting(true);
    setError("");
    try {
      const scan = await uploadScan(file, productName || undefined, commodityType || undefined);
      navigate(`/scans/${scan.id}`);
    } catch (err) {
      setError(err?.response?.data?.detail || "Could not process this image. Try another photo.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <Layout>
      <div className="page-header">
        <div>
          <h1>Scan a package label</h1>
          <p className="text-muted">
            Upload a clear photo of the product label. The system will extract the printed
            declarations and check them against the Legal Metrology (Packaged Commodities)
            Rules, 2011.
          </p>
        </div>
        <Link to="/scan/batch" className="btn btn-ghost btn-sm">
          <Layers size={14} /> Batch scan multiple labels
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
          <span>Product name (optional)</span>
          <input
            value={productName}
            onChange={(e) => setProductName(e.target.value)}
            placeholder="e.g. Refined Sunflower Oil 1L"
          />
        </label>

        <label className="field">
          <span>Commodity type (optional)</span>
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
          <span className="text-muted text-small" style={{ marginTop: 4, display: "block" }}>
            Enables extra checks: standard package-size validation against the Second Schedule,
            and food-specific declarations like the FSSAI license number.
          </span>
        </label>

        <div
          className={`dropzone ${dragActive ? "dropzone-active" : ""}`}
          onDragOver={(e) => {
            e.preventDefault();
            setDragActive(true);
          }}
          onDragLeave={() => setDragActive(false)}
          onDrop={onDrop}
          onClick={() => document.getElementById("file-input").click()}
        >
          {preview ? (
            <div className="dropzone-preview-wrap">
              <img src={preview} alt="Label preview" className="dropzone-preview" />
            </div>
          ) : (
            <>
              <span className="dropzone-icon-chip">
                <UploadCloud size={24} strokeWidth={2} />
              </span>
              <p className="dropzone-title">Drag & drop a label photo here, or click to browse</p>
              <p className="text-muted text-small">JPG, PNG or WEBP</p>
            </>
          )}
          <input
            id="file-input"
            type="file"
            accept="image/jpeg,image/png,image/webp,image/bmp"
            hidden
            onChange={(e) => handleFile(e.target.files?.[0])}
          />
        </div>

        <button className="btn btn-primary btn-block" type="submit" disabled={submitting}>
          {submitting && <span className="spinner" />}
          {submitting ? SCAN_STAGES[stageIndex] : "Run compliance scan"}
        </button>
      </form>
    </Layout>
  );
}
