import { useCallback, useEffect, useState } from 'react';
import { Plus } from 'lucide-react';
import api from '../../api/client';
import { useToast } from '../../context/ToastContext';
import { Badge, Button, Card, Input, LoadingRows, Modal, PageHeader, Select, TableWrap, Textarea } from '../../components/ui';
import { formatDateIST } from '../../utils/format';

export default function EmployeeLeavePage() {
  const toast = useToast();
  const [data, setData] = useState({ types: [], balances: [], applications: [] });
  const [loading, setLoading] = useState(true);
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState({ leave_type_id: '', start_date: '', end_date: '', reason: '' });

  const load = useCallback(() => {
    setLoading(true);
    api.get('/api/employee/leave').then((r) => setData(r.data)).catch((e) => toast.error(e.friendlyMessage)).finally(() => setLoading(false));
  }, [toast]);

  useEffect(() => { load(); }, [load]);

  const submit = async (e) => {
    e.preventDefault();
    try {
      await api.post('/api/employee/leave', { ...form, leave_type_id: Number(form.leave_type_id) });
      toast.success('Leave request submitted');
      setOpen(false);
      setForm({ leave_type_id: '', start_date: '', end_date: '', reason: '' });
      load();
    } catch (err) { toast.error(err.friendlyMessage); }
  };

  if (loading) return <Card><LoadingRows /></Card>;

  return (
    <div className="space-y-5">
      <PageHeader title="My Leave" subtitle="View your leave balances and submit new requests" actions={<Button onClick={() => setOpen(true)}><Plus className="w-4 h-4" /> Request Leave</Button>} />
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        {data.balances.map((b) => (
          <Card key={b.id} className="p-4">
            <p className="text-[11px] uppercase font-bold text-slate-400">{b.leave_type_name}</p>
            <p className="text-2xl font-bold text-slate-900 mt-1">{b.available_days}</p>
            <p className="text-[11px] text-slate-500">Used: {b.used_days} • Pending: {b.pending_days}</p>
          </Card>
        ))}
      </div>
      <Card>
        <TableWrap>
          <table className="w-full text-left text-xs min-w-[600px]">
            <thead className="bg-slate-50 border-b text-[11px] font-bold uppercase text-slate-500">
              <tr><th className="px-4 py-3">Type</th><th className="px-4 py-3">Dates</th><th className="px-4 py-3">Days</th><th className="px-4 py-3">Reason</th><th className="px-4 py-3">Status</th></tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {data.applications.map((a) => (
                <tr key={a.id}>
                  <td className="px-4 py-3 font-semibold">{a.leave_type_name}</td>
                  <td className="px-4 py-3">{formatDateIST(a.start_date)} – {formatDateIST(a.end_date)}</td>
                  <td className="px-4 py-3">{a.days_count}</td>
                  <td className="px-4 py-3 text-slate-600">{a.reason}</td>
                  <td className="px-4 py-3"><Badge>{a.status}</Badge></td>
                </tr>
              ))}
            </tbody>
          </table>
        </TableWrap>
      </Card>
      <Modal open={open} onClose={() => setOpen(false)} title="Request Leave">
        <form onSubmit={submit} className="space-y-4">
          <Select label="Leave Type *" required value={form.leave_type_id} onChange={(e) => setForm({ ...form, leave_type_id: e.target.value })}>
            <option value="">Select type</option>
            {data.types.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
          </Select>
          <div className="grid grid-cols-2 gap-3">
            <Input label="Start Date *" type="date" required value={form.start_date} onChange={(e) => setForm({ ...form, start_date: e.target.value })} />
            <Input label="End Date *" type="date" required value={form.end_date} onChange={(e) => setForm({ ...form, end_date: e.target.value })} />
          </div>
          <Textarea label="Reason *" required value={form.reason} onChange={(e) => setForm({ ...form, reason: e.target.value })} />
          <div className="flex justify-end gap-2">
            <Button type="button" variant="secondary" onClick={() => setOpen(false)}>Cancel</Button>
            <Button type="submit">Submit Request</Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
