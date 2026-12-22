import { useCallback, useEffect, useState } from 'react';
import {
  Plus, Megaphone, Eye, Paperclip, Archive, CheckCircle2, Users, Pencil,
} from 'lucide-react';
import api from '../../api/client';
import { useAuth } from '../../context/AuthContext';
import { useToast } from '../../context/ToastContext';
import {
  Badge, Button, Card, EmptyState, Input, LoadingRows, Modal, PageHeader, Select, Textarea,
} from '../../components/ui';
import { formatDateIST, formatDateTimeIST } from '../../utils/format';

const CATEGORIES = ['GENERAL', 'IMPORTANT', 'HR_NOTICE', 'ATTENDANCE', 'HOLIDAY', 'MEETING', 'POLICY_UPDATE', 'TRAINING', 'EMERGENCY', 'OTHER'];
const PRIORITIES = ['NORMAL', 'IMPORTANT', 'URGENT'];
const PRIORITY_BADGE = { URGENT: 'danger', IMPORTANT: 'warning', NORMAL: 'default' };
const STATUS_BADGE = { PUBLISHED: 'success', SCHEDULED: 'info', DRAFT: 'default', EXPIRED: 'warning', ARCHIVED: 'default' };

const BLANK_FORM = {
  title: '', description: '', category: 'GENERAL', priority: 'NORMAL', status: 'PUBLISHED',
  audience_scope: 'ALL', target_manager_ids: [], target_department_ids: [], target_team_ids: [],
  publish_date: new Date().toISOString().slice(0, 10), expiry_date: '',
};

export default function AnnouncementsPage() {
  const { user } = useAuth();
  const isAdmin = user?.role === 'ADMIN';
  const toast = useToast();

  const [items, setItems] = useState([]);
  const [opts, setOpts] = useState({ managers: [], departments: [], teams: [] });
  const [loading, setLoading] = useState(true);
  const [statusFilter, setStatusFilter] = useState('ALL');

  const [formOpen, setFormOpen] = useState(false);
  const [editingId, setEditingId] = useState(null);
  const [form, setForm] = useState(BLANK_FORM);
  const [attachmentFile, setAttachmentFile] = useState(null);

  const [reading, setReading] = useState(null);
  const [receiptsModal, setReceiptsModal] = useState(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const reqs = [api.get('/api/announcements')];
      if (isAdmin) reqs.push(api.get('/api/announcements/options'));
      const [aRes, oRes] = await Promise.all(reqs);
      setItems(aRes.data || []);
      if (oRes?.data) setOpts(oRes.data);
    } catch (e) {
      toast.error(e.friendlyMessage);
    } finally {
      setLoading(false);
    }
  }, [isAdmin, toast]);

  useEffect(() => { load(); }, [load]);

  const toggleId = (field, id) => {
    setForm((prev) => {
      const list = prev[field] || [];
      return {
        ...prev,
        [field]: list.includes(id) ? list.filter((x) => x !== id) : [...list, id],
      };
    });
  };

  const openCreate = () => {
    setEditingId(null);
    setForm({ ...BLANK_FORM, publish_date: new Date().toISOString().slice(0, 10) });
    setAttachmentFile(null);
    setFormOpen(true);
  };

  const openEdit = (a) => {
    setEditingId(a.id);
    setForm({
      title: a.title,
      description: a.description,
      category: a.category,
      priority: a.priority,
      status: a.status === 'EXPIRED' ? 'PUBLISHED' : a.status,
      audience_scope: a.audience_scope,
      target_manager_ids: a.target_manager_ids || [],
      target_department_ids: a.target_department_ids || [],
      target_team_ids: a.target_team_ids || [],
      publish_date: a.publish_date || new Date().toISOString().slice(0, 10),
      expiry_date: a.expiry_date || '',
    });
    setAttachmentFile(null);
    setFormOpen(true);
  };

  const handleSave = async (e) => {
    e.preventDefault();
    const payload = {
      ...form,
      publish_date: form.publish_date || null,
      expiry_date: form.expiry_date || null,
    };
    try {
      let id = editingId;
      if (editingId) {
        await api.put(`/api/announcements/${editingId}`, payload);
        toast.success('Announcement updated');
      } else {
        const { data } = await api.post('/api/announcements', payload);
        id = data.id;
        toast.success('Announcement saved');
      }
      if (attachmentFile && id) {
        const fd = new FormData();
        fd.append('file', attachmentFile);
        await api.post(`/api/announcements/${id}/attachment`, fd, {
          headers: { 'Content-Type': 'multipart/form-data' },
        });
      }
      setFormOpen(false);
      setEditingId(null);
      setAttachmentFile(null);
      load();
    } catch (err) { toast.error(err.friendlyMessage); }
  };

  const handleArchive = async (a) => {
    if (!window.confirm(`Archive announcement "${a.title}"?`)) return;
    try {
      await api.post(`/api/announcements/${a.id}/archive`);
      toast.success('Announcement archived');
      load();
    } catch (err) { toast.error(err.friendlyMessage); }
  };

  const openRead = async (a) => {
    setReading(a);
    if (!isAdmin && !a.is_read) {
      try {
        await api.post(`/api/announcements/${a.id}/read`);
        load();
      } catch { /* ignore */ }
    }
  };

  const openReceipts = async (a) => {
    try {
      const { data } = await api.get(`/api/announcements/${a.id}/receipts`);
      setReceiptsModal(data);
    } catch (err) { toast.error(err.friendlyMessage); }
  };

  const downloadAttachment = async (a) => {
    try {
      const res = await api.get(`/api/announcements/${a.id}/attachment`, { responseType: 'blob' });
      const url = window.URL.createObjectURL(new Blob([res.data]));
      const link = document.createElement('a');
      link.href = url;
      link.download = a.attachment_name || 'attachment';
      document.body.appendChild(link);
      link.click();
      link.remove();
    } catch (err) { toast.error(err.friendlyMessage); }
  };

  const filtered = items.filter((a) => statusFilter === 'ALL' || a.status === statusFilter);
  const unreadCount = items.filter((a) => !a.is_read).length;

  return (
    <div className="space-y-5">
      <PageHeader
        title="Company Announcements"
        subtitle={
          isAdmin
            ? 'Create, target, schedule, publish & track read receipts across Managers, Departments, and Teams'
            : `${unreadCount} unread announcement${unreadCount === 1 ? '' : 's'} targeted to you`
        }
        actions={
          isAdmin && (
            <Button onClick={openCreate}>
              <Plus className="w-4 h-4" /> New Announcement
            </Button>
          )
        }
      />

      {isAdmin && (
        <div className="flex flex-wrap gap-2">
          {['ALL', 'PUBLISHED', 'SCHEDULED', 'DRAFT', 'EXPIRED', 'ARCHIVED'].map((st) => (
            <button key={st} onClick={() => setStatusFilter(st)} className={`px-3 py-1.5 rounded-xl text-xs font-semibold border transition ${statusFilter === st ? 'bg-brand-600 text-white border-brand-600' : 'bg-white text-slate-600 border-slate-200'}`}>
              {st}
            </button>
          ))}
        </div>
      )}

      {loading ? <Card><LoadingRows /></Card> : filtered.length === 0 ? (
        <Card><EmptyState title="No announcements available" subtitle={isAdmin ? 'Click "New Announcement" to broadcast a company notice.' : 'You are all caught up!'} /></Card>
      ) : (
        <div className="grid grid-cols-1 gap-4">
          {filtered.map((a) => (
            <Card key={a.id} className={`p-5 space-y-2.5 ${!isAdmin && !a.is_read ? 'border-l-4 border-l-brand-600' : ''}`}>
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div className="space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <Megaphone className="w-4 h-4 text-brand-600" />
                    <h3 className="text-base font-bold text-slate-900">{a.title}</h3>
                    <Badge variant={PRIORITY_BADGE[a.priority] || 'default'}>{a.priority}</Badge>
                    <Badge>{a.category}</Badge>
                    {isAdmin && <Badge variant={STATUS_BADGE[a.status] || 'default'}>{a.status}</Badge>}
                    {!isAdmin && (
                      <Badge variant={a.is_read ? 'success' : 'info'}>{a.is_read ? 'READ' : 'UNREAD'}</Badge>
                    )}
                  </div>
                  <p className="text-xs text-slate-500">
                    Published {formatDateIST(a.publish_date)} {a.expiry_date ? `• Expires ${formatDateIST(a.expiry_date)}` : ''} • By {a.published_by}
                  </p>
                </div>
                <div className="flex flex-wrap gap-2 text-xs">
                  <Button size="sm" variant="secondary" onClick={() => openRead(a)}><Eye className="w-3.5 h-3.5" /> Read</Button>
                  {a.has_attachment && (
                    <Button size="sm" variant="secondary" onClick={() => downloadAttachment(a)}><Paperclip className="w-3.5 h-3.5" /> Attachment</Button>
                  )}
                  {isAdmin && (
                    <>
                      <Button size="sm" variant="secondary" onClick={() => openReceipts(a)}><Users className="w-3.5 h-3.5" /> Receipts ({a.read_count ?? 0}/{a.target_count ?? 0})</Button>
                      <button onClick={() => openEdit(a)} className="px-2 py-1 text-slate-600 font-semibold hover:underline inline-flex items-center gap-1"><Pencil className="w-3 h-3" /> Edit</button>
                      {a.status !== 'ARCHIVED' && (
                        <button onClick={() => handleArchive(a)} className="px-2 py-1 text-rose-600 font-semibold hover:underline inline-flex items-center gap-1"><Archive className="w-3 h-3" /> Archive</button>
                      )}
                    </>
                  )}
                </div>
              </div>
              <p className="text-sm text-slate-700 line-clamp-2">{a.description}</p>
            </Card>
          ))}
        </div>
      )}

      {/* Create / Edit Announcement Modal (Admin Only) */}
      <Modal open={formOpen} onClose={() => setFormOpen(false)} title={editingId ? 'Edit Announcement' : 'Create Company Announcement'} maxWidth="max-w-2xl">
        <form onSubmit={handleSave} className="space-y-4 text-xs">
          <Input label="Title *" required value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} />
          <Textarea label="Announcement Content *" required value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} />
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <Select label="Category" value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })}>
              {CATEGORIES.map((c) => <option key={c} value={c}>{c.replace('_', ' ')}</option>)}
            </Select>
            <Select label="Priority" value={form.priority} onChange={(e) => setForm({ ...form, priority: e.target.value })}>
              {PRIORITIES.map((p) => <option key={p} value={p}>{p}</option>)}
            </Select>
            <Select label="Status" value={form.status} onChange={(e) => setForm({ ...form, status: e.target.value })}>
              <option value="PUBLISHED">Publish Now</option>
              <option value="DRAFT">Save as Draft</option>
              <option value="SCHEDULED">Scheduled</option>
            </Select>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <Input label="Publish Date" type="date" value={form.publish_date} onChange={(e) => setForm({ ...form, publish_date: e.target.value })} />
            <Input label="Expiry Date (optional)" type="date" value={form.expiry_date} onChange={(e) => setForm({ ...form, expiry_date: e.target.value })} />
          </div>

          <div className="p-3 rounded-xl bg-slate-50 border space-y-3">
            <Select label="Target Audience" value={form.audience_scope} onChange={(e) => setForm({ ...form, audience_scope: e.target.value })}>
              <option value="ALL">Entire Company (All Managers)</option>
              <option value="ALL_MANAGERS">All Managers</option>
              <option value="TARGETED">Selected Managers / Departments / Teams</option>
            </Select>
            {form.audience_scope === 'TARGETED' && (
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 pt-1">
                <div>
                  <p className="font-bold text-slate-700 mb-1">Managers</p>
                  <div className="max-h-32 overflow-y-auto space-y-1 bg-white border rounded-lg p-2">
                    {opts.managers.map((m) => (
                      <label key={m.id} className="flex items-center gap-1.5"><input type="checkbox" checked={form.target_manager_ids.includes(m.id)} onChange={() => toggleId('target_manager_ids', m.id)} /> {m.full_name}</label>
                    ))}
                  </div>
                </div>
                <div>
                  <p className="font-bold text-slate-700 mb-1">Departments</p>
                  <div className="max-h-32 overflow-y-auto space-y-1 bg-white border rounded-lg p-2">
                    {opts.departments.map((d) => (
                      <label key={d.id} className="flex items-center gap-1.5"><input type="checkbox" checked={form.target_department_ids.includes(d.id)} onChange={() => toggleId('target_department_ids', d.id)} /> {d.name}</label>
                    ))}
                  </div>
                </div>
                <div>
                  <p className="font-bold text-slate-700 mb-1">Teams</p>
                  <div className="max-h-32 overflow-y-auto space-y-1 bg-white border rounded-lg p-2">
                    {opts.teams.map((t) => (
                      <label key={t.id} className="flex items-center gap-1.5"><input type="checkbox" checked={form.target_team_ids.includes(t.id)} onChange={() => toggleId('target_team_ids', t.id)} /> {t.name}</label>
                    ))}
                  </div>
                </div>
              </div>
            )}
          </div>

          <div>
            <label className="block font-semibold text-slate-700 mb-1">Attachment (PDF, DOC/DOCX, XLS/XLSX, JPG/PNG, max 10 MB)</label>
            <input type="file" accept=".pdf,.doc,.docx,.xls,.xlsx,.jpg,.jpeg,.png" onChange={(e) => setAttachmentFile(e.target.files?.[0] || null)} className="text-xs" />
          </div>

          <div className="flex justify-end gap-2">
            <Button type="button" variant="secondary" onClick={() => setFormOpen(false)}>Cancel</Button>
            <Button type="submit">{editingId ? 'Save Changes' : 'Save Announcement'}</Button>
          </div>
        </form>
      </Modal>

      {/* Read Modal */}
      <Modal open={!!reading} onClose={() => setReading(null)} title={reading?.title || ''}>
        {reading && (
          <div className="space-y-4 text-sm">
            <div className="flex flex-wrap gap-2 text-xs">
              <Badge variant={PRIORITY_BADGE[reading.priority] || 'default'}>{reading.priority}</Badge>
              <Badge>{reading.category}</Badge>
              <span className="text-slate-500">Published {formatDateIST(reading.publish_date)}</span>
            </div>
            <p className="whitespace-pre-wrap text-slate-800 leading-relaxed">{reading.description}</p>
            {reading.has_attachment && (
              <Button size="sm" variant="secondary" onClick={() => downloadAttachment(reading)}>
                <Paperclip className="w-3.5 h-3.5" /> Download {reading.attachment_name}
              </Button>
            )}
            {!isAdmin && (
              <p className="text-xs text-emerald-700 inline-flex items-center gap-1"><CheckCircle2 className="w-4 h-4" /> Marked as read</p>
            )}
          </div>
        )}
      </Modal>

      {/* Admin Read Receipts Modal */}
      <Modal open={!!receiptsModal} onClose={() => setReceiptsModal(null)} title={`Read Receipts — ${receiptsModal?.title || ''}`}>
        {receiptsModal && (
          <div className="space-y-4 text-xs">
            <div>
              <p className="font-bold text-emerald-700 mb-1">Read ({receiptsModal.read.length})</p>
              <div className="border rounded-xl divide-y max-h-44 overflow-y-auto">
                {receiptsModal.read.map((u) => (
                  <div key={u.id} className="p-2.5 flex justify-between">
                    <span><b>{u.full_name}</b> ({u.email})</span>
                    <span className="text-slate-400">{formatDateTimeIST(u.read_at)}</span>
                  </div>
                ))}
                {receiptsModal.read.length === 0 && <p className="p-3 text-slate-400">No one has read this yet.</p>}
              </div>
            </div>
            <div>
              <p className="font-bold text-amber-700 mb-1">Unread ({receiptsModal.unread.length})</p>
              <div className="border rounded-xl divide-y max-h-44 overflow-y-auto">
                {receiptsModal.unread.map((u) => (
                  <div key={u.id} className="p-2.5">
                    <b>{u.full_name}</b> ({u.email})
                  </div>
                ))}
                {receiptsModal.unread.length === 0 && <p className="p-3 text-slate-400">All target Managers have read this!</p>}
              </div>
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
}
