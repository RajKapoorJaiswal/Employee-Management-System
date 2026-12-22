import { useCallback, useEffect, useState } from 'react';
import { Plus, Shield, KeyRound, Eye, EyeOff, Wand2, Copy, Check } from 'lucide-react';
import api from '../../api/client';
import { useToast } from '../../context/ToastContext';
import {
  Badge, Button, Card, Input, LoadingRows, Modal, PageHeader, Select, TableWrap,
} from '../../components/ui';

function generateStrongPassword(len = 14) {
  const chars = 'ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789!@#$%&*';
  const arr = new Uint32Array(len);
  window.crypto.getRandomValues(arr);
  return Array.from(arr, (n) => chars[n % chars.length]).join('');
}

export default function ManagersPermissionsPage() {
  const toast = useToast();
  const [managers, setManagers] = useState([]);
  const [catalog, setCatalog] = useState([]);
  const [depts, setDepts] = useState([]);
  const [loading, setLoading] = useState(true);

  const [createOpen, setCreateOpen] = useState(false);
  const [showPwd, setShowPwd] = useState(false);
  const [confirmPassword, setConfirmPassword] = useState('');
  const [permTarget, setPermTarget] = useState(null);
  const [selectedPerms, setSelectedPerms] = useState([]);

  const [resetTarget, setResetTarget] = useState(null);
  const [newPassword, setNewPassword] = useState('');
  const [confirmResetPwd, setConfirmResetPwd] = useState('');
  const [showResetPwd, setShowResetPwd] = useState(false);

  const [oneTimeReveal, setOneTimeReveal] = useState(null); // { email, password, title }
  const [copied, setCopied] = useState(false);

  const [form, setForm] = useState({
    full_name: '', email: '', password: '', designation: 'Engineering Manager', department_id: '', is_team_leader: false,
  });

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [mRes, cRes, dRes] = await Promise.all([
        api.get('/api/managers'),
        api.get('/api/managers/permissions/catalog'),
        api.get('/api/organization/departments'),
      ]);
      setManagers(mRes.data);
      setCatalog(cRes.data);
      setDepts(dRes.data);
    } catch (e) {
      toast.error(e.friendlyMessage);
    } finally {
      setLoading(false);
    }
  }, [toast]);

  useEffect(() => { load(); }, [load]);

  const handleCopy = async (text) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      toast.success('Copied to clipboard');
      setTimeout(() => setCopied(false), 2000);
    } catch {
      toast.error('Unable to copy automatically — please select and copy manually.');
    }
  };

  const handleCreate = async (e) => {
    e.preventDefault();
    if (form.password !== confirmPassword) {
      toast.error('Password and Confirm Password do not match.');
      return;
    }
    const tempPwd = form.password;
    const targetEmail = form.email;
    try {
      await api.post('/api/managers', {
        ...form,
        department_id: form.department_id ? Number(form.department_id) : null,
      });
      toast.success('Manager account created');
      setCreateOpen(false);
      setOneTimeReveal({ title: 'Manager Account Created', email: targetEmail, password: tempPwd });
      setForm({ full_name: '', email: '', password: '', designation: 'Engineering Manager', department_id: '', is_team_leader: false });
      setConfirmPassword('');
      setShowPwd(false);
      load();
    } catch (err) {
      toast.error(err.friendlyMessage);
    }
  };

  const openPerms = (m) => {
    setPermTarget(m);
    setSelectedPerms(m.permissions || []);
  };

  const togglePerm = (code) => {
    setSelectedPerms((prev) => prev.includes(code) ? prev.filter((c) => c !== code) : [...prev, code]);
  };

  const savePerms = async () => {
    try {
      await api.put(`/api/managers/${permTarget.id}/permissions`, { permissions: selectedPerms });
      toast.success(`Updated permissions for ${permTarget.full_name}`);
      setPermTarget(null);
      load();
    } catch (err) {
      toast.error(err.friendlyMessage);
    }
  };

  const handleResetPassword = async (e) => {
    e.preventDefault();
    if (newPassword !== confirmResetPwd) {
      toast.error('New password and Confirm Password do not match.');
      return;
    }
    const tempPwd = newPassword;
    const targetEmail = resetTarget.email;
    try {
      await api.post(`/api/managers/${resetTarget.id}/reset-password`, { new_password: tempPwd });
      toast.success(`Temporary password issued for ${targetEmail}`);
      setResetTarget(null);
      setNewPassword('');
      setConfirmResetPwd('');
      setShowResetPwd(false);
      setOneTimeReveal({ title: 'Temporary Password Issued (24h)', email: targetEmail, password: tempPwd });
    } catch (err) {
      toast.error(err.friendlyMessage);
    }
  };

  return (
    <div className="space-y-5">
      <PageHeader
        title="Managers & Team Leaders"
        subtitle="Manage Manager accounts, Team Leader designations, temporary passwords, and granular backend-enforced permissions"
        actions={<Button onClick={() => setCreateOpen(true)}><Plus className="w-4 h-4" /> Create Manager</Button>}
      />

      <Card>
        {loading ? <LoadingRows /> : (
          <TableWrap>
            <table className="w-full text-left border-collapse min-w-[720px]">
              <thead className="bg-slate-50 border-b border-slate-200 text-[11px] font-bold uppercase text-slate-500">
                <tr>
                  <th className="px-4 py-3">Manager</th>
                  <th className="px-4 py-3">Designation</th>
                  <th className="px-4 py-3">Department / Teams</th>
                  <th className="px-4 py-3">Permissions</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 text-sm">
                {managers.map((m) => (
                  <tr key={m.id} className="hover:bg-slate-50/70">
                    <td className="px-4 py-3">
                      <p className="font-semibold text-slate-900">{m.full_name}</p>
                      <p className="text-xs text-slate-500">{m.email}</p>
                    </td>
                    <td className="px-4 py-3 text-xs">
                      <p className="font-medium text-slate-800">{m.designation}</p>
                      {m.is_team_leader && <Badge variant="info">Team Leader</Badge>}
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-600">
                      <p>{m.department_name || '—'}</p>
                      <p className="text-slate-400">{m.assigned_teams.length} team(s) • {m.assigned_employees_count} emp</p>
                    </td>
                    <td className="px-4 py-3 text-xs font-semibold text-slate-700">{m.permissions.length} granted</td>
                    <td className="px-4 py-3"><Badge>{m.is_active ? 'ACTIVE' : 'INACTIVE'}</Badge></td>
                    <td className="px-4 py-3 text-right whitespace-nowrap space-x-3">
                      <button onClick={() => openPerms(m)} className="inline-flex items-center gap-1 text-xs font-semibold text-brand-600 hover:underline">
                        <Shield className="w-3.5 h-3.5" /> Permissions
                      </button>
                      <button onClick={() => { setResetTarget(m); setNewPassword(''); setConfirmResetPwd(''); }} className="inline-flex items-center gap-1 text-xs font-semibold text-slate-600 hover:text-slate-900">
                        <KeyRound className="w-3.5 h-3.5" /> Reset Pwd
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </TableWrap>
        )}
      </Card>

      {/* Create Manager Modal */}
      <Modal open={createOpen} onClose={() => setCreateOpen(false)} title="Create Manager Account">
        <form onSubmit={handleCreate} className="space-y-4">
          <Input label="Full Name *" required value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} />
          <Input label="Work Email *" type="email" required value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />
          <div className="space-y-1.5">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold text-slate-700">Temporary Password * (min 8 chars)</span>
              <button
                type="button"
                onClick={() => {
                  const g = generateStrongPassword(14);
                  setForm({ ...form, password: g });
                  setConfirmPassword(g);
                  setShowPwd(true);
                }}
                className="inline-flex items-center gap-1 text-[11px] font-semibold text-brand-600 hover:underline"
              >
                <Wand2 className="w-3 h-3" /> Generate Secure Password
              </button>
            </div>
            <div className="relative">
              <input
                type={showPwd ? 'text' : 'password'}
                required
                minLength={8}
                value={form.password}
                onChange={(e) => setForm({ ...form, password: e.target.value })}
                className="w-full rounded-xl border border-slate-300 px-3.5 py-2 pr-10 text-sm"
              />
              <button type="button" onClick={() => setShowPwd((v) => !v)} className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-700" aria-label={showPwd ? 'Hide password' : 'Show password'}>
                {showPwd ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
              </button>
            </div>
          </div>
          <Input label="Confirm Password *" type={showPwd ? 'text' : 'password'} required minLength={8} value={confirmPassword} onChange={(e) => setConfirmPassword(e.target.value)} />
          <Input label="Designation" value={form.designation} onChange={(e) => setForm({ ...form, designation: e.target.value })} />
          <Select label="Primary Department" value={form.department_id} onChange={(e) => setForm({ ...form, department_id: e.target.value })}>
            <option value="">Select department</option>
            {depts.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
          </Select>
          <label className="inline-flex items-center gap-2 text-xs font-medium text-slate-700">
            <input type="checkbox" checked={form.is_team_leader} onChange={(e) => setForm({ ...form, is_team_leader: e.target.checked })} />
            Has Team Leader responsibilities (stays inside Manager portal)
          </label>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="secondary" onClick={() => setCreateOpen(false)}>Cancel</Button>
            <Button type="submit">Create Manager</Button>
          </div>
        </form>
      </Modal>

      {/* One-Time Temporary Password Display Modal */}
      <Modal open={!!oneTimeReveal} onClose={() => setOneTimeReveal(null)} title={oneTimeReveal?.title || 'Temporary Password'}>
        {oneTimeReveal && (
          <div className="space-y-4 text-xs">
            <div className="rounded-xl bg-amber-50 border border-amber-200 p-3.5 text-amber-900">
              <b>Save or share this password now.</b> For security, it is stored only as an Argon2 hash and will <b>not</b> be shown again.
            </div>
            <div className="bg-slate-50 border border-slate-200 rounded-xl p-4 space-y-2">
              <p><span className="text-slate-500">Email:</span> <b className="font-mono">{oneTimeReveal.email}</b></p>
              <div className="flex items-center justify-between gap-2 pt-1">
                <code className="text-sm font-bold text-slate-900 bg-white border border-slate-200 px-3 py-1.5 rounded-lg break-all flex-1">{oneTimeReveal.password}</code>
                <Button type="button" size="sm" variant="secondary" onClick={() => handleCopy(oneTimeReveal.password)}>
                  {copied ? <Check className="w-3.5 h-3.5 text-emerald-600" /> : <Copy className="w-3.5 h-3.5" />}
                  {copied ? 'Copied' : 'Copy'}
                </Button>
              </div>
            </div>
            <div className="flex justify-end">
              <Button onClick={() => setOneTimeReveal(null)}>Done</Button>
            </div>
          </div>
        )}
      </Modal>

      {/* Permissions Modal */}
      <Modal open={!!permTarget} onClose={() => setPermTarget(null)} title={`Permissions — ${permTarget?.full_name || ''}`} maxWidth="max-w-2xl">
        <div className="space-y-4">
          <p className="text-xs text-slate-500">All permissions are enforced strictly by FastAPI backend APIs. Changes take effect immediately.</p>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 max-h-[50vh] overflow-y-auto pr-1">
            {catalog.map((p) => (
              <label key={p.code} className="flex items-start gap-2.5 p-2.5 rounded-xl border border-slate-200 hover:bg-slate-50 cursor-pointer text-xs">
                <input type="checkbox" checked={selectedPerms.includes(p.code)} onChange={() => togglePerm(p.code)} className="mt-0.5 rounded border-slate-300 text-brand-600" />
                <div>
                  <p className="font-semibold text-slate-800">{p.name}</p>
                  <p className="text-slate-500 text-[11px]">{p.category} • {p.code}</p>
                </div>
              </label>
            ))}
          </div>
          <div className="flex justify-end gap-2 pt-2 border-t border-slate-200">
            <Button variant="secondary" onClick={() => setPermTarget(null)}>Cancel</Button>
            <Button onClick={savePerms}>Save Permissions</Button>
          </div>
        </div>
      </Modal>

      {/* Reset Manager Password Modal */}
      <Modal open={!!resetTarget} onClose={() => setResetTarget(null)} title={`Reset Password — ${resetTarget?.full_name || ''}`}>
        <form onSubmit={handleResetPassword} className="space-y-4">
          <div className="space-y-1.5">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold text-slate-700">New Temporary Password *</span>
              <button
                type="button"
                onClick={() => {
                  const g = generateStrongPassword(14);
                  setNewPassword(g);
                  setConfirmResetPwd(g);
                  setShowResetPwd(true);
                }}
                className="inline-flex items-center gap-1 text-[11px] font-semibold text-brand-600 hover:underline"
              >
                <Wand2 className="w-3 h-3" /> Generate Secure
              </button>
            </div>
            <div className="relative">
              <input type={showResetPwd ? 'text' : 'password'} required minLength={8} value={newPassword} onChange={(e) => setNewPassword(e.target.value)} className="w-full rounded-xl border border-slate-300 px-3.5 py-2 pr-10 text-sm" />
              <button type="button" onClick={() => setShowResetPwd((v) => !v)} className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-700">
                {showResetPwd ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
              </button>
            </div>
          </div>
          <Input label="Confirm Temporary Password *" type={showResetPwd ? 'text' : 'password'} required minLength={8} value={confirmResetPwd} onChange={(e) => setConfirmResetPwd(e.target.value)} />
          <div className="flex justify-end gap-2">
            <Button type="button" variant="secondary" onClick={() => setResetTarget(null)}>Cancel</Button>
            <Button type="submit">Issue Temporary Password</Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
