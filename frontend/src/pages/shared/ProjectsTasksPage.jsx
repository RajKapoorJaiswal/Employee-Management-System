import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  Plus, LayoutGrid, List, Search, Eye, CheckCircle2, XCircle, Send, Paperclip, CalendarClock, RotateCcw,
} from 'lucide-react';
import api from '../../api/client';
import { useAuth } from '../../context/AuthContext';
import { useToast } from '../../context/ToastContext';
import {
  Badge, Button, Card, Input, LoadingRows, Modal, PageHeader, Select, StatCard, TableWrap, Textarea,
} from '../../components/ui';
import { formatDateIST, formatDateTimeIST } from '../../utils/format';

const COLUMNS = [
  ['TODO', 'Not Started'],
  ['IN_PROGRESS', 'In Progress'],
  ['REVIEW', 'Submitted'],
  ['REVISION_REQUESTED', 'Revision'],
  ['DONE', 'Completed'],
];

const PRIORITY_BADGE = { CRITICAL: 'danger', HIGH: 'warning', MEDIUM: 'info', LOW: 'default' };
const FLAG_BADGE = { OVERDUE: 'danger', DUE_TODAY: 'warning', DUE_SOON: 'info', COMPLETED_ON_TIME: 'success', COMPLETED_LATE: 'warning' };

export default function ProjectsTasksPage() {
  const { user } = useAuth();
  const toast = useToast();
  const isAdmin = user?.role === 'ADMIN';

  const [view, setView] = useState('list');
  const [tasks, setTasks] = useState([]);
  const [stats, setStats] = useState(null);
  const [projects, setProjects] = useState([]);
  const [emps, setEmps] = useState([]);
  const [opts, setOpts] = useState({ managers: [] });
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('ALL');
  const [loading, setLoading] = useState(true);

  const [createOpen, setCreateOpen] = useState(false);
  const [form, setForm] = useState({
    title: '', description: '', project_id: '', assigned_to_manager_id: '',
    assigned_team_id: '', assigned_employee_id: '', priority: 'MEDIUM', start_date: '', deadline: '',
  });

  // Details modal
  const [detail, setDetail] = useState(null);
  const [detailTab, setDetailTab] = useState('overview');
  const [progressVal, setProgressVal] = useState(0);
  const [progressNote, setProgressNote] = useState('');
  const [newComment, setNewComment] = useState('');
  const [reviewComment, setReviewComment] = useState('');
  const [assignEmpIds, setAssignEmpIds] = useState([]);
  const [extendDate, setExtendDate] = useState('');
  const [extendReason, setExtendReason] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const reqs = [
        api.get('/api/operations/tasks'),
        api.get('/api/operations/tasks/stats'),
        api.get('/api/operations/projects'),
        api.get('/api/employees', { params: { page_size: 100 } }).catch(() => ({ data: { items: [] } })),
      ];
      if (isAdmin) reqs.push(api.get('/api/employees/assignment-options'));
      const [tRes, sRes, pRes, eRes, oRes] = await Promise.all(reqs);
      setTasks(tRes.data || []);
      setStats(sRes.data || null);
      setProjects(pRes.data || []);
      setEmps(eRes.data.items || []);
      if (oRes?.data) setOpts(oRes.data);
    } catch (e) { toast.error(e.friendlyMessage); }
    finally { setLoading(false); }
  }, [isAdmin, toast]);

  useEffect(() => { load(); }, [load]);

  const openDetails = async (taskId, initialTab = 'overview') => {
    try {
      const { data } = await api.get(`/api/operations/tasks/${taskId}/details`);
      setDetail(data);
      setDetailTab(initialTab);
      setProgressVal(data.task.progress);
      setProgressNote('');
      setReviewComment('');
      setAssignEmpIds([]);
      setExtendDate(data.task.deadline || '');
      setExtendReason('');
    } catch (e) { toast.error(e.friendlyMessage); }
  };

  const selectedManager = useMemo(() => {
    if (!form.assigned_to_manager_id) return null;
    return opts.managers.find((m) => String(m.id) === String(form.assigned_to_manager_id)) || null;
  }, [form.assigned_to_manager_id, opts.managers]);

  const teamEmployees = useMemo(() => {
    if (!form.assigned_team_id) return emps;
    return emps.filter((e) => String(e.team_id) === String(form.assigned_team_id));
  }, [emps, form.assigned_team_id]);

  const filtered = tasks.filter((t) => {
    if (statusFilter === 'OVERDUE' && !t.is_overdue) return false;
    else if (statusFilter === 'DUE_TODAY' && t.deadline_flag !== 'DUE_TODAY') return false;
    else if (statusFilter === 'NOT_STARTED' && !['TODO', 'DRAFT', 'ASSIGNED'].includes(t.status)) return false;
    else if (statusFilter === 'IN_PROGRESS' && !['IN_PROGRESS', 'ACKNOWLEDGED', 'BLOCKED'].includes(t.status)) return false;
    else if (statusFilter === 'SUBMITTED' && !['REVIEW', 'SUBMITTED_FOR_REVIEW'].includes(t.status)) return false;
    else if (statusFilter === 'COMPLETED' && !['DONE', 'APPROVED', 'COMPLETED'].includes(t.status)) return false;
    else if (statusFilter === 'REVISION_REQUESTED' && t.status !== 'REVISION_REQUESTED') return false;
    else if (statusFilter === 'REJECTED' && t.status !== 'REJECTED') return false;

    if (search.trim()) {
      const q = search.trim().toLowerCase();
      return (
        (t.task_code || '').toLowerCase().includes(q) ||
        t.title.toLowerCase().includes(q) ||
        (t.assigned_employee_name || '').toLowerCase().includes(q) ||
        (t.assigned_to_manager_name || '').toLowerCase().includes(q) ||
        (t.assigned_team_name || '').toLowerCase().includes(q)
      );
    }
    return true;
  });

  const handleCreate = async (e) => {
    e.preventDefault();
    try {
      await api.post('/api/operations/tasks', {
        title: form.title,
        description: form.description || null,
        project_id: form.project_id ? Number(form.project_id) : null,
        assigned_to_manager_id: form.assigned_to_manager_id ? Number(form.assigned_to_manager_id) : null,
        assigned_team_id: form.assigned_team_id ? Number(form.assigned_team_id) : null,
        assigned_employee_id: form.assigned_employee_id ? Number(form.assigned_employee_id) : null,
        priority: form.priority,
        start_date: form.start_date || null,
        deadline: form.deadline || null,
      });
      toast.success('Task created and assigned');
      setCreateOpen(false);
      setForm({ title: '', description: '', project_id: '', assigned_to_manager_id: '', assigned_team_id: '', assigned_employee_id: '', priority: 'MEDIUM', start_date: '', deadline: '' });
      load();
    } catch (err) { toast.error(err.friendlyMessage); }
  };

  const handleProgressSave = async () => {
    try {
      await api.post(`/api/operations/tasks/${detail.task.id}/progress`, {
        progress: Number(progressVal),
        status: Number(progressVal) > 0 && ['TODO', 'ASSIGNED'].includes(detail.task.status) ? 'IN_PROGRESS' : undefined,
        note: progressNote || null,
      });
      toast.success('Progress updated');
      openDetails(detail.task.id, 'overview');
      load();
    } catch (err) { toast.error(err.friendlyMessage); }
  };

  const handleSubmitReview = async () => {
    try {
      await api.post(`/api/operations/tasks/${detail.task.id}/submit-review`, { comment: reviewComment || null });
      toast.success('Submitted for Admin review');
      openDetails(detail.task.id, 'overview');
      load();
    } catch (err) { toast.error(err.friendlyMessage); }
  };

  const handleAdminReview = async (decision) => {
    try {
      await api.post(`/api/operations/tasks/${detail.task.id}/review`, { decision, comment: reviewComment || null });
      toast.success(`Task ${decision.toLowerCase().replace('_', ' ')}`);
      openDetails(detail.task.id, 'overview');
      load();
    } catch (err) { toast.error(err.friendlyMessage); }
  };

  const handleAddComment = async (e) => {
    e.preventDefault();
    if (!newComment.trim()) return;
    try {
      await api.post(`/api/operations/tasks/${detail.task.id}/comments`, { comment: newComment.trim() });
      setNewComment('');
      openDetails(detail.task.id, 'comments');
    } catch (err) { toast.error(err.friendlyMessage); }
  };

  const handleAssignEmps = async () => {
    if (assignEmpIds.length === 0) return;
    try {
      const { data } = await api.post(`/api/operations/tasks/${detail.task.id}/assign-employees`, { employee_ids: assignEmpIds });
      toast.success(data.message);
      openDetails(detail.task.id, 'employees');
      load();
    } catch (err) { toast.error(err.friendlyMessage); }
  };

  const handleExtendDeadline = async (e) => {
    e.preventDefault();
    try {
      await api.post(`/api/operations/tasks/${detail.task.id}/extend-deadline`, {
        new_deadline: extendDate,
        reason: extendReason,
      });
      toast.success('Deadline extended (original preserved)');
      openDetails(detail.task.id, 'overview');
      load();
    } catch (err) { toast.error(err.friendlyMessage); }
  };

  const handleFileUpload = async (file) => {
    if (!file) return;
    const fd = new FormData();
    fd.append('file', file);
    try {
      await api.post(`/api/operations/tasks/${detail.task.id}/attachments`, fd, { headers: { 'Content-Type': 'multipart/form-data' } });
      toast.success('Attachment uploaded');
      openDetails(detail.task.id, 'attachments');
      load();
    } catch (err) { toast.error(err.friendlyMessage); }
  };

  const downloadAttachment = async (att) => {
    try {
      const res = await api.get(`/api/operations/tasks/${detail.task.id}/attachments/${att.id}`, { responseType: 'blob' });
      const url = window.URL.createObjectURL(new Blob([res.data]));
      const a = document.createElement('a');
      a.href = url;
      a.download = att.original_name;
      document.body.appendChild(a);
      a.click();
      a.remove();
    } catch (err) { toast.error(err.friendlyMessage); }
  };

  return (
    <div className="space-y-5">
      <PageHeader
        title="Task Management"
        subtitle="Unique Task IDs, Manager-first assignment, employee distribution, progress tracking, attachments & Admin review"
        actions={<Button onClick={() => setCreateOpen(true)}><Plus className="w-4 h-4" /> Create Task</Button>}
      />

      {stats && (
        <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-8 gap-2.5">
          <StatCard label="Total" value={stats.total} color="slate" />
          <StatCard label="Not Started" value={stats.not_started} color="slate" />
          <StatCard label="In Progress" value={stats.in_progress} color="blue" />
          <StatCard label="Submitted" value={stats.submitted} color="indigo" />
          <StatCard label="Revision" value={stats.revision_requested} color="amber" />
          <StatCard label="Completed" value={stats.completed} color="emerald" />
          <StatCard label="Due Today" value={stats.due_today} color="amber" />
          <StatCard label="Overdue" value={stats.overdue} color="rose" />
        </div>
      )}

      <div className="flex flex-col gap-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap gap-1.5">
            {[['ALL', 'All'], ['NOT_STARTED', 'Not Started'], ['IN_PROGRESS', 'In Progress'], ['SUBMITTED', 'Submitted'], ['REVISION_REQUESTED', 'Revision'], ['COMPLETED', 'Completed'], ['DUE_TODAY', 'Due Today'], ['OVERDUE', 'Overdue'], ['REJECTED', 'Rejected']].map(([k, lbl]) => (
              <button key={k} onClick={() => setStatusFilter(k)} className={`px-3 py-1.5 rounded-xl text-xs font-semibold border transition ${statusFilter === k ? 'bg-brand-600 text-white border-brand-600' : 'bg-white text-slate-600 border-slate-200'}`}>
                {lbl}
              </button>
            ))}
          </div>
          <div className="flex items-center gap-2">
            <button onClick={() => setView('list')} className={`inline-flex items-center gap-1 px-3 py-1.5 rounded-xl text-xs font-semibold border ${view === 'list' ? 'bg-brand-600 text-white border-brand-600' : 'bg-white text-slate-600 border-slate-200'}`}><List className="w-3.5 h-3.5" /> List</button>
            <button onClick={() => setView('kanban')} className={`inline-flex items-center gap-1 px-3 py-1.5 rounded-xl text-xs font-semibold border ${view === 'kanban' ? 'bg-brand-600 text-white border-brand-600' : 'bg-white text-slate-600 border-slate-200'}`}><LayoutGrid className="w-3.5 h-3.5" /> Kanban</button>
          </div>
        </div>
        <div className="relative max-w-md">
          <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
          <input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search task ID, title, Manager, employee, team…" className="w-full rounded-xl border border-slate-300 pl-9 pr-3 py-2 text-xs bg-white" />
        </div>
      </div>

      {loading ? <Card><LoadingRows /></Card> : view === 'kanban' ? (
        <div className="grid grid-cols-1 md:grid-cols-3 xl:grid-cols-5 gap-3">
          {COLUMNS.map(([colId, colLabel]) => {
            const colTasks = filtered.filter((t) => (colId === 'TODO' ? ['TODO', 'DRAFT', 'ASSIGNED'].includes(t.status) : colId === 'DONE' ? ['DONE', 'APPROVED', 'COMPLETED'].includes(t.status) : t.status === colId));
            return (
              <Card key={colId} className="p-3 bg-slate-50/70 space-y-2.5">
                <div className="flex justify-between items-center px-1">
                  <span className="text-xs font-bold text-slate-700">{colLabel}</span>
                  <Badge>{colTasks.length}</Badge>
                </div>
                {colTasks.map((t) => (
                  <div key={t.id} onClick={() => openDetails(t.id)} className="bg-white border border-slate-200 rounded-xl p-3 space-y-1.5 cursor-pointer hover:border-brand-400 transition">
                    <div className="flex justify-between items-center text-[10px]">
                      <span className="font-mono text-brand-700 font-semibold">{t.task_code}</span>
                      <Badge variant={PRIORITY_BADGE[t.priority] || 'default'}>{t.priority}</Badge>
                    </div>
                    <p className="text-xs font-bold text-slate-900">{t.title}</p>
                    <p className="text-[11px] text-slate-500">{t.assigned_to_manager_name || 'Unassigned'} {t.assigned_team_name ? `• ${t.assigned_team_name}` : ''}</p>
                    <div className="w-full bg-slate-100 h-1.5 rounded-full overflow-hidden">
                      <div className="bg-brand-600 h-full" style={{ width: `${t.progress}%` }} />
                    </div>
                  </div>
                ))}
              </Card>
            );
          })}
        </div>
      ) : (
        <Card>
          <TableWrap>
            <table className="w-full text-left text-xs min-w-[900px]">
              <thead className="bg-slate-50 border-b text-[11px] uppercase text-slate-500">
                <tr>
                  <th className="px-4 py-3">Task ID</th><th className="px-4 py-3">Title</th><th className="px-4 py-3">Manager / Team</th>
                  <th className="px-4 py-3">Priority</th><th className="px-4 py-3">Deadline</th><th className="px-4 py-3">Progress</th>
                  <th className="px-4 py-3">Status</th><th className="px-4 py-3 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y">
                {filtered.map((t) => (
                  <tr key={t.id} className="hover:bg-slate-50/70">
                    <td className="px-4 py-3 font-mono font-semibold text-brand-700">{t.task_code}</td>
                    <td className="px-4 py-3 font-semibold text-slate-900">{t.title}</td>
                    <td className="px-4 py-3 text-slate-600">{t.assigned_to_manager_name || '—'}<div className="text-[11px] text-slate-400">{t.assigned_team_name || '—'} • {t.assigned_count} emp</div></td>
                    <td className="px-4 py-3"><Badge variant={PRIORITY_BADGE[t.priority] || 'default'}>{t.priority}</Badge></td>
                    <td className="px-4 py-3">
                      {t.deadline ? formatDateIST(t.deadline) : '—'}
                      {FLAG_BADGE[t.deadline_flag] && <div className="mt-0.5"><Badge variant={FLAG_BADGE[t.deadline_flag]}>{t.deadline_flag.replace(/_/g, ' ')}</Badge></div>}
                    </td>
                    <td className="px-4 py-3 w-28">
                      <div className="text-[11px] font-semibold mb-0.5">{t.progress}%</div>
                      <div className="w-full bg-slate-100 h-1.5 rounded-full overflow-hidden"><div className="bg-brand-600 h-full" style={{ width: `${t.progress}%` }} /></div>
                    </td>
                    <td className="px-4 py-3"><Badge>{t.status.replace(/_/g, ' ')}</Badge></td>
                    <td className="px-4 py-3 text-right">
                      <Button size="sm" variant="secondary" onClick={() => openDetails(t.id)}><Eye className="w-3.5 h-3.5" /> Open</Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </TableWrap>
        </Card>
      )}

      {/* Create Task Modal */}
      <Modal open={createOpen} onClose={() => setCreateOpen(false)} title="Create New Task" maxWidth="max-w-2xl">
        <form onSubmit={handleCreate} className="space-y-4 text-xs">
          <Input label="Task Title *" required value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} />
          <Textarea label="Description & Instructions" value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} />
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <Select label="Project (Optional)" value={form.project_id} onChange={(e) => setForm({ ...form, project_id: e.target.value })}>
              <option value="">None</option>
              {projects.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
            </Select>
            <Select label="Priority" value={form.priority} onChange={(e) => setForm({ ...form, priority: e.target.value })}>
              <option value="LOW">Low</option><option value="MEDIUM">Medium</option>
              <option value="HIGH">High</option><option value="CRITICAL">Critical</option>
            </Select>
            {isAdmin && (
              <>
                <Select label="Assign Manager" value={form.assigned_to_manager_id} onChange={(e) => setForm({ ...form, assigned_to_manager_id: e.target.value, assigned_team_id: '', assigned_employee_id: '' })}>
                  <option value="">Select Manager</option>
                  {opts.managers.map((m) => <option key={m.id} value={m.id}>{m.full_name} ({m.department_name})</option>)}
                </Select>
                <Select label="Team" value={form.assigned_team_id} onChange={(e) => setForm({ ...form, assigned_team_id: e.target.value, assigned_employee_id: '' })} disabled={!selectedManager}>
                  <option value="">{selectedManager ? 'Select Team' : 'Select Manager first'}</option>
                  {(selectedManager?.teams || []).map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
                </Select>
              </>
            )}
            <Select label="Initial Employee (Optional)" value={form.assigned_employee_id} onChange={(e) => setForm({ ...form, assigned_employee_id: e.target.value })}>
              <option value="">Assign later</option>
              {teamEmployees.map((e) => <option key={e.id} value={e.id}>{e.full_name} ({e.employee_id})</option>)}
            </Select>
            <Input label="Start Date" type="date" value={form.start_date} onChange={(e) => setForm({ ...form, start_date: e.target.value })} />
            <Input label="Deadline" type="date" value={form.deadline} onChange={(e) => setForm({ ...form, deadline: e.target.value })} />
          </div>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="secondary" onClick={() => setCreateOpen(false)}>Cancel</Button>
            <Button type="submit">Create Task</Button>
          </div>
        </form>
      </Modal>

      {/* Task Details Workspace Modal */}
      <Modal open={!!detail} onClose={() => setDetail(null)} title={detail ? `${detail.task.task_code} — ${detail.task.title}` : ''} maxWidth="max-w-3xl">
        {detail && (
          <div className="space-y-4 text-xs">
            <div className="flex flex-wrap gap-1.5 border-b pb-2">
              {[['overview', 'Overview & Progress'], ['employees', `Employees (${detail.assignments.length})`], ['comments', `Comments (${detail.comments.length})`], ['attachments', `Files (${detail.attachments.length})`], ['activity', 'Activity']].map(([k, lbl]) => (
                <button key={k} onClick={() => setDetailTab(k)} className={`px-3 py-1.5 rounded-lg font-semibold ${detailTab === k ? 'bg-brand-600 text-white' : 'text-slate-600 hover:bg-slate-100'}`}>
                  {lbl}
                </button>
              ))}
            </div>

            {detailTab === 'overview' && (
              <div className="space-y-4">
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 p-3 rounded-xl bg-slate-50 border">
                  <div><span className="text-slate-400">Status</span><p><Badge>{detail.task.status.replace(/_/g, ' ')}</Badge></p></div>
                  <div><span className="text-slate-400">Priority</span><p><Badge variant={PRIORITY_BADGE[detail.task.priority]}>{detail.task.priority}</Badge></p></div>
                  <div><span className="text-slate-400">Deadline</span><p className="font-semibold">{detail.task.deadline ? formatDateIST(detail.task.deadline) : 'Not set'}</p></div>
                  <div><span className="text-slate-400">Original Deadline</span><p className="font-semibold">{detail.task.original_deadline ? formatDateIST(detail.task.original_deadline) : '—'}</p></div>
                </div>
                <p className="text-slate-700 whitespace-pre-wrap">{detail.task.description || 'No description provided.'}</p>

                <div className="p-3 rounded-xl border space-y-2">
                  <div className="flex justify-between items-center">
                    <span className="font-bold">Update Progress</span>
                    <b className="text-brand-700">{progressVal}%</b>
                  </div>
                  <input type="range" min="0" max="100" step="5" value={progressVal} onChange={(e) => setProgressVal(Number(e.target.value))} className="w-full" />
                  <div className="flex gap-2">
                    <input value={progressNote} onChange={(e) => setProgressNote(e.target.value)} placeholder="Progress note..." className="flex-1 rounded-xl border border-slate-300 px-3 py-1.5" />
                    <Button size="sm" onClick={handleProgressSave}>Save Progress</Button>
                  </div>
                </div>

                <div className="p-3 rounded-xl bg-slate-50 border space-y-2">
                  <Input label="Submission / Review Comment" value={reviewComment} onChange={(e) => setReviewComment(e.target.value)} placeholder="Add completion notes or feedback..." />
                  <div className="flex flex-wrap gap-2">
                    {!isAdmin && detail.task.status !== 'DONE' && (
                      <Button size="sm" onClick={handleSubmitReview}><Send className="w-3.5 h-3.5" /> Submit for Admin Review</Button>
                    )}
                    {isAdmin && (
                      <>
                        <Button size="sm" onClick={() => handleAdminReview('APPROVED')}><CheckCircle2 className="w-3.5 h-3.5" /> Approve & Complete</Button>
                        <Button size="sm" variant="secondary" onClick={() => handleAdminReview('REVISION_REQUESTED')}><RotateCcw className="w-3.5 h-3.5" /> Request Revision</Button>
                        <Button size="sm" variant="danger" onClick={() => handleAdminReview('REJECTED')}><XCircle className="w-3.5 h-3.5" /> Reject</Button>
                      </>
                    )}
                  </div>
                </div>

                {isAdmin && (
                  <form onSubmit={handleExtendDeadline} className="p-3 rounded-xl border border-amber-200 bg-amber-50/40 flex flex-wrap gap-2 items-end">
                    <Input label="Extend Deadline" type="date" required value={extendDate} onChange={(e) => setExtendDate(e.target.value)} />
                    <div className="flex-1 min-w-[160px]"><Input label="Reason *" required value={extendReason} onChange={(e) => setExtendReason(e.target.value)} /></div>
                    <Button size="sm" type="submit" variant="secondary"><CalendarClock className="w-3.5 h-3.5" /> Extend</Button>
                  </form>
                )}
              </div>
            )}

            {detailTab === 'employees' && (
              <div className="space-y-3">
                <div className="divide-y border rounded-xl">
                  {detail.assignments.map((a) => (
                    <div key={a.id} className="p-3 flex justify-between">
                      <div><b>{a.employee_name}</b> <span className="font-mono text-slate-400">{a.employee_code}</span></div>
                      <Badge>{a.work_status} ({a.progress}%)</Badge>
                    </div>
                  ))}
                  {detail.assignments.length === 0 && <p className="p-4 text-center text-slate-400">No employees assigned yet.</p>}
                </div>
                <div className="border rounded-xl p-3 space-y-2">
                  <p className="font-bold">Assign Eligible Employees</p>
                  <div className="max-h-36 overflow-y-auto grid grid-cols-1 sm:grid-cols-2 gap-1.5">
                    {emps.filter((e) => e.is_active).map((e) => (
                      <label key={e.id} className="flex items-center gap-2">
                        <input type="checkbox" checked={assignEmpIds.includes(e.id)} onChange={() => setAssignEmpIds((prev) => prev.includes(e.id) ? prev.filter((x) => x !== e.id) : [...prev, e.id])} />
                        {e.full_name} ({e.employee_id})
                      </label>
                    ))}
                  </div>
                  <Button size="sm" onClick={handleAssignEmps} disabled={assignEmpIds.length === 0}>Assign Selected</Button>
                </div>
              </div>
            )}

            {detailTab === 'comments' && (
              <div className="space-y-3">
                <form onSubmit={handleAddComment} className="flex gap-2">
                  <input value={newComment} onChange={(e) => setNewComment(e.target.value)} placeholder="Write a comment..." className="flex-1 rounded-xl border border-slate-300 px-3 py-2" />
                  <Button type="submit" size="sm">Post</Button>
                </form>
                <div className="divide-y border rounded-xl max-h-60 overflow-y-auto">
                  {detail.comments.map((c) => (
                    <div key={c.id} className="p-3">
                      <div className="flex justify-between text-[11px] text-slate-500"><b>{c.author_name}</b><span>{formatDateTimeIST(c.created_at)}</span></div>
                      <p className="text-slate-800 mt-1">{c.comment}</p>
                    </div>
                  ))}
                  {detail.comments.length === 0 && <p className="p-4 text-center text-slate-400">No comments yet.</p>}
                </div>
              </div>
            )}

            {detailTab === 'attachments' && (
              <div className="space-y-3">
                <label className="cursor-pointer inline-flex items-center gap-1.5 px-3 py-2 rounded-xl border border-slate-300 font-semibold hover:bg-slate-50">
                  <Paperclip className="w-3.5 h-3.5" /> Upload File (PDF/DOC/XLS/PPT/IMG, max 15 MB)
                  <input type="file" accept=".pdf,.doc,.docx,.xls,.xlsx,.ppt,.pptx,.jpg,.jpeg,.png" className="hidden" onChange={(e) => handleFileUpload(e.target.files?.[0])} />
                </label>
                <div className="divide-y border rounded-xl">
                  {detail.attachments.map((f) => (
                    <div key={f.id} className="p-3 flex justify-between items-center">
                      <span><b>{f.original_name}</b> • {f.uploaded_by_name}</span>
                      <Button size="sm" variant="secondary" onClick={() => downloadAttachment(f)}>Download</Button>
                    </div>
                  ))}
                  {detail.attachments.length === 0 && <p className="p-4 text-center text-slate-400">No attachments uploaded yet.</p>}
                </div>
              </div>
            )}

            {detailTab === 'activity' && (
              <div className="divide-y border rounded-xl max-h-64 overflow-y-auto">
                {detail.activity.map((l) => (
                  <div key={l.id} className="p-3 flex justify-between gap-2">
                    <div><b>{l.action}</b> • {l.actor_name} {l.details ? `— ${l.details}` : ''}</div>
                    <span className="text-slate-400 shrink-0">{formatDateTimeIST(l.created_at)}</span>
                  </div>
                ))}
                {detail.activity.length === 0 && <p className="p-4 text-center text-slate-400">No activity recorded yet.</p>}
              </div>
            )}
          </div>
        )}
      </Modal>
    </div>
  );
}
