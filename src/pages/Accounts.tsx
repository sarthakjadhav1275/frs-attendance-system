import { FormEvent, useEffect, useMemo, useState } from "react";
import { api, AccountItem, Role } from "../api/client";
import { useAuth } from "../contexts/AuthContext";
import {
  AlertCircle,
  Building2,
  CheckCircle2,
  KeyRound,
  Plus,
  Shield,
  ShieldCheck,
  Trash2,
  UserRound,
} from "lucide-react";

const ROLE_LABEL: Record<Role, string> = {
  viewer: "Viewer",
  admin: "Admin",
  superadmin: "Superadmin",
};

const ROLE_HINT: Record<Role, string> = {
  viewer: "Attendance dashboard only",
  admin: "Everything operational in this institute",
  superadmin: "Accounts, database wipes and integrations",
};

function roleRank(role: Role) {
  return role === "superadmin" ? 3 : role === "admin" ? 2 : 1;
}

export default function Accounts() {
  const { role, label, accountId, hasRole, refresh } = useAuth();
  const isSuperadmin = hasRole("superadmin");

  const [accounts, setAccounts] = useState<AccountItem[]>([]);
  const [institute, setInstitute] = useState("");
  const [instituteDraft, setInstituteDraft] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);

  const [newLabel, setNewLabel] = useState("");
  const [newRole, setNewRole] = useState<Role>("viewer");
  const [newPassword, setNewPassword] = useState("");
  const [creating, setCreating] = useState(false);

  const [resetFor, setResetFor] = useState<string | null>(null);
  const [resetPassword, setResetPassword] = useState("");

  const [currentPassword, setCurrentPassword] = useState("");
  const [ownPassword, setOwnPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [changing, setChanging] = useState(false);

  const creatableRoles = useMemo<Role[]>(
    () =>
      isSuperadmin
        ? ["viewer", "admin", "superadmin"]
        : ["viewer", "admin"],
    [isSuperadmin]
  );

  const load = async () => {
    setLoading(true);
    try {
      const [res, inst] = await Promise.all([api.listAccounts(), api.getInstitute()]);
      setAccounts(res.accounts);
      setInstitute(inst.name);
      setInstituteDraft(inst.name);
    } catch (err: any) {
      setError(err.response?.data?.detail || "Could not load accounts.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const flash = (message: string) => {
    setNotice(message);
    setError(null);
    window.setTimeout(() => setNotice(null), 4000);
  };

  const fail = (err: any, fallback: string) => {
    setError(err.response?.data?.detail || fallback);
  };

  const handleCreate = async (event: FormEvent) => {
    event.preventDefault();
    setCreating(true);
    setError(null);
    try {
      await api.createAccount({
        label: newLabel.trim(),
        role: newRole,
        password: newPassword,
      });
      setNewLabel("");
      setNewPassword("");
      setNewRole("viewer");
      flash("Account created.");
      await load();
    } catch (err: any) {
      fail(err, "Could not create the account.");
    } finally {
      setCreating(false);
    }
  };

  const handleResetPassword = async (id: string) => {
    setBusyId(id);
    setError(null);
    try {
      await api.updateAccount(id, { password: resetPassword });
      setResetFor(null);
      setResetPassword("");
      flash("Password updated. Existing sessions were signed out.");
      await load();
    } catch (err: any) {
      fail(err, "Could not reset the password.");
    } finally {
      setBusyId(null);
    }
  };

  const handleToggleActive = async (account: AccountItem) => {
    setBusyId(account.id);
    setError(null);
    try {
      await api.updateAccount(account.id, { active: !account.active });
      flash(account.active ? "Account disabled." : "Account enabled.");
      await load();
    } catch (err: any) {
      fail(err, "Could not update the account.");
    } finally {
      setBusyId(null);
    }
  };

  const handleDelete = async (account: AccountItem) => {
    if (!window.confirm(`Delete the account “${account.label}”?`)) return;
    setBusyId(account.id);
    setError(null);
    try {
      await api.deleteAccount(account.id);
      flash("Account deleted.");
      await load();
    } catch (err: any) {
      fail(err, "Could not delete the account.");
    } finally {
      setBusyId(null);
    }
  };

  const handleRenameInstitute = async (event: FormEvent) => {
    event.preventDefault();
    setError(null);
    try {
      const res = await api.updateInstitute(instituteDraft.trim());
      setInstitute(res.name);
      flash("Institute renamed.");
    } catch (err: any) {
      fail(err, "Could not rename the institute.");
    }
  };

  const handleChangeOwnPassword = async (event: FormEvent) => {
    event.preventDefault();
    if (ownPassword !== confirmPassword) {
      setError("The new passwords do not match.");
      return;
    }
    setChanging(true);
    setError(null);
    try {
      await api.changePassword(currentPassword, ownPassword);
      setCurrentPassword("");
      setOwnPassword("");
      setConfirmPassword("");
      flash("Your password was updated.");
      await refresh();
    } catch (err: any) {
      fail(err, "Could not change your password.");
    } finally {
      setChanging(false);
    }
  };

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <div className="page-kicker">
            <span className="page-index">06</span>
            <span className="kicker-rule" />
            <span>Access</span>
          </div>
          <h1>Accounts</h1>
          <p>
            Shared access levels for this installation. Accounts are not personal:
            everyone at a level uses the same credential.
          </p>
        </div>
      </div>

      {error && (
        <div className="notice notice-error">
          <AlertCircle className="icon" />
          <span>{error}</span>
        </div>
      )}
      {notice && (
        <div className="notice">
          <CheckCircle2 className="icon" />
          <span>{notice}</span>
        </div>
      )}

      <section className="panel">
        <div className="panel-head">
          <h3>
            <Building2 className="icon" /> Institute
          </h3>
        </div>
        <div className="panel-body">
          {isSuperadmin ? (
            <form className="inline-form" onSubmit={handleRenameInstitute}>
              <div className="field">
                <label htmlFor="institute-name">Display name</label>
                <input
                  id="institute-name"
                  className="input"
                  value={instituteDraft}
                  onChange={(event) => setInstituteDraft(event.target.value)}
                  maxLength={80}
                  required
                />
              </div>
              <button
                className="btn btn-secondary"
                type="submit"
                disabled={!instituteDraft.trim() || instituteDraft === institute}
              >
                Save name
              </button>
            </form>
          ) : (
            <p className="muted">
              {institute || "—"} — only a superadmin can rename this installation.
            </p>
          )}
        </div>
      </section>

      <section className="panel">
        <div className="panel-head">
          <h3>
            <UserRound className="icon" /> Accounts
          </h3>
          <span className="panel-meta">
            Signed in as {label ?? "—"} ({role ? ROLE_LABEL[role] : "—"})
          </span>
        </div>

        {loading ? (
          <div className="loading-state">
            <span className="spinner" />
            Loading accounts…
          </div>
        ) : (
          <div className="table-wrap">
            <table className="data">
              <thead>
                <tr>
                  <th>Label</th>
                  <th>Access level</th>
                  <th>Status</th>
                  <th>Last sign-in</th>
                  <th className="col-actions">Actions</th>
                </tr>
              </thead>
              <tbody>
                {accounts.map((account) => {
                  const isSelf = account.id === accountId;
                  const editable =
                    !isSelf && (isSuperadmin || roleRank(account.role) <= 2);
                  const chip =
                    account.role === "superadmin"
                      ? "chip-accent"
                      : account.role === "admin"
                      ? "chip-success"
                      : "chip-neutral";
                  return (
                    <tr key={account.id}>
                      <td>
                        {account.label}
                        {isSelf && <span className="panel-meta"> (you)</span>}
                      </td>
                      <td>
                        <span className={`chip ${chip}`}>
                          {ROLE_LABEL[account.role]}
                        </span>
                      </td>
                      <td>
                        <span
                          className={`chip ${
                            account.active ? "chip-success" : "chip-neutral"
                          }`}
                        >
                          {account.active ? "Active" : "Disabled"}
                        </span>
                      </td>
                      <td className="mono">
                        {account.last_login_at
                          ? new Date(account.last_login_at).toLocaleString("en-GB")
                          : "Never"}
                      </td>
                      <td className="col-actions">
                        {resetFor === account.id ? (
                          <div className="row-actions">
                            <input
                              className="input"
                              type="password"
                              aria-label="New password"
                              placeholder="New password"
                              value={resetPassword}
                              onChange={(event) => setResetPassword(event.target.value)}
                              autoFocus
                            />
                            <button
                              className="btn btn-primary btn-sm"
                              disabled={busyId === account.id || resetPassword.length < 8}
                              onClick={() => handleResetPassword(account.id)}
                            >
                              Save
                            </button>
                            <button
                              className="btn btn-ghost btn-sm"
                              onClick={() => {
                                setResetFor(null);
                                setResetPassword("");
                              }}
                            >
                              Cancel
                            </button>
                          </div>
                        ) : (
                          <div className="row-actions">
                            <button
                              className="btn btn-ghost btn-sm"
                              disabled={!editable || busyId === account.id}
                              onClick={() => {
                                setResetFor(account.id);
                                setResetPassword("");
                              }}
                            >
                              <KeyRound className="icon" /> Password
                            </button>
                            <button
                              className="btn btn-ghost btn-sm"
                              disabled={!editable || busyId === account.id}
                              onClick={() => handleToggleActive(account)}
                            >
                              {account.active ? "Disable" : "Enable"}
                            </button>
                            <button
                              className="btn btn-ghost btn-sm"
                              disabled={!editable || busyId === account.id}
                              onClick={() => handleDelete(account)}
                            >
                              <Trash2 className="icon" /> Delete
                            </button>
                          </div>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section className="panel">
        <div className="panel-head">
          <h3>
            <Plus className="icon" /> New account
          </h3>
        </div>
        <div className="panel-body">
          <form className="inline-form" onSubmit={handleCreate}>
            <div className="field">
              <label htmlFor="new-account-label">Label</label>
              <input
                id="new-account-label"
                className="input"
                value={newLabel}
                onChange={(event) => setNewLabel(event.target.value)}
                placeholder="Front desk"
                maxLength={60}
                required
              />
            </div>
            <div className="field">
              <label htmlFor="new-account-role">Access level</label>
              <select
                id="new-account-role"
                className="select"
                value={newRole}
                onChange={(event) => setNewRole(event.target.value as Role)}
              >
                {creatableRoles.map((option) => (
                  <option key={option} value={option}>
                    {ROLE_LABEL[option]} — {ROLE_HINT[option]}
                  </option>
                ))}
              </select>
            </div>
            <div className="field">
              <label htmlFor="new-account-password">Password</label>
              <input
                id="new-account-password"
                className="input"
                type="password"
                value={newPassword}
                onChange={(event) => setNewPassword(event.target.value)}
                placeholder="At least 8 characters"
                minLength={8}
                autoComplete="new-password"
                required
              />
            </div>
            <button
              className="btn btn-primary"
              type="submit"
              disabled={creating || !newLabel.trim() || newPassword.length < 8}
            >
              {creating ? <span className="spinner spinner-sm" /> : <Plus className="icon" />}
              Create account
            </button>
          </form>
          <p className="note-line">
            <Shield className="icon" />
            <span>
              Passwords must be unique across accounts, because sign-in matches
              the password to an account.
            </span>
          </p>
        </div>
      </section>

      <section className="panel">
        <div className="panel-head">
          <h3>
            <ShieldCheck className="icon" /> Your password
          </h3>
        </div>
        <div className="panel-body">
          <form className="inline-form" onSubmit={handleChangeOwnPassword}>
            <div className="field">
              <label htmlFor="own-current-password">Current password</label>
              <input
                id="own-current-password"
                className="input"
                type="password"
                value={currentPassword}
                onChange={(event) => setCurrentPassword(event.target.value)}
                autoComplete="current-password"
                required
              />
            </div>
            <div className="field">
              <label htmlFor="own-new-password">New password</label>
              <input
                id="own-new-password"
                className="input"
                type="password"
                value={ownPassword}
                onChange={(event) => setOwnPassword(event.target.value)}
                minLength={8}
                autoComplete="new-password"
                required
              />
            </div>
            <div className="field">
              <label htmlFor="own-confirm-password">Confirm new password</label>
              <input
                id="own-confirm-password"
                className="input"
                type="password"
                value={confirmPassword}
                onChange={(event) => setConfirmPassword(event.target.value)}
                minLength={8}
                autoComplete="new-password"
                required
              />
            </div>
            <button
              className="btn btn-secondary"
              type="submit"
              disabled={
                changing ||
                !currentPassword ||
                ownPassword.length < 8 ||
                ownPassword !== confirmPassword
              }
            >
              {changing ? <span className="spinner spinner-sm" /> : <KeyRound className="icon" />}
              Update password
            </button>
          </form>
          <p className="note-line">
            <ShieldCheck className="icon" />
            <span>
              Changing your password signs out every other session using this account.
            </span>
          </p>
        </div>
      </section>
    </div>
  );
}
