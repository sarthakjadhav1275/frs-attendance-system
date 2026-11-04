import axios, { AxiosInstance } from "axios";

const getApiBase = () => {
  if (typeof window !== "undefined") {
    if (window.location.port === "8000" || window.location.port === "") {
      return "/api";
    }
    const host = window.location.hostname || "localhost";
    return `http://${host}:8000/api`;
  }
  return "http://localhost:8000/api";
};

export interface PersonItem {
  id: string;
  name: string;
  role?: string;
  consent_at?: string;
  active?: boolean;
  embedding_count?: number;
}

export interface SystemStats {
  total_people: number;
  today_attendance: number;
  today_events: number;
  mode: string;
  door_state: string;
  camera_active: boolean;
}

export interface EnrollResult {
  success: boolean;
  person_id: string;
  captured: number;
  needed: number;
  quality?: number;
  message?: string;
}

export interface EmbeddingAuditResult {
  total_identities: number;
  total_with_embeddings: number;
  tau_attendance: number;
  tau_entry: number;
  margin_delta: number;
  people: Array<{
    id: string;
    name: string;
    role: string;
    vector_count: number;
    intra_consistency: number;
    quality_avg: number;
    assessment: "EXCELLENT" | "GOOD" | "LOW_CONSISTENCY" | "NEEDS_CAPTURE";
  }>;
  cross_similarities: Array<{
    person1_id: string;
    person1_name: string;
    person2_id: string;
    person2_name: string;
    similarity: number;
    status: "CRITICAL" | "WARNING" | "SAFE";
  }>;
}

class ApiClient {
  private client: AxiosInstance;
  private token: string | null = null;

  constructor() {
    this.client = axios.create({
      baseURL: getApiBase(),
      headers: { "Content-Type": "application/json" },
    });

    this.client.interceptors.request.use((config) => {
      if (this.token) {
        config.headers.Authorization = `Bearer ${this.token}`;
      }
      return config;
    });

    this.client.interceptors.response.use(
      (response) => response,
      (error) => {
        if (error.response?.status === 401 && !window.location.pathname.includes("/login")) {
          this.token = null;
          localStorage.removeItem("frs_token");
          window.location.href = "/login";
        }
        return Promise.reject(error);
      }
    );
  }

  setToken(token: string | null) {
    this.token = token;
  }

  getToken() {
    return this.token;
  }

  async health(): Promise<{ status: string }> {
    const res = await this.client.get("/health");
    return res.data;
  }

  async getAuthStatus(): Promise<{ setup_required: boolean; mode: string }> {
    const res = await this.client.get("/auth/status");
    return res.data;
  }

  async setupPassword(password: string): Promise<{ token: string; message: string }> {
    const res = await this.client.post("/auth/setup", { password });
    return res.data;
  }

  async login(password: string): Promise<{ token: string }> {
    const res = await this.client.post("/auth/login", { password });
    return res.data;
  }

  async getStats(): Promise<SystemStats> {
    const res = await this.client.get("/stats");
    return res.data;
  }

  async listPeople(): Promise<{ people: PersonItem[] }> {
    const res = await this.client.get("/people");
    return res.data;
  }

  async addPerson(person: { id: string; name: string; role?: string }) {
    const res = await this.client.post("/people", person);
    return res.data;
  }

  async getPerson(id: string): Promise<PersonItem> {
    const res = await this.client.get(`/people/${id}`);
    return res.data;
  }

  async updatePerson(id: string, data: { name?: string; active?: boolean }) {
    const res = await this.client.patch(`/people/${id}`, data);
    return res.data;
  }

  async removePerson(id: string) {
    const res = await this.client.delete(`/people/${id}`);
    return res.data;
  }

  async enrollSnap(personId: string): Promise<EnrollResult> {
    const res = await this.client.post(`/enroll/${personId}/snap`);
    return res.data;
  }

  async enrollUpload(personId: string, file: File): Promise<EnrollResult> {
    const formData = new FormData();
    formData.append("file", file);
    const res = await this.client.post(`/enroll/${personId}/upload`, formData, {
      headers: { "Content-Type": "multipart/form-data" },
    });
    return res.data;
  }

  async startEnrollment(personId: string) {
    const res = await this.client.post(`/enroll/${personId}/start`);
    return res.data;
  }

  async cancelEnrollment(personId: string) {
    const res = await this.client.post(`/enroll/${personId}/cancel`);
    return res.data;
  }

  async getEvents(params?: { mode?: string; decision?: string }) {
    const res = await this.client.get("/events", { params });
    return res.data;
  }

  async getMode(): Promise<{ mode: string }> {
    const res = await this.client.get("/mode");
    return res.data;
  }

  async setMode(mode: string) {
    const res = await this.client.put("/mode", { mode });
    return res.data;
  }

  async getConfig() {
    const res = await this.client.get("/config");
    return res.data;
  }

  async getAttendance(date?: string) {
    const res = await this.client.get("/attendance", { params: { date } });
    return res.data;
  }

  async exportAttendanceCsv(date?: string) {
    const res = await this.client.get("/attendance/export.csv", {
      params: { date },
      responseType: "blob",
    });
    return res.data;
  }

  async clearPersonEmbeddings(personId: string) {
    const res = await this.client.delete(`/people/${personId}/embeddings`);
    return res.data;
  }

  async clearAllEmbeddings() {
    const res = await this.client.delete("/database/embeddings");
    return res.data;
  }

  async clearAttendance() {
    const res = await this.client.delete("/database/attendance");
    return res.data;
  }

  async clearEvents() {
    const res = await this.client.delete("/database/events");
    return res.data;
  }

  async resetDatabase() {
    const res = await this.client.post("/database/reset", { confirmation: "WIPE_ALL" });
    return res.data;
  }

  async getCameraStatus(): Promise<{ active: boolean }> {
    const res = await this.client.get("/camera/status");
    return res.data;
  }

  async getCameraDevices(): Promise<{ current_index: number | string; devices: Array<{ index: number | string; label: string }> }> {
    const res = await this.client.get("/camera/devices");
    return res.data;
  }

  async switchCamera(index: number | string): Promise<{ success: boolean; index: number | string; active: boolean; message: string }> {
    const res = await this.client.post("/camera/switch", { index });
    return res.data;
  }

  async updateThresholds(thresholds: {
    tau_attendance?: number;
    tau_entry?: number;
    margin_delta?: number;
    passive_threshold?: number;
  }): Promise<{ success: boolean; message: string; config: any }> {
    const res = await this.client.post("/config/thresholds", thresholds);
    return res.data;
  }

  async getEmbeddingAudit(): Promise<EmbeddingAuditResult> {
    const res = await this.client.get("/embeddings/audit");
    return res.data;
  }

  async getPersonEmbeddings(personId: string): Promise<{
    person_id: string;
    name: string;
    role: string;
    count: number;
    samples: Array<{
      id: number;
      created_at: string;
      quality: number;
      norm: number;
      dimensions: number;
      stats: { min: number; max: number; mean: number; std: number };
      preview_16d: number[];
      vector_512d: number[];
    }>;
    similarity_matrix: number[][];
  }> {
    const res = await this.client.get(`/people/${personId}/embeddings`);
    return res.data;
  }

  async toggleCamera(active?: boolean): Promise<{ active: boolean; message: string }> {
    const res = await this.client.post("/camera/toggle", active !== undefined ? { active } : {});
    return res.data;
  }

  getVideoUrl(raw?: boolean): string {
    return `${getApiBase()}/video${raw ? "?raw=true" : ""}`;
  }

  getWsUrl(): string {
    const ws = window.location.protocol === "https:" ? "wss" : "ws";
    const host = (window.location.port === "8000" || window.location.port === "")
      ? window.location.host
      : `${window.location.hostname || "localhost"}:8000`;
    return `${ws}://${host}/ws/events`;
  }
}

export const api = new ApiClient();