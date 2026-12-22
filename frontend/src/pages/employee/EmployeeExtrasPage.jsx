import { useCallback, useEffect, useState } from 'react';
import api from '../../api/client';
import { useToast } from '../../context/ToastContext';
import { Badge, Button, Card, Input, LoadingRows, PageHeader, TableWrap } from '../../components/ui';
import { formatDateIST, formatINR } from '../../utils/format';
import BrandLogo from '../../components/ui/BrandLogo';

export function EmployeeTasksPage() {
  const toast = useToast();
  const [tasks, setTasks] = useState([]);
  const [loading, setLoading] = useState(true);

  const load = useCallback(() => {
    setLoading(true);
    api.get('/api/employee/tasks').then((r) => setTasks(r.data)).catch((e) => toast.error(e.friendlyMessage)).finally(() => setLoading(false));
  }, [toast]);

  useEffect(() => { load(); }, [load]);

  const markDone = async (id) => {
    try {
      await api.patch(`/api/employee/tasks/${id}`, { progress: 100, status: 'DONE' });
      toast.success('Task marked done');
      load();
    } catch (e) { toast.error(e.friendlyMessage); }
  };

  return (
    <div className="space-y-5">
      <PageHeader title="My Tasks" subtitle="Update progress on tasks assigned to you" />
      <Card>
        {loading ? <LoadingRows /> : (
          <TableWrap>
            <table className="w-full text-left text-xs min-w-[600px]">
              <thead className="bg-slate-50 border-b text-[11px] font-bold uppercase text-slate-500">
                <tr><th className="px-4 py-3">Task</th><th className="px-4 py-3">Project</th><th className="px-4 py-3">Deadline</th><th className="px-4 py-3">Priority</th><th className="px-4 py-3">Status</th><th className="px-4 py-3 text-right">Action</th></tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {tasks.map((t) => (
                  <tr key={t.id}>
                    <td className="px-4 py-3 font-semibold">{t.title}</td>
                    <td className="px-4 py-3">{t.project_name || '—'}</td>
                    <td className="px-4 py-3">{formatDateIST(t.deadline)}</td>
                    <td className="px-4 py-3"><Badge>{t.priority}</Badge></td>
                    <td className="px-4 py-3"><Badge>{t.status}</Badge></td>
                    <td className="px-4 py-3 text-right">
                      {t.status !== 'DONE' && <button onClick={() => markDone(t.id)} className="text-emerald-700 font-semibold hover:underline">Mark Done</button>}
                    </td>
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

export function EmployeePayslipsPage() {
  const [rows, setRows] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api.get('/api/employee/payslips').then((r) => setRows(r.data)).finally(() => setLoading(false));
  }, []);

  return (
    <div className="space-y-5">
      <PageHeader title="My Payslips (INR)" subtitle="Only your own payslip records are visible here" />
      <Card>
        {loading ? <LoadingRows /> : (
          <TableWrap>
            <table className="w-full text-left text-xs min-w-[600px]">
              <thead className="bg-slate-50 border-b text-[11px] font-bold uppercase text-slate-500">
                <tr><th className="px-4 py-3">Period</th><th className="px-4 py-3">Payslip No.</th><th className="px-4 py-3">Gross</th><th className="px-4 py-3">Deductions</th><th className="px-4 py-3">Net Pay</th><th className="px-4 py-3">Status</th></tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {rows.map((r) => (
                  <tr key={r.id}>
                    <td className="px-4 py-3 font-semibold">{r.period_label}</td>
                    <td className="px-4 py-3 font-mono">{r.payslip_number || 'Pending'}</td>
                    <td className="px-4 py-3 tabular-nums">{formatINR(r.gross_salary)}</td>
                    <td className="px-4 py-3 tabular-nums text-rose-600">{formatINR(r.total_deductions)}</td>
                    <td className="px-4 py-3 tabular-nums font-bold text-emerald-700">{formatINR(r.net_salary)}</td>
                    <td className="px-4 py-3"><Badge>{r.payment_status}</Badge></td>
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

export function EmployeeProfilePage() {
  const toast = useToast();
  const [profile, setProfile] = useState(null);
  const [form, setForm] = useState({ phone: '', personal_email: '', address: '' });

  useEffect(() => {
    api.get('/api/employee/profile').then((r) => {
      setProfile(r.data);
      setForm({ phone: r.data.phone || '', personal_email: r.data.personal_email || '', address: r.data.address || '' });
    });
  }, []);

  const save = async (e) => {
    e.preventDefault();
    try {
      await api.put('/api/employee/profile', form);
      toast.success('Personal details updated');
    } catch (err) { toast.error(err.friendlyMessage); }
  };

  if (!profile) return <Card><LoadingRows /></Card>;

  return (
    <div className="space-y-5">
      <PageHeader title="My Profile & Employee ID Card" subtitle="View your permanent Employee ID and update permitted contact details" />
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <Card className="p-6 bg-navy-900 text-white space-y-4">
          <BrandLogo variant="dark" size="md" />
          <div className="border-t border-white/10 pt-4 space-y-1">
            <p className="text-xl font-bold">{profile.full_name}</p>
            <p className="text-sm text-blue-300">{profile.designation}</p>
            <p className="text-xs text-slate-300">{profile.department_name} • {profile.team_name}</p>
          </div>
          <div className="inline-block px-3 py-1.5 rounded-lg bg-white/10 font-mono text-sm font-bold tracking-wider">
            {profile.employee_id}
          </div>
        </Card>
        <Card className="p-6">
          <h3 className="text-sm font-bold text-slate-900 mb-4">Permitted Personal Details</h3>
          <form onSubmit={save} className="space-y-4">
            <Input label="Phone" value={form.phone} onChange={(e) => setForm({ ...form, phone: e.target.value })} />
            <Input label="Personal Email" type="email" value={form.personal_email} onChange={(e) => setForm({ ...form, personal_email: e.target.value })} />
            <Input label="Address" value={form.address} onChange={(e) => setForm({ ...form, address: e.target.value })} />
            <Button type="submit">Save Details</Button>
          </form>
        </Card>
      </div>
    </div>
  );
}
