import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  IndianRupee, Users, Briefcase, AlertTriangle, CheckCircle2, Clock, Search, History,
} from 'lucide-react';
import api from '../../api/client';
import { useToast } from '../../context/ToastContext';
import {
  Badge, Button, Card, EmptyState, Input, LoadingRows, Modal, PageHeader, Select, StatCard, TableWrap, Textarea,
} from '../../components/ui';
import { formatDateIST, formatDateTimeIST, formatINR } from '../../utils/format';

const STATUS_BADGE = {
  PAID: 'success',
  PARTIALLY_PAID: 'info',
  OVERDUE: 'danger',
  DUE_SOON: 'warning',
  PENDING: 'default',
};

export default function UnifiedPayrollPage() {
  const toast = useToast();
  const [monthStr, setMonthStr] = useState(new Date().toISOString().slice(0, 7));
  const [year, month] = monthStr.split('-').map(Number);
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [filterStatus, setFilterStatus] = useState('ALL');
  const [filterSource, setFilterSource] = useState('ALL');
  const [search, setSearch] = useState('');
  const [page, setPage] = useState(1);
  const pageSize = 15;

  const [payRow, setPayRow] = useState(null);
  const [payForm, setPayForm] = useState({
    amount: '', payment_date: new Date().toISOString().slice(0, 10),
    payment_method: 'BANK_TRANSFER', reference_number: '', remarks: '',
  });
  const [savingPay, setSavingPay] = useState(false);

  const [histRow, setHistRow] = useState(null);
  const [histItems, setHistItems] = useState([]);
  const [loadingHist, setLoadingHist] = useState(false);

  const [previewData, setPreviewData] = useState(null);
  const [generating, setGenerating] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const { data: res } = await api.get('/api/payroll/unified-dashboard', { params: { year, month } });
      setData(res);
    } catch (e) {
      toast.error(e.friendlyMessage);
    } finally {
      setLoading(false);
    }
  }, [year, month, toast]);

  useEffect(() => { load(); }, [load]);

  const openPayModal = (r) => {
    setPayRow(r);
    setPayForm({
      amount: String(r.outstanding),
      payment_date: new Date().toISOString().slice(0, 10),
      payment_method: r.source === 'WORKFORCE' ? 'CASH' : 'BANK_TRANSFER',
      reference_number: '',
      remarks: '',
    });
  };

  const handleConfirmPayment = async (e) => {
    e.preventDefault();
    setSavingPay(true);
    try {
      if (payRow.source === 'EMPLOYEE') {
        const { data: resp } = await api.post('/api/payroll/payments', {
          payroll_record_id: payRow.record_id,
          amount_inr: Number(payForm.amount),
          paid_on: payForm.payment_date,
          payment_mode: payForm.payment_method,
          reference_number: payForm.reference_number || '',
          notes: payForm.remarks || null,
        });
        toast.success(resp.message);
      } else {
        const { data: resp } = await api.post(`/api/workforce/obligations/${payRow.record_id}/payments`, {
          amount_paid: Number(payForm.amount),
          payment_date: payForm.payment_date,
          payment_method: payForm.payment_method,
          reference_number: payForm.reference_number || null,
          remarks: payForm.remarks || null,
        });
        toast.success(`Payment ${resp.payment_code} recorded (${resp.obligation_status})`);
      }
      setPayRow(null);
      load();
    } catch (err) {
      toast.error(err.friendlyMessage);
    } finally {
      setSavingPay(false);
    }
  };

  const openHistoryModal = async (r) => {
    setHistRow(r);
    setLoadingHist(true);
    try {
      if (r.source === 'EMPLOYEE') {
        const { data: resp } = await api.get(`/api/payroll/records/${r.record_id}/payments`);
        setHistItems(resp.map((p) => ({
          id: p.id,
          date: p.payment_date,
          amount: p.amount_inr,
          method: p.payment_method,
          reference: p.reference_number,
          remarks: p.remarks,
          recorded_by: p.recorded_by_name,
          created_at: p.created_at,
        })));
      } else {
        const { data: resp } = await api.get('/api/workforce/payments', { params: { worker_id: r.person_pk } });
        setHistItems(resp.map((p) => ({
          id: p.id,
          date: p.payment_date,
          amount: p.amount_paid,
          method: p.payment_method,
          reference: p.reference_number || p.payment_code,
          remarks: p.remarks,
          recorded_by: p.recorded_by_name,
          created_at: p.created_at,
        })));
      }
    } catch (err) {
      toast.error(err.friendlyMessage);
    } finally {
      setLoadingHist(false);
    }
  };

  const openPreviewMissing = async () => {
    if (!data?.period?.id) return;
    try {
      const { data: res } = await api.get(`/api/payroll/periods/${data.period.id}/preview-missing`);
      setPreviewData(res);
    } catch (err) {
      toast.error(err.friendlyMessage);
    }
  };

  const handleGenerateMissing = async () => {
    if (!previewData?.period_id) return;
    setGenerating(true);
    try {
      const { data: res } = await api.post(`/api/payroll/periods/${previewData.period_id}/calculate`);
      toast.success(res.message);
      setPreviewData(null);
      load();
    } catch (err) {
      toast.error(err.friendlyMessage);
    } finally {
      setGenerating(false);
    }
  };

  const filtered = (data?.rows || []).filter((r) => {
    const mStatus = filterStatus === 'ALL' || r.status === filterStatus;
    const mSource = filterSource === 'ALL' || r.source === filterSource;
    const q = search.trim().toLowerCase();
    const mSearch = !q || r.person_id.toLowerCase().includes(q) || r.name.toLowerCase().includes(q) || (r.group || '').toLowerCase().includes(q);
    return mStatus && mSource && mSearch;
  });

  const totalPages = Math.max(1, Math.ceil(filtered.length / pageSize));
  const safePage = Math.min(page, totalPages);
  const pageRows = filtered.slice((safePage - 1) * pageSize, safePage * pageSize);

  return (
    <div className="space-y-5">
      <PageHeader
        title="Company Payroll Overview"
        subtitle={`Admin-Only • Regular Employees & Non-Department Workforce (${data?.period?.label || monthStr})`}
        actions={
          <>
            <input type="month" value={monthStr} onChange={(e) => { setMonthStr(e.target.value); setPage(1); }} className="rounded-xl border border-slate-300 px-3 py-2 text-xs bg-white" />
            <Link to="/admin/salary"><Button variant="secondary"><IndianRupee className="w-4 h-4" /> Employee Salaries</Button></Link>
            <Link to="/admin/workforce/payments"><Button><Briefcase className="w-4 h-4" /> Workforce Payments</Button></Link>
          </>
        }
      />

      {loading ? <Card><LoadingRows /></Card> : data && (
        <>
          {data.period?.missing_eligible_count > 0 && !['APPROVED', 'PAID'].includes(data.period?.status) && (
            <div className="p-4 rounded-xl bg-amber-50 border border-amber-200 flex flex-wrap items-center justify-between gap-3 text-xs">
              <div>
                <p className="font-bold text-amber-900">
                  {data.period.missing_eligible_count} eligible employee(s) have a salary structure but no payroll record for {data.period.label}.
                </p>
                <p className="text-amber-800">
                  Existing records will be preserved. Mid-month joiners/exits are automatically prorated by calendar days.
                </p>
              </div>
              <Button size="sm" onClick={openPreviewMissing}>Preview &amp; Generate Missing Payroll</Button>
            </div>
          )}
          <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-5 gap-3">
            <StatCard label="Total Payable" value={formatINR(data.stats.total_commitment)} icon={IndianRupee} color="blue" />
            <StatCard label="Total Paid" value={formatINR(data.stats.total_paid)} icon={CheckCircle2} color="emerald" />
            <StatCard label="Outstanding" value={formatINR(data.stats.total_outstanding)} icon={Clock} color="indigo" />
            <StatCard label="Employees Total" value={formatINR(data.stats.employee_total ?? 0)} icon={Users} color="slate" />
            <StatCard label="Workforce Total" value={formatINR(data.stats.workforce_total ?? 0)} icon={Briefcase} color="slate" />
            <StatCard label="Fully Paid" value={data.stats.paid_count} color="emerald" />
            <StatCard label="Partially Paid" value={data.stats.partial_count} color="blue" />
            <StatCard label="Pending" value={data.stats.pending_count ?? 0} color="slate" />
            <StatCard label="Due Soon" value={data.stats.due_soon_count ?? 0} color="amber" />
            <StatCard label="Overdue" value={data.stats.overdue_count} icon={AlertTriangle} color="rose" />
          </div>

          <Card>
            <div className="p-4 border-b space-y-3">
              <div className="flex flex-wrap gap-2 justify-between items-center">
                <div className="flex flex-wrap gap-1.5">
                  {[
                    ['ALL', 'ALL'],
                    ['PAID', 'PAID'],
                    ['PARTIALLY_PAID', 'PARTIALLY PAID'],
                    ['PENDING', 'PENDING'],
                    ['DUE_SOON', 'DUE SOON'],
                    ['OVERDUE', 'OVERDUE'],
                  ].map(([code, label]) => (
                    <button key={code} onClick={() => { setFilterStatus(code); setPage(1); }} className={`px-3 py-1.5 rounded-xl text-xs font-semibold border transition ${filterStatus === code ? 'bg-brand-600 text-white border-brand-600' : 'bg-white text-slate-600 border-slate-200'}`}>
                      {label}
                    </button>
                  ))}
                </div>
                <select value={filterSource} onChange={(e) => { setFilterSource(e.target.value); setPage(1); }} className="rounded-xl border border-slate-300 px-3 py-1.5 text-xs bg-white">
                  <option value="ALL">All Categories</option>
                  <option value="EMPLOYEE">Regular Employees</option>
                  <option value="WORKFORCE">Non-Dept Workforce</option>
                </select>
              </div>
              <div className="relative max-w-md">
                <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
                <input
                  value={search}
                  onChange={(e) => { setSearch(e.target.value); setPage(1); }}
                  placeholder="Search by Employee / Worker ID, name, or department..."
                  className="w-full pl-9 pr-3 py-2 rounded-xl border border-slate-300 text-xs"
                />
              </div>
            </div>

            {pageRows.length === 0 ? <EmptyState title="No payroll records match your filters" /> : (
              <TableWrap>
                <table className="w-full text-left text-xs min-w-[880px]">
                  <thead className="bg-slate-50 border-b text-[11px] uppercase text-slate-500">
                    <tr>
                      <th className="px-4 py-3">ID</th>
                      <th className="px-4 py-3">Name</th>
                      <th className="px-4 py-3">Dept / Group</th>
                      <th className="px-4 py-3 text-right">Net Payable</th>
                      <th className="px-4 py-3 text-right">Paid</th>
                      <th className="px-4 py-3 text-right">Outstanding</th>
                      <th className="px-4 py-3">Due Date</th>
                      <th className="px-4 py-3">Status</th>
                      <th className="px-4 py-3 text-right">Action</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y">
                    {pageRows.map((r) => (
                      <tr key={`${r.source}-${r.record_id}`} className="hover:bg-slate-50/70">
                        <td className="px-4 py-3 font-mono font-semibold text-brand-700">{r.person_id}</td>
                        <td className="px-4 py-3 font-semibold text-slate-900">
                          <Link to={r.source === 'EMPLOYEE' ? '/admin/employees' : '/admin/workforce/workers'} className="hover:text-brand-600 hover:underline">
                            {r.name}
                          </Link>
                        </td>
                        <td className="px-4 py-3 text-slate-600">{r.group}</td>
                        <td className="px-4 py-3 text-right font-semibold">{formatINR(r.net_payable)}</td>
                        <td className="px-4 py-3 text-right text-emerald-700 font-semibold">{formatINR(r.amount_paid)}</td>
                        <td className="px-4 py-3 text-right text-rose-600 font-semibold">{formatINR(r.outstanding)}</td>
                        <td className="px-4 py-3">{formatDateIST(r.due_date)}</td>
                        <td className="px-4 py-3"><Badge variant={STATUS_BADGE[r.status] || 'default'}>{r.status.replace('_', ' ')}</Badge></td>
                        <td className="px-4 py-3 text-right whitespace-nowrap space-x-2">
                          {r.outstanding > 0 && (
                            <Button size="sm" onClick={() => openPayModal(r)}>Record Payment</Button>
                          )}
                          <button onClick={() => openHistoryModal(r)} className="text-brand-600 font-semibold hover:underline inline-flex items-center gap-1">
                            <History className="w-3.5 h-3.5" /> History
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </TableWrap>
            )}

            <div className="px-4 py-3 border-t flex items-center justify-between text-xs text-slate-500">
              <span>Showing {pageRows.length} of {filtered.length} record(s)</span>
              <div className="flex gap-2">
                <Button size="sm" variant="secondary" disabled={safePage <= 1} onClick={() => setPage((p) => p - 1)}>Prev</Button>
                <span className="py-1.5">Page {safePage} / {totalPages}</span>
                <Button size="sm" variant="secondary" disabled={safePage >= totalPages} onClick={() => setPage((p) => p + 1)}>Next</Button>
              </div>
            </div>
          </Card>
        </>
      )}

      {/* Preview & Generate Missing Payroll Modal */}
      <Modal open={!!previewData} onClose={() => setPreviewData(null)} title={`Preview Missing Payroll — ${previewData?.label || ''}`} maxWidth="max-w-3xl">
        {previewData && (
          <div className="space-y-4 text-xs">
            <p className="text-slate-600">
              Only missing eligible employees will be generated. Existing payroll records for this period will remain untouched. Mid-month joiners/exits are prorated using calendar days.
            </p>
            <div className="border rounded-xl overflow-hidden">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 border-b text-[10px] uppercase text-slate-500">
                  <tr>
                    <th className="px-3 py-2">Employee ID</th>
                    <th className="px-3 py-2">Name</th>
                    <th className="px-3 py-2">Status</th>
                    <th className="px-3 py-2">Joining</th>
                    <th className="px-3 py-2">Eligible Days</th>
                    <th className="px-3 py-2 text-right">Est. Gross</th>
                  </tr>
                </thead>
                <tbody className="divide-y">
                  {(previewData.missing_eligible || []).map((e) => (
                    <tr key={e.id}>
                      <td className="px-3 py-2 font-mono font-semibold text-brand-700">{e.employee_id}</td>
                      <td className="px-3 py-2 font-semibold">{e.full_name}</td>
                      <td className="px-3 py-2"><Badge>{e.employment_status}</Badge></td>
                      <td className="px-3 py-2">{formatDateIST(e.joining_date)}</td>
                      <td className="px-3 py-2">{e.eligible_days}/{e.days_in_month} {e.prorated && <Badge variant="info">Prorated</Badge>}</td>
                      <td className="px-3 py-2 text-right font-semibold">{formatINR(e.estimated_gross)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="flex justify-end gap-2">
              <Button variant="secondary" onClick={() => setPreviewData(null)}>Cancel</Button>
              <Button onClick={handleGenerateMissing} disabled={generating || previewData.locked || (previewData.missing_eligible || []).length === 0}>
                {generating ? 'Generating…' : `Generate ${(previewData.missing_eligible || []).length} Record(s)`}
              </Button>
            </div>
          </div>
        )}
      </Modal>

      {/* Unified Record Payment Modal */}
      <Modal open={!!payRow} onClose={() => setPayRow(null)} title={`Record Payment — ${payRow?.name || ''} (${payRow?.person_id || ''})`}>
        {payRow && (
          <form onSubmit={handleConfirmPayment} className="space-y-4 text-xs">
            <div className="grid grid-cols-2 gap-2 p-3 rounded-xl bg-slate-50 border">
              <div><span className="text-slate-400">Dept / Group</span><p className="font-semibold">{payRow.group}</p></div>
              <div><span className="text-slate-400">Payroll Month</span><p className="font-semibold">{data?.period?.label}</p></div>
              <div><span className="text-slate-400">Net Payable</span><p className="font-semibold">{formatINR(payRow.net_payable)}</p></div>
              <div><span className="text-slate-400">Already Paid</span><p className="font-semibold text-emerald-700">{formatINR(payRow.amount_paid)}</p></div>
              <div className="col-span-2 pt-1 border-t flex justify-between">
                <span className="font-semibold">Remaining Outstanding:</span>
                <b className="text-rose-600">{formatINR(payRow.outstanding)}</b>
              </div>
            </div>
            <Input label="Amount Paid Now (₹) *" type="number" step="0.01" min="0.01" max={payRow.outstanding} required value={payForm.amount} onChange={(e) => setPayForm({ ...payForm, amount: e.target.value })} />
            <Input label="Payment Date *" type="date" required value={payForm.payment_date} onChange={(e) => setPayForm({ ...payForm, payment_date: e.target.value })} />
            <Select label="Payment Method *" value={payForm.payment_method} onChange={(e) => setPayForm({ ...payForm, payment_method: e.target.value })}>
              <option value="BANK_TRANSFER">Bank Transfer</option>
              <option value="UPI">UPI</option>
              <option value="CASH">Cash</option>
              <option value="OTHER">Other</option>
            </Select>
            <Input label="Transaction / Reference Number" value={payForm.reference_number} onChange={(e) => setPayForm({ ...payForm, reference_number: e.target.value })} />
            <Textarea label="Remarks" value={payForm.remarks} onChange={(e) => setPayForm({ ...payForm, remarks: e.target.value })} />
            <div className="flex justify-end gap-2">
              <Button type="button" variant="secondary" onClick={() => setPayRow(null)}>Cancel</Button>
              <Button type="submit" disabled={savingPay}>{savingPay ? 'Recording…' : 'Confirm Payment'}</Button>
            </div>
          </form>
        )}
      </Modal>

      {/* Unified Payment History Modal */}
      <Modal open={!!histRow} onClose={() => setHistRow(null)} title={`Payment History — ${histRow?.name || ''} (${histRow?.person_id || ''})`} maxWidth="max-w-2xl">
        {histRow && (
          <div className="space-y-3 text-xs">
            <div className="p-3 rounded-xl bg-slate-50 border flex justify-between">
              <span>Net Payable: <b>{formatINR(histRow.net_payable)}</b> • Paid: <b className="text-emerald-700">{formatINR(histRow.amount_paid)}</b></span>
              <span>Outstanding: <b className="text-rose-600">{formatINR(histRow.outstanding)}</b></span>
            </div>
            {loadingHist ? <LoadingRows count={3} /> : histItems.length === 0 ? (
              <p className="py-6 text-center text-slate-400">No payments recorded yet.</p>
            ) : (
              <div className="border rounded-xl divide-y max-h-72 overflow-y-auto">
                {histItems.map((h) => (
                  <div key={h.id} className="p-3 flex justify-between gap-2">
                    <div>
                      <p className="font-bold text-slate-900">{formatINR(h.amount)} <span className="font-normal text-slate-500">via {h.method}</span></p>
                      <p className="text-slate-500">Ref: {h.reference || '—'} {h.remarks ? `• ${h.remarks}` : ''}</p>
                      <p className="text-[11px] text-slate-400">Recorded by {h.recorded_by} • {formatDateTimeIST(h.created_at)}</p>
                    </div>
                    <span className="text-slate-500 shrink-0">{formatDateIST(h.date)}</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </Modal>
    </div>
  );
}
