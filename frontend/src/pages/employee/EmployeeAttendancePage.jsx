import { useCallback, useEffect, useState } from 'react';
import { LogIn, LogOut } from 'lucide-react';
import api from '../../api/client';
import { useToast } from '../../context/ToastContext';
import { Badge, Button, Card, LoadingRows, PageHeader, TableWrap } from '../../components/ui';
import { formatDateIST, formatDateTimeIST } from '../../utils/format';

export default function EmployeeAttendancePage() {
  const toast = useToast();
  const [rows, setRows] = useState([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => {
    setLoading(true);
    api.get('/api/employee/attendance').then((r) => setRows(r.data)).catch((e) => toast.error(e.friendlyMessage)).finally(() => setLoading(false));
  }, [toast]);

  useEffect(() => { load(); }, [load]);

  const act = async (type) => {
    setBusy(true);
    try {
      const { data } = await api.post(`/api/employee/attendance/${type}`, {});
      toast.success(data.message);
      load();
    } catch (e) { toast.error(e.friendlyMessage); }
    finally { setBusy(false); }
  };

  return (
    <div className="space-y-5">
      <PageHeader
        title="My Attendance"
        subtitle="Record attendance using your authenticated session. Location is never tracked continuously."
        actions={
          <>
            <Button onClick={() => act('check-in')} disabled={busy}><LogIn className="w-4 h-4" /> Check In</Button>
            <Button variant="navy" onClick={() => act('check-out')} disabled={busy}><LogOut className="w-4 h-4" /> Check Out</Button>
          </>
        }
      />
      <Card>
        {loading ? <LoadingRows /> : (
          <TableWrap>
            <table className="w-full text-left text-xs min-w-[600px]">
              <thead className="bg-slate-50 border-b text-[11px] font-bold uppercase text-slate-500">
                <tr><th className="px-4 py-3">Date</th><th className="px-4 py-3">Check In</th><th className="px-4 py-3">Check Out</th><th className="px-4 py-3">Hours</th><th className="px-4 py-3">Status</th></tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {rows.map((r) => (
                  <tr key={r.id}>
                    <td className="px-4 py-3 font-medium">{formatDateIST(r.attendance_date)}</td>
                    <td className="px-4 py-3">{formatDateTimeIST(r.check_in_at)}</td>
                    <td className="px-4 py-3">{formatDateTimeIST(r.check_out_at)}</td>
                    <td className="px-4 py-3 tabular-nums">{r.working_hours}h</td>
                    <td className="px-4 py-3"><Badge>{r.status}</Badge></td>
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
