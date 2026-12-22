import { useCallback, useEffect, useState } from 'react';
import { Plus, CheckCircle2, XCircle } from 'lucide-react';
import api from '../../api/client';
import { useAuth } from '../../context/AuthContext';
import { useToast } from '../../context/ToastContext';
import {
  Badge, Button, Card, Input, LoadingRows, Modal, PageHeader, Select, TableWrap, Textarea,
} from '../../components/ui';
import { formatDateIST } from '../../utils/format';

export default function LeavePage() {
  const { user, hasPermission } = useAuth();
  const toast = useToast();
  const isAdmin = user?.role === 'ADMIN';
  const canApprove = isAdmin || hasPermission('leave.approve');

  const [apps, setApps] = useState([]);
  const [types, setTypes] = useState([]);
  const [emps, setEmps] = useState([]);
  const [loading, setLoading] = useState(true);
  const [applyOpen, setApplyOpen] = useState(false);
  const [form, setForm] = useState({ employee_id: '', leave_type_id: '', start_date: '', end_date: '', reason: '' });

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [aRes, tRes, eRes] = await Promise.all([
        api.get('/api/leave/applications'),
        api.get('/api/leave/types'),
        api.get('/api/employees', { params: { page_size: 100 } }),
      ]);
      setApps(aRes.data);
      setTypes(tRes.data);
      setEmps(eRes.data.items || []);
    } catch (e) { toast.error(e.friendlyMessage); }
    finally { setLoading(false); }
  }, [toast]);

  useEffect(() => { load(); }, [load]);

  const handleApply = async (e) => {
    e.preventDefault();
    try {
      await api.post('/api/leave/applications', {
        ...form,
        employee_id: Number(form.employee_id),
        leave_type_id: Number(form.leave_type_id),
      });
      toast.success('Leave application submitted');
      setApplyOpen(false);
      setForm({ employee_id: '', leave_type_id: '', start_date: '', end_date: '', reason: '' });
      load();
    } catch (err) { toast.error(err.friendlyMessage); }
  };

  const handleReview = async (id, decision) => {
    try {
      await api.post(`/api/leave/applications/${id}/review`, { decision });
      toast.success(`Leave ${decision.toLowerCase()}`);
      load();
    } catch (err) { toast.error(err.friendlyMessage); }
  };

  return (
    <div className="space-y-5">
      <PageHeader
        title="Leave Management"
        subtitle="Transactional leave balance tracking with overlap validation"
        actions={<Button onClick={() => setApplyOpen(true)}><Plus className="w-4 h-4" /> Apply Leave</Button>}
      />

      <Card>
        {loading ? <LoadingRows /> : (
          <TableWrap>
            <table className="w-full text-left border-collapse min-w-[700px]">
              <thead className="bg-slate-50 border-b border-slate-200 text-[11px] font-bold uppercase text-slate-500">
                <tr>
                  <th className="px-4 py-3">Employee</th>
                  <th className="px-4 py-3">Type</th>
                  <th className="px-4 py-3">Dates</th>
                  <th className="px-4 py-3">Days</th>
                  <th className="px-4 py-3">Reason</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 text-xs">
                {apps.map((a) => (
                  <tr key={a.id}>
                    <td className="px-4 py-3"><b>{a.employee_name}</b> <span className="text-slate-400">{a.employee_code}</span></td>
                    <td className="px-4 py-3">{a.leave_type_name}</td>
                    <td className="px-4 py-3 whitespace-nowrap">{formatDateIST(a.start_date)} – {formatDateIST(a.end_date)}</td>
                    <td className="px-4 py-3 font-semibold tabular-nums">{a.days_count}</td>
                    <td className="px-4 py-3 text-slate-600 max-w-xs truncate">{a.reason}</td>
                    <td className="px-4 py-3"><Badge>{a.status}</Badge></td>
                    <td className="px-4 py-3 text-right space-x-2 whitespace-nowrap">
                      {a.status === 'PENDING' && canApprove && (
                        <>
                          <button onClick={() => handleReview(a.id, 'APPROVED')} className="text-emerald-700 hover:underline font-semibold inline-flex items-center gap-1"><CheckCircle2 className="w-4 h-4" /> Approve</button>
                          <button onClick={() => handleReview(a.id, 'REJECTED')} className="text-rose-700 hover:underline font-semibold inline-flex items-center gap-1"><XCircle className="w-4 h-4" /> Reject</button>
                        </>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </TableWrap>
        )}
      </Card>

      <Modal open={applyOpen} onClose={() => setApplyOpen(false)} title="Submit Leave Application">
        <form onSubmit={handleApply} className="space-y-4">
          <Select label="Employee *" required value={form.employee_id} onChange={(e) => setForm({ ...form, employee_id: e.target.value })}>
            <option value="">Select employee</option>
            {emps.map((e) => <option key={e.id} value={e.id}>{e.full_name} ({e.employee_id})</option>)}
          </Select>
          <Select label="Leave Type *" required value={form.leave_type_id} onChange={(e) => setForm({ ...form, leave_type_id: e.target.value })}>
            <option value="">Select type</option>
            {types.map((t) => <option key={t.id} value={t.id}>{t.name} ({t.annual_entitlement} days/yr)</option>)}
          </Select>
          <div className="grid grid-cols-2 gap-3">
            <Input label="Start Date *" type="date" required value={form.start_date} onChange={(e) => setForm({ ...form, start_date: e.target.value })} />
            <Input label="End Date *" type="date" required value={form.end_date} onChange={(e) => setForm({ ...form, end_date: e.target.value })} />
          </div>
          <Textarea label="Reason *" required value={form.reason} onChange={(e) => setForm({ ...form, reason: e.target.value })} />
          <div className="flex justify-end gap-2">
            <Button type="button" variant="secondary" onClick={() => setApplyOpen(false)}>Cancel</Button>
            <Button type="submit">Submit Request</Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
