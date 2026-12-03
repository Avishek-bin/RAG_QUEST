import axios from "axios";

const api = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || "/api",
  timeout: 120000,
});

export async function fetchHealth() {
  const { data } = await api.get("/health");
  return data;
}

export async function fetchDatasetStats() {
  const { data } = await api.get("/dataset/stats");
  return data;
}

export async function fetchDocuments() {
  const { data } = await api.get("/documents");
  return data;
}

export async function triggerIngestion(force = false, buildVectors = true) {
  const { data } = await api.post("/documents/ingest", {
    force,
    build_vectors: buildVectors,
  });
  return data;
}

export async function previewSource({ citation, filename }) {
  const params = {};
  if (citation) params.citation = citation;
  if (filename) params.filename = filename;
  const { data } = await api.get("/documents/preview", { params });
  return data;
}

export async function runInvestigation(question, topK = 12, includeSql = true) {
  const { data } = await api.post("/chat", {
    question,
    top_k: topK,
    include_sql: includeSql,
  });
  return data;
}

export async function fetchHistory(limit = 30) {
  const { data } = await api.get("/chat/history", { params: { limit } });
  return data;
}

export async function fetchInvestigationById(investigationId) {
  const { data } = await api.get(`/investigations/${investigationId}`);
  return data;
}
