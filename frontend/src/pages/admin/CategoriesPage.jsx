import { useCallback, useEffect, useState } from 'react';
import { Plus, Pencil, Layers } from 'lucide-react';
import api from '../../api/client';
import { useToast } from '../../context/ToastContext';
import { Badge, Button, Card, Input, LoadingRows, Modal, PageHeader, Select } from '../../components/ui';

export default function CategoriesPage() {
  const toast = useToast();
  const [cats, setCats] = useState([]);
  const [depts, setDepts] = useState([]);
  const [loading, setLoading] = useState(true);
  const [open, setOpen] = useState(false);
  const [editingId, setEditingId] = useState(null);
  const [form, setForm] = useState({ code: '', name: '', id_prefix: '', description: '', department_id: '', is_active: true });

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [cRes, dRes] = await Promise.all([
        api.get('/api/categories'),
        api.get('/api/organization/departments'),
      ]);
      setCats(cRes.data);
      setDepts(dRes.data);
    } catch (e) {
      toast.error(e.friendlyMessage);
    } finally {
      setLoading(false);
    }
  }, [toast]);

  useEffect(() => { load(); }, [load]);

  const handleSave = async (e) => {
    e.preventDefault();
    const payload = {
      ...form,
      department_id: form.department_id ? Number(form.department_id) : null,
    };
    try {
      if (editingId) {
        await api.put(`/api/categories/${editingId}`, payload);
        toast.success('Category updated');
      } else {
        await api.post('/api/categories', payload);
        toast.success('Employee category created');
      }
      setOpen(false);
      setEditingId(null);
      load();
    } catch (err) {
      toast.error(err.friendlyMessage);
    }
  };

  return (
    <div className="space-y-5">
      <PageHeader
        title="Employee Categories & Workforce"
        subtitle="Manage Technical, Non-Technical, Housekeeping, Cooking, Security, and custom categories with unique Employee ID prefixes"
        actions={
          <Button onClick={() => { setEditingId(null); setForm({ code: '', name: '', id_prefix: '', description: '', department_id: '', is_active: true }); setOpen(true); }}>
            <Plus className="w-4 h-4" /> New Category
          </Button>
        }
      />

      {loading ? <Card><LoadingRows /></Card> : (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
          {cats.map((c) => (
            <Card key={c.id} className="p-5 space-y-2.5">
              <div className="flex items-start justify-between gap-2">
                <div className="flex items-center gap-2.5">
                  <div className="w-9 h-9 rounded-xl bg-brand-50 text-brand-600 flex items-center justify-center shrink-0">
                    <Layers className="w-4 h-4" />
                  </div>
                  <div>
                    <h3 className="text-sm font-bold text-slate-900">{c.name}</h3>
                    <p className="text-[11px] font-mono text-brand-700">RAJEVO-{c.id_prefix}-0001</p>
                  </div>
                </div>
                <Badge>{c.is_active ? 'ACTIVE' : 'INACTIVE'}</Badge>
              </div>
              <p className="text-xs text-slate-500">{c.description || 'Workforce category'}</p>
              <div className="pt-2 border-t border-slate-100 flex items-center justify-between text-xs text-slate-600">
                <span>Dept: <b>{c.department_name || 'All'}</b></span>
                <span><b>{c.active_employees_count}</b> active / {c.employees_count} total</span>
              </div>
              <div className="flex justify-end">
                <button
                  onClick={() => {
                    setEditingId(c.id);
                    setForm({
                      code: c.code, name: c.name, id_prefix: c.id_prefix,
                      description: c.description || '', department_id: c.department_id ? String(c.department_id) : '',
                      is_active: c.is_active,
                    });
                    setOpen(true);
                  }}
                  className="text-xs font-semibold text-brand-600 hover:underline inline-flex items-center gap-1"
                >
                  <Pencil className="w-3 h-3" /> Edit
                </button>
              </div>
            </Card>
          ))}
        </div>
      )}

      <Modal open={open} onClose={() => setOpen(false)} title={editingId ? 'Edit Employee Category' : 'Create Employee Category'}>
        <form onSubmit={handleSave} className="space-y-4">
          <Input label="Category Name *" required placeholder="e.g. Drivers & Logistics" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
          <div className="grid grid-cols-2 gap-3">
            <Input label="Category Code *" required placeholder="e.g. DRIVERS" value={form.code} onChange={(e) => setForm({ ...form, code: e.target.value })} />
            <Input label="Employee ID Prefix *" required placeholder="e.g. DRIVER" value={form.id_prefix} onChange={(e) => setForm({ ...form, id_prefix: e.target.value })} />
          </div>
          <p className="text-[11px] text-slate-500">
            Generated Employee ID preview: <b className="font-mono text-brand-700">RAJEVO-{(form.id_prefix || 'PREFIX').toUpperCase().replace(/[^A-Z0-9]/g, '')}-0001</b>
          </p>
          <Select label="Linked Department (optional)" value={form.department_id} onChange={(e) => setForm({ ...form, department_id: e.target.value })}>
            <option value="">Any / Cross-Department</option>
            {depts.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
          </Select>
          <Input label="Description" value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} />
          <div className="flex justify-end gap-2">
            <Button type="button" variant="secondary" onClick={() => setOpen(false)}>Cancel</Button>
            <Button type="submit">{editingId ? 'Save Changes' : 'Create Category'}</Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
