import { useCallback, useEffect, useState } from 'react';
import { Plus, BookOpen, CheckCircle2, Archive, Pencil, Users } from 'lucide-react';
import api from '../../api/client';
import { useAuth } from '../../context/AuthContext';
import { useToast } from '../../context/ToastContext';
import {
  Badge, Button, Card, EmptyState, Input, LoadingRows, Modal, PageHeader, Select, Textarea,
} from '../../components/ui';
import { formatDateIST, formatDateTimeIST } from '../../utils/format';

const STATUS_BADGE = { PUBLISHED: 'success', DRAFT: 'default', ARCHIVED: 'warning' };

const BLANK_FORM = {
  title: '', category: 'General Company Policies', description: '',
  effective_date: new Date().toISOString().slice(0, 10), review_date: '',
  status: 'PUBLISHED', audience_scope: 'ALL_MANAGERS',
  target_manager_ids: [], target_department_ids: [], target_team_ids: [],
  requires_acknowledgement: true,
};

export default function CompanyRulesPage() {
  const { user } = useAuth();
  const isAdmin = user?.role === 'ADMIN';
  const toast = useToast();

  const [rules, setRules] = useState([]);
  const [categories, setCategories] = useState([]);
  const [opts, setOpts] = useState({ managers: [], departments: [], teams: [] });
  const [loading, setLoading] = useState(true);
  const [catFilter, setCatFilter] = useState('');

  const [formOpen, setFormOpen] = useState(false);
  const [editingId, setEditingId] = useState(null);
  const [form, setForm] = useState(BLANK_FORM);

  const [ackModal, setAckModal] = useState(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const reqs = [api.get('/api/rules'), api.get('/api/rules/categories')];
      if (isAdmin) reqs.push(api.get('/api/rules/options'));
      const [rRes, cRes, oRes] = await Promise.all(reqs);
      setRules(rRes.data || []);
      setCategories(cRes.data || []);
      if (oRes?.data) setOpts(oRes.data);
    } catch (e) { toast.error(e.friendlyMessage); }
    finally { setLoading(false); }
  }, [isAdmin, toast]);

  useEffect(() => { load(); }, [load]);

  const toggleId = (field, id) => {
    setForm((prev) => {
      const list = prev[field] || [];
      return { ...prev, [field]: list.includes(id) ? list.filter((x) => x !== id) : [...list, id] };
    });
  };

  const openEdit = (r) => {
    setEditingId(r.id);
    setForm({
      title: r.title, category: r.category, description: r.description,
      effective_date: r.effective_date || '', review_date: r.review_date || '',
      status: r.status, audience_scope: r.audience_scope,
      target_manager_ids: r.target_manager_ids || [],
      target_department_ids: r.target_department_ids || [],
      target_team_ids: r.target_team_ids || [],
      requires_acknowledgement: Boolean(r.requires_acknowledgement),
    });
    setFormOpen(true);
  };

  const handleSave = async (e) => {
    e.preventDefault();
    const payload = {
      ...form,
      effective_date: form.effective_date || null,
      review_date: form.review_date || null,
    };
    try {
      if (editingId) {
        await api.put(`/api/rules/${editingId}`, payload);
        toast.success('Company rule updated');
      } else {
        await api.post('/api/rules', payload);
        toast.success('Company rule created');
      }
      setFormOpen(false);
      setEditingId(null);
      load();
    } catch (err) { toast.error(err.friendlyMessage); }
  };

  const handleArchive = async (r) => {
    if (!window.confirm(`Archive rule "${r.title}"?`)) return;
    try {
      await api.post(`/api/rules/${r.id}/archive`);
      toast.success('Rule archived');
      load();
    } catch (err) { toast.error(err.friendlyMessage); }
  };

  const handleAcknowledge = async (r) => {
    try {
      await api.post(`/api/rules/${r.id}/acknowledge`);
      toast.success('Rule acknowledged');
      load();
    } catch (err) { toast.error(err.friendlyMessage); }
  };

  const openAckTracking = async (r) => {
    try {
      const { data } = await api.get(`/api/rules/${r.id}/acknowledgements`);
      setAckModal(data);
    } catch (err) { toast.error(err.friendlyMessage); }
  };

  const filtered = rules.filter((r) => !catFilter || r.category === catFilter);

  return (
    <div className="space-y-5">
      <PageHeader
        title="Company Rules & Policies"
        subtitle={
          isAdmin
            ? 'Rajevo Private Limited • Create, target, publish, archive & track Manager acknowledgements'
            : 'Read-only company rules and policies targeted to you'
        }
        actions={
          isAdmin && (
            <Button onClick={() => { setEditingId(null); setForm(BLANK_FORM); setFormOpen(true); }}>
              <Plus className="w-4 h-4" /> New Company Rule
            </Button>
          )
        }
      />

      <div className="flex flex-wrap gap-2 items-center">
        <select value={catFilter} onChange={(e) => setCatFilter(e.target.value)} className="rounded-xl border border-slate-300 px-3 py-2 text-xs bg-white">
          <option value="">All Rule Categories</option>
          {categories.map((c) => <option key={c.id} value={c.name}>{c.name}</option>)}
        </select>
      </div>

      {loading ? <Card><LoadingRows /></Card> : filtered.length === 0 ? (
        <Card><EmptyState title="No company rules found" subtitle={isAdmin ? 'Click "New Company Rule" to publish your first policy.' : 'No rules are currently targeted to your account.'} /></Card>
      ) : (
        <div className="grid grid-cols-1 gap-4">
          {filtered.map((r) => (
            <Card key={r.id} className="p-5 space-y-2.5">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <BookOpen className="w-4 h-4 text-brand-600" />
                    <h3 className="text-base font-bold text-slate-900">{r.title}</h3>
                    <Badge>{r.category}</Badge>
                    <Badge variant={STATUS_BADGE[r.status] || 'default'}>{r.status}</Badge>
                  </div>
                  <p className="text-xs text-slate-500 mt-1">
                    Effective: {r.effective_date ? formatDateIST(r.effective_date) : 'Immediate'}
                    {r.updated_at ? ` • Updated: ${formatDateIST(r.updated_at)}` : ''}
                  </p>
                </div>
                <div className="flex flex-wrap gap-2 text-xs">
                  {!isAdmin && r.requires_acknowledgement && (
                    r.is_acknowledged ? (
                      <Badge variant="success"><CheckCircle2 className="w-3 h-3 mr-1 inline" /> Acknowledged</Badge>
                    ) : (
                      <Button size="sm" onClick={() => handleAcknowledge(r)}>Acknowledge</Button>
                    )
                  )}
                  {isAdmin && (
                    <>
                      {r.requires_acknowledgement && (
                        <Button size="sm" variant="secondary" onClick={() => openAckTracking(r)}>
                          <Users className="w-3.5 h-3.5" /> Acknowledgements ({r.acknowledged_count ?? 0}/{r.target_count ?? 0})
                        </Button>
                      )}
                      <button onClick={() => openEdit(r)} className="px-2 py-1 text-slate-600 font-semibold hover:underline inline-flex items-center gap-1"><Pencil className="w-3 h-3" /> Edit</button>
                      {r.status !== 'ARCHIVED' && (
                        <button onClick={() => handleArchive(r)} className="px-2 py-1 text-rose-600 font-semibold hover:underline inline-flex items-center gap-1"><Archive className="w-3 h-3" /> Archive</button>
                      )}
                    </>
                  )}
                </div>
              </div>
              <p className="text-sm text-slate-700 whitespace-pre-wrap">{r.description}</p>
            </Card>
          ))}
        </div>
      )}

      {/* Create / Edit Rule Modal (Admin Only) */}
      <Modal open={formOpen} onClose={() => setFormOpen(false)} title={editingId ? 'Edit Company Rule' : 'New Company Rule'} maxWidth="max-w-2xl">
        <form onSubmit={handleSave} className="space-y-3 text-xs">
          <Input label="Rule Title *" required value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} />
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <Select label="Category" value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })}>
              {categories.map((c) => <option key={c.id} value={c.name}>{c.name}</option>)}
            </Select>
            <Select label="Status" value={form.status} onChange={(e) => setForm({ ...form, status: e.target.value })}>
              <option value="PUBLISHED">Published</option>
              <option value="DRAFT">Draft</option>
              <option value="ARCHIVED">Archived</option>
            </Select>
            <Input label="Effective Date" type="date" value={form.effective_date} onChange={(e) => setForm({ ...form, effective_date: e.target.value })} />
            <Input label="Review Date (optional)" type="date" value={form.review_date} onChange={(e) => setForm({ ...form, review_date: e.target.value })} />
          </div>
          <Textarea label="Detailed Rule Description *" required value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} />
          <label className="flex items-center gap-2 font-semibold text-slate-700">
            <input type="checkbox" checked={form.requires_acknowledgement} onChange={(e) => setForm({ ...form, requires_acknowledgement: e.target.checked })} />
            Require Manager acknowledgement
          </label>
          <div className="p-3 rounded-xl bg-slate-50 border space-y-2">
            <Select label="Target Audience" value={form.audience_scope} onChange={(e) => setForm({ ...form, audience_scope: e.target.value })}>
              <option value="ALL_MANAGERS">All Managers</option>
              <option value="TARGETED">Selected Managers / Departments / Teams</option>
            </Select>
            {form.audience_scope === 'TARGETED' && (
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-2 pt-1">
                <div className="bg-white border rounded-lg p-2 max-h-32 overflow-y-auto space-y-1">
                  <p className="font-bold">Managers</p>
                  {opts.managers.map((m) => (
                    <label key={m.id} className="flex items-center gap-1.5"><input type="checkbox" checked={form.target_manager_ids.includes(m.id)} onChange={() => toggleId('target_manager_ids', m.id)} /> {m.full_name}</label>
                  ))}
                </div>
                <div className="bg-white border rounded-lg p-2 max-h-32 overflow-y-auto space-y-1">
                  <p className="font-bold">Departments</p>
                  {opts.departments.map((d) => (
                    <label key={d.id} className="flex items-center gap-1.5"><input type="checkbox" checked={form.target_department_ids.includes(d.id)} onChange={() => toggleId('target_department_ids', d.id)} /> {d.name}</label>
                  ))}
                </div>
                <div className="bg-white border rounded-lg p-2 max-h-32 overflow-y-auto space-y-1">
                  <p className="font-bold">Teams</p>
                  {opts.teams.map((t) => (
                    <label key={t.id} className="flex items-center gap-1.5"><input type="checkbox" checked={form.target_team_ids.includes(t.id)} onChange={() => toggleId('target_team_ids', t.id)} /> {t.name}</label>
                  ))}
                </div>
              </div>
            )}
          </div>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="secondary" onClick={() => setFormOpen(false)}>Cancel</Button>
            <Button type="submit">{editingId ? 'Save Changes' : 'Save Rule'}</Button>
          </div>
        </form>
      </Modal>

      {/* Admin Acknowledgement Tracking Modal */}
      <Modal open={!!ackModal} onClose={() => setAckModal(null)} title={`Acknowledgements — ${ackModal?.title || ''}`}>
        {ackModal && (
          <div className="space-y-4 text-xs">
            <div>
              <p className="font-bold text-emerald-700 mb-1">Acknowledged ({ackModal.acknowledged.length})</p>
              <div className="border rounded-xl divide-y max-h-40 overflow-y-auto">
                {ackModal.acknowledged.map((u) => (
                  <div key={u.id} className="p-2.5 flex justify-between">
                    <span><b>{u.full_name}</b> ({u.email})</span>
                    <span className="text-slate-400">{formatDateTimeIST(u.acknowledged_at)}</span>
                  </div>
                ))}
                {ackModal.acknowledged.length === 0 && <p className="p-3 text-slate-400">No acknowledgements yet.</p>}
              </div>
            </div>
            <div>
              <p className="font-bold text-amber-700 mb-1">Pending ({ackModal.pending.length})</p>
              <div className="border rounded-xl divide-y max-h-40 overflow-y-auto">
                {ackModal.pending.map((u) => (
                  <div key={u.id} className="p-2.5"><b>{u.full_name}</b> ({u.email})</div>
                ))}
                {ackModal.pending.length === 0 && <p className="p-3 text-slate-400">All targeted Managers have acknowledged.</p>}
              </div>
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
}
