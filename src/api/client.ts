import axios, { AxiosInstance } from "axios";

const getApiBase = () => {
  if (typeof window !== "undefined") {
    // Use relative /api so requests go through the Vite dev proxy
    // (localhost:5173/5174 → backend:8000) and avoid CORS entirely.
    return "/api";
  }
  return "http://localhost:8000/api";
};

export type Role = "viewer" | "admin" | "superadmin";

export const ROLE_RANK: Record<Role, number> = {
  viewer: 1,
  admin: 2,
  superadmin: 3,
};

export function roleAtLeast(role: Role | null, minimum: Role): boolean {
  if (!role) return false;
  return ROLE_RANK[role] >= ROLE_RANK[minimum];
}

export interface AccountItem {
  id: string;
  label: string;
  role: Role;
  active: boolean;
  created_at?: string;
  last_login_at?: string | null;
}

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
  cameras_active: number;
  cameras_total: number;
}

export interface CameraStatus {
  id: string;
  label: string;
  index: number | string;
  entry: boolean;
  auto_start: boolean;
  active: boolean;
  fps: number;
  width: number;
  height: number;
  faces: number;
  has_frame: boolean;
  last_frame_ts: number;
  last_error: string;
}

export interface AuditEntry {
  id: number;
  ts: string;
  actor: string;
  action: string;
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
        const status = error.response?.status;
        // 401 means the session is gone (expired, revoked, account disabled):
        // drop the cached identity and send the user back to sign in.
        // 403 means the session is valid but the role is too low: never sign
        // out for that, the caller decides how to report it.
        if (status === 401 && !window.location.pathname.includes("/login")) {
          this.token = null;
          localStorage.removeItem("frs_token");
          localStorage.removeItem("frs_role");
          localStorage.removeItem("frs_label");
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

  async getAuthStatus(): Promise<{
    setup_required: boolean;
    mode: string;
    institute?: string;
  }> {
    const res = await this.client.get("/auth/status");
    return res.data;
  }

  async setupPassword(
    password: string
  ): Promise<{ token: string; role: Role; label: string; message: string }> {
    const res = await this.client.post("/auth/setup", { password });
    return res.data;
  }

  async login(
    password: string
  ): Promise<{ token: string; role: Role; label: string }> {
    const res = await this.client.post("/auth/login", { password });
    return res.data;
  }

  async me(): Promise<{
    label: string;
    role: Role;
    account_id: string;
    institute: string;
  }> {
    const res = await this.client.get("/auth/me");
    return res.data;
  }

  async logout(): Promise<void> {
    // Send the token explicitly: the caller may clear the client token before
    // this request leaves, and the session must still be revoked server-side.
    const token = this.token;
    await this.client.post(
      "/auth/logout",
      undefined,
      token ? { headers: { Authorization: `Bearer ${token}` } } : undefined
    );
  }

  async changePassword(current_password: string, new_password: string) {
    const res = await this.client.post("/auth/change-password", {
      current_password,
      new_password,
    });
    return res.data;
  }

  async listAccounts(): Promise<{ accounts: AccountItem[] }> {
    const res = await this.client.get("/accounts");
    return res.data;
  }

  async createAccount(account: {
    label: string;
    role: Role;
    password: string;
  }): Promise<AccountItem> {
    const res = await this.client.post("/accounts", account);
    return res.data;
  }

  async updateAccount(
    id: string,
    data: { label?: string; role?: Role; active?: boolean; password?: string }
  ): Promise<AccountItem> {
    const res = await this.client.patch(`/accounts/${encodeURIComponent(id)}`, data);
    return res.data;
  }

  async deleteAccount(id: string): Promise<{ message: string }> {
    const res = await this.client.delete(`/accounts/${encodeURIComponent(id)}`);
    return res.data;
  }

  async getInstitute(): Promise<{ name: string }> {
    const res = await this.client.get("/institute");
    return res.data;
  }

  async updateInstitute(name: string): Promise<{ name: string }> {
    const res = await this.client.patch("/institute", { name });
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

  async enrollSnap(personId: string, cameraId?: string): Promise<EnrollResult> {
    const res = await this.client.post(`/enroll/${personId}/snap`, null, {
      params: cameraId ? { camera_id: cameraId } : undefined,
    });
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

  async getEvents(params?: { mode?: string; decision?: string; camera_id?: string }) {
    const res = await this.client.get("/events", { params });
    return res.data;
  }

  async listAudit(params?: {
    actor?: string;
    action?: string;
    include_access?: boolean;
    limit?: number;
    offset?: number;
  }): Promise<{
    entries: AuditEntry[];
    actors: string[];
    total: number;
    limit: number;
    offset: number;
    include_access: boolean;
  }> {
    const res = await this.client.get("/audit", { params });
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

  async getAttendance(date?: string): Promise<{
    attendance: Array<{
      id?: string;
      person_id: string;
      name?: string;
      date: string;
      first_in?: string;
      last_seen?: string;
      source?: string;
      source_label?: string;
    }>;
    total_people: number;
  }> {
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

  async getCameraStatus(cameraId?: string): Promise<{ active: boolean; camera_id?: string | null }> {
    const res = await this.client.get("/camera/status", {
      params: cameraId ? { camera_id: cameraId } : undefined,
    });
    return res.data;
  }

  async getCameras(): Promise<{ cameras: CameraStatus[] }> {
    const res = await this.client.get("/cameras");
    return res.data;
  }

  async getCamera(cameraId: string): Promise<CameraStatus> {
    const res = await this.client.get(`/cameras/${encodeURIComponent(cameraId)}/status`);
    return res.data;
  }

  async getCameraDevices(): Promise<{
    current_index: number | string;
    devices: Array<{ index: number | string; label: string }>;
    cameras?: CameraStatus[];
  }> {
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

  async toggleCamera(
    active?: boolean,
    cameraId?: string
  ): Promise<{ active: boolean; camera_id?: string; message: string }> {
    if (cameraId) {
      const res = await this.client.post(
        `/cameras/${encodeURIComponent(cameraId)}/toggle`,
        active !== undefined ? { active } : {}
      );
      return res.data;
    }
    const res = await this.client.post("/camera/toggle", active !== undefined ? { active } : {});
    return res.data;
  }

  async unlockDoor(): Promise<{ state: string; message: string }> {
    const res = await this.client.post("/door/unlock");
    return res.data;
  }

  getVideoUrl(raw?: boolean, cameraId?: string): string {
    const params = new URLSearchParams();
    if (raw) params.set("raw", "true");
    if (cameraId) params.set("camera_id", cameraId);
    // An <img> tag cannot send an Authorization header, so the session token
    // travels as a query parameter. The feed is admin-only.
    if (this.token) params.set("token", this.token);
    const query = params.toString();
    return `${getApiBase()}/video${query ? `?${query}` : ""}`;
  }

  getWsUrl(): string {
    // Use the current window's host so WebSocket goes through the Vite dev
    // server's /ws proxy (localhost:5173/5174 → backend:8000) and avoids CORS.
    // Browsers cannot set an Authorization header on a WebSocket handshake, so
    // the bearer token is passed as a query parameter instead.
    const ws = window.location.protocol === "https:" ? "wss" : "ws";
    const token = this.token ? `?token=${encodeURIComponent(this.token)}` : "";
    return `${ws}://${window.location.host}/ws/events${token}`;
  }
}

export const api = new ApiClient();