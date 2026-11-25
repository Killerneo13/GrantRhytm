import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { api, errorMessage } from "@/api/client";
import type { AdminUser, Page } from "@/api/types";
import { PageHeader } from "@/components/layout/AppLayout";
import { DataTable, Pagination, Pill, SkeletonCard, toast, type Column } from "@/components/ui";
import { AdminTabs } from "@/features/admin/AdminTabs";
import { useAuth } from "@/features/auth/authStore";
import { formatDateTime } from "@/lib/format";

export default function AdminUsers() {
  const me = useAuth((s) => s.user);
  const queryClient = useQueryClient();
  const [input, setInput] = useState("");
  const [q, setQ] = useState("");
  const [page, setPage] = useState(1);
  useEffect(() => { const id = window.setTimeout(() => { setQ(input); setPage(1); }, 400); return () => window.clearTimeout(id); }, [input]);
  const list = useQuery({ queryKey: ["admin", "users", q, page], queryFn: () => api<Page<AdminUser>>("/admin/users", { query: { q: q || undefined, page, page_size: 25 } }), placeholderData: keepPreviousData });
  const patch = useMutation({
    mutationFn: ({ id, body }: { id: number; body: Record<string, unknown> }) => api<AdminUser>(`/admin/users/${id}`, { method: "PATCH", body }),
    onSuccess: () => { toast.success("User updated"); queryClient.invalidateQueries({ queryKey: ["admin", "users"] }); },
    onError: (e) => toast.error(errorMessage(e)),
  });
  const columns: Column<AdminUser>[] = [
    { key: "n", header: "User", cell: (u) => <div><p className="font-semibold">{u.full_name}</p><p className="text-xs text-muted">{u.email}</p></div> },
    {
      key: "r", header: "Role",
      cell: (u) => (
        <select aria-label={`Role of ${u.full_name}`} className="input w-auto py-1.5 text-sm" value={u.role} disabled={u.id === me?.id}
          onChange={(e) => patch.mutate({ id: u.id, body: { role: e.target.value } })}>
          <option value="student">student</option><option value="admin">admin</option>
        </select>
      ),
    },
    {
      key: "a", header: "Status",
      cell: (u) => (
        <button type="button" disabled={u.id === me?.id} onClick={() => patch.mutate({ id: u.id, body: { is_active: !u.is_active } })}
          className="disabled:opacity-50" title={u.is_active ? "Deactivate" : "Activate"}>
          {u.is_active ? <Pill tone="green" dot>active</Pill> : <Pill tone="red" dot>deactivated</Pill>}
        </button>
      ),
    },
    { key: "x", header: "XP / answers", cell: (u) => <span className="tabular-nums text-sm">{u.xp} / {u.answers}</span>, hideOnMobile: true },
    { key: "l", header: "Last login", cell: (u) => <span className="text-xs text-muted">{formatDateTime(u.last_login_at)}</span>, hideOnMobile: true },
  ];
  return (
    <div>
      <PageHeader eyebrow="Admin" title="Users">Deactivating a user signs them out everywhere. You cannot change your own role or status.</PageHeader>
      <AdminTabs />
      <input type="search" className="input mb-4 max-w-sm" placeholder="Search name or email" aria-label="Search users" value={input} onChange={(e) => setInput(e.target.value)} />
      {list.isLoading ? <SkeletonCard lines={6} /> : list.data && (
        <div className="space-y-4">
          <DataTable columns={columns} rows={list.data.items} rowKey={(u) => u.id} empty={<p className="text-muted">No users found.</p>} />
          <Pagination page={page} pageSize={25} total={list.data.total} onChange={setPage} />
        </div>
      )}
    </div>
  );
}
