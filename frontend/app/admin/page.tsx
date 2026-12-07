"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

interface AdminUser {
  id: number;
  name: string;
  email: string;
  credits: number;
  plan: string;
  role: "user" | "admin" | "head_admin";
  created_at: string;
}

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export default function AdminPage() {
  const [me, setMe] = useState<AdminUser | null>(null);
  const [users, setUsers] = useState<AdminUser[]>([]);
  const [totalPacks, setTotalPacks] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busyUserId, setBusyUserId] = useState<number | null>(null);

  async function loadAdminData() {
    const token = window.localStorage.getItem("clipforge_token");
    if (!token) {
      setError("Please log in as an Admin or Head Admin first.");
      setLoading(false);
      return;
    }

    try {
      const meRes = await fetch(`${API_BASE}/api/auth/me`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!meRes.ok) throw new Error("Session expired. Please log in again.");
      const meData = await meRes.json();
      setMe(meData.user);

      const res = await fetch(`${API_BASE}/api/admin/users`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Admin access denied.");
      setUsers(data.users || []);
      setTotalPacks(data.total_packs || 0);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to load admin panel.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadAdminData();
  }, []);

  async function handleRoleChange(targetId: number, newRole: "user" | "admin") {
    const token = window.localStorage.getItem("clipforge_token");
    if (!token) return;
    setBusyUserId(targetId);
    setError(null);
    try {
      const res = await fetch(`${API_BASE}/api/admin/set-role`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({ user_id: targetId, role: newRole }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Failed to update role.");
      setUsers((prev) => prev.map((u) => (u.id === targetId ? data.user : u)));
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Role update failed.");
    } finally {
      setBusyUserId(null);
    }
  }

  async function handleAddCredits(targetId: number, amount: number) {
    const token = window.localStorage.getItem("clipforge_token");
    if (!token) return;
    setBusyUserId(targetId);
    setError(null);
    try {
      const res = await fetch(`${API_BASE}/api/admin/add-credits`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({ user_id: targetId, credits: amount }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Failed to update credits.");
      setUsers((prev) => prev.map((u) => (u.id === targetId ? data.user : u)));
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Credit update failed.");
    } finally {
      setBusyUserId(null);
    }
  }

  return (
    <div className="min-h-screen bg-zinc-950 text-zinc-100 px-4 sm:px-6 py-8">
      <div className="max-w-6xl mx-auto space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-4 border-b border-zinc-800 pb-4">
          <div className="flex items-center gap-3">
            <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-violet-500 to-fuchsia-500 flex items-center justify-center font-bold text-white">
              CL
            </div>
            <div>
              <h1 className="text-lg font-semibold text-white">Cliply — Admin Console</h1>
              <p className="text-xs text-zinc-400">
                {me
                  ? `Signed in as ${me.name} (${me.role.toUpperCase()})`
                  : "Role-based user & credit management"}
              </p>
            </div>
          </div>

          <Link
            href="/"
            className="px-3.5 py-2 rounded-xl border border-zinc-800 bg-zinc-900 hover:bg-zinc-800 text-xs font-medium text-zinc-200"
          >
            ← Back to Studio
          </Link>
        </div>

        {error && (
          <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-xs text-rose-200">
            {error}
          </div>
        )}

        {loading ? (
          <p className="text-sm text-zinc-400">Loading admin console...</p>
        ) : !error || users.length > 0 ? (
          <>
            <div className="grid sm:grid-cols-3 gap-4">
              <div className="rounded-2xl border border-zinc-800 bg-zinc-900/50 p-4">
                <p className="text-xs text-zinc-400">Total Users</p>
                <p className="text-2xl font-bold text-white mt-1">{users.length}</p>
              </div>
              <div className="rounded-2xl border border-zinc-800 bg-zinc-900/50 p-4">
                <p className="text-xs text-zinc-400">Admins &amp; Head Admins</p>
                <p className="text-2xl font-bold text-violet-400 mt-1">
                  {users.filter((u) => u.role === "admin" || u.role === "head_admin").length}
                </p>
              </div>
              <div className="rounded-2xl border border-zinc-800 bg-zinc-900/50 p-4">
                <p className="text-xs text-zinc-400">Total Content Packs</p>
                <p className="text-2xl font-bold text-fuchsia-400 mt-1">{totalPacks}</p>
              </div>
            </div>

            <div className="rounded-2xl border border-zinc-800 bg-zinc-900/50 overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-zinc-800 text-zinc-400 bg-zinc-950/60">
                  <tr>
                    <th className="py-3 px-4">User</th>
                    <th className="py-3 px-4">Role</th>
                    <th className="py-3 px-4">Plan</th>
                    <th className="py-3 px-4">Credits</th>
                    <th className="py-3 px-4 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-zinc-800/70">
                  {users.map((u) => (
                    <tr key={u.id} className="hover:bg-zinc-950/40">
                      <td className="py-3 px-4">
                        <div className="font-medium text-white">{u.name}</div>
                        <div className="text-zinc-400">{u.email}</div>
                      </td>
                      <td className="py-3 px-4">
                        <span
                          className={`px-2 py-0.5 rounded-full text-[11px] font-medium ${
                            u.role === "head_admin"
                              ? "bg-amber-500/20 text-amber-300 border border-amber-500/30"
                              : u.role === "admin"
                              ? "bg-violet-500/20 text-violet-300 border border-violet-500/30"
                              : "bg-zinc-800 text-zinc-300"
                          }`}
                        >
                          {u.role}
                        </span>
                      </td>
                      <td className="py-3 px-4 uppercase text-zinc-300">{u.plan}</td>
                      <td className="py-3 px-4 font-semibold text-white">{u.credits}</td>
                      <td className="py-3 px-4 text-right space-x-2 whitespace-nowrap">
                        <button
                          type="button"
                          disabled={busyUserId === u.id}
                          onClick={() => handleAddCredits(u.id, 10)}
                          className="px-2.5 py-1 rounded-lg bg-zinc-800 hover:bg-zinc-700 text-zinc-200"
                        >
                          +10 Credits
                        </button>

                        {me?.role === "head_admin" && u.role !== "head_admin" && (
                          u.role === "admin" ? (
                            <button
                              type="button"
                              disabled={busyUserId === u.id}
                              onClick={() => handleRoleChange(u.id, "user")}
                              className="px-2.5 py-1 rounded-lg bg-rose-500/20 hover:bg-rose-500/30 text-rose-300"
                            >
                              Remove Admin
                            </button>
                          ) : (
                            <button
                              type="button"
                              disabled={busyUserId === u.id}
                              onClick={() => handleRoleChange(u.id, "admin")}
                              className="px-2.5 py-1 rounded-lg bg-violet-600 hover:bg-violet-500 text-white"
                            >
                              Make Admin
                            </button>
                          )
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        ) : null}
      </div>
    </div>
  );
}
