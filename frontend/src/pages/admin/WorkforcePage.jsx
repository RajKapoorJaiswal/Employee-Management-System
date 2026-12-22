import { useCallback, useEffect, useState } from 'react';
import {
  Plus, Search, Download, Eye, Pencil, Camera, IndianRupee, Layers, RotateCcw,
} from 'lucide-react';
import api from '../../api/client';
import { useToast } from '../../context/ToastContext';
import {
  Badge, Button, Card, EmptyState, Input, LoadingRows, Modal, PageHeader, Select, StatCard, TableWrap, Textarea,
} from '../../components/ui';
import { formatDateIST, formatINR } from '../../utils/format';

const show = (v) => (v !== null && v !== undefined && String(v).trim() !== '' ? v : 'Not provided');

const STATUS_BADGE = {
  PAID: 'success',
  PARTIALLY_PAID: 'info',
  OVERDUE: 'danger',
  DUE_SOON: 'warning',
  PENDING: 'default',
};

const BLANK_WORKER = {
  category_id: '', full_name: '', gender: '', date_of_birth: '', marital_status: '', nationality: 'Indian',
  personal_email: '', official_email: '', phone: '', alt_phone: '',
  emergency_contact_name: '', emergency_contact_relationship: '', emergency_contact_phone: '',
  job_title: '', joining_date: new Date().toISOString().slice(0, 10), exit_date: '',
  employment_type: 'FULL_TIME', work_location: 'Bengaluru, Karnataka, India',
  work_schedule: '', reporting_contact: '', is_active: true, notes: '',
  monthly_agreed_amount: '', payment_frequency: 'MONTHLY', payment_due_day: '5',
  payment_start_date: new Date().toISOString().slice(0, 10), payment_method: 'CASH',
  payment_reference_details: '', term_effective_date: new Date().toISOString().slice(0, 10),
  term_change_reason: '',
};

const BLANK_CAT = {
  code: '', name: '', description: '', default_monthly_payment: '', payment_frequency: 'MONTHLY', is_active: true,
};

export default function WorkforcePage({ defaultTab = 'dashboard' }) {
  const toast = useToast();
  const [tab, setTab] = useState(defaultTab);
  const [monthStr, setMonthStr] = useState(new Date().toISOString().slice(0, 7));
  const [year, month] = monthStr.split('-').map(Number);

  const [dash, setDash] = useState(null);
  const [categories, setCategories] = useState([]);
  const [workers, setWorkers] = useState([]);
  const [obligations, setObligations] = useState([]);
  const [payments, setPayments] = useState([]);
  const [loading, setLoading] = useState(true);

  const [search, setSearch] = useState('');
  const [catFilter, setCatFilter] = useState('');
  const [statusFilter, setStatusFilter] = useState('');

  const [workerOpen, setWorkerOpen] = useState(false);
  const [editingWorkerId, setEditingWorkerId] = useState(null);
  const [workerForm, setWorkerForm] = useState(BLANK_WORKER);

  const [detailData, setDetailData] = useState(null);

  const [catOpen, setCatOpen] = useState(false);
  const [editingCatId, setEditingCatId] = useState(null);
  const [catForm, setCatForm] = useState(BLANK_CAT);

  const [payOb, setPayOb] = useState(null);
  const [payForm, setPayForm] = useState({
    amount_paid: '', payment_date: new Date().toISOString().slice(0, 10),
    payment_method: 'CASH', reference_number: '', remarks: '',
  });

  const [adjOb, setAdjOb] = useState(null);
  const [adjForm, setAdjForm] = useState({ adjusted_amount: '', adjustment_reason: '' });

  useEffect(() => { setTab(defaultTab); }, [defaultTab]);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [dRes, cRes, wRes, oRes, pRes] = await Promise.all([
        api.get('/api/workforce/dashboard', { params: { year, month } }),
        api.get('/api/workforce/categories'),
        api.get('/api/workforce/workers', { params: { search: search || undefined, category_id: catFilter || undefined } }),
        api.get('/api/workforce/obligations', { params: { year, month, category_id: catFilter || undefined, status: statusFilter || undefined, search: search || undefined } }),
        api.get('/api/workforce/payments'),
      ]);
      setDash(dRes.data);
      setCategories(cRes.data);
      setWorkers(wRes.data);
      setObligations(oRes.data);
      setPayments(pRes.data);
    } catch (e) {
      toast.error(e.friendlyMessage);
    } finally {
      setLoading(false);
    }
  }, [year, month, search, catFilter, statusFilter, toast]);

  useEffect(() => { load(); }, [load]);

  const openWorkerDetail = async (id) => {
    try {
      const { data } = await api.get(`/api/workforce/workers/${id}`);
      setDetailData(data);
    } catch (e) { toast.error(e.friendlyMessage); }
  };

  const openEditWorker = (w) => {
    setEditingWorkerId(w.id);
    setWorkerForm({
      ...BLANK_WORKER,
      ...w,
      category_id: String(w.category_id),
      date_of_birth: w.date_of_birth || '',
      exit_date: w.exit_date || '',
      monthly_agreed_amount: String(w.monthly_agreed_amount ?? ''),
      payment_due_day: String(w.payment_due_day ?? 5),
      term_effective_date: new Date().toISOString().slice(0, 10),
      term_change_reason: '',
    });
    setWorkerOpen(true);
  };

  const handleSaveWorker = async (e) => {
    e.preventDefault();
    const payload = {
      ...workerForm,
      category_id: Number(workerForm.category_id),
      monthly_agreed_amount: Number(workerForm.monthly_agreed_amount),
      payment_due_day: Number(workerForm.payment_due_day),
      date_of_birth: workerForm.date_of_birth || null,
      exit_date: workerForm.exit_date || null,
      personal_email: workerForm.personal_email || null,
      official_email: workerForm.official_email || null,
      term_effective_date: workerForm.term_effective_date || null,
      term_change_reason: workerForm.term_change_reason || null,
    };
    try {
      if (editingWorkerId) {
        await api.put(`/api/workforce/workers/${editingWorkerId}`, payload);
        toast.success('Worker profile updated');
      } else {
        const { data } = await api.post('/api/workforce/workers', payload);
        toast.success(`Worker ${data.worker_id} added`);
      }
      setWorkerOpen(false);
      setEditingWorkerId(null);
      load();
      if (detailData?.worker?.id === editingWorkerId) openWorkerDetail(editingWorkerId);
    } catch (err) { toast.error(err.friendlyMessage); }
  };

  const handleWorkerPhoto = async (workerPk, file) => {
    if (!file) return;
    const fd = new FormData();
    fd.append('file', file);
    try {
      await api.post(`/api/workforce/workers/${workerPk}/photo`, fd, { headers: { 'Content-Type': 'multipart/form-data' } });
      toast.success('Worker photo updated');
      load();
      openWorkerDetail(workerPk);
    } catch (err) { toast.error(err.friendlyMessage); }
  };

  const handleSaveCat = async (e) => {
    e.preventDefault();
    const payload = {
      ...catForm,
      default_monthly_payment: catForm.default_monthly_payment ? Number(catForm.default_monthly_payment) : null,
    };
    try {
      if (editingCatId) {
        await api.put(`/api/workforce/categories/${editingCatId}`, payload);
        toast.success('Category updated');
      } else {
        await api.post('/api/workforce/categories', payload);
        toast.success('Category created');
      }
      setCatOpen(false);
      setEditingCatId(null);
      load();
    } catch (err) { toast.error(err.friendlyMessage); }
  };

  const handleRecordPayment = async (e) => {
    e.preventDefault();
    try {
      const { data } = await api.post(`/api/workforce/obligations/${payOb.id}/payments`, {
        amount_paid: Number(payForm.amount_paid),
        payment_date: payForm.payment_date,
        payment_method: payForm.payment_method,
        reference_number: payForm.reference_number || null,
        remarks: payForm.remarks || null,
      });
      toast.success(`Payment ${data.payment_code} recorded (${data.obligation_status})`);
      setPayOb(null);
      load();
    } catch (err) { toast.error(err.friendlyMessage); }
  };

  const handleAdjust = async (e) => {
    e.preventDefault();
    try {
      await api.put(`/api/workforce/obligations/${adjOb.id}/adjust`, {
        adjusted_amount: Number(adjForm.adjusted_amount),
        adjustment_reason: adjForm.adjustment_reason,
      });
      toast.success('Monthly amount adjusted');
      setAdjOb(null);
      load();
    } catch (err) { toast.error(err.friendlyMessage); }
  };

  const handleReverse = async (p) => {
    const reason = window.prompt(`Enter reason to reverse payment ${p.payment_code} (${formatINR(p.amount_paid)}):`);
    if (!reason || reason.trim().length < 2) return;
    try {
      const { data } = await api.post(`/api/workforce/payments/${p.id}/reverse`, { reason: reason.trim() });
      toast.success(data.message);
      load();
    } catch (err) { toast.error(err.friendlyMessage); }
  };

  const handleExportCsv = async () => {
    try {
      const res = await api.get('/api/workforce/reports/export-csv', { params: { year, month }, responseType: 'blob' });
      const url = window.URL.createObjectURL(new Blob([res.data]));
      const a = document.createElement('a');
      a.href = url;
      a.download = `workforce_payments_${year}_${String(month).padStart(2, '0')}.csv`;
      document.body.appendChild(a);
      a.click();
      a.remove();
    } catch (err) { toast.error(err.friendlyMessage); }
  };

  return (
    <div className="space-y-5">
      <PageHeader
        title="Non-Department Workforce"
        subtitle="Admin-Only • Cleaning, Cooking, Housekeeping, Security, Drivers & Support Staff (Separate from Regular Payroll)"
        actions={
          <>
            <input type="month" value={monthStr} onChange={(e) => setMonthStr(e.target.value)} className="rounded-xl border border-slate-300 px-3 py-2 text-xs bg-white" />
            <Button variant="secondary" onClick={handleExportCsv}><Download className="w-4 h-4" /> Export CSV</Button>
            <Button onClick={() => { setEditingWorkerId(null); setWorkerForm({ ...BLANK_WORKER, category_id: categories[0] ? String(categories[0].id) : '' }); setWorkerOpen(true); }}><Plus className="w-4 h-4" /> Add Worker</Button>
          </>
        }
      />

      <div className="flex flex-wrap gap-2">
        {[
          ['dashboard', 'Dashboard'],
          ['workers', 'All Workers'],
          ['categories', 'Categories'],
          ['payments', 'Monthly Payments'],
          ['history', 'Payment History'],
        ].map(([id, label]) => (
          <button key={id} onClick={() => setTab(id)} className={`px-4 py-2 rounded-xl text-xs font-semibold border transition ${tab === id ? 'bg-brand-600 text-white border-brand-600' : 'bg-white text-slate-600 border-slate-200 hover:bg-slate-50'}`}>
            {label}
          </button>
        ))}
      </div>

      {loading ? <Card><LoadingRows /></Card> : tab === 'dashboard' && dash ? (
        <div className="space-y-5">
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            <StatCard label="Total Workers" value={dash.stats.total_workers} color="slate" />
            <StatCard label="Active Workers" value={dash.stats.active_workers} color="emerald" />
            <StatCard label="Inactive Workers" value={dash.stats.inactive_workers} color="amber" />
            <StatCard label="Monthly Commitment" value={formatINR(dash.stats.monthly_commitment)} color="blue" />
            <StatCard label="Paid This Month" value={formatINR(dash.stats.paid_this_month)} color="emerald" />
            <StatCard label="Pending This Month" value={formatINR(dash.stats.pending_this_month)} color="indigo" />
            <StatCard label="Overdue Payments" value={dash.stats.overdue_payments} color="rose" />
            <StatCard label="Due Soon (≤5d)" value={dash.stats.due_soon_count} color="amber" />
          </div>
          <Card className="p-5">
            <h3 className="text-sm font-bold text-slate-900 mb-3">Category-wise Summary — {dash.period.label}</h3>
            {dash.category_summary.length === 0 ? <EmptyState title="No monthly obligations yet" subtitle="Add active support workers to generate monthly payment obligations automatically." /> : (
              <TableWrap>
                <table className="w-full text-left text-xs">
                  <thead className="bg-slate-50 border-b text-[11px] uppercase text-slate-500">
                    <tr><th className="px-4 py-2.5">Category</th><th className="px-4 py-2.5">Workers</th><th className="px-4 py-2.5 text-right">Due</th><th className="px-4 py-2.5 text-right">Paid</th><th className="px-4 py-2.5 text-right">Pending</th></tr>
                  </thead>
                  <tbody className="divide-y">
                    {dash.category_summary.map((c) => (
                      <tr key={c.category}>
                        <td className="px-4 py-2.5 font-semibold">{c.category}</td>
                        <td className="px-4 py-2.5">{c.workers}</td>
                        <td className="px-4 py-2.5 text-right">{formatINR(c.due)}</td>
                        <td className="px-4 py-2.5 text-right text-emerald-700 font-semibold">{formatINR(c.paid)}</td>
                        <td className="px-4 py-2.5 text-right text-rose-600 font-semibold">{formatINR(c.pending)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </TableWrap>
            )}
          </Card>
        </div>
      ) : tab === 'workers' ? (
        <Card>
          <div className="p-4 border-b flex flex-wrap gap-3">
            <div className="relative flex-1 min-w-[200px]">
              <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
              <input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search worker ID, name, job title, phone..." className="w-full pl-9 pr-3 py-2 rounded-xl border border-slate-300 text-xs" />
            </div>
            <select value={catFilter} onChange={(e) => setCatFilter(e.target.value)} className="rounded-xl border border-slate-300 px-3 py-2 text-xs bg-white">
              <option value="">All Categories</option>
              {categories.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
            </select>
          </div>
          {workers.length === 0 ? <EmptyState title="No support workers added yet" /> : (
            <TableWrap>
              <table className="w-full text-left text-xs min-w-[780px]">
                <thead className="bg-slate-50 border-b text-[11px] uppercase text-slate-500">
                  <tr><th className="px-4 py-3">Worker</th><th className="px-4 py-3">ID</th><th className="px-4 py-3">Category</th><th className="px-4 py-3">Monthly Amount</th><th className="px-4 py-3">Due Day</th><th className="px-4 py-3">Status</th><th className="px-4 py-3 text-right">Actions</th></tr>
                </thead>
                <tbody className="divide-y">
                  {workers.map((w) => (
                    <tr key={w.id}>
                      <td className="px-4 py-3 flex items-center gap-2.5">
                        {w.photo_url ? <img src={w.photo_url} alt={w.full_name} className="w-8 h-8 rounded-full object-cover border" /> : <div className="w-8 h-8 rounded-full bg-brand-50 text-brand-700 font-bold flex items-center justify-center">{w.full_name[0]}</div>}
                        <div><b>{w.full_name}</b><div className="text-slate-500">{w.job_title}</div></div>
                      </td>
                      <td className="px-4 py-3 font-mono font-bold text-brand-600"><button onClick={() => openWorkerDetail(w.id)} className="hover:underline">{w.worker_id}</button></td>
                      <td className="px-4 py-3">{w.category_name}</td>
                      <td className="px-4 py-3 font-semibold">{formatINR(w.monthly_agreed_amount)}</td>
                      <td className="px-4 py-3">Day {w.payment_due_day}</td>
                      <td className="px-4 py-3"><Badge variant={w.is_active ? 'success' : 'default'}>{w.is_active ? 'ACTIVE' : 'INACTIVE'}</Badge></td>
                      <td className="px-4 py-3 text-right space-x-2.5">
                        <button onClick={() => openWorkerDetail(w.id)} className="text-brand-600 font-semibold hover:underline inline-flex items-center gap-1"><Eye className="w-3.5 h-3.5" /> View</button>
                        <button onClick={() => openEditWorker(w)} className="text-slate-700 font-semibold hover:underline inline-flex items-center gap-1"><Pencil className="w-3.5 h-3.5" /> Edit</button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </TableWrap>
          )}
        </Card>
      ) : tab === 'categories' ? (
        <div className="space-y-4">
          <div className="flex justify-end">
            <Button onClick={() => { setEditingCatId(null); setCatForm(BLANK_CAT); setCatOpen(true); }}><Layers className="w-4 h-4" /> New Category</Button>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
            {categories.map((c) => (
              <Card key={c.id} className="p-5 space-y-2 text-xs">
                <div className="flex justify-between items-start">
                  <div><span className="font-mono text-slate-400">{c.code}</span><h3 className="text-sm font-bold text-slate-900">{c.name}</h3></div>
                  <Badge variant={c.is_active ? 'success' : 'default'}>{c.is_active ? 'ACTIVE' : 'INACTIVE'}</Badge>
                </div>
                <p className="text-slate-500">{c.description || 'Support category'}</p>
                <div className="pt-2 border-t flex justify-between items-center text-slate-600">
                  <span>{c.workers_count} worker(s) • {c.payment_frequency}</span>
                  <button onClick={() => { setEditingCatId(c.id); setCatForm({ code: c.code, name: c.name, description: c.description || '', default_monthly_payment: c.default_monthly_payment != null ? String(c.default_monthly_payment) : '', payment_frequency: c.payment_frequency, is_active: c.is_active }); setCatOpen(true); }} className="text-brand-600 font-semibold hover:underline">Edit</button>
                </div>
              </Card>
            ))}
          </div>
        </div>
      ) : tab === 'payments' ? (
        <Card>
          <div className="p-4 border-b flex flex-wrap gap-3">
            <select value={catFilter} onChange={(e) => setCatFilter(e.target.value)} className="rounded-xl border border-slate-300 px-3 py-2 text-xs bg-white">
              <option value="">All Categories</option>
              {categories.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
            </select>
            <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className="rounded-xl border border-slate-300 px-3 py-2 text-xs bg-white">
              <option value="">All Statuses</option>
              <option value="PAID">Paid</option><option value="PARTIALLY_PAID">Partially Paid</option>
              <option value="PENDING">Pending</option><option value="DUE_SOON">Due Soon</option><option value="OVERDUE">Overdue</option>
            </select>
          </div>
          {obligations.length === 0 ? <EmptyState title="No monthly obligations for this period" /> : (
            <TableWrap>
              <table className="w-full text-left text-xs min-w-[820px]">
                <thead className="bg-slate-50 border-b text-[11px] uppercase text-slate-500">
                  <tr><th className="px-4 py-3">Worker</th><th className="px-4 py-3">Category</th><th className="px-4 py-3">Due Date</th><th className="px-4 py-3 text-right">Amount Due</th><th className="px-4 py-3 text-right">Paid</th><th className="px-4 py-3 text-right">Pending</th><th className="px-4 py-3">Status</th><th className="px-4 py-3 text-right">Actions</th></tr>
                </thead>
                <tbody className="divide-y">
                  {obligations.map((o) => (
                    <tr key={o.id}>
                      <td className="px-4 py-3"><b>{o.worker_name}</b> <span className="font-mono text-slate-400">{o.worker_id}</span></td>
                      <td className="px-4 py-3">{o.category_name}</td>
                      <td className="px-4 py-3">{formatDateIST(o.due_date)}</td>
                      <td className="px-4 py-3 text-right font-semibold">{formatINR(o.effective_amount)}{o.adjusted_amount != null && <span className="block text-[10px] text-amber-700">Adjusted</span>}</td>
                      <td className="px-4 py-3 text-right text-emerald-700 font-semibold">{formatINR(o.amount_paid)}</td>
                      <td className="px-4 py-3 text-right text-rose-600 font-semibold">{formatINR(o.pending)}</td>
                      <td className="px-4 py-3"><Badge variant={STATUS_BADGE[o.status] || 'default'}>{o.status}</Badge></td>
                      <td className="px-4 py-3 text-right space-x-2 whitespace-nowrap">
                        <button onClick={() => { setAdjOb(o); setAdjForm({ adjusted_amount: String(o.effective_amount), adjustment_reason: o.adjustment_reason || '' }); }} className="text-slate-600 font-semibold hover:underline">Adjust</button>
                        {o.pending > 0 && (
                          <Button size="sm" onClick={() => { setPayOb(o); setPayForm({ amount_paid: String(o.pending), payment_date: new Date().toISOString().slice(0, 10), payment_method: o.payment_method || 'CASH', reference_number: '', remarks: '' }); }}>
                            <IndianRupee className="w-3 h-3" /> Record Payment
                          </Button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </TableWrap>
          )}
        </Card>
      ) : (
        <Card>
          {payments.length === 0 ? <EmptyState title="No payment records yet" /> : (
            <TableWrap>
              <table className="w-full text-left text-xs min-w-[820px]">
                <thead className="bg-slate-50 border-b text-[11px] uppercase text-slate-500">
                  <tr><th className="px-4 py-3">Payment ID</th><th className="px-4 py-3">Worker</th><th className="px-4 py-3">Period</th><th className="px-4 py-3">Date</th><th className="px-4 py-3">Method</th><th className="px-4 py-3 text-right">Amount</th><th className="px-4 py-3">Remarks</th><th className="px-4 py-3 text-right">Action</th></tr>
                </thead>
                <tbody className="divide-y">
                  {payments.map((p) => (
                    <tr key={p.id} className={p.is_reversal ? 'bg-rose-50/40' : ''}>
                      <td className="px-4 py-3 font-mono font-semibold">{p.payment_code}</td>
                      <td className="px-4 py-3"><b>{p.worker_name_snapshot}</b> <span className="text-slate-400">{p.worker_code_snapshot}</span></td>
                      <td className="px-4 py-3">{p.period_label}</td>
                      <td className="px-4 py-3">{formatDateIST(p.payment_date)}</td>
                      <td className="px-4 py-3">{p.payment_method}</td>
                      <td className={`px-4 py-3 text-right font-bold ${p.is_reversal ? 'text-rose-600' : 'text-emerald-700'}`}>{formatINR(p.amount_paid)}</td>
                      <td className="px-4 py-3 text-slate-500">{p.remarks || p.reference_number || '—'}</td>
                      <td className="px-4 py-3 text-right">
                        {!p.is_reversal && (
                          <button onClick={() => handleReverse(p)} className="text-rose-600 font-semibold hover:underline inline-flex items-center gap-1"><RotateCcw className="w-3 h-3" /> Reverse</button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </TableWrap>
          )}
        </Card>
      )}

      {/* Add / Edit Worker Modal */}
      <Modal open={workerOpen} onClose={() => setWorkerOpen(false)} title={editingWorkerId ? 'Edit Support Worker' : 'Add Non-Department Worker'} maxWidth="max-w-3xl">
        <form onSubmit={handleSaveWorker} className="space-y-4 text-xs">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <Input label="Full Name *" required value={workerForm.full_name} onChange={(e) => setWorkerForm({ ...workerForm, full_name: e.target.value })} />
            <Select label="Workforce Category *" required value={workerForm.category_id} onChange={(e) => {
              const cid = e.target.value;
              const cat = categories.find((c) => String(c.id) === cid);
              setWorkerForm({
                ...workerForm,
                category_id: cid,
                monthly_agreed_amount: workerForm.monthly_agreed_amount || (cat?.default_monthly_payment != null ? String(cat.default_monthly_payment) : ''),
              });
            }}>
              <option value="">Select category</option>
              {categories.filter((c) => c.is_active || String(c.id) === workerForm.category_id).map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
            </Select>
            <Input label="Job Title / Role *" required value={workerForm.job_title} onChange={(e) => setWorkerForm({ ...workerForm, job_title: e.target.value })} />
            <Input label="Joining Date *" type="date" required value={workerForm.joining_date} onChange={(e) => setWorkerForm({ ...workerForm, joining_date: e.target.value })} />
            <Input label="Phone Number" value={workerForm.phone} onChange={(e) => setWorkerForm({ ...workerForm, phone: e.target.value })} />
            <Input label="Alternate Phone" value={workerForm.alt_phone} onChange={(e) => setWorkerForm({ ...workerForm, alt_phone: e.target.value })} />
            <Select label="Gender" value={workerForm.gender} onChange={(e) => setWorkerForm({ ...workerForm, gender: e.target.value })}>
              <option value="">Not specified</option><option value="Male">Male</option><option value="Female">Female</option><option value="Other">Other</option>
            </Select>
            <Input label="Date of Birth" type="date" value={workerForm.date_of_birth} onChange={(e) => setWorkerForm({ ...workerForm, date_of_birth: e.target.value })} />
            <Input label="Monthly Agreed Payment (₹) *" type="number" step="0.01" min="0" required value={workerForm.monthly_agreed_amount} onChange={(e) => setWorkerForm({ ...workerForm, monthly_agreed_amount: e.target.value })} />
            <Input label="Payment Due Day (1-28) *" type="number" min="1" max="28" required value={workerForm.payment_due_day} onChange={(e) => setWorkerForm({ ...workerForm, payment_due_day: e.target.value })} />
            <Select label="Payment Method" value={workerForm.payment_method} onChange={(e) => setWorkerForm({ ...workerForm, payment_method: e.target.value })}>
              <option value="CASH">Cash</option><option value="BANK_TRANSFER">Bank Transfer</option><option value="UPI">UPI</option><option value="OTHER">Other</option>
            </Select>
            <Select label="Payment Frequency" value={workerForm.payment_frequency} onChange={(e) => setWorkerForm({ ...workerForm, payment_frequency: e.target.value })}>
              <option value="MONTHLY">Monthly</option><option value="WEEKLY">Weekly</option><option value="DAILY">Daily</option><option value="OTHER">Other</option>
            </Select>
            <Input label="Emergency Contact Name" value={workerForm.emergency_contact_name} onChange={(e) => setWorkerForm({ ...workerForm, emergency_contact_name: e.target.value })} />
            <Input label="Emergency Contact Phone" value={workerForm.emergency_contact_phone} onChange={(e) => setWorkerForm({ ...workerForm, emergency_contact_phone: e.target.value })} />
            <Input label="Work Schedule" value={workerForm.work_schedule} onChange={(e) => setWorkerForm({ ...workerForm, work_schedule: e.target.value })} />
            <Input label="Reporting Contact" value={workerForm.reporting_contact} onChange={(e) => setWorkerForm({ ...workerForm, reporting_contact: e.target.value })} />
          </div>
          {editingWorkerId && (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 p-3 rounded-xl bg-amber-50 border border-amber-200">
              <Input label="Term Effective Date" type="date" value={workerForm.term_effective_date} onChange={(e) => setWorkerForm({ ...workerForm, term_effective_date: e.target.value })} />
              <Input label="Reason for Term Change" value={workerForm.term_change_reason} onChange={(e) => setWorkerForm({ ...workerForm, term_change_reason: e.target.value })} />
            </div>
          )}
          <Textarea label="Notes" value={workerForm.notes} onChange={(e) => setWorkerForm({ ...workerForm, notes: e.target.value })} />
          <div className="flex justify-end gap-2">
            <Button type="button" variant="secondary" onClick={() => setWorkerOpen(false)}>Cancel</Button>
            <Button type="submit">{editingWorkerId ? 'Save Changes' : 'Add Worker'}</Button>
          </div>
        </form>
      </Modal>

      {/* Worker Profile Modal */}
      <Modal open={!!detailData} onClose={() => setDetailData(null)} title={detailData ? `${detailData.worker.full_name} (${detailData.worker.worker_id})` : ''} maxWidth="max-w-3xl">
        {detailData && (
          <div className="space-y-4 text-xs">
            <div className="flex flex-wrap items-center gap-4 p-4 rounded-xl bg-slate-50 border">
              {detailData.worker.photo_url ? <img src={detailData.worker.photo_url} alt={detailData.worker.full_name} className="w-16 h-16 rounded-full object-cover border" /> : <div className="w-16 h-16 rounded-full bg-brand-100 text-brand-700 font-bold text-xl flex items-center justify-center">{detailData.worker.full_name[0]}</div>}
              <div className="flex-1">
                <h4 className="font-bold text-base">{detailData.worker.full_name}</h4>
                <p className="text-brand-700 font-mono font-semibold">{detailData.worker.worker_id} • {detailData.worker.category_name}</p>
                <p className="text-slate-600">{detailData.worker.job_title} • Joined {formatDateIST(detailData.worker.joining_date)}</p>
              </div>
              <label className="cursor-pointer inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl border bg-white font-semibold hover:bg-slate-50">
                <Camera className="w-3.5 h-3.5" /> Photo
                <input type="file" accept="image/jpeg,image/png,image/webp" className="hidden" onChange={(e) => handleWorkerPhoto(detailData.worker.id, e.target.files?.[0])} />
              </label>
            </div>
            <div className="grid grid-cols-3 gap-3 text-center">
              <div className="p-3 rounded-xl bg-slate-50"><b className="block text-sm">{formatINR(detailData.totals.total_due)}</b><span className="text-slate-500">Total Due</span></div>
              <div className="p-3 rounded-xl bg-emerald-50"><b className="block text-sm text-emerald-800">{formatINR(detailData.totals.total_paid)}</b><span className="text-emerald-700">Total Paid</span></div>
              <div className="p-3 rounded-xl bg-rose-50"><b className="block text-sm text-rose-800">{formatINR(detailData.totals.outstanding)}</b><span className="text-rose-700">Outstanding</span></div>
            </div>
            <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 p-4 rounded-xl border">
              <div><span className="text-slate-400">Phone</span><p className="font-semibold">{show(detailData.worker.phone)}</p></div>
              <div><span className="text-slate-400">Gender / Age</span><p className="font-semibold">{show(detailData.worker.gender)} {detailData.worker.age != null ? `• ${detailData.worker.age} yrs` : ''}</p></div>
              <div><span className="text-slate-400">Emergency Contact</span><p className="font-semibold">{show(detailData.worker.emergency_contact_name)} {detailData.worker.emergency_contact_phone ? `(${detailData.worker.emergency_contact_phone})` : ''}</p></div>
              <div><span className="text-slate-400">Agreed Monthly</span><p className="font-semibold">{formatINR(detailData.worker.monthly_agreed_amount)}</p></div>
              <div><span className="text-slate-400">Due Day / Method</span><p className="font-semibold">Day {detailData.worker.payment_due_day} • {detailData.worker.payment_method}</p></div>
              <div><span className="text-slate-400">Schedule</span><p className="font-semibold">{show(detailData.worker.work_schedule)}</p></div>
            </div>
            <div className="border rounded-xl p-3 space-y-1">
              <p className="font-bold">Payment Term History</p>
              {detailData.terms_history.map((t) => (
                <div key={t.id} className="flex justify-between border-t py-1">
                  <span>{formatDateIST(t.effective_date)}: {t.previous_amount != null ? `${formatINR(t.previous_amount)} → ` : ''}<b>{formatINR(t.new_amount)}</b> ({t.reason || '—'})</span>
                  <span>{t.payment_method}</span>
                </div>
              ))}
            </div>
          </div>
        )}
      </Modal>

      {/* Category Modal */}
      <Modal open={catOpen} onClose={() => setCatOpen(false)} title={editingCatId ? 'Edit Workforce Category' : 'New Workforce Category'}>
        <form onSubmit={handleSaveCat} className="space-y-4 text-xs">
          <Input label="Category Code *" required value={catForm.code} onChange={(e) => setCatForm({ ...catForm, code: e.target.value })} />
          <Input label="Category Name *" required value={catForm.name} onChange={(e) => setCatForm({ ...catForm, name: e.target.value })} />
          <Input label="Default Monthly Payment (₹)" type="number" min="0" value={catForm.default_monthly_payment} onChange={(e) => setCatForm({ ...catForm, default_monthly_payment: e.target.value })} />
          <Select label="Payment Frequency" value={catForm.payment_frequency} onChange={(e) => setCatForm({ ...catForm, payment_frequency: e.target.value })}>
            <option value="MONTHLY">Monthly</option><option value="WEEKLY">Weekly</option><option value="DAILY">Daily</option><option value="OTHER">Other</option>
          </Select>
          <Input label="Description" value={catForm.description} onChange={(e) => setCatForm({ ...catForm, description: e.target.value })} />
          <label className="flex items-center gap-2"><input type="checkbox" checked={catForm.is_active} onChange={(e) => setCatForm({ ...catForm, is_active: e.target.checked })} /> Active Category</label>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="secondary" onClick={() => setCatOpen(false)}>Cancel</Button>
            <Button type="submit">Save Category</Button>
          </div>
        </form>
      </Modal>

      {/* Record Payment Modal */}
      <Modal open={!!payOb} onClose={() => setPayOb(null)} title={`Record Payment — ${payOb?.worker_name || ''} (${payOb?.period_label || ''})`}>
        {payOb && (
          <form onSubmit={handleRecordPayment} className="space-y-4 text-xs">
            <div className="p-3 rounded-xl bg-slate-50 border flex justify-between">
              <span>Remaining Balance:</span>
              <b className="text-rose-600">{formatINR(payOb.pending)}</b>
            </div>
            <Input label="Amount Paid (₹) *" type="number" step="0.01" min="0.01" max={payOb.pending} required value={payForm.amount_paid} onChange={(e) => setPayForm({ ...payForm, amount_paid: e.target.value })} />
            <Input label="Payment Date *" type="date" required value={payForm.payment_date} onChange={(e) => setPayForm({ ...payForm, payment_date: e.target.value })} />
            <Select label="Payment Method *" value={payForm.payment_method} onChange={(e) => setPayForm({ ...payForm, payment_method: e.target.value })}>
              <option value="CASH">Cash</option><option value="BANK_TRANSFER">Bank Transfer</option><option value="UPI">UPI</option><option value="OTHER">Other</option>
            </Select>
            <Input label="Reference / Transaction Number" value={payForm.reference_number} onChange={(e) => setPayForm({ ...payForm, reference_number: e.target.value })} />
            <Textarea label="Remarks" value={payForm.remarks} onChange={(e) => setPayForm({ ...payForm, remarks: e.target.value })} />
            <div className="flex justify-end gap-2">
              <Button type="button" variant="secondary" onClick={() => setPayOb(null)}>Cancel</Button>
              <Button type="submit">Confirm & Record Payment</Button>
            </div>
          </form>
        )}
      </Modal>

      {/* Adjust Obligation Modal */}
      <Modal open={!!adjOb} onClose={() => setAdjOb(null)} title={`Adjust Monthly Amount — ${adjOb?.worker_name || ''}`}>
        {adjOb && (
          <form onSubmit={handleAdjust} className="space-y-4 text-xs">
            <Input label="Adjusted Amount (₹) *" type="number" step="0.01" min="0" required value={adjForm.adjusted_amount} onChange={(e) => setAdjForm({ ...adjForm, adjusted_amount: e.target.value })} />
            <Textarea label="Reason (e.g. mid-month joining) *" required value={adjForm.adjustment_reason} onChange={(e) => setAdjForm({ ...adjForm, adjustment_reason: e.target.value })} />
            <div className="flex justify-end gap-2">
              <Button type="button" variant="secondary" onClick={() => setAdjOb(null)}>Cancel</Button>
              <Button type="submit">Save Adjustment</Button>
            </div>
          </form>
        )}
      </Modal>
    </div>
  );
}
