import { useCallback, useEffect, useState } from 'react';
import { Plus, Calculator, CheckCircle2, Download } from 'lucide-react';
import api from '../../api/client';
import { useAuth } from '../../context/AuthContext';
import { useToast } from '../../context/ToastContext';
import { Badge, Button, Card, Input, LoadingRows, Modal, PageHeader, TableWrap } from '../../components/ui';
import { formatINR } from '../../utils/format';

export default function PayrollPage() {
  const { user } = useAuth();
  const toast = useToast();
  const isAdmin = user?.role === 'ADMIN';

  const [periods, setPeriods] = useState([]);
  const [selectedPeriod, setSelectedPeriod] = useState(null);
  const [records, setRecords] = useState([]);
  const [loading, setLoading] = useState(true);
  const [createOpen, setCreateOpen] = useState(false);
  const [form, setForm] = useState({ year: new Date().getFullYear(), month: new Date().getMonth() + 1 });

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const { data } = await api.get('/api/payroll/periods');
      setPeriods(data);
    } catch (e) { toast.error(e.friendlyMessage); }
    finally { setLoading(false); }
  }, [toast]);

  useEffect(() => { load(); }, [load]);

  const openPeriod = async (p) => {
    setSelectedPeriod(p);
    try {
      const { data } = await api.get(`/api/payroll/periods/${p.id}/records`);
      setRecords(data);
    } catch (e) { toast.error(e.friendlyMessage); }
  };

  const handleCreate = async (e) => {
    e.preventDefault();
    try {
      await api.post('/api/payroll/periods', { year: Number(form.year), month: Number(form.month) });
      toast.success('Payroll period created');
      setCreateOpen(false);
      load();
    } catch (err) { toast.error(err.friendlyMessage); }
  };

  const handleCalculate = async (id) => {
    try {
      const { data } = await api.post(`/api/payroll/periods/${id}/calculate`);
      toast.success(data.message);
      load();
    } catch (err) { toast.error(err.friendlyMessage); }
  };

  const handleApprove = async (id) => {
    try {
      const { data } = await api.post(`/api/payroll/periods/${id}/approve`);
      toast.success(data.message);
      load();
    } catch (err) { toast.error(err.friendlyMessage); }
  };

  const handleExport = async (p) => {
    try {
      const res = await api.get(`/api/payroll/periods/${p.id}/export-csv`, { responseType: 'blob' });
      const url = window.URL.createObjectURL(new Blob([res.data]));
      const link = document.createElement('a');
      link.href = url;
      link.setAttribute('download', `payroll_${p.year}_${p.month}.csv`);
      document.body.appendChild(link);
      link.click();
      link.remove();
    } catch (err) { toast.error(err.friendlyMessage); }
  };

  return (
    <div className="space-y-5">
      <PageHeader
        title="Payroll & Finance (INR)"
        subtitle="Indian currency payroll processing, payslips, and payment status records (no bank transfers)"
        actions={isAdmin && <Button onClick={() => setCreateOpen(true)}><Plus className="w-4 h-4" /> New Payroll Period</Button>}
      />

      <Card>
        {loading ? <LoadingRows /> : (
          <TableWrap>
            <table className="w-full text-left border-collapse min-w-[700px]">
              <thead className="bg-slate-50 border-b border-slate-200 text-[11px] font-bold uppercase text-slate-500">
                <tr>
                  <th className="px-4 py-3">Period</th>
                  <th className="px-4 py-3">Employees</th>
                  <th className="px-4 py-3">Gross (INR)</th>
                  <th className="px-4 py-3">Deductions</th>
                  <th className="px-4 py-3">Net (INR)</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 text-xs">
                {periods.map((p) => (
                  <tr key={p.id} className="hover:bg-slate-50/70">
                    <td className="px-4 py-3 font-bold text-slate-900">{p.label}</td>
                    <td className="px-4 py-3">{p.records_count}</td>
                    <td className="px-4 py-3 tabular-nums">{formatINR(p.total_gross)}</td>
                    <td className="px-4 py-3 tabular-nums text-rose-600">{formatINR(p.total_deductions)}</td>
                    <td className="px-4 py-3 tabular-nums font-bold text-emerald-700">{formatINR(p.total_net)}</td>
                    <td className="px-4 py-3"><Badge>{p.status}</Badge></td>
                    <td className="px-4 py-3 text-right space-x-2 whitespace-nowrap">
                      <button onClick={() => openPeriod(p)} className="text-brand-600 font-semibold hover:underline">View</button>
                      {isAdmin && p.status === 'DRAFT' && (
                        <button onClick={() => handleCalculate(p.id)} className="text-indigo-600 font-semibold hover:underline inline-flex items-center gap-1"><Calculator className="w-3.5 h-3.5" /> Calc</button>
                      )}
                      {isAdmin && p.status === 'CALCULATED' && (
                        <button onClick={() => handleApprove(p.id)} className="text-emerald-700 font-semibold hover:underline inline-flex items-center gap-1"><CheckCircle2 className="w-3.5 h-3.5" /> Approve</button>
                      )}
                      {isAdmin && (
                        <button onClick={() => handleExport(p)} className="text-slate-600 font-semibold hover:underline inline-flex items-center gap-1"><Download className="w-3.5 h-3.5" /> CSV</button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </TableWrap>
        )}
      </Card>

      {selectedPeriod && (
        <Card>
          <div className="px-5 py-3 border-b border-slate-200 flex items-center justify-between">
            <h3 className="text-sm font-bold text-slate-900">Payslip Records — {selectedPeriod.label}</h3>
            <button onClick={() => setSelectedPeriod(null)} className="text-xs text-slate-500 hover:text-slate-800">Close</button>
          </div>
          <TableWrap>
            <table className="w-full text-left border-collapse min-w-[700px] text-xs">
              <thead className="bg-slate-50 border-b border-slate-200 text-[11px] font-bold uppercase text-slate-500">
                <tr>
                  <th className="px-4 py-2.5">Employee</th>
                  <th className="px-4 py-2.5">Basic</th>
                  <th className="px-4 py-2.5">HRA</th>
                  <th className="px-4 py-2.5">Gross</th>
                  <th className="px-4 py-2.5">Deductions</th>
                  <th className="px-4 py-2.5">Net Salary</th>
                  <th className="px-4 py-2.5">Payslip</th>
                  <th className="px-4 py-2.5">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {records.map((r) => (
                  <tr key={r.id}>
                    <td className="px-4 py-2.5"><b>{r.employee_name}</b> <span className="text-slate-400">{r.employee_code}</span></td>
                    <td className="px-4 py-2.5 tabular-nums">{formatINR(r.basic)}</td>
                    <td className="px-4 py-2.5 tabular-nums">{formatINR(r.hra)}</td>
                    <td className="px-4 py-2.5 tabular-nums">{formatINR(r.gross_salary)}</td>
                    <td className="px-4 py-2.5 tabular-nums text-rose-600">{formatINR(r.total_deductions)}</td>
                    <td className="px-4 py-2.5 tabular-nums font-bold">{formatINR(r.net_salary)}</td>
                    <td className="px-4 py-2.5 font-mono text-[11px]">{r.payslip_number || 'Pending'}</td>
                    <td className="px-4 py-2.5"><Badge>{r.payment_status}</Badge></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </TableWrap>
        </Card>
      )}

      <Modal open={createOpen} onClose={() => setCreateOpen(false)} title="Create Payroll Period">
        <form onSubmit={handleCreate} className="space-y-4">
          <div className="grid grid-cols-2 gap-3">
            <Input label="Year" type="number" required value={form.year} onChange={(e) => setForm({ ...form, year: e.target.value })} />
            <Input label="Month (1–12)" type="number" min={1} max={12} required value={form.month} onChange={(e) => setForm({ ...form, month: e.target.value })} />
          </div>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="secondary" onClick={() => setCreateOpen(false)}>Cancel</Button>
            <Button type="submit">Create Period</Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
