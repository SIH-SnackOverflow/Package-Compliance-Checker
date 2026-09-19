import axios from "axios";

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000";

export const api = axios.create({ baseURL: API_BASE_URL });

api.interceptors.request.use((config) => {
  const token = localStorage.getItem("access_token");
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

api.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error?.response?.status === 401) {
      localStorage.removeItem("access_token");
      localStorage.removeItem("user");
      if (!window.location.pathname.startsWith("/login")) {
        window.location.href = "/login";
      }
    }
    return Promise.reject(error);
  }
);

export async function login(username, password) {
  const form = new URLSearchParams();
  form.append("username", username);
  form.append("password", password);
  const res = await api.post("/api/auth/login", form, {
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
  });
  return res.data;
}

export async function fetchMe() {
  const res = await api.get("/api/auth/me");
  return res.data;
}

export async function uploadScan(file, productName, commodityType) {
  const form = new FormData();
  form.append("file", file);
  if (productName) form.append("product_name", productName);
  if (commodityType) form.append("commodity_type", commodityType);
  const res = await api.post("/api/scans", form, {
    headers: { "Content-Type": "multipart/form-data" },
  });
  return res.data;
}

export async function uploadBatchScan(files, commodityType) {
  const form = new FormData();
  for (const f of files) form.append("files", f);
  if (commodityType) form.append("commodity_type", commodityType);
  const res = await api.post("/api/scans/batch", form, {
    headers: { "Content-Type": "multipart/form-data" },
  });
  return res.data;
}

export async function fetchCommodityTypes() {
  const res = await api.get("/api/scans/commodity-types");
  return res.data;
}

export async function listScans(params = {}) {
  const res = await api.get("/api/scans", { params });
  return res.data;
}

export async function getScan(scanId) {
  const res = await api.get(`/api/scans/${scanId}`);
  return res.data;
}

export function scanImageUrl(scanId) {
  return `${API_BASE_URL}/api/scans/${scanId}/image`;
}

export async function fetchScanImageBlob(scanId) {
  const res = await api.get(`/api/scans/${scanId}/image`, { responseType: "blob" });
  return URL.createObjectURL(res.data);
}

export async function downloadReport(scanId) {
  const res = await api.post(`/api/scans/${scanId}/report`, null, { responseType: "blob" });
  return res.data;
}

export async function downloadNotice(scanId) {
  const res = await api.post(`/api/scans/${scanId}/notice`, null, { responseType: "blob" });
  return res.data;
}

export async function deleteScan(scanId) {
  await api.delete(`/api/scans/${scanId}`);
}

export async function fetchDashboardStats(days = 30) {
  const res = await api.get("/api/dashboard/stats", { params: { days } });
  return res.data;
}

export async function correctDeclaration(scanId, ruleId, { passed, matchedText, note }) {
  const res = await api.patch(`/api/scans/${scanId}/declarations/${ruleId}/correct`, {
    passed,
    matched_text: matchedText ?? null,
    note: note || null,
  });
  return res.data;
}

export async function fetchCorrections(scanId) {
  const res = await api.get(`/api/scans/${scanId}/corrections`);
  return res.data;
}

export async function downloadCorrectionsDataset() {
  const res = await api.get("/api/scans/export-corrections.jsonl", { responseType: "blob" });
  return res.data;
}

export async function fetchUsers() {
  const res = await api.get("/api/auth/users");
  return res.data;
}

export async function createCase(payload) {
  const res = await api.post("/api/cases", payload);
  return res.data;
}

export async function listCases(params = {}) {
  const res = await api.get("/api/cases", { params });
  return res.data;
}

export async function getCase(caseId) {
  const res = await api.get(`/api/cases/${caseId}`);
  return res.data;
}

export async function updateCase(caseId, payload) {
  const res = await api.patch(`/api/cases/${caseId}`, payload);
  return res.data;
}

export async function downloadScansCsv(params = {}) {
  const res = await api.get("/api/scans/export.csv", { params, responseType: "blob" });
  return res.data;
}

const publicApi = axios.create({ baseURL: API_BASE_URL });

export async function fetchPublicVerification(token) {
  const res = await publicApi.get(`/api/public/verify/${token}`);
  return res.data;
}

export function publicVerificationImageUrl(token) {
  return `${API_BASE_URL}/api/public/verify/${token}/image`;
}

export function publicVerificationQrUrl(token) {
  return `${API_BASE_URL}/api/public/verify/${token}/qr.png`;
}