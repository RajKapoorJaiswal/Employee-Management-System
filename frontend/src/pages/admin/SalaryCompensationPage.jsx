import { useCallback, useEffect, useMemo, useState } from 'react';
import { IndianRupee, Plus, Search, Eye, Users } from 'lucide-react';
import api from '../../api/client';
import { useToast } from '../../context/ToastContext';
import { Badge, Button, Card, Input, LoadingRows, Modal, PageHeader, Select, StatCard, TableWrap } from '../../components/ui';
import { formatDateIST, formatINR } from '../../utils/format';

export default function SalaryCompensationPage() {
  const toast = useToast();
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [deptFilter, setDeptFilter] = useState('');
  const [selected, setSelected] = useState(null);
  const [exactId, setExactId] = useState('');
  const [exactResult, setExactResult] = useState(null);
  const [exactError, setExactError] = useState('');
  const [createOpen, setCreateOpen] = useState(false);
  const [form, setForm] = useState({
    employee_id: '',
    annual_ctc: '',
    effective_date: new Date().toISOString().slice(0, 10),
    other_allowance: '0',
    other_deduction: '0',
    bonus_eligible: false,
    bonus_type: 'AMOUNT',
    bonus_value: '',
  });

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const { data: res } = await api.get('/api/dashboard/manager/compensation');
      setData(res);
    } catch (e) {
      toast.error(e.friendlyMessage);
    } finally {
      setLoading(false);
    }
  }, [toast]);

  useEffect(() => { load(); }, [load]);

  const depts = useMemo(() => {
    if (!data?.employees) return [];
    return [...new Set(data.employees.map((e) => e.department_name))].sort();
  }, [data]);

  const filtered = useMemo(() => {
    if (!data?.employees) return [];
    return data.employees.filter((e) => {
      if (deptFilter && e.department_name !== deptFilter) return false;
      if (search.trim()) {
        const q = search.trim().toLowerCase();
        return e.full_name.toLowerCase().includes(q) || e.employee_id.toLowerCase().includes(q) || e.designation.toLowerCase().includes(q);
      }
      return true;
    });
  }, [data, search, deptFilter]);

  const deptSummary = useMemo(() => {
    if (!data?.employees) return [];
    const map = {};
    for (const e of data.employees) {
      const k = e.department_name;
      if (!map[k]) map[k] = { department: k, count: 0, annual: 0, monthly: 0 };
      map[k].count += 1;
      map[k].annual += e.annual_ctc || 0;
      map[k].monthly += e.monthly_gross || 0;
    }
    return Object.values(map).sort((a, b) => b.annual - a.annual);
  }, [data]);

  const handleSave = async (e) => {
    e.preventDefault();
    try {
      await api.post('/api/payroll/salary-structures', {
        employee_id: Number(form.employee_id),
        effective_date: form.effective_date,
        annual_ctc: Number(form.annual_ctc),
        other_allowance: Number(form.other_allowance || 0),
        other_deduction: Number(form.other_deduction || 0),
        bonus_eligible: form.bonus_eligible,
        bonus_type: form.bonus_eligible ? form.bonus_type : null,
        bonus_value: form.bonus_eligible && form.bonus_value ? Number(form.bonus_value) : null,
      });
      toast.success('Salary structure saved');
      setCreateOpen(false);
      setForm({ employee_id: '', annual_ctc: '', effective_date: new Date().toISOString().slice(0, 10), other_allowance: '0', other_deduction: '0' });
      load();
    } catch (err) {
      toast.error(err.friendlyMessage);
    }
  };

  const handleExactSearch = async (e) => {
    e.preventDefault();
    const code = exactId.trim();
    if (!code) return;
    setExactError('');
    setExactResult(null);
    try {
      const { data: res } = await api.get(`/api/payroll/employee-by-code/${encodeURIComponent(code)}`);
      setExactResult(res);
    } catch (err) {
      setExactError(err.friendlyMessage || `No employee found with exact Employee ID "${code}"`);
    }
  };

  if (loading) return <Card><LoadingRows count={6} /></Card>;
  const s = data?.summary || {};

  return (
    <div className="space-y-6">
      <PageHeader
        title="Salary & Compensation Management"
        subtitle="Admin-only company compensation structures, exact Employee ID lookup, and INR payroll summaries"
        actions={<Button onClick={() => setCreateOpen(true)}><Plus className="w-4 h-4" /> Set / Update Salary</Button>}
      />

      {/* Exact Employee ID Lookup */}
      <Card className="p-4 space-y-3">
        <form onSubmit={handleExactSearch} className="flex flex-wrap gap-2 items-end">
          <div className="flex-1 min-w-[240px]">
            <Input
              label="Search by Exact Employee ID"
              placeholder="e.g. RJ-EMP-1001 or RAJEVO-DEVOPS-0001"
              value={exactId}
              onChange={(e) => setExactId(e.target.value)}
            />
          </div>
          <Button type="submit"><Search className="w-4 h-4" /> Find Employee</Button>
          {(exactResult || exactError) && (
            <Button type="button" variant="secondary" onClick={() => { setExactId(''); setExactResult(null); setExactError(''); }}>Clear</Button>
          )}
        </form>
        {exactError && <p className="text-xs font-medium text-rose-600">{exactError}</p>}
        {exactResult && (
          <div className="p-4 rounded-xl bg-slate-50 border flex flex-wrap items-center justify-between gap-4 text-xs">
            <div className="flex items-center gap-3">
              {exactResult.employee.photo_url ? (
                <img src={exactResult.employee.photo_url} alt={exactResult.employee.full_name} className="w-12 h-12 rounded-full object-cover border" />
              ) : (
                <div className="w-12 h-12 rounded-full bg-brand-100 text-brand-700 font-bold text-base flex items-center justify-center">
                  {exactResult.employee.full_name[0]}
                </div>
              )}
              <div>
                <p className="font-bold text-sm text-slate-900">{exactResult.employee.full_name} <span className="font-mono text-brand-700">{exactResult.employee.employee_id}</span></p>
                <p className="text-slate-600">{exactResult.employee.department_name} • {exactResult.employee.designation} • <Badge>{exactResult.employee.employment_status}</Badge></p>
                <p className="text-slate-500 mt-0.5">
                  {exactResult.current_structure
                    ? `Current CTC: ${formatINR(exactResult.current_structure.annual_ctc)} (Effective ${formatDateIST(exactResult.current_structure.effective_date)}) • ${exactResult.history.length} version(s)`
                    : 'No salary structure configured yet'}
                </p>
              </div>
            </div>
            <Button size="sm" onClick={() => {
              const cs = exactResult.current_structure;
              setForm({
                employee_id: String(exactResult.employee.id),
                annual_ctc: cs ? String(cs.annual_ctc) : '',
                effective_date: new Date().toISOString().slice(0, 10),
                other_allowance: cs ? String(cs.other_allowance) : '0',
                other_deduction: cs ? String(cs.other_deduction) : '0',
                bonus_eligible: cs ? Boolean(cs.bonus_eligible) : false,
                bonus_type: cs?.bonus_type || 'AMOUNT',
                bonus_value: cs?.bonus_value != null ? String(cs.bonus_value) : '',
              });
              setCreateOpen(true);
            }}>
              <Eye className="w-3.5 h-3.5" /> View / Edit Salary
            </Button>
          </div>
        )}
      </Card>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard label="Employees Tracked" value={s.total_employees || 0} hint={`${s.configured_count || 0} configured`} icon={Users} color="blue" />
        <StatCard label="Total Annual CTC" value={formatINR(s.total_annual_ctc || 0)} icon={IndianRupee} color="indigo" />
        <StatCard label="Monthly Gross Payroll" value={formatINR(s.total_monthly_gross || 0)} icon={IndianRupee} color="emerald" />
        <StatCard label="Average Annual CTC" value={s.avg_annual_ctc != null ? formatINR(s.avg_annual_ctc) : 'Not configured'} icon={IndianRupee} color="amber" />
      </div>

      {/* Department-wise summary */}
      <Card>
        <div className="px-5 py-3.5 border-b border-slate-200"><h3 className="text-sm font-bold text-slate-900">Department-wise Compensation Summary</h3></div>
        <TableWrap>
          <table className="w-full text-left text-xs min-w-[540px]">
            <thead className="bg-slate-50 border-b text-[11px] font-bold uppercase text-slate-500">
              <tr><th className="px-4 py-2.5">Department</th><th className="px-4 py-2.5">Employees</th><th className="px-4 py-2.5">Annual CTC Total</th><th className="px-4 py-2.5">Monthly Gross Total</th></tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {deptSummary.map((d) => (
                <tr key={d.department}>
                  <td className="px-4 py-2.5 font-semibold text-slate-900">{d.department}</td>
                  <td className="px-4 py-2.5">{d.count}</td>
                  <td className="px-4 py-2.5 tabular-nums font-semibold">{formatINR(d.annual)}</td>
                  <td className="px-4 py-2.5 tabular-nums text-emerald-700 font-semibold">{formatINR(d.monthly)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </TableWrap>
      </Card>

      {/* Employee-wise table */}
      <Card>
        <div className="p-4 border-b border-slate-200 flex flex-col sm:flex-row gap-3">
          <div className="relative flex-1">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search Employee ID, name, or designation…" className="w-full rounded-xl border border-slate-300 pl-9 pr-3 py-2 text-xs" />
          </div>
          <select value={deptFilter} onChange={(e) => setDeptFilter(e.target.value)} className="rounded-xl border border-slate-300 px-3 py-2 text-xs bg-white">
            <option value="">All Departments</option>
            {depts.map((d) => <option key={d} value={d}>{d}</option>)}
          </select>
        </div>
        <TableWrap>
          <table className="w-full text-left text-xs min-w-[780px]">
            <thead className="bg-slate-50 border-b text-[11px] font-bold uppercase text-slate-500">
              <tr>
                <th className="px-4 py-3">Employee ID</th><th className="px-4 py-3">Employee</th><th className="px-4 py-3">Department</th>
                <th className="px-4 py-3">Annual CTC</th><th className="px-4 py-3">Monthly Gross</th><th className="px-4 py-3">Est. Take-Home</th>
                <th className="px-4 py-3">Status</th><th className="px-4 py-3 text-right">Details</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {filtered.map((row) => (
                <tr key={row.id} className="hover:bg-slate-50/70">
                  <td className="px-4 py-3 font-mono">{row.employee_id}</td>
                  <td className="px-4 py-3"><b>{row.full_name}</b><br /><span className="text-slate-500">{row.designation}</span></td>
                  <td className="px-4 py-3">{row.department_name}</td>
                  <td className="px-4 py-3 tabular-nums font-semibold">{row.annual_ctc != null ? formatINR(row.annual_ctc) : <span className="text-slate-400 font-normal">Not configured</span>}</td>
                  <td className="px-4 py-3 tabular-nums">{row.monthly_gross != null ? formatINR(row.monthly_gross) : <span className="text-slate-400">Not configured</span>}</td>
                  <td className="px-4 py-3 tabular-nums text-emerald-700 font-semibold">{row.estimated_take_home != null ? formatINR(row.estimated_take_home) : <span className="text-slate-400 font-normal">Not configured</span>}</td>
                  <td className="px-4 py-3"><Badge variant={row.compensation_status === 'CONFIGURED' ? 'success' : 'neutral'}>{row.compensation_status}</Badge></td>
                  <td className="px-4 py-3 text-right"><button onClick={() => setSelected(row)} className="text-brand-600 font-semibold hover:underline inline-flex items-center gap-1"><Eye className="w-3.5 h-3.5" /> View</button></td>
                </tr>
              ))}
            </tbody>
          </table>
        </TableWrap>
      </Card>

      <Modal open={!!selected} onClose={() => setSelected(null)} title={selected ? `Salary Structure — ${selected.full_name} (${selected.employee_id})` : ''}>
        {selected && (
          <div className="space-y-4 text-xs">
            <div className="grid grid-cols-2 gap-3 bg-slate-50 p-4 rounded-xl border border-slate-200">
              <div><span className="text-slate-500 block">Annual CTC</span><b className="text-sm">{selected.annual_ctc != null ? formatINR(selected.annual_ctc) : 'Not configured'}</b></div>
              <div><span className="text-slate-500 block">Monthly Gross</span><b className="text-sm">{selected.monthly_gross != null ? formatINR(selected.monthly_gross) : 'Not configured'}</b></div>
              <div><span className="text-slate-500 block">Effective Date</span><b>{selected.effective_date ? formatDateIST(selected.effective_date) : 'Not configured'}</b></div>
              <div><span className="text-slate-500 block">Estimated Take-Home</span><b className="text-sm text-emerald-700">{selected.estimated_take_home != null ? formatINR(selected.estimated_take_home) : 'Not configured'}</b></div>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div className="p-3 rounded-xl border border-slate-200 space-y-1.5">
                <p className="font-bold uppercase text-[10px] text-slate-500">Monthly Earnings</p>
                <div className="flex justify-between"><span>Basic</span><b>{selected.basic_monthly != null ? formatINR(selected.basic_monthly) : '—'}</b></div>
                <div className="flex justify-between"><span>HRA</span><b>{selected.hra_monthly != null ? formatINR(selected.hra_monthly) : '—'}</b></div>
                <div className="flex justify-between"><span>Allowances</span><b>{selected.allowances_monthly != null ? formatINR(selected.allowances_monthly) : '—'}</b></div>
              </div>
              <div className="p-3 rounded-xl border border-slate-200 space-y-1.5">
                <p className="font-bold uppercase text-[10px] text-slate-500">Deductions & Employer PF</p>
                <div className="flex justify-between"><span>PF Deduction</span><b>{selected.pf_deduction != null ? formatINR(selected.pf_deduction) : '—'}</b></div>
                <div className="flex justify-between"><span>Professional Tax</span><b>{selected.professional_tax != null ? formatINR(selected.professional_tax) : '—'}</b></div>
                <div className="flex justify-between"><span>Employer Contribution</span><b>{selected.employer_contributions != null ? formatINR(selected.employer_contributions) : '—'}</b></div>
              </div>
            </div>
            <p className="text-[11px] text-slate-500">CTC, Monthly Gross, and Take-Home are tracked separately from stored structure records.</p>
          </div>
        )}
      </Modal>

      <Modal open={createOpen} onClose={() => setCreateOpen(false)} title="Create / Update Salary Structure">
        <form onSubmit={handleSave} className="space-y-4">
          <Select label="Employee *" required value={form.employee_id} onChange={(e) => setForm({ ...form, employee_id: e.target.value })}>
            <option value="">Select employee</option>
            {(data?.employees || []).map((e) => <option key={e.id} value={e.id}>{e.full_name} ({e.employee_id})</option>)}
          </Select>
          <div className="grid grid-cols-2 gap-3">
            <Input label="Annual CTC (INR) *" type="number" min={1} required value={form.annual_ctc} onChange={(e) => setForm({ ...form, annual_ctc: e.target.value })} />
            <Input label="Effective Date *" type="date" required value={form.effective_date} onChange={(e) => setForm({ ...form, effective_date: e.target.value })} />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <Input label="Other Allowance / month" type="number" value={form.other_allowance} onChange={(e) => setForm({ ...form, other_allowance: e.target.value })} />
            <Input label="Other Deduction / month" type="number" value={form.other_deduction} onChange={(e) => setForm({ ...form, other_deduction: e.target.value })} />
          </div>
          <div className="rounded-xl bg-slate-50 border border-slate-200 p-3 space-y-3">
            <label className="inline-flex items-center gap-2 text-xs font-semibold text-slate-700 cursor-pointer">
              <input type="checkbox" checked={form.bonus_eligible} onChange={(e) => setForm({ ...form, bonus_eligible: e.target.checked })} />
              Bonus Eligible
            </label>
            {form.bonus_eligible && (
              <div className="grid grid-cols-2 gap-3">
                <Select label="Bonus Type" value={form.bonus_type} onChange={(e) => setForm({ ...form, bonus_type: e.target.value })}>
                  <option value="AMOUNT">Fixed Amount (INR)</option>
                  <option value="PERCENTAGE">Percentage of CTC (%)</option>
                </Select>
                <Input label="Bonus Value" type="number" step="0.01" value={form.bonus_value} onChange={(e) => setForm({ ...form, bonus_value: e.target.value })} />
              </div>
            )}
          </div>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="secondary" onClick={() => setCreateOpen(false)}>Cancel</Button>
            <Button type="submit">Save Structure</Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
