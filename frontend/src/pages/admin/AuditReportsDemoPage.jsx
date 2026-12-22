import { useCallback, useEffect, useState } from 'react';
import { Download, RefreshCw, Search } from 'lucide-react';
import api from '../../api/client';
import { useToast } from '../../context/ToastContext';
import { Badge, Button, Card, LoadingRows, PageHeader, TableWrap } from '../../components/ui';
import { formatDateTimeIST } from '../../utils/format';

export default function AuditReportsDemoPage() {
  const toast = useToast();
  const [logs, setLogs] = useState([]);
  const [search, setSearch] = useState('');
  const [actionFilter, setActionFilter] = useState('');
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const params = {};
      if (search.trim()) params.search = search.trim();
      if (actionFilter) params.action = actionFilter;
      const { data } = await api.get('/api/lifecycle/audit-logs', { params });
      setLogs(data);
    } catch (e) {
      toast.error(e.friendlyMessage);
    } finally {
      setLoading(false);
    }
  }, [search, actionFilter, toast]);

  useEffect(() => { load(); }, [load]);

  const actions = [...new Set(logs.map((l) => l.action))].sort();

  const downloadCsv = async (path, filename) => {
    try {
      const res = await api.get(path, { responseType: 'blob' });
      const url = window.URL.createObjectURL(new Blob([res.data]));
      const a = document.createElement('a');
      a.href = url;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      a.remove();
    } catch (e) {
      toast.error(e.friendlyMessage);
    }
  };

  return (
    <div className="space-y-5">
      <PageHeader
        title="Audit Logs & Reports"
        subtitle="Immutable, append-only activity records displaying actual user identities in IST"
        actions={
          <>
            <Button variant="secondary" onClick={() => downloadCsv('/api/employees/export/csv', 'rajevo_employees.csv')}>
              <Download className="w-4 h-4" /> Employees CSV
            </Button>
            <Button variant="secondary" onClick={() => downloadCsv('/api/lifecycle/reports/attendance-csv', 'rajevo_attendance.csv')}>
              <Download className="w-4 h-4" /> Attendance CSV
            </Button>
            <Button variant="ghost" onClick={load}><RefreshCw className="w-4 h-4" /></Button>
          </>
        }
      />

      <Card>
        <div className="p-4 border-b border-slate-200 flex flex-col sm:flex-row gap-3">
          <div className="relative flex-1">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search actor name, email, action, or entity…"
              className="w-full rounded-xl border border-slate-300 pl-9 pr-3 py-2 text-xs"
            />
          </div>
          <select value={actionFilter} onChange={(e) => setActionFilter(e.target.value)} className="rounded-xl border border-slate-300 px-3 py-2 text-xs bg-white">
            <option value="">All Actions</option>
            {actions.map((a) => <option key={a} value={a}>{a}</option>)}
          </select>
        </div>

        {loading ? <LoadingRows /> : (
          <TableWrap>
            <table className="w-full text-left text-xs min-w-[640px]">
              <thead className="bg-slate-50 border-b text-[11px] font-bold uppercase text-slate-500">
                <tr>
                  <th className="px-4 py-3">Timestamp (IST)</th>
                  <th className="px-4 py-3">Actor</th>
                  <th className="px-4 py-3">Role</th>
                  <th className="px-4 py-3">Department / Designation</th>
                  <th className="px-4 py-3">Action</th>
                  <th className="px-4 py-3">Entity</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {logs.map((l) => (
                  <tr key={l.id} className="hover:bg-slate-50/70">
                    <td className="px-4 py-3 whitespace-nowrap text-slate-600">{formatDateTimeIST(l.created_at)}</td>
                    <td className="px-4 py-3 font-semibold text-slate-900">{l.actor_full_name || l.actor_email || 'System'}</td>
                    <td className="px-4 py-3"><Badge variant="neutral">{l.actor_role || 'SYSTEM'}</Badge></td>
                    <td className="px-4 py-3 text-slate-600">{l.actor_department_designation || '—'}</td>
                    <td className="px-4 py-3"><Badge variant="info">{l.action}</Badge></td>
                    <td className="px-4 py-3 text-slate-700">{l.entity_label || l.entity_type}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </TableWrap>
        )}
      </Card>
    </div>
  );
}
