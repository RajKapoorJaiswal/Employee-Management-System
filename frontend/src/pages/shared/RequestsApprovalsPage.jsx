import { useCallback, useEffect, useState } from 'react';
import { Plus, CheckCircle2, XCircle } from 'lucide-react';
import api from '../../api/client';
import { useAuth } from '../../context/AuthContext';
import { useToast } from '../../context/ToastContext';
import { Badge, Button, Card, Input, LoadingRows, Modal, PageHeader, Select, TableWrap, Textarea } from '../../components/ui';
import { formatDateTimeIST } from '../../utils/format';

export default function RequestsApprovalsPage() {
  const { user } = useAuth();
  const toast = useToast();
  const isAdmin = user?.role === 'ADMIN';
  const [rows, setRows] = useState([]);
  const [depts, setDepts] = useState([]);
  const [teams, setTeams] = useState([]);
  const [emps, setEmps] = useState([]);
  const [loading, setLoading] = useState(true);
  const [open, setOpen] = useState(false);
  const [reviewTarget, setReviewTarget] = useState(null);
  const [comment, setComment] = useState('');
  const [form, setForm] = useState({ request_type: 'TEAM_CREATE', department_id: '', team_id: '', employee_id: '', title: '', details: '' });

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [rRes, dRes, tRes, eRes] = await Promise.all([
        api.get('/api/lifecycle/requests'),
        api.get('/api/organization/departments'),
        api.get('/api/organization/teams'),
        api.get('/api/employees', { params: { page_size: 100 } }).catch(() => ({ data: { items: [] } })),
      ]);
      setRows(rRes.data);
      setDepts(dRes.data);
      setTeams(tRes.data);
      setEmps(eRes.data.items || []);
    } catch (e) { toast.error(e.friendlyMessage); }
    finally { setLoading(false); }
  }, [toast]);

  useEffect(() => { load(); }, [load]);

  const handleCreate = async (e) => {
    e.preventDefault();
    try {
      const payloadJson = form.request_type === 'TEAM_CREATE' ? JSON.stringify({ team_name: form.title, description: form.details, department_id: form.department_id ? Number(form.department_id) : null }) : null;
      await api.post('/api/lifecycle/requests', {
        request_type: form.request_type,
        department_id: form.department_id ? Number(form.department_id) : null,
        team_id: form.team_id ? Number(form.team_id) : null,
        employee_id: form.employee_id ? Number(form.employee_id) : null,
        title: form.title,
        details: form.details,
        payload_json: payloadJson,
      });
      toast.success('Request submitted for Admin approval');
      setOpen(false);
      setForm({ request_type: 'TEAM_CREATE', department_id: '', team_id: '', employee_id: '', title: '', details: '' });
      load();
    } catch (err) { toast.error(err.friendlyMessage); }
  };

  const handleReview = async (decision) => {
    try {
      const { data } = await api.post(`/api/lifecycle/requests/${reviewTarget.id}/review`, { decision, reviewer_comments: comment || null });
      toast.success(data.applied ? `${data.message} — ${data.applied}` : data.message);
      setReviewTarget(null);
      setComment('');
      load();
    } catch (err) { toast.error(err.friendlyMessage); }
  };

  return (
    <div className="space-y-5">
      <PageHeader
        title={isAdmin ? 'Approval Workspace' : 'Team Requests'}
        subtitle={isAdmin ? 'Approving team creation or transfer requests automatically updates MySQL records' : 'Submit new team creation, employee addition, or transfer requests for Admin approval'}
        actions={!isAdmin && <Button onClick={() => setOpen(true)}><Plus className="w-4 h-4" /> New Team Request</Button>}
      />
      <Card>
        {loading ? <LoadingRows /> : (
          <TableWrap>
            <table className="w-full text-left text-xs min-w-[740px]">
              <thead className="bg-slate-50 border-b text-[11px] font-bold uppercase text-slate-500">
                <tr><th className="px-4 py-3">ID</th><th className="px-4 py-3">Type</th><th className="px-4 py-3">Details</th><th className="px-4 py-3">Dept / Team / Emp</th><th className="px-4 py-3">Requested By</th><th className="px-4 py-3">Status</th><th className="px-4 py-3 text-right">Action</th></tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {rows.map((r) => (
                  <tr key={r.id}>
                    <td className="px-4 py-3 font-mono text-slate-500">#{r.id}</td>
                    <td className="px-4 py-3"><Badge variant="info">{r.request_type}</Badge></td>
                    <td className="px-4 py-3 max-w-xs"><b>{r.title}</b><p className="text-slate-500">{r.details}</p>{r.reviewer_comments && <p className="text-[11px] text-emerald-700 mt-1">Note: {r.reviewer_comments}</p>}</td>
                    <td className="px-4 py-3 text-slate-600">{r.department_name || '—'} / {r.team_name || '—'} / {r.employee_name || '—'}</td>
                    <td className="px-4 py-3">{r.requested_by_name}<br /><span className="text-[10px] text-slate-400">{formatDateTimeIST(r.created_at)}</span></td>
                    <td className="px-4 py-3"><Badge>{r.status}</Badge></td>
                    <td className="px-4 py-3 text-right whitespace-nowrap">
                      {isAdmin && r.status === 'PENDING' && (
                        <button onClick={() => setReviewTarget(r)} className="text-brand-600 font-semibold hover:underline">Review</button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </TableWrap>
        )}
      </Card>

      <Modal open={open} onClose={() => setOpen(false)} title="Submit Team Request (Requires Admin Approval)">
        <form onSubmit={handleCreate} className="space-y-4">
          <Select label="Request Type" value={form.request_type} onChange={(e) => setForm({ ...form, request_type: e.target.value })}>
            <option value="TEAM_CREATE">New Team Creation</option>
            <option value="TEAM_ADD_EMPLOYEE">Add Employee to Team</option>
            <option value="TEAM_TRANSFER">Transfer Employee Between Teams</option>
            <option value="PROMOTION">Promotion Recommendation</option>
            <option value="HIRING">Hiring Request</option>
          </Select>
          <Select label="Department" value={form.department_id} onChange={(e) => setForm({ ...form, department_id: e.target.value })}>
            <option value="">Select department</option>
            {depts.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
          </Select>
          {form.request_type !== 'TEAM_CREATE' && (
            <>
              <Select label="Target Team" value={form.team_id} onChange={(e) => setForm({ ...form, team_id: e.target.value })}>
                <option value="">Select team</option>
                {teams.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
              </Select>
              <Select label="Employee" value={form.employee_id} onChange={(e) => setForm({ ...form, employee_id: e.target.value })}>
                <option value="">Select employee</option>
                {emps.map((e) => <option key={e.id} value={e.id}>{e.full_name} ({e.employee_id})</option>)}
              </Select>
            </>
          )}
          <Input label={form.request_type === 'TEAM_CREATE' ? 'Proposed Team Name *' : 'Title *'} required value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} />
          <Textarea label="Reason & Description *" required value={form.details} onChange={(e) => setForm({ ...form, details: e.target.value })} />
          <div className="flex justify-end gap-2">
            <Button type="button" variant="secondary" onClick={() => setOpen(false)}>Cancel</Button>
            <Button type="submit">Submit Request</Button>
          </div>
        </form>
      </Modal>

      <Modal open={!!reviewTarget} onClose={() => setReviewTarget(null)} title={`Review Request #${reviewTarget?.id || ''}`}>
        {reviewTarget && (
          <div className="space-y-4 text-xs">
            <div className="bg-slate-50 p-3.5 rounded-xl border border-slate-200 space-y-1">
              <p><Badge variant="info">{reviewTarget.request_type}</Badge></p>
              <p className="font-bold text-sm text-slate-900 pt-1">{reviewTarget.title}</p>
              <p className="text-slate-600">{reviewTarget.details}</p>
            </div>
            <Textarea label="Decision Comment (optional)" value={comment} onChange={(e) => setComment(e.target.value)} />
            <div className="flex justify-end gap-2">
              <Button variant="danger" onClick={() => handleReview('REJECTED')}><XCircle className="w-4 h-4" /> Reject</Button>
              <Button onClick={() => handleReview('APPROVED')}><CheckCircle2 className="w-4 h-4" /> Approve & Apply</Button>
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
}
