import { ChangeEvent, FormEvent, useEffect, useMemo, useState } from "react";
import { api, CameraStatus, EnrollResult, PersonItem } from "../api/client";
import {
  AlertCircle,
  Camera,
  ChevronRight,
  Download,
  Image as ImageIcon,
  Plus,
  Power,
  Search,
  Trash2,
  Upload,
  X,
} from "lucide-react";

const TARGET_CAPTURES = 5;

type EnrollMessage = { text: string; type: "success" | "error" | "info" };

function initials(name: string) {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) return "?";
  return parts
    .slice(0, 2)
    .map((part) => part.charAt(0).toUpperCase())
    .join("");
}

function formatDate(raw?: string) {
  if (!raw) return "—";
  const date = new Date(raw);
  if (Number.isNaN(date.getTime())) return raw;
  return date.toLocaleDateString("en-GB", {
    day: "2-digit",
    month: "short",
    year: "numeric",
  });
}

export default function People() {
  const [people, setPeople] = useState<PersonItem[]>([]);
  const [loading, setLoading] = useState(true);

  const [showCreateModal, setShowCreateModal] = useState(false);
  const [newPerson, setNewPerson] = useState({ id: "", name: "", role: "Staff" });
  const [createSubmitting, setCreateSubmitting] = useState(false);
  const [createError, setCreateError] = useState<string | null>(null);

  const [selectedPerson, setSelectedPerson] = useState<PersonItem | null>(null);
  const [sheetMode, setSheetMode] = useState<"detail" | "enroll">("detail");
  const [enrollMethod, setEnrollMethod] = useState<"camera" | "upload">("camera");
  const [snapping, setSnapping] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [enrollMessage, setEnrollMessage] = useState<EnrollMessage | null>(null);
  const [capturedCount, setCapturedCount] = useState(0);
  const [modalCameraActive, setModalCameraActive] = useState(false);
  const [cameras, setCameras] = useState<CameraStatus[]>([]);
  const [selectedCameraId, setSelectedCameraId] = useState<string>("");
  const [streamKey, setStreamKey] = useState(Date.now());

  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState<"all" | "enrolled" | "incomplete">(
    "all"
  );
  const [roleFilter, setRoleFilter] = useState("all");

  const loadPeople = async () => {
    try {
      setLoading(true);
      const res = await api.listPeople();
      setPeople(res.people || []);
    } catch {
      /* ignore */
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadPeople();
  }, []);

  useEffect(() => {
    document.body.classList.toggle("sheet-open", Boolean(selectedPerson));
    return () => document.body.classList.remove("sheet-open");
  }, [selectedPerson]);

  useEffect(() => {
    document.body.classList.toggle("modal-open", showCreateModal);
    return () => document.body.classList.remove("modal-open");
  }, [showCreateModal]);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      if (showCreateModal) setShowCreateModal(false);
      else if (selectedPerson) setSelectedPerson(null);
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [showCreateModal, selectedPerson]);

  const isFullyEnrolled = (count: number) => count >= TARGET_CAPTURES;

  const openDetail = (person: PersonItem) => {
    setSelectedPerson(person);
    setSheetMode("detail");
    setCapturedCount(person.embedding_count || 0);
    setEnrollMessage(null);
  };

  const openEnrollment = async (person: PersonItem) => {
    setSelectedPerson(person);
    setSheetMode("enroll");
    setCapturedCount(person.embedding_count || 0);
    setEnrollMessage({
      text:
        person.embedding_count && person.embedding_count >= TARGET_CAPTURES
          ? `Person is fully enrolled (${person.embedding_count} captures). You can add more captures if needed.`
          : `Capture ${TARGET_CAPTURES} headshots from different angles (straight, slight left, slight right).`,
      type: "info",
    });
    try {
      const camRes = await api.getCameras();
      const available = camRes.cameras || [];
      setCameras(available);
      const preferred =
        available.find((camera) => camera.entry) || available[0] || null;
      if (preferred) {
        setSelectedCameraId(preferred.id);
        if (!preferred.active) {
          const toggleRes = await api.toggleCamera(true, preferred.id);
          setModalCameraActive(toggleRes.active);
        } else {
          setModalCameraActive(true);
        }
      }
      setStreamKey(Date.now());
    } catch {
      /* camera unavailable; upload still works */
    }
  };

  const closeSheet = () => {
    setSelectedPerson(null);
    setEnrollMessage(null);
  };

  const handleCreatePerson = async (event: FormEvent) => {
    event.preventDefault();
    if (!newPerson.id.trim() || !newPerson.name.trim()) return;
    const normalizedId = newPerson.id.trim().toLowerCase().replace(/\s+/g, "_");
    const normalizedName = newPerson.name.trim();
    const normalizedRole = newPerson.role.trim() || "Staff";
    setCreateSubmitting(true);
    setCreateError(null);
    try {
      await api.addPerson({
        id: normalizedId,
        name: normalizedName,
        role: normalizedRole,
      });
      setShowCreateModal(false);
      setNewPerson({ id: "", name: "", role: "Staff" });
      await loadPeople();
      openEnrollment({
        id: normalizedId,
        name: normalizedName,
        role: normalizedRole,
        embedding_count: 0,
      });
    } catch (error: any) {
      setCreateError(
        error.response?.data?.detail || "Failed to add person. ID may already exist."
      );
    } finally {
      setCreateSubmitting(false);
    }
  };

  const handleDelete = async (person: PersonItem) => {
    if (
      !window.confirm(
        `Are you sure you want to remove "${person.name}" and all their face embeddings?`
      )
    ) {
      return;
    }
    try {
      await api.removePerson(person.id);
      closeSheet();
      loadPeople();
    } catch {
      setCreateError("Failed to remove person.");
    }
  };

  const handleSelectCamera = async (cameraId: string) => {
    const camera = cameras.find((item) => item.id === cameraId);
    if (!camera) return;
    setSelectedCameraId(cameraId);
    setStreamKey(Date.now());
    if (!camera.active) {
      try {
        const res = await api.toggleCamera(true, cameraId);
        setModalCameraActive(res.active);
        setCameras((prev) =>
          prev.map((item) =>
            item.id === cameraId ? { ...item, active: res.active } : item
          )
        );
      } catch (error) {
        console.error("Failed to activate camera:", error);
      }
    } else {
      setModalCameraActive(true);
    }
  };

  const toggleModalCamera = async () => {
    try {
      const res = await api.toggleCamera(
        !modalCameraActive,
        selectedCameraId || undefined
      );
      setModalCameraActive(res.active);
      setCameras((prev) =>
        prev.map((item) =>
          item.id === selectedCameraId ? { ...item, active: res.active } : item
        )
      );
      setStreamKey(Date.now());
    } catch (error) {
      console.error("Failed to toggle camera:", error);
    }
  };

  const handleSnap = async () => {
    if (!selectedPerson) return;
    setSnapping(true);
    setEnrollMessage(null);
    try {
      const res: EnrollResult = await api.enrollSnap(
        selectedPerson.id,
        selectedCameraId || undefined
      );
      setCapturedCount(res.captured);
      if (res.captured >= TARGET_CAPTURES) {
        setEnrollMessage({
          text: `Enrollment complete: ${res.captured} captures registered for ${selectedPerson.name}.`,
          type: "success",
        });
      } else {
        const remaining = TARGET_CAPTURES - res.captured;
        setEnrollMessage({
          text: `Capture saved (${res.captured}/${TARGET_CAPTURES}). Need ${remaining} more. Slightly shift head angle.`,
          type: "success",
        });
      }
      loadPeople();
    } catch (error: any) {
      const detail = error.response?.data?.detail;
      setEnrollMessage({
        text:
          detail ||
          "Could not detect face or quality failed. Look directly into camera.",
        type: "error",
      });
    } finally {
      setSnapping(false);
    }
  };

  const handleFileUpload = async (event: ChangeEvent<HTMLInputElement>) => {
    if (!selectedPerson || !event.target.files || event.target.files.length === 0) {
      return;
    }
    const files = Array.from(event.target.files);
    setUploading(true);
    setEnrollMessage({
      text: `Processing ${files.length} photo(s)…`,
      type: "info",
    });

    let successCount = 0;
    let latestCaptured = capturedCount;

    for (const file of files) {
      try {
        const res = await api.enrollUpload(selectedPerson.id, file);
        latestCaptured = res.captured;
        successCount += 1;
      } catch (error: any) {
        setEnrollMessage({
          text: `Error processing ${file.name}: ${
            error.response?.data?.detail || "No face detected"
          }`,
          type: "error",
        });
      }
    }

    setCapturedCount(latestCaptured);
    setUploading(false);
    loadPeople();

    if (successCount > 0) {
      setEnrollMessage({
        text: `Processed ${successCount} photo(s). Embeddings now: ${latestCaptured}/${TARGET_CAPTURES}.`,
        type: latestCaptured >= TARGET_CAPTURES ? "success" : "info",
      });
    }
    event.target.value = "";
  };

  const enrolledCount = people.filter((person) =>
    isFullyEnrolled(person.embedding_count || 0)
  ).length;
  const incompleteCount = people.length - enrolledCount;
  const roles = useMemo(
    () =>
      Array.from(
        new Set(people.map((person) => person.role || "Staff").filter(Boolean))
      ).sort(),
    [people]
  );

  const filtered = useMemo(() => {
    const query = search.trim().toLowerCase();
    return people.filter((person) => {
      const count = person.embedding_count || 0;
      const matchesSearch =
        !query ||
        person.name.toLowerCase().includes(query) ||
        person.id.toLowerCase().includes(query);
      const matchesStatus =
        statusFilter === "all" ||
        (statusFilter === "enrolled" && isFullyEnrolled(count)) ||
        (statusFilter === "incomplete" && !isFullyEnrolled(count));
      const matchesRole = roleFilter === "all" || (person.role || "Staff") === roleFilter;
      return matchesSearch && matchesStatus && matchesRole;
    });
  }, [people, search, statusFilter, roleFilter]);

  const exportCsv = () => {
    const rows = [
      ["id", "name", "role", "embedding_count", "consent_at", "active"],
      ...people.map((person) => [
        person.id,
        person.name,
        person.role || "Staff",
        String(person.embedding_count || 0),
        person.consent_at || "",
        person.active === false ? "false" : "true",
      ]),
    ];
    const csv = rows
      .map((row) =>
        row.map((cell) => `"${String(cell).replace(/"/g, '""')}"`).join(",")
      )
      .join("\n");
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = "frs-people.csv";
    anchor.click();
    URL.revokeObjectURL(url);
  };

  const currentCount = selectedPerson?.embedding_count || 0;
  const sheetCount = Math.max(capturedCount, currentCount);

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <div className="page-kicker">
            <span className="page-index">03</span>
            <span className="kicker-rule" />
            <span>Records</span>
          </div>
          <h1>People</h1>
          <p>Enrolled identities and their biometric capture status.</p>
        </div>
        <div className="page-actions">
          <button className="btn btn-secondary btn-sm" onClick={exportCsv}>
            <Download className="icon" />
            Export
          </button>
          <button className="btn btn-primary" onClick={() => setShowCreateModal(true)}>
            <Plus className="icon" />
            Add person
          </button>
        </div>
      </div>

      <div className="toolbar">
        <div className="search">
          <Search className="icon" />
          <input
            type="search"
            placeholder="Search name or ID…"
            aria-label="Search people"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
          />
        </div>
        <div className="filter-chips">
          <button
            className={`chip-filter${statusFilter === "all" ? " is-active" : ""}`}
            onClick={() => setStatusFilter("all")}
          >
            All <span>{people.length}</span>
          </button>
          <button
            className={`chip-filter${statusFilter === "enrolled" ? " is-active" : ""}`}
            onClick={() => setStatusFilter("enrolled")}
          >
            Enrolled <span>{enrolledCount}</span>
          </button>
          <button
            className={`chip-filter${statusFilter === "incomplete" ? " is-active" : ""}`}
            onClick={() => setStatusFilter("incomplete")}
          >
            Incomplete <span>{incompleteCount}</span>
          </button>
        </div>
        <div className="toolbar-right">
          <select
            className="select"
            aria-label="Filter by role"
            value={roleFilter}
            onChange={(event) => setRoleFilter(event.target.value)}
          >
            <option value="all">All roles</option>
            {roles.map((role) => (
              <option key={role} value={role}>
                {role}
              </option>
            ))}
          </select>
        </div>
      </div>

      <div className="panel">
        {loading ? (
          <div className="loading-state">
            <span className="spinner" />
            Loading people records…
          </div>
        ) : filtered.length === 0 ? (
          <div className="empty-state">
            <div className="empty-icon">
              <UsersIcon />
            </div>
            <h3>{people.length === 0 ? "No members registered yet" : "No matching people"}</h3>
            <p>
              {people.length === 0
                ? "Add a person to create an identity and capture reference samples."
                : "Adjust the search or filters to find a profile."}
            </p>
            {people.length === 0 && (
              <button className="btn btn-primary btn-sm" onClick={() => setShowCreateModal(true)}>
                <Plus className="icon" />
                Add person
              </button>
            )}
          </div>
        ) : (
          <div className="table-wrap">
            <table className="data">
              <thead>
                <tr>
                  <th>Person</th>
                  <th className="col-role">Role</th>
                  <th>Captures</th>
                  <th className="col-added">Added</th>
                  <th>Status</th>
                  <th className="th-action">
                    <span className="sr-only">Open</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {filtered.map((person) => {
                  const count = person.embedding_count || 0;
                  const full = isFullyEnrolled(count);
                  return (
                    <tr key={person.id} onClick={() => openDetail(person)}>
                      <td>
                        <div className="person-cell">
                          <span className="person-avatar">{initials(person.name)}</span>
                          <div>
                            <div className="person-name">{person.name}</div>
                            <div className="person-id">{person.id}</div>
                          </div>
                        </div>
                      </td>
                      <td className="col-role">{person.role || "Staff"}</td>
                      <td>
                        <div className="captures">
                          <span className="dots">
                            {Array.from({ length: TARGET_CAPTURES }).map((_, index) => (
                              <i key={index} className={index < count ? "on" : ""} />
                            ))}
                          </span>
                          <span>
                            {Math.min(count, TARGET_CAPTURES)}/{TARGET_CAPTURES}
                          </span>
                        </div>
                      </td>
                      <td className="mono col-added">{formatDate(person.consent_at)}</td>
                      <td>
                        <span
                          className={`chip ${
                            full
                              ? "chip-success"
                              : count > 0
                              ? "chip-warning"
                              : "chip-neutral"
                          }`}
                        >
                          {full ? "Enrolled" : count > 0 ? "Partial" : "Needs capture"}
                        </span>
                      </td>
                      <td className="td-action">
                        <ChevronRight className="icon" />
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
        <div className="table-foot">
          <span>
            {filtered.length} profiles · {enrolledCount} fully enrolled
          </span>
          <span className="mono">Select a row to open the record</span>
        </div>
      </div>

      {showCreateModal && (
        <>
          <div className="modal-scrim" onClick={() => setShowCreateModal(false)} />
          <div className="modal" role="dialog" aria-modal="true" aria-labelledby="create-title">
            <div className="modal-head">
              <h2 id="create-title">Register new member</h2>
              <button
                className="modal-close"
                aria-label="Close"
                onClick={() => setShowCreateModal(false)}
              >
                <X className="icon" />
              </button>
            </div>
            <form className="modal-body" onSubmit={handleCreatePerson}>
              <div className="field">
                <label htmlFor="person-name">Full name</label>
                <input
                  id="person-name"
                  className="input"
                  value={newPerson.name}
                  onChange={(event) => {
                    const name = event.target.value;
                    setNewPerson({
                      ...newPerson,
                      name,
                      id:
                        newPerson.id ||
                        name.toLowerCase().replace(/[^a-z0-9]/g, "_"),
                    });
                  }}
                  placeholder="e.g. Sarthak Sharma"
                  autoFocus
                />
              </div>
              <div className="field">
                <label htmlFor="person-id">Unique ID</label>
                <input
                  id="person-id"
                  className="input"
                  value={newPerson.id}
                  onChange={(event) =>
                    setNewPerson({ ...newPerson, id: event.target.value })
                  }
                  placeholder="e.g. sarthak_01"
                />
                <p className="field-hint">
                  Lowercase letters, digits and underscores. Used by the recognition
                  pipeline and audit log.
                </p>
              </div>
              <div className="field">
                <label htmlFor="person-role">Role / department</label>
                <input
                  id="person-role"
                  className="input"
                  value={newPerson.role}
                  onChange={(event) =>
                    setNewPerson({ ...newPerson, role: event.target.value })
                  }
                  placeholder="e.g. Engineering Lead, Student, Visitor"
                />
              </div>
              {createError && (
                <div className="notice notice-error">
                  <AlertCircle className="icon" />
                  {createError}
                </div>
              )}
              <div className="modal-actions">
                <button
                  type="button"
                  className="btn btn-ghost btn-sm"
                  onClick={() => setShowCreateModal(false)}
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className="btn btn-primary btn-sm"
                  disabled={createSubmitting}
                >
                  {createSubmitting && <span className="spinner spinner-sm" />}
                  Save &amp; continue
                </button>
              </div>
            </form>
          </div>
        </>
      )}

      <div
        className="sheet-scrim"
        onClick={closeSheet}
        aria-hidden={!selectedPerson}
      />
      <aside
        className="sheet"
        aria-label="Person record"
        aria-hidden={!selectedPerson}
        role="dialog"
        aria-modal="true"
      >
        <div className="sheet-head">
          <h2>{sheetMode === "enroll" ? "Biometric enrollment" : "Person record"}</h2>
          <button className="sheet-close" aria-label="Close person record" onClick={closeSheet}>
            <X className="icon" />
          </button>
        </div>
        {selectedPerson && (
          <div className="sheet-body">
            {sheetMode === "detail" ? (
              <>
                <div className="sheet-person">
                  <div className="sheet-avatar">{initials(selectedPerson.name)}</div>
                  <div>
                    <h3>{selectedPerson.name}</h3>
                    <p>
                      {selectedPerson.id} · {selectedPerson.role || "Staff"}
                    </p>
                  </div>
                </div>

                <div className="sheet-section">
                  <div className="sheet-section-head">
                    <h4>Face captures</h4>
                    <span
                      className={`chip ${
                        isFullyEnrolled(sheetCount) ? "chip-success" : "chip-warning"
                      }`}
                    >
                      {sheetCount} / {TARGET_CAPTURES}
                    </span>
                  </div>
                  <div className="capture-grid">
                    {Array.from({ length: TARGET_CAPTURES }).map((_, index) => (
                      <div
                        key={index}
                        className={`capture${index < sheetCount ? "" : " is-empty"}`}
                      >
                        <span className="capture-index">
                          {String(index + 1).padStart(2, "0")}
                        </span>
                      </div>
                    ))}
                  </div>
                  <div className="sheet-progress">
                    <div className="track">
                      <i
                        style={{
                          width: `${Math.min(
                            100,
                            (sheetCount / TARGET_CAPTURES) * 100
                          )}%`,
                        }}
                      />
                    </div>
                    <span>
                      {sheetCount} of {TARGET_CAPTURES} captures
                    </span>
                  </div>
                </div>

                <div className="sheet-section">
                  <div className="sheet-section-head">
                    <h4>Record</h4>
                  </div>
                  <div className="sheet-rows">
                    <div className="sheet-row">
                      <span>Person ID</span>
                      <b>{selectedPerson.id}</b>
                    </div>
                    <div className="sheet-row">
                      <span>Role</span>
                      <b>{selectedPerson.role || "Staff"}</b>
                    </div>
                    <div className="sheet-row">
                      <span>Added</span>
                      <b>{formatDate(selectedPerson.consent_at)}</b>
                    </div>
                    <div className="sheet-row">
                      <span>Embeddings</span>
                      <b>{sheetCount} × float32[512]</b>
                    </div>
                    <div className="sheet-row">
                      <span>Status</span>
                      <b>{selectedPerson.active === false ? "Inactive" : "Active"}</b>
                    </div>
                  </div>
                </div>

                <div className="sheet-section">
                  <div className="sheet-section-head">
                    <h4>Actions</h4>
                  </div>
                  <div className="sheet-actions">
                    <button
                      className="btn btn-primary"
                      onClick={() => openEnrollment(selectedPerson)}
                    >
                      <Camera className="icon" />
                      {isFullyEnrolled(sheetCount) ? "Capture more" : "Enroll face"}
                    </button>
                    <button
                      className="btn btn-secondary"
                      onClick={() => {
                        setSheetMode("enroll");
                        setEnrollMethod("upload");
                        setEnrollMessage(null);
                      }}
                    >
                      <Upload className="icon" />
                      Upload photo
                    </button>
                  </div>
                  <div className="sheet-danger">
                    <button
                      className="btn btn-danger"
                      onClick={() => handleDelete(selectedPerson)}
                    >
                      <Trash2 className="icon" />
                      Remove person
                    </button>
                  </div>
                </div>
              </>
            ) : (
              <>
                <button
                  className="btn btn-ghost btn-sm"
                  onClick={() => setSheetMode("detail")}
                  style={{ marginBottom: 10, paddingLeft: 0 }}
                >
                  ← Back to record
                </button>

                <div className="sheet-person">
                  <div className="sheet-avatar">{initials(selectedPerson.name)}</div>
                  <div>
                    <h3>{selectedPerson.name}</h3>
                    <p>
                      {selectedPerson.id} · {selectedPerson.role || "Staff"}
                    </p>
                  </div>
                </div>

                <div className="sheet-section">
                  <div className="sheet-section-head">
                    <h4>Registered samples</h4>
                    <span
                      className={`chip ${
                        isFullyEnrolled(capturedCount) ? "chip-success" : "chip-warning"
                      }`}
                    >
                      {capturedCount} / {TARGET_CAPTURES}
                    </span>
                  </div>
                  <div className="sheet-progress" style={{ marginTop: 0 }}>
                    <div className="track">
                      <i
                        style={{
                          width: `${Math.min(
                            100,
                            (capturedCount / TARGET_CAPTURES) * 100
                          )}%`,
                        }}
                      />
                    </div>
                    <span>
                      {capturedCount} of {TARGET_CAPTURES}
                    </span>
                  </div>
                </div>

                <div className="segmented" style={{ width: "100%", marginBottom: 12 }}>
                  <button
                    className={enrollMethod === "camera" ? "is-active" : ""}
                    onClick={() => setEnrollMethod("camera")}
                    style={{ flex: 1 }}
                  >
                    <Camera className="icon" /> Live camera
                  </button>
                  <button
                    className={enrollMethod === "upload" ? "is-active" : ""}
                    onClick={() => setEnrollMethod("upload")}
                    style={{ flex: 1 }}
                  >
                    <Upload className="icon" /> File upload
                  </button>
                </div>

                {enrollMessage && (
                  <div
                    className={`sheet-enroll-status ${
                      enrollMessage.type === "success"
                        ? "is-success"
                        : enrollMessage.type === "error"
                        ? "is-error"
                        : "is-live"
                    }`}
                  >
                    <strong>
                      {enrollMessage.type === "success"
                        ? "Sample accepted"
                        : enrollMessage.type === "error"
                        ? "Capture failed"
                        : "Enrollment"}
                    </strong>
                    {enrollMessage.text}
                  </div>
                )}

                {enrollMethod === "camera" ? (
                  <>
                    <div className="stage-toolbar" style={{ marginBottom: 8 }}>
                      <div className="stage-id">
                        <i
                          className={`dot ${
                            modalCameraActive ? "dot-live" : "dot-idle"
                          }`}
                        />
                        <strong>
                          {modalCameraActive ? "CAM LIVE" : "STANDBY"}
                        </strong>
                      </div>
                      <div className="stage-actions">
                        {cameras.length > 0 && (
                          <select
                            className="select"
                            aria-label="Enrollment camera"
                            value={selectedCameraId}
                            onChange={(event) => handleSelectCamera(event.target.value)}
                          >
                            {cameras.map((camera) => (
                              <option key={camera.id} value={camera.id}>
                                {camera.label}
                                {camera.entry ? " · entry" : ""}
                              </option>
                            ))}
                          </select>
                        )}
                        <button
                          className="btn btn-ghost btn-sm"
                          onClick={toggleModalCamera}
                        >
                          <Power className="icon" />
                          {modalCameraActive ? "Standby" : "Turn on"}
                        </button>
                      </div>
                    </div>

                    <div className="capture-preview">
                      {modalCameraActive ? (
                        <img
                          key={streamKey}
                          src={`${api.getVideoUrl(true, selectedCameraId || undefined)}&t=${streamKey}`}
                          alt="Live enrollment stream"
                        />
                      ) : (
                        <div className="video-off" style={{ display: "flex" }}>
                          <div className="video-off-icon">
                            <Camera className="icon" />
                          </div>
                          <h3>Camera in standby</h3>
                          <p>Turn on the camera to capture a live sample.</p>
                          <button
                            className="btn btn-primary btn-sm"
                            onClick={toggleModalCamera}
                          >
                            <Power className="icon" />
                            Turn on camera
                          </button>
                        </div>
                      )}
                      {modalCameraActive && <span className="hud-tag">Raw stream</span>}
                    </div>

                    <button
                      className="btn btn-primary"
                      style={{ width: "100%" }}
                      onClick={handleSnap}
                      disabled={snapping || !modalCameraActive}
                    >
                      {snapping ? (
                        <>
                          <span className="spinner spinner-sm" />
                          Extracting vector…
                        </>
                      ) : (
                        <>
                          <Camera className="icon" />
                          Capture sample ({capturedCount}/{TARGET_CAPTURES})
                        </>
                      )}
                    </button>
                  </>
                ) : (
                  <>
                    <label className="upload-zone">
                      <ImageIcon className="icon" />
                      <strong>Select headshot images</strong>
                      <span>
                        JPEG, PNG or WebP. 1–5 clear face photos work best.
                      </span>
                      <input
                        type="file"
                        multiple
                        accept="image/jpeg,image/png,image/webp"
                        onChange={handleFileUpload}
                        disabled={uploading}
                      />
                    </label>
                    {uploading && (
                      <div className="loading-state" style={{ padding: "12px 0" }}>
                        <span className="spinner spinner-sm" />
                        Processing photos…
                      </div>
                    )}
                    <p className="field-hint">
                      Uploads are processed by the local backend. Face images never
                      leave this machine.
                    </p>
                  </>
                )}
              </>
            )}
          </div>
        )}
      </aside>
    </div>
  );
}

function UsersIcon() {
  return (
    <svg className="icon" viewBox="0 0 24 24" aria-hidden="true">
      <path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2" />
      <circle cx="9" cy="7" r="4" />
      <path d="M22 21v-2a4 4 0 0 0-3-3.87" />
      <path d="M16 3.13a4 4 0 0 1 0 7.75" />
    </svg>
  );
}
