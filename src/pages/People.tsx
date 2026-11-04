import React, { useState, useEffect } from "react";
import { api, PersonItem, EnrollResult } from "../api/client";
import {
  Users,
  UserPlus,
  Camera,
  Upload,
  Trash2,
  CheckCircle2,
  AlertCircle,
  X,
  Sparkles,
  Loader2,
  ShieldCheck,
  RefreshCw,
  Power,
  Image as ImageIcon,
  Eye,
  Copy,
  Check,
  Layers,
  ChevronDown,
  ChevronUp
} from "lucide-react";

export default function People() {
  const [people, setPeople] = useState<PersonItem[]>([]);
  const [loading, setLoading] = useState(true);

  // New person modal state
  const [showCreateModal, setShowCreateModal] = useState(false);
  const [newPerson, setNewPerson] = useState({ id: "", name: "", role: "Staff" });
  const [createSubmitting, setCreateSubmitting] = useState(false);
  const [createError, setCreateError] = useState<string | null>(null);

  // Face enrollment modal state
  const [enrollPerson, setEnrollPerson] = useState<PersonItem | null>(null);
  const [enrollMethod, setEnrollMethod] = useState<"camera" | "upload">("camera");
  const [snapping, setSnapping] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [enrollMessage, setEnrollMessage] = useState<{ text: string; type: "success" | "error" | "info" } | null>(null);
  const [capturedCount, setCapturedCount] = useState<number>(0);
  const [modalCameraActive, setModalCameraActive] = useState<boolean>(false);
  const [cameraDevices, setCameraDevices] = useState<Array<{ index: number | string; label: string }>>([]);
  const [selectedCamera, setSelectedCamera] = useState<number | string>(0);
  const [streamKey, setStreamKey] = useState<number>(Date.now());
  const targetCount = 5;

  // Biometric Audit modal state
  const [showAuditModal, setShowAuditModal] = useState(false);
  const [auditLoading, setAuditLoading] = useState(false);
  const [auditData, setAuditData] = useState<any>(null);

  const loadAuditData = async () => {
    try {
      setAuditLoading(true);
      const res = await api.getEmbeddingAudit();
      setAuditData(res);
      setShowAuditModal(true);
    } catch (err) {
      console.error("Failed to load audit data:", err);
    } finally {
      setAuditLoading(false);
    }
  };

  // Vector Inspector modal state
  const [inspectPerson, setInspectPerson] = useState<PersonItem | null>(null);
  const [inspectData, setInspectData] = useState<any | null>(null);
  const [inspectLoading, setInspectLoading] = useState<boolean>(false);
  const [expandedVectorId, setExpandedVectorId] = useState<number | null>(null);
  const [copiedId, setCopiedId] = useState<number | null>(null);

  const openInspector = async (p: PersonItem) => {
    setInspectPerson(p);
    setInspectLoading(true);
    setInspectData(null);
    setExpandedVectorId(null);
    try {
      const res = await api.getPersonEmbeddings(p.id);
      setInspectData(res);
    } catch (err) {
      console.error("Failed to load embeddings:", err);
    } finally {
      setInspectLoading(false);
    }
  };

  const handleCopyVector = (id: number, vector: number[]) => {
    navigator.clipboard.writeText(JSON.stringify(vector));
    setCopiedId(id);
    setTimeout(() => setCopiedId(null), 2000);
  };

  const loadPeople = async () => {
    try {
      setLoading(true);
      const res = await api.listPeople();
      setPeople(res.people);
    } catch {
      /* ignore */
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadPeople();
  }, []);

  const handleCreatePerson = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newPerson.id.trim() || !newPerson.name.trim()) return;
    setCreateSubmitting(true);
    setCreateError(null);
    try {
      await api.addPerson({
        id: newPerson.id.trim().toLowerCase().replace(/\s+/g, "_"),
        name: newPerson.name.trim(),
        role: newPerson.role.trim(),
      });
      const createdId = newPerson.id.trim().toLowerCase().replace(/\s+/g, "_");
      const createdName = newPerson.name.trim();
      const createdRole = newPerson.role.trim();

      setShowCreateModal(false);
      setNewPerson({ id: "", name: "", role: "Staff" });
      await loadPeople();

      // Immediately offer to enroll face for this new person
      openEnrollment({
        id: createdId,
        name: createdName,
        role: createdRole,
        embedding_count: 0
      });
    } catch (err: any) {
      setCreateError(err.response?.data?.detail || "Failed to add person. ID may already exist.");
    } finally {
      setCreateSubmitting(false);
    }
  };

  const handleDelete = async (id: string, name: string) => {
    if (!window.confirm(`Are you sure you want to remove "${name}" and all their face embeddings?`)) {
      return;
    }
    try {
      await api.removePerson(id);
      loadPeople();
    } catch {
      alert("Failed to remove person.");
    }
  };

  const openEnrollment = async (p: PersonItem) => {
    setEnrollPerson(p);
    setCapturedCount(p.embedding_count || 0);
    setEnrollMessage({
      text: p.embedding_count && p.embedding_count >= targetCount
        ? `Person is fully enrolled (${p.embedding_count} captures). You can add more captures if needed.`
        : "Capture 5 headshots from different angles (straight, slight left, slight right).",
      type: "info"
    });
    try {
      const status = await api.getCameraStatus();
      if (!status.active) {
        const toggleRes = await api.toggleCamera(true);
        setModalCameraActive(toggleRes.active);
      } else {
        setModalCameraActive(true);
      }

      const camRes = await api.getCameraDevices();
      if (camRes.devices && camRes.devices.length > 0) {
        setCameraDevices(camRes.devices);
      }
      if (camRes.current_index !== undefined) {
        setSelectedCamera(camRes.current_index);
      }

      setStreamKey(Date.now());
    } catch {
      // ignore
    }
  };

  const handleSwitchCamera = async (newIdx: number | string) => {
    try {
      const res = await api.switchCamera(newIdx);
      setSelectedCamera(res.index);
      setModalCameraActive(res.active);
      setStreamKey(Date.now());
    } catch (e) {
      console.error("Failed to switch camera:", e);
    }
  };

  const toggleModalCamera = async () => {
    try {
      const res = await api.toggleCamera(!modalCameraActive);
      setModalCameraActive(res.active);
      setStreamKey(Date.now());
    } catch (e) {
      console.error("Failed to toggle camera:", e);
    }
  };

  const handleSnap = async () => {
    if (!enrollPerson) return;
    setSnapping(true);
    setEnrollMessage(null);
    try {
      const res: EnrollResult = await api.enrollSnap(enrollPerson.id);
      setCapturedCount(res.captured);
      if (res.captured >= targetCount) {
        setEnrollMessage({
          text: `Enrollment complete: ${res.captured} captures registered for ${enrollPerson.name}.`,
          type: "success"
        });
      } else {
        const remaining = targetCount - res.captured;
        setEnrollMessage({
          text: `Capture saved (${res.captured}/${targetCount}). Need ${remaining} more. Slightly shift head angle.`,
          type: "success"
        });
      }
      loadPeople();
    } catch (err: any) {
      const detail = err.response?.data?.detail;
      setEnrollMessage({
        text: detail || "Could not detect face or quality failed. Look directly into camera.",
        type: "error"
      });
    } finally {
      setSnapping(false);
    }
  };

  const handleFileUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    if (!enrollPerson || !e.target.files || e.target.files.length === 0) return;
    const files = Array.from(e.target.files);
    setUploading(true);
    setEnrollMessage({ text: `Processing ${files.length} photo(s)...`, type: "info" });

    let successCount = 0;
    let latestCaptured = capturedCount;

    for (const file of files) {
      try {
        const res = await api.enrollUpload(enrollPerson.id, file);
        latestCaptured = res.captured;
        successCount++;
      } catch (err: any) {
        setEnrollMessage({
          text: `Error processing ${file.name}: ${err.response?.data?.detail || "No face detected"}`,
          type: "error"
        });
      }
    }

    setCapturedCount(latestCaptured);
    setUploading(false);
    loadPeople();

    if (successCount > 0) {
      setEnrollMessage({
        text: `Processed ${successCount} photo(s). Embeddings now: ${latestCaptured}/${targetCount}.`,
        type: latestCaptured >= targetCount ? "success" : "info"
      });
    }
  };

  return (
    <div className="space-y-5">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 pb-2 border-b border-[#1d2230]">
        <div>
          <div className="flex items-center gap-2.5">
            <h1 className="text-lg font-semibold tracking-tight text-[#f3f4f8]">
              People & Biometric Directory
            </h1>
            <span className="text-[11px] font-mono px-2 py-0.5 rounded bg-[#181b24] border border-[#2a3144] text-[#9aa3b8]">
              {people.length} registered
            </span>
          </div>
          <p className="text-xs text-[#9aa3b8] mt-0.5">
            Manage identity profiles and calibrate ArcFace 512-d biometric embeddings via live camera or upload.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <button
            onClick={loadAuditData}
            disabled={auditLoading}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 bg-[#181b24] hover:bg-[#202533] text-[#f3f4f8] border border-[#2a3144] rounded-lg text-xs font-medium transition-colors shadow-xs cursor-pointer shrink-0"
          >
            {auditLoading ? (
              <Loader2 className="w-3.5 h-3.5 animate-spin text-[#9aa3b8]" />
            ) : (
              <Sparkles className="w-3.5 h-3.5 text-[#00e599]" />
            )}
            <span>Audit Embeddings</span>
          </button>

          <button
            onClick={() => setShowCreateModal(true)}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 bg-[#f3f4f8] hover:bg-white text-[#090a0f] rounded-lg text-xs font-medium transition-colors shadow-xs cursor-pointer shrink-0"
          >
            <UserPlus className="w-3.5 h-3.5" />
            <span>Register Member</span>
          </button>
        </div>
      </div>

      {/* People Table */}
      <div className="bg-[#12141c] border border-[#1d2230] rounded-xl overflow-hidden shadow-xs">
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse text-xs">
            <thead>
              <tr className="border-b border-[#1d2230] bg-[#0c0e14] text-[11px] font-medium uppercase tracking-wider text-[#9aa3b8]">
                <th className="py-2.5 px-4">Member</th>
                <th className="py-2.5 px-4">Identifier (ID)</th>
                <th className="py-2.5 px-4">Role</th>
                <th className="py-2.5 px-4">Biometric Status</th>
                <th className="py-2.5 px-4 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#1d2230]">
              {loading ? (
                <tr>
                  <td colSpan={5} className="py-12 text-center text-[#5c657a]">
                    <Loader2 className="w-5 h-5 animate-spin mx-auto mb-2 text-[#5c657a]" />
                    <p className="text-xs font-mono">Loading people records...</p>
                  </td>
                </tr>
              ) : people.length === 0 ? (
                <tr>
                  <td colSpan={5} className="py-14 text-center">
                    <Users className="w-8 h-8 text-[#5c657a] mx-auto mb-2.5 opacity-60" />
                    <h3 className="text-xs font-semibold text-[#f3f4f8]">No members registered yet</h3>
                    <p className="text-[11px] text-[#5c657a] mt-1 max-w-sm mx-auto">
                      Click "Register Member" above to create an identity and capture ArcFace reference samples.
                    </p>
                  </td>
                </tr>
              ) : (
                people.map((p) => {
                  const count = p.embedding_count || 0;
                  const isFullyEnrolled = count >= targetCount;
                  return (
                    <tr key={p.id} className="hover:bg-[#181b24] transition-colors">
                      <td className="py-3 px-4">
                        <div className="flex items-center gap-3">
                          <div className="w-7 h-7 rounded-lg bg-[#181b24] text-[#f3f4f8] flex items-center justify-center font-bold text-xs border border-[#2a3144]">
                            {p.name.charAt(0).toUpperCase()}
                          </div>
                          <div>
                            <div className="font-medium text-[#f3f4f8]">{p.name}</div>
                            <div className="text-[10px] text-[#5c657a]">Enrolled identity</div>
                          </div>
                        </div>
                      </td>
                      <td className="py-3 px-4 font-mono text-xs text-[#9aa3b8]">
                        {p.id}
                      </td>
                      <td className="py-3 px-4">
                        <span className="inline-block px-2 py-0.5 rounded text-[11px] font-mono bg-[#181b24] text-[#9aa3b8] border border-[#2a3144]">
                          {p.role || "Staff"}
                        </span>
                      </td>
                      <td className="py-3 px-4">
                        {isFullyEnrolled ? (
                          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[11px] font-mono font-medium bg-[#00e599]/10 text-[#00e599] border border-[#00e599]/30">
                            <CheckCircle2 className="w-3 h-3" />
                            ENROLLED ({count}/{targetCount})
                          </span>
                        ) : count > 0 ? (
                          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[11px] font-mono font-medium bg-[#ffb020]/10 text-[#ffb020] border border-[#ffb020]/30">
                            <AlertCircle className="w-3 h-3" />
                            PARTIAL ({count}/{targetCount})
                          </span>
                        ) : (
                          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-[11px] font-mono font-medium bg-[#181b24] text-[#5c657a] border border-[#2a3144]">
                            NEEDS CAPTURE
                          </span>
                        )}
                      </td>
                      <td className="py-3 px-4 text-right">
                        <div className="flex items-center justify-end gap-1.5">
                          {count > 0 && (
                            <button
                              onClick={() => openInspector(p)}
                              className="inline-flex items-center gap-1 px-2.5 py-1 rounded text-xs font-mono font-medium bg-[#06b6d4]/10 hover:bg-[#06b6d4]/20 text-[#06b6d4] border border-[#06b6d4]/30 transition-colors cursor-pointer"
                              title="Inspect 512-d Biometric Vectors"
                            >
                              <Eye className="w-3 h-3" />
                              <span>Vectors</span>
                            </button>
                          )}
                          <button
                            onClick={() => openEnrollment(p)}
                            className="inline-flex items-center gap-1 px-2.5 py-1 rounded text-xs font-mono font-medium bg-[#181b24] hover:bg-[#202532] text-[#f3f4f8] border border-[#2a3144] transition-colors cursor-pointer"
                          >
                            <Camera className="w-3 h-3 text-[#9aa3b8]" />
                            <span>{count >= targetCount ? "Manage" : "Enroll"}</span>
                          </button>
                          <button
                            onClick={() => handleDelete(p.id, p.name)}
                            className="p-1 rounded text-[#5c657a] hover:text-[#ff3b5c] hover:bg-[#ff3b5c]/10 transition-colors cursor-pointer"
                            title="Delete person"
                          >
                            <Trash2 className="w-3.5 h-3.5" />
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* MODAL 1: Create Person */}
      {showCreateModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 backdrop-blur-xs p-4">
          <div className="bg-[#12141c] border border-[#2a3144] rounded-xl w-full max-w-md p-5 shadow-2xl relative">
            <div className="flex items-center justify-between pb-3 border-b border-[#1d2230]">
              <div className="flex items-center gap-2">
                <UserPlus className="w-4 h-4 text-[#f3f4f8]" />
                <h3 className="text-sm font-semibold text-[#f3f4f8]">Register New Member</h3>
              </div>
              <button
                onClick={() => setShowCreateModal(false)}
                className="text-[#5c657a] hover:text-[#f3f4f8] p-1 rounded-md transition-colors cursor-pointer"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <form onSubmit={handleCreatePerson} className="mt-4 space-y-3.5">
              <div>
                <label className="block text-[11px] font-mono uppercase tracking-wider text-[#9aa3b8] mb-1.5">
                  Full Name
                </label>
                <input
                  type="text"
                  required
                  value={newPerson.name}
                  onChange={(e) => {
                    const name = e.target.value;
                    setNewPerson({
                      ...newPerson,
                      name,
                      id: newPerson.id || name.toLowerCase().replace(/[^a-z0-9]/g, "_")
                    });
                  }}
                  placeholder="e.g. Sarthak Sharma"
                  className="w-full px-3 py-2 bg-[#090a0f] border border-[#1d2230] rounded-lg text-xs text-[#f3f4f8] placeholder:text-[#5c657a] focus:outline-none focus:border-[#2a3144]"
                />
              </div>

              <div>
                <label className="block text-[11px] font-mono uppercase tracking-wider text-[#9aa3b8] mb-1.5">
                  Unique ID / Identifier
                </label>
                <input
                  type="text"
                  required
                  value={newPerson.id}
                  onChange={(e) => setNewPerson({ ...newPerson, id: e.target.value })}
                  placeholder="e.g. sarthak_01"
                  className="w-full px-3 py-2 bg-[#090a0f] border border-[#1d2230] rounded-lg text-xs font-mono text-[#f3f4f8] placeholder:text-[#5c657a] focus:outline-none focus:border-[#2a3144]"
                />
              </div>

              <div>
                <label className="block text-[11px] font-mono uppercase tracking-wider text-[#9aa3b8] mb-1.5">
                  Role / Department
                </label>
                <input
                  type="text"
                  value={newPerson.role}
                  onChange={(e) => setNewPerson({ ...newPerson, role: e.target.value })}
                  placeholder="e.g. Engineering Lead, Student, Visitor"
                  className="w-full px-3 py-2 bg-[#090a0f] border border-[#1d2230] rounded-lg text-xs text-[#f3f4f8] placeholder:text-[#5c657a] focus:outline-none focus:border-[#2a3144]"
                />
              </div>

              {createError && (
                <div className="p-2.5 rounded-lg bg-[#ff3b5c]/10 border border-[#ff3b5c]/30 text-xs font-mono text-[#ff3b5c]">
                  {createError}
                </div>
              )}

              <div className="pt-2 flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setShowCreateModal(false)}
                  className="px-3.5 py-1.5 border border-[#2a3144] rounded-lg text-xs font-mono font-medium text-[#9aa3b8] hover:bg-[#181b24] cursor-pointer"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={createSubmitting}
                  className="px-3.5 py-1.5 bg-[#f3f4f8] hover:bg-white text-[#090a0f] rounded-lg text-xs font-medium shadow-xs flex items-center gap-1.5 cursor-pointer disabled:opacity-50"
                >
                  {createSubmitting ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : null}
                  <span>Save & Continue</span>
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* MODAL 2: Interactive Face Enrollment */}
      {enrollPerson && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/85 backdrop-blur-xs p-4">
          <div className="bg-[#12141c] border border-[#2a3144] rounded-xl w-full max-w-xl p-5 shadow-2xl relative flex flex-col max-h-[92vh] overflow-y-auto">
            {/* Header */}
            <div className="flex items-center justify-between pb-3 border-b border-[#1d2230]">
              <div>
                <div className="flex items-center gap-2">
                  <Camera className="w-4 h-4 text-[#00e599]" />
                  <h3 className="text-sm font-semibold text-[#f3f4f8]">
                    Biometric Enrollment: {enrollPerson.name}
                  </h3>
                </div>
                <p className="text-[11px] text-[#5c657a] font-mono mt-0.5">ID: {enrollPerson.id}</p>
              </div>
              <button
                onClick={() => setEnrollPerson(null)}
                className="text-[#5c657a] hover:text-[#f3f4f8] p-1 rounded-md transition-colors cursor-pointer"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            {/* Tabs: Camera vs Photo Upload */}
            <div className="mt-4 flex bg-[#090a0f] p-1 rounded-lg border border-[#1d2230] text-xs font-mono">
              <button
                onClick={() => setEnrollMethod("camera")}
                className={`flex-1 py-1.5 rounded-md flex items-center justify-center gap-2 transition-all cursor-pointer ${
                  enrollMethod === "camera"
                    ? "bg-[#181b24] text-[#f3f4f8] border border-[#2a3144] shadow-xs"
                    : "text-[#5c657a] hover:text-[#f3f4f8]"
                }`}
              >
                <Camera className="w-3.5 h-3.5" />
                <span>Live Camera Snap</span>
              </button>
              <button
                onClick={() => setEnrollMethod("upload")}
                className={`flex-1 py-1.5 rounded-md flex items-center justify-center gap-2 transition-all cursor-pointer ${
                  enrollMethod === "upload"
                    ? "bg-[#181b24] text-[#f3f4f8] border border-[#2a3144] shadow-xs"
                    : "text-[#5c657a] hover:text-[#f3f4f8]"
                }`}
              >
                <Upload className="w-3.5 h-3.5" />
                <span>File Upload</span>
              </button>
            </div>

            {/* Progress Bar */}
            <div className="mt-3.5 bg-[#090a0f] border border-[#1d2230] rounded-lg p-3">
              <div className="flex items-center justify-between text-xs mb-1.5">
                <span className="text-[#9aa3b8] font-mono">Registered Samples</span>
                <span className={`font-mono text-xs font-semibold tabular-nums ${capturedCount >= targetCount ? "text-[#00e599]" : "text-[#f3f4f8]"}`}>
                  {capturedCount} / {targetCount} {capturedCount >= targetCount ? "✓ Enrolled" : ""}
                </span>
              </div>
              <div className="w-full bg-[#181b24] rounded-full h-1.5 overflow-hidden">
                <div
                  className={`h-full transition-all duration-300 ${
                    capturedCount >= targetCount ? "bg-[#00e599]" : "bg-[#f3f4f8]"
                  }`}
                  style={{ width: `${Math.min(100, (capturedCount / targetCount) * 100)}%` }}
                />
              </div>
            </div>

            {/* Method A: Live Camera Snap */}
            {enrollMethod === "camera" && (
              <div className="mt-3.5 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2 px-1">
                  <div className="flex items-center gap-2">
                    <span
                      className={`w-2 h-2 rounded-full ${
                        modalCameraActive ? "bg-[#00e599] animate-pulse" : "bg-[#5c657a]"
                      }`}
                    />
                    <span className="text-[11px] font-mono text-[#9aa3b8]">
                      {modalCameraActive ? "Clean Camera Preview" : "Camera Standby (Powered off)"}
                    </span>
                  </div>
                  
                  <div className="flex items-center gap-2">
                    {/* Enrollment Camera Device Selector */}
                    {cameraDevices.length > 0 && (
                      <select
                        value={selectedCamera}
                        onChange={(e) => {
                          const val = e.target.value;
                          const num = Number(val);
                          handleSwitchCamera(isNaN(num) ? val : num);
                        }}
                        className="px-2 py-1 bg-[#181b24] text-[#9aa3b8] hover:text-[#f3f4f8] border border-[#2a3144] rounded text-[11px] font-mono focus:outline-none focus:border-[#00e599] cursor-pointer"
                        title="Switch camera sensor"
                      >
                        {cameraDevices.map((dev) => (
                          <option key={dev.index} value={dev.index}>
                            {dev.label}
                          </option>
                        ))}
                      </select>
                    )}

                    <button
                      type="button"
                      onClick={toggleModalCamera}
                      className="px-2.5 py-1 rounded text-[11px] font-mono text-[#f3f4f8] bg-[#181b24] border border-[#2a3144] hover:bg-[#202532] transition-colors cursor-pointer flex items-center gap-1.5"
                    >
                      <Power className="w-3 h-3 text-[#9aa3b8]" />
                      <span>{modalCameraActive ? "Standby" : "Turn On Camera"}</span>
                    </button>
                  </div>
                </div>

                <div className="relative rounded-xl overflow-hidden bg-black aspect-[4/3] flex items-center justify-center border border-[#1d2230]">
                  <img
                    key={streamKey}
                    src={`${api.getVideoUrl(true)}&t=${streamKey}`}
                    alt="Live Enrollment Stream"
                    className="w-full h-full object-contain"
                  />
                  {/* Subtle hairline guide */}
                  <div className="absolute inset-0 pointer-events-none flex items-center justify-center">
                    <div className="w-44 h-56 border border-dashed border-white/40 rounded-[50%]"></div>
                  </div>
                  <div className="absolute bottom-2.5 inset-x-0 text-center pointer-events-none">
                    <span className="bg-[#090a0f]/80 backdrop-blur-xs text-[#9aa3b8] text-[11px] font-mono px-2.5 py-0.5 rounded-full border border-[#1d2230]">
                      Align face within oval guide
                    </span>
                  </div>
                </div>

                <button
                  onClick={handleSnap}
                  disabled={snapping}
                  className="w-full py-2 bg-[#f3f4f8] hover:bg-white disabled:bg-[#181b24] disabled:text-[#5c657a] text-[#090a0f] rounded-lg text-xs font-medium transition-colors flex items-center justify-center gap-1.5 cursor-pointer disabled:cursor-not-allowed shadow-xs"
                >
                  {snapping ? (
                    <>
                      <Loader2 className="w-3.5 h-3.5 animate-spin" />
                      <span>Extracting ArcFace Vector...</span>
                    </>
                  ) : (
                    <>
                      <Camera className="w-3.5 h-3.5" />
                      <span>Capture Sample ({capturedCount}/{targetCount})</span>
                    </>
                  )}
                </button>
              </div>
            )}

            {/* Method B: Upload Headshots */}
            {enrollMethod === "upload" && (
              <div className="mt-3.5 space-y-3">
                <div className="border border-dashed border-[#2a3144] hover:border-[#434b5c] rounded-xl p-6 text-center bg-[#090a0f]/40 transition-colors">
                  <ImageIcon className="w-8 h-8 text-[#5c657a] mx-auto mb-2 opacity-70" />
                  <h4 className="text-xs font-semibold text-[#f3f4f8]">Select Headshot Images</h4>
                  <p className="text-[11px] text-[#5c657a] mt-1 max-w-xs mx-auto">
                    Select 1 to 5 clear face photos (JPEG, PNG). High resolution with frontal or slight angles works best.
                  </p>

                  <label className="mt-3.5 inline-flex items-center gap-1.5 px-3 py-1.5 bg-[#181b24] hover:bg-[#202532] text-[#f3f4f8] border border-[#2a3144] text-xs font-mono rounded-lg cursor-pointer transition-colors">
                    <Upload className="w-3.5 h-3.5 text-[#9aa3b8]" />
                    <span>Choose Images from Computer</span>
                    <input
                      type="file"
                      multiple
                      accept="image/jpeg,image/png,image/webp"
                      onChange={handleFileUpload}
                      className="hidden"
                      disabled={uploading}
                    />
                  </label>
                </div>
              </div>
            )}

            {/* Feedback Message */}
            {enrollMessage && (
              <div
                className={`mt-3.5 p-2.5 rounded-lg text-xs font-mono flex items-start gap-2 ${
                  enrollMessage.type === "success"
                    ? "bg-[#00e599]/10 text-[#00e599] border border-[#00e599]/30"
                    : enrollMessage.type === "error"
                    ? "bg-[#ff3b5c]/10 text-[#ff3b5c] border border-[#ff3b5c]/30"
                    : "bg-[#090a0f] text-[#9aa3b8] border border-[#1d2230]"
                }`}
              >
                {enrollMessage.type === "success" ? (
                  <CheckCircle2 className="w-3.5 h-3.5 text-[#00e599] shrink-0 mt-0.5" />
                ) : enrollMessage.type === "error" ? (
                  <AlertCircle className="w-3.5 h-3.5 text-[#ff3b5c] shrink-0 mt-0.5" />
                ) : (
                  <Sparkles className="w-3.5 h-3.5 text-[#5c657a] shrink-0 mt-0.5" />
                )}
                <div className="flex-1 text-[11px]">{enrollMessage.text}</div>
              </div>
            )}

            {/* Footer */}
            <div className="mt-4 pt-3 border-t border-[#1d2230] flex items-center justify-between">
              {capturedCount > 0 ? (
                <button
                  type="button"
                  onClick={async () => {
                    if (window.confirm(`Reset face embeddings for ${enrollPerson.name}? You can capture new face samples immediately.`)) {
                      try {
                        await api.clearPersonEmbeddings(enrollPerson.id);
                        setCapturedCount(0);
                        setEnrollMessage({ text: "Face embeddings cleared. You can now re-enroll fresh samples.", type: "info" });
                        loadPeople();
                      } catch {
                        setEnrollMessage({ text: "Failed to reset face embeddings.", type: "error" });
                      }
                    }
                  }}
                  className="text-xs text-[#ff3b5c] hover:text-rose-300 font-mono font-medium flex items-center gap-1 cursor-pointer"
                >
                  <Trash2 className="w-3 h-3" />
                  <span>Reset Face Data</span>
                </button>
              ) : <div />}
              <button
                onClick={() => setEnrollPerson(null)}
                className="px-4 py-1.5 bg-[#181b24] hover:bg-[#202532] text-[#f3f4f8] border border-[#2a3144] rounded-lg text-xs font-mono font-medium transition-colors cursor-pointer"
              >
                Done
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Biometric Embeddings Audit Modal */}
      {showAuditModal && auditData && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/75 backdrop-blur-sm">
          <div className="bg-[#12141c] border border-[#1d2230] rounded-xl max-w-2xl w-full p-5 shadow-2xl space-y-4 max-h-[90vh] overflow-y-auto">
            <div className="flex items-center justify-between pb-3 border-b border-[#1d2230]">
              <div className="flex items-center gap-2">
                <Sparkles className="w-4 h-4 text-[#00e599]" />
                <h3 className="text-sm font-semibold text-[#f3f4f8]">
                  Biometric Embeddings & Gallery Audit
                </h3>
              </div>
              <button
                onClick={() => setShowAuditModal(false)}
                className="text-[#9aa3b8] hover:text-[#f3f4f8] transition-colors cursor-pointer"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            {/* Threshold & Reference Summary */}
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
              <div className="p-2.5 rounded-lg bg-[#0c0e14] border border-[#1d2230]">
                <div className="text-[10px] font-mono text-[#5c657a] uppercase">Enrolled Identities</div>
                <div className="text-base font-mono font-bold text-[#f3f4f8] mt-0.5">
                  {auditData.total_with_embeddings} / {auditData.total_identities}
                </div>
              </div>
              <div className="p-2.5 rounded-lg bg-[#0c0e14] border border-[#1d2230]">
                <div className="text-[10px] font-mono text-[#5c657a] uppercase">Attendance τ</div>
                <div className="text-base font-mono font-bold text-[#00e599] mt-0.5">
                  {Number(auditData.tau_attendance).toFixed(2)}
                </div>
              </div>
              <div className="p-2.5 rounded-lg bg-[#0c0e14] border border-[#1d2230]">
                <div className="text-[10px] font-mono text-[#5c657a] uppercase">Entry Gate τ</div>
                <div className="text-base font-mono font-bold text-[#3b82f6] mt-0.5">
                  {Number(auditData.tau_entry).toFixed(2)}
                </div>
              </div>
              <div className="p-2.5 rounded-lg bg-[#0c0e14] border border-[#1d2230]">
                <div className="text-[10px] font-mono text-[#5c657a] uppercase">Top-2 Margin Δ</div>
                <div className="text-base font-mono font-bold text-[#ffb020] mt-0.5">
                  {Number(auditData.margin_delta).toFixed(2)}
                </div>
              </div>
            </div>

            {/* Identities Table */}
            <div className="space-y-2">
              <div className="text-xs font-semibold text-[#f3f4f8]">Enrolled Identity Profiles</div>
              <div className="border border-[#1d2230] rounded-lg overflow-hidden">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-[#1d2230] bg-[#0c0e14] text-[10px] font-mono text-[#5c657a] uppercase">
                      <th className="py-2 px-3">Identity</th>
                      <th className="py-2 px-3">Vectors</th>
                      <th className="py-2 px-3">Consistency</th>
                      <th className="py-2 px-3">Quality</th>
                      <th className="py-2 px-3 text-right">Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#1d2230]">
                    {auditData.people.map((p: any) => (
                      <tr key={p.id} className="hover:bg-[#181b24] transition-colors">
                        <td className="py-2.5 px-3">
                          <span className="font-medium text-[#f3f4f8]">{p.name}</span>
                          <span className="ml-1.5 text-[10px] font-mono text-[#5c657a]">({p.id})</span>
                        </td>
                        <td className="py-2.5 px-3 font-mono text-[#9aa3b8]">
                          {p.vector_count}/5
                        </td>
                        <td className="py-2.5 px-3 font-mono text-[#f3f4f8]">
                          {(Number(p.intra_consistency) * 100).toFixed(1)}%
                        </td>
                        <td className="py-2.5 px-3 font-mono text-[#9aa3b8]">
                          {p.quality_avg}
                        </td>
                        <td className="py-2.5 px-3 text-right">
                          {p.assessment === "EXCELLENT" ? (
                            <span className="px-2 py-0.5 rounded text-[10px] font-mono font-semibold bg-[#00e599]/10 text-[#00e599] border border-[#00e599]/30">
                              EXCELLENT
                            </span>
                          ) : p.assessment === "GOOD" ? (
                            <span className="px-2 py-0.5 rounded text-[10px] font-mono font-semibold bg-[#3b82f6]/10 text-[#3b82f6] border border-[#3b82f6]/30">
                              GOOD
                            </span>
                          ) : p.assessment === "LOW_CONSISTENCY" ? (
                            <span className="px-2 py-0.5 rounded text-[10px] font-mono font-semibold bg-[#ffb020]/10 text-[#ffb020] border border-[#ffb020]/30">
                              LOW CONSISTENCY
                            </span>
                          ) : (
                            <span className="px-2 py-0.5 rounded text-[10px] font-mono font-semibold bg-[#181b24] text-[#5c657a] border border-[#2a3144]">
                              NO VECTORS
                            </span>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            {/* Cross-Identity Separation Table */}
            {auditData.cross_similarities && auditData.cross_similarities.length > 0 ? (
              <div className="space-y-2">
                <div className="text-xs font-semibold text-[#f3f4f8]">Pairwise Biometric Separation</div>
                <div className="border border-[#1d2230] rounded-lg overflow-hidden">
                  <table className="w-full text-left text-xs">
                    <thead>
                      <tr className="border-b border-[#1d2230] bg-[#0c0e14] text-[10px] font-mono text-[#5c657a] uppercase">
                        <th className="py-2 px-3">Identity Pair</th>
                        <th className="py-2 px-3">Cosine Similarity</th>
                        <th className="py-2 px-3 text-right">Separation</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#1d2230]">
                      {auditData.cross_similarities.map((pair: any, idx: number) => (
                        <tr key={idx} className="hover:bg-[#181b24] transition-colors">
                          <td className="py-2 px-3 font-medium text-[#f3f4f8]">
                            {pair.person1_name} vs {pair.person2_name}
                          </td>
                          <td className="py-2 px-3 font-mono font-semibold text-[#9aa3b8]">
                            {Number(pair.similarity).toFixed(4)}
                          </td>
                          <td className="py-2 px-3 text-right">
                            {pair.status === "SAFE" ? (
                              <span className="px-2 py-0.5 rounded text-[10px] font-mono font-semibold bg-[#00e599]/10 text-[#00e599] border border-[#00e599]/30">
                                SAFE (&lt; 0.45)
                              </span>
                            ) : pair.status === "WARNING" ? (
                              <span className="px-2 py-0.5 rounded text-[10px] font-mono font-semibold bg-[#ffb020]/10 text-[#ffb020] border border-[#ffb020]/30">
                                GRAY ZONE (0.45 - 0.55)
                              </span>
                            ) : (
                              <span className="px-2 py-0.5 rounded text-[10px] font-mono font-semibold bg-[#ff3b5c]/10 text-[#ff3b5c] border border-[#ff3b5c]/30">
                                HIGH SIMILARITY (&ge; 0.55)
                              </span>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            ) : (
              <div className="p-3 bg-[#181b24] border border-[#2a3144] rounded-lg text-xs space-y-1">
                <div className="flex items-center gap-1.5 font-medium text-[#ffb020]">
                  <AlertCircle className="w-4 h-4 shrink-0" />
                  <span>Single Enrolled Identity Advisory</span>
                </div>
                <p className="text-[11px] text-[#9aa3b8]">
                  Currently, only 1 identity has reference embeddings stored. When only 1 person is enrolled in the gallery, the safety margin check between top-1 and top-2 is not active. Keep Attendance Threshold at <span className="font-mono text-[#00e599] font-semibold">&ge; 0.55</span> in Settings to prevent unregistered visitors from being matched.
                </p>
              </div>
            )}

            <div className="pt-2 flex justify-end">
              <button
                onClick={() => setShowAuditModal(false)}
                className="px-4 py-1.5 bg-[#181b24] hover:bg-[#202532] text-[#f3f4f8] border border-[#2a3144] rounded-lg text-xs font-mono font-medium transition-colors cursor-pointer"
              >
                Close Audit
              </button>
            </div>
          </div>
        </div>
      )}

      {/* MODAL 4: 512-d Biometric Vector Inspector */}
      {inspectPerson && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/80 backdrop-blur-xs">
          <div className="bg-[#12141c] border border-[#1d2230] rounded-xl max-w-3xl w-full p-5 shadow-2xl space-y-4 max-h-[90vh] overflow-y-auto">
            {/* Header */}
            <div className="flex items-center justify-between pb-3 border-b border-[#1d2230]">
              <div className="flex items-center gap-2.5">
                <div className="w-8 h-8 rounded-lg bg-[#06b6d4]/10 border border-[#06b6d4]/20 flex items-center justify-center text-[#06b6d4]">
                  <Layers className="w-4 h-4" />
                </div>
                <div>
                  <h3 className="text-sm font-semibold text-[#f3f4f8] flex items-center gap-2">
                    <span>Biometric Embeddings Inspector: {inspectPerson.name}</span>
                    <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-[#181b24] border border-[#2a3144] text-[#9aa3b8]">
                      {inspectPerson.id}
                    </span>
                  </h3>
                  <p className="text-[11px] text-[#5c657a]">
                    InsightFace ArcFace 512-dimensional L2-normalized hyperspherical feature vectors.
                  </p>
                </div>
              </div>
              <button
                onClick={() => setInspectPerson(null)}
                className="text-[#5c657a] hover:text-[#f3f4f8] p-1 rounded-md transition-colors cursor-pointer"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            {/* Architecture Metadata Badges */}
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
              <div className="p-2 rounded-lg bg-[#0c0e14] border border-[#1d2230]">
                <div className="text-[10px] font-mono text-[#5c657a] uppercase">Vector Dimensions</div>
                <div className="text-sm font-mono font-bold text-[#06b6d4] mt-0.5">512 Floats</div>
              </div>
              <div className="p-2 rounded-lg bg-[#0c0e14] border border-[#1d2230]">
                <div className="text-[10px] font-mono text-[#5c657a] uppercase">L2 Unit Norm</div>
                <div className="text-sm font-mono font-bold text-[#00e599] mt-0.5">||v|| ≈ 1.000</div>
              </div>
              <div className="p-2 rounded-lg bg-[#0c0e14] border border-[#1d2230]">
                <div className="text-[10px] font-mono text-[#5c657a] uppercase">Samples Stored</div>
                <div className="text-sm font-mono font-bold text-[#f3f4f8] mt-0.5">
                  {inspectData?.count || 0} Registered
                </div>
              </div>
              <div className="p-2 rounded-lg bg-[#0c0e14] border border-[#1d2230]">
                <div className="text-[10px] font-mono text-[#5c657a] uppercase">Match Metric</div>
                <div className="text-sm font-mono font-bold text-[#8b5cf6] mt-0.5">Cosine Dot Product</div>
              </div>
            </div>

            {inspectLoading ? (
              <div className="py-12 text-center text-[#5c657a]">
                <Loader2 className="w-6 h-6 animate-spin mx-auto mb-2 text-[#06b6d4]" />
                <p className="text-xs font-mono">Loading 512-d feature vectors from SQLite database...</p>
              </div>
            ) : !inspectData || inspectData.samples.length === 0 ? (
              <div className="py-8 text-center text-[#5c657a]">
                <p className="text-xs">No biometric embeddings enrolled yet for this identity.</p>
              </div>
            ) : (
              <div className="space-y-4">
                {/* Sample Vector Cards */}
                <div className="space-y-3">
                  <div className="text-xs font-semibold text-[#f3f4f8] flex items-center justify-between">
                    <span>Enrolled Vector Samples ({inspectData.samples.length})</span>
                    <span className="text-[10px] font-mono text-[#5c657a]">Sorted by latest captured</span>
                  </div>

                  {inspectData.samples.map((s: any, idx: number) => {
                    const isExpanded = expandedVectorId === s.id;
                    const isCopied = copiedId === s.id;

                    return (
                      <div
                        key={s.id}
                        className="bg-[#0c0e14] border border-[#1d2230] hover:border-[#2a3144] rounded-xl p-3.5 space-y-2.5 transition-colors"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div className="flex items-center gap-2">
                            <span className="w-5 h-5 rounded-md bg-[#181b24] text-[#06b6d4] border border-[#2a3144] flex items-center justify-center font-mono text-xs font-bold">
                              #{idx + 1}
                            </span>
                            <span className="text-xs font-mono text-[#f3f4f8]">Vector Sample ID: {s.id}</span>
                            <span className="text-[10px] font-mono text-[#5c657a]">
                              {s.created_at ? s.created_at.split(".")[0].replace("T", " ") : "Recently captured"}
                            </span>
                          </div>

                          <div className="flex items-center gap-1.5">
                            <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-[#00e599]/10 text-[#00e599] border border-[#00e599]/20">
                              Norm: {s.norm}
                            </span>
                            <button
                              onClick={() => handleCopyVector(s.id, s.vector_512d)}
                              className="inline-flex items-center gap-1 px-2 py-1 rounded text-[11px] font-mono bg-[#181b24] hover:bg-[#202532] text-[#9aa3b8] hover:text-[#f3f4f8] border border-[#2a3144] transition-colors cursor-pointer"
                              title="Copy complete 512-d array as JSON"
                            >
                              {isCopied ? <Check className="w-3 h-3 text-[#00e599]" /> : <Copy className="w-3 h-3" />}
                              <span>{isCopied ? "Copied" : "Copy JSON"}</span>
                            </button>
                            <button
                              onClick={() => setExpandedVectorId(isExpanded ? null : s.id)}
                              className="inline-flex items-center gap-1 px-2 py-1 rounded text-[11px] font-mono bg-[#181b24] hover:bg-[#202532] text-[#9aa3b8] hover:text-[#f3f4f8] border border-[#2a3144] transition-colors cursor-pointer"
                            >
                              {isExpanded ? <ChevronUp className="w-3 h-3" /> : <ChevronDown className="w-3 h-3" />}
                              <span>{isExpanded ? "Collapse" : "Full 512-d"}</span>
                            </button>
                          </div>
                        </div>

                        {/* Vector Dimensional Stats */}
                        <div className="flex flex-wrap gap-3 text-[10px] font-mono text-[#5c657a]">
                          <span>Min: <strong className="text-[#9aa3b8]">{s.stats.min}</strong></span>
                          <span>Max: <strong className="text-[#9aa3b8]">{s.stats.max}</strong></span>
                          <span>Mean: <strong className="text-[#9aa3b8]">{s.stats.mean}</strong></span>
                          <span>Std: <strong className="text-[#9aa3b8]">{s.stats.std}</strong></span>
                        </div>

                        {/* Visual Sparkline Distribution */}
                        <div className="space-y-1">
                          <div className="text-[9px] font-mono text-[#5c657a] flex justify-between">
                            <span>Dimension 0</span>
                            <span>Weight Density (512 dimensions)</span>
                            <span>Dimension 511</span>
                          </div>
                          <div className="h-6 w-full bg-[#07080c] rounded border border-[#1d2230] p-0.5 flex items-center gap-[1px] overflow-hidden">
                            {s.vector_512d.slice(0, 128).map((val: number, vIdx: number) => {
                              const heightPct = Math.min(100, Math.max(10, Math.abs(val) * 600));
                              const isPositive = val >= 0;
                              return (
                                <div
                                  key={vIdx}
                                  title={`Dim ${vIdx * 4}: ${val}`}
                                  style={{ height: `${heightPct}%` }}
                                  className={`flex-1 rounded-[0.5px] ${
                                    isPositive ? "bg-[#06b6d4]/80" : "bg-[#8b5cf6]/80"
                                  }`}
                                />
                              );
                            })}
                          </div>
                        </div>

                        {/* Numerical Preview */}
                        <div className="bg-[#07080c] rounded-lg p-2 border border-[#181b24] font-mono text-[10px] text-[#9aa3b8] leading-relaxed">
                          <span className="text-[#5c657a] block mb-1">Preview (Dimensions 0–15):</span>
                          <span className="text-[#06b6d4]">
                            [{s.preview_16d.join(", ")}, …]
                          </span>
                        </div>

                        {/* Full 512-d Expanded View */}
                        {isExpanded && (
                          <div className="bg-[#07080c] rounded-lg p-2.5 border border-[#2a3144] font-mono text-[9px] text-[#9aa3b8] max-h-48 overflow-y-auto space-y-1">
                            <span className="text-[#5c657a] block mb-1">Full 512-dimensional float32 vector:</span>
                            <div className="grid grid-cols-4 sm:grid-cols-8 gap-1">
                              {s.vector_512d.map((val: number, dIdx: number) => (
                                <div
                                  key={dIdx}
                                  className={`px-1 py-0.5 rounded text-center ${
                                    val >= 0 ? "bg-[#06b6d4]/10 text-[#06b6d4]" : "bg-[#8b5cf6]/10 text-[#a78bfa]"
                                  }`}
                                >
                                  <span className="text-[#5c657a] text-[8px] mr-1">{dIdx}:</span>
                                  {val}
                                </div>
                              ))}
                            </div>
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>

                {/* Intra-Sample Consistency Matrix */}
                {inspectData.similarity_matrix && inspectData.similarity_matrix.length > 1 && (
                  <div className="bg-[#0c0e14] border border-[#1d2230] rounded-xl p-3.5 space-y-2">
                    <div className="flex items-center justify-between">
                      <h4 className="text-xs font-semibold text-[#f3f4f8]">
                        Intra-Sample Cosine Repeatability Matrix
                      </h4>
                      <span className="text-[10px] font-mono text-[#00e599]">
                        Repeatability across angles
                      </span>
                    </div>
                    <p className="text-[11px] text-[#5c657a]">
                      Pairwise cosine similarities (v_i · v_j) between face angles enrolled for {inspectPerson.name}. Values &gt; 0.85 indicate excellent facial biometric stability.
                    </p>

                    <div className="overflow-x-auto">
                      <table className="w-full text-center border-collapse text-xs font-mono">
                        <thead>
                          <tr className="border-b border-[#1d2230] text-[#5c657a] text-[10px]">
                            <th className="py-1 px-2 text-left">Sample</th>
                            {inspectData.similarity_matrix.map((_: any, i: number) => (
                              <th key={i} className="py-1 px-2">#{i + 1}</th>
                            ))}
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-[#181b24]">
                          {inspectData.similarity_matrix.map((row: number[], i: number) => (
                            <tr key={i} className="hover:bg-[#181b24]/50">
                              <td className="py-1 px-2 text-left font-bold text-[#f3f4f8]">#{i + 1}</td>
                              {row.map((sim: number, j: number) => {
                                const isSelf = i === j;
                                const isHigh = sim >= 0.85;
                                return (
                                  <td
                                    key={j}
                                    className={`py-1 px-2 tabular-nums ${
                                      isSelf 
                                        ? "text-[#5c657a]" 
                                        : isHigh 
                                        ? "text-[#00e599] font-bold" 
                                        : "text-[#eab308]"
                                    }`}
                                  >
                                    {isSelf ? "1.000" : sim.toFixed(4)}
                                  </td>
                                );
                              })}
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                )}
              </div>
            )}

            {/* Footer */}
            <div className="pt-2 flex justify-end">
              <button
                onClick={() => setInspectPerson(null)}
                className="px-4 py-1.5 bg-[#181b24] hover:bg-[#202532] text-[#f3f4f8] border border-[#2a3144] rounded-lg text-xs font-mono font-medium transition-colors cursor-pointer"
              >
                Close Inspector
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
