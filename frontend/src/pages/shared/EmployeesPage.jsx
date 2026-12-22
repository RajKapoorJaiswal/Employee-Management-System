import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  Plus, Search, Download, Eye, Pencil, UserMinus, UserCircle, UsersRound, Camera, Trash2,
} from 'lucide-react';
import api from '../../api/client';
import { useAuth } from '../../context/AuthContext';
import { useToast } from '../../context/ToastContext';
import {
  Badge, Button, Card, EmptyState, Input, LoadingRows, Modal, PageHeader, Select, TableWrap, Textarea,
} from '../../components/ui';
import { formatDateIST, formatDateTimeIST } from '../../utils/format';

const show = (v) => (v !== null && v !== undefined && String(v).trim() !== '' ? v : 'Not provided');

const BLANK_FORM = {
  full_name: '', company_email: '', personal_email: '', phone: '', alt_phone: '',
  date_of_birth: '', gender: '', marital_status: '', nationality: '',
  emergency_contact_name: '', emergency_contact_phone: '',
  designation: '', specialization: '', joining_date: new Date().toISOString().slice(0, 10),
  department_id: '', reporting_manager_id: '', team_id: '', annual_ctc: '',
  address: '', permanent_address: '', bank_name: '', account_holder_name: '',
  account_number: '', ifsc_code: '', pan_number: '', uan_number: '',
  skills: '', education: '', qualifications: '', previous_experience: '', certifications: '', bio: '',
};

export default function EmployeesPage() {
  const { user, hasPermission } = useAuth();
  const toast = useToast();
  const isAdmin = user?.role === 'ADMIN';
  const canEditMgr = isAdmin || hasPermission('employees.edit') || hasPermission('employees.edit_personal') || hasPermission('employees.edit_contact') || hasPermission('employees.edit_education_skills');
  const canEditPhoto = isAdmin || hasPermission('employees.edit_photo') || hasPermission('employees.edit');

  const [items, setItems] = useState([]);
  const [total, setTotal] = useState(0);
  const [depts, setDepts] = useState([]);
  const [opts, setOpts] = useState({ departments: [], managers: [], specializations: [] });
  const [search, setSearch] = useState('');
  const [deptFilter, setDeptFilter] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [loading, setLoading] = useState(true);

  const [createOpen, setCreateOpen] = useState(false);
  const [editingId, setEditingId] = useState(null);
  const [editingEmpCode, setEditingEmpCode] = useState('');
  const [detailEmp, setDetailEmp] = useState(null);
  const [detailTab, setDetailTab] = useState('personal');
  const [empDocs, setEmpDocs] = useState([]);
  const [resignEmp, setResignEmp] = useState(null);
  const [resignForm, setResignForm] = useState({
    employment_status: 'RESIGNED',
    resignation_date: new Date().toISOString().slice(0, 10),
    exit_date: '',
    reason: '',
  });
  const [form, setForm] = useState(BLANK_FORM);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const params = { page_size: 100 };
      if (search) params.search = search;
      if (deptFilter) params.department_id = deptFilter;
      if (statusFilter) params.status = statusFilter;
      const reqs = [
        api.get('/api/employees', { params }),
        api.get('/api/organization/departments'),
      ];
      if (isAdmin) reqs.push(api.get('/api/employees/assignment-options'));
      const [empRes, deptRes, optRes] = await Promise.all(reqs);
      setItems(empRes.data.items);
      setTotal(empRes.data.total);
      setDepts(deptRes.data);
      if (optRes?.data) setOpts(optRes.data);
    } catch (e) {
      toast.error(e.friendlyMessage);
    } finally {
      setLoading(false);
    }
  }, [search, deptFilter, statusFilter, isAdmin, toast]);

  useEffect(() => { load(); }, [load]);

  const selectedManager = useMemo(() => {
    if (!form.reporting_manager_id) return null;
    return opts.managers.find((m) => String(m.id) === String(form.reporting_manager_id)) || null;
  }, [form.reporting_manager_id, opts.managers]);

  const compatibleTeams = useMemo(() => {
    if (!selectedManager) return [];
    if (!form.department_id) return selectedManager.teams;
    const filtered = selectedManager.teams.filter((t) => String(t.department_id) === String(form.department_id));
    return filtered.length ? filtered : selectedManager.teams;
  }, [selectedManager, form.department_id]);

  const handleManagerChange = (managerId) => {
    const mgr = opts.managers.find((m) => String(m.id) === String(managerId));
    setForm((prev) => ({
      ...prev,
      reporting_manager_id: managerId,
      department_id: prev.department_id || (mgr?.department_id ? String(mgr.department_id) : ''),
      team_id: '',
    }));
  };

  const openCreate = () => {
    setEditingId(null);
    setEditingEmpCode('');
    setForm({ ...BLANK_FORM, joining_date: new Date().toISOString().slice(0, 10) });
    setCreateOpen(true);
  };

  const openEdit = async (emp) => {
    try {
      const { data } = await api.get(`/api/employees/${emp.id}`);
      const e = data.employee;
      setEditingId(e.id);
      setEditingEmpCode(e.employee_id);
      setForm({
        full_name: e.full_name || '',
        company_email: e.company_email || '',
        personal_email: e.personal_email || '',
        phone: e.phone || '',
        alt_phone: e.alt_phone || '',
        date_of_birth: e.date_of_birth || '',
        gender: e.gender || '',
        marital_status: e.marital_status || '',
        nationality: e.nationality || '',
        emergency_contact_name: e.emergency_contact_name || '',
        emergency_contact_phone: e.emergency_contact_phone || '',
        designation: e.designation || '',
        specialization: e.specialization || '',
        joining_date: e.joining_date || new Date().toISOString().slice(0, 10),
        department_id: e.department_id ? String(e.department_id) : '',
        reporting_manager_id: e.reporting_manager_id ? String(e.reporting_manager_id) : '',
        team_id: e.team_id ? String(e.team_id) : '',
        annual_ctc: e.annual_ctc != null ? String(e.annual_ctc) : '',
        address: e.address || '',
        permanent_address: e.permanent_address || '',
        bank_name: e.bank_name || '',
        account_holder_name: e.account_holder_name || '',
        account_number: e.account_number || '',
        ifsc_code: e.ifsc_code || '',
        pan_number: e.pan_number || '',
        uan_number: e.uan_number || '',
        skills: e.skills || '',
        education: e.education || '',
        qualifications: e.qualifications || '',
        previous_experience: e.previous_experience || '',
        certifications: e.certifications || '',
        bio: e.bio || '',
      });
      setCreateOpen(true);
    } catch (err) {
      toast.error(err.friendlyMessage);
    }
  };

  const handleSave = async (e) => {
    e.preventDefault();
    try {
      if (editingId) {
        const payload = isAdmin ? {
          ...form,
          department_id: form.department_id ? Number(form.department_id) : null,
          reporting_manager_id: form.reporting_manager_id ? Number(form.reporting_manager_id) : null,
          team_id: form.team_id ? Number(form.team_id) : null,
          annual_ctc: form.annual_ctc ? Number(form.annual_ctc) : null,
          personal_email: form.personal_email || null,
          date_of_birth: form.date_of_birth || null,
        } : {
          full_name: form.full_name,
          phone: form.phone || null,
          alt_phone: form.alt_phone || null,
          personal_email: form.personal_email || null,
          address: form.address || null,
          gender: form.gender || null,
          date_of_birth: form.date_of_birth || null,
          marital_status: form.marital_status || null,
          nationality: form.nationality || null,
          emergency_contact_name: form.emergency_contact_name || null,
          emergency_contact_phone: form.emergency_contact_phone || null,
          education: form.education || null,
          qualifications: form.qualifications || null,
          skills: form.skills || null,
          certifications: form.certifications || null,
          previous_experience: form.previous_experience || null,
          bio: form.bio || null,
        };
        if (isAdmin) {
          delete payload.company_email;
          delete payload.joining_date;
        }
        await api.put(`/api/employees/${editingId}`, payload);
        toast.success('Employee profile updated');
      } else {
        const payload = {
          ...form,
          department_id: form.department_id ? Number(form.department_id) : null,
          reporting_manager_id: form.reporting_manager_id ? Number(form.reporting_manager_id) : null,
          team_id: form.team_id ? Number(form.team_id) : null,
          annual_ctc: form.annual_ctc ? Number(form.annual_ctc) : null,
          personal_email: form.personal_email || null,
          date_of_birth: form.date_of_birth || null,
        };
        await api.post('/api/employees', payload);
        toast.success('Employee created and assigned successfully');
      }
      setCreateOpen(false);
      setEditingId(null);
      load();
      if (detailEmp?.employee?.id === editingId) openDetail(editingId);
    } catch (err) {
      toast.error(err.friendlyMessage);
    }
  };

  const handlePhotoUpload = async (empId, file) => {
    if (!file) return;
    const fd = new FormData();
    fd.append('file', file);
    try {
      const { data } = await api.post(`/api/employees/${empId}/photo`, fd, {
        headers: { 'Content-Type': 'multipart/form-data' },
      });
      toast.success(data.message);
      load();
      if (detailEmp?.employee?.id === empId) openDetail(empId);
    } catch (err) {
      toast.error(err.friendlyMessage);
    }
  };

  const handlePhotoRemove = async (empId) => {
    if (!window.confirm('Remove this employee profile photo?')) return;
    try {
      const { data } = await api.delete(`/api/employees/${empId}/photo`);
      toast.success(data.message);
      load();
      if (detailEmp?.employee?.id === empId) openDetail(empId);
    } catch (err) {
      toast.error(err.friendlyMessage);
    }
  };

  const handleResignSubmit = async (e) => {
    e.preventDefault();
    try {
      await api.post(`/api/employees/${resignEmp.id}/resign`, {
        employment_status: resignForm.employment_status,
        resignation_date: resignForm.resignation_date || null,
        exit_date: resignForm.exit_date || null,
        reason: resignForm.reason || null,
      });
      toast.success(`Updated status for ${resignEmp.full_name}`);
      setResignEmp(null);
      load();
    } catch (err) {
      toast.error(err.friendlyMessage);
    }
  };

  const openDetail = async (id) => {
    try {
      const [dRes, docRes] = await Promise.all([
        api.get(`/api/employees/${id}`),
        api.get('/api/documents', { params: { employee_id: id } }).catch(() => ({ data: [] })),
      ]);
      setDetailEmp(dRes.data);
      setEmpDocs(docRes.data || []);
      setDetailTab('personal');
    } catch (err) { toast.error(err.friendlyMessage); }
  };

  const handleEmpDocDownload = async (d) => {
    try {
      const res = await api.get(`/api/documents/${d.id}/download`, { responseType: 'blob' });
      const url = window.URL.createObjectURL(new Blob([res.data]));
      const a = document.createElement('a');
      a.href = url;
      a.download = d.original_filename;
      document.body.appendChild(a);
      a.click();
      a.remove();
    } catch (err) { toast.error(err.friendlyMessage); }
  };

  const handleExportCsv = async () => {
    try {
      const res = await api.get('/api/employees/export/csv', { responseType: 'blob' });
      const url = window.URL.createObjectURL(new Blob([res.data]));
      const a = document.createElement('a');
      a.href = url;
      a.download = 'rajevo_employees.csv';
      document.body.appendChild(a);
      a.click();
      a.remove();
    } catch (err) { toast.error(err.friendlyMessage); }
  };

  return (
    <div className="space-y-5">
      <PageHeader
        title={isAdmin ? 'Employee Management' : 'Team Members'}
        subtitle={`${total} employee record${total === 1 ? '' : 's'} • Employee IDs are permanent • Sensitive banking & identity data is Admin-only`}
        actions={
          isAdmin && (
            <>
              <Button variant="secondary" onClick={handleExportCsv}><Download className="w-4 h-4" /> Export CSV</Button>
              <Button onClick={openCreate}><Plus className="w-4 h-4" /> Add Employee</Button>
            </>
          )
        }
      />

      <Card>
        <div className="p-4 border-b border-slate-200 flex flex-col sm:flex-row gap-3">
          <div className="relative flex-1">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search name, Employee ID, email, designation…" className="w-full rounded-xl border border-slate-300 pl-9 pr-3 py-2 text-sm" />
          </div>
          <select value={deptFilter} onChange={(e) => setDeptFilter(e.target.value)} className="rounded-xl border border-slate-300 px-3 py-2 text-sm bg-white">
            <option value="">All Departments</option>
            {depts.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
          </select>
          <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className="rounded-xl border border-slate-300 px-3 py-2 text-sm bg-white">
            <option value="">All Statuses</option>
            <option value="ACTIVE">Active</option><option value="ON_NOTICE_PERIOD">Notice Period</option>
            <option value="RESIGNED">Resigned</option><option value="TERMINATED">Terminated</option>
            <option value="ONBOARDING">Onboarding</option><option value="INACTIVE">Inactive</option>
          </select>
        </div>

        {loading ? <LoadingRows /> : items.length === 0 ? <EmptyState title="No employees found" /> : (
          <TableWrap>
            <table className="w-full text-left border-collapse min-w-[820px]">
              <thead className="bg-slate-50 border-b border-slate-200 text-[11px] font-bold uppercase text-slate-500">
                <tr>
                  <th className="px-4 py-3">Employee</th>
                  <th className="px-4 py-3">ID</th>
                  <th className="px-4 py-3">Department / Team</th>
                  <th className="px-4 py-3">Designation</th>
                  <th className="px-4 py-3">Manager</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 text-xs">
                {items.map((emp) => (
                  <tr key={emp.id} className="hover:bg-slate-50/70">
                    <td className="px-4 py-3">
                      <div className="flex items-center gap-2.5">
                        {emp.photo_url ? (
                          <img src={emp.photo_url} alt={emp.full_name} className="w-8 h-8 rounded-full object-cover border border-slate-200 shrink-0" />
                        ) : (
                          <div className="w-8 h-8 rounded-full bg-brand-50 text-brand-700 flex items-center justify-center font-bold text-xs shrink-0">
                            {(emp.full_name || 'E')[0]}
                          </div>
                        )}
                        <div>
                          <b className="text-slate-900">{emp.full_name}</b><br />
                          <span className="text-slate-500">{emp.company_email}</span>
                        </div>
                      </div>
                    </td>
                    <td className="px-4 py-3 font-mono">
                      <button type="button" onClick={() => openDetail(emp.id)} className="font-bold text-brand-600 hover:underline">
                        {emp.employee_id}
                      </button>
                    </td>
                    <td className="px-4 py-3"><b className="text-slate-800">{emp.department_name || '—'}</b><br /><span className="text-slate-500">{emp.team_name || 'Unassigned'}</span></td>
                    <td className="px-4 py-3">{emp.designation}{emp.specialization && <span className="block text-brand-700 font-medium">{emp.specialization}</span>}</td>
                    <td className="px-4 py-3 text-slate-600">{emp.reporting_manager_name || 'Unassigned'}</td>
                    <td className="px-4 py-3"><Badge>{emp.employment_status}</Badge></td>
                    <td className="px-4 py-3 text-right whitespace-nowrap space-x-2.5">
                      <button onClick={() => openDetail(emp.id)} className="inline-flex items-center gap-1 font-semibold text-brand-600 hover:underline"><Eye className="w-3.5 h-3.5" /> View Profile</button>
                      {canEditMgr && (
                        <button onClick={() => openEdit(emp)} className="inline-flex items-center gap-1 font-semibold text-slate-700 hover:text-slate-900"><Pencil className="w-3.5 h-3.5" /> Edit</button>
                      )}
                      {isAdmin && (
                        <button onClick={() => { setResignEmp(emp); setResignForm({ employment_status: 'RESIGNED', resignation_date: new Date().toISOString().slice(0, 10), exit_date: '', reason: '' }); }} className="inline-flex items-center gap-1 font-semibold text-rose-600 hover:underline"><UserMinus className="w-3.5 h-3.5" /> Exit</button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </TableWrap>
        )}
      </Card>

      {/* Add / Edit Employee Modal */}
      <Modal open={createOpen} onClose={() => setCreateOpen(false)} title={editingId ? `Edit Employee Profile (${editingEmpCode})` : 'Add New Employee & Assign Team'} maxWidth="max-w-3xl">
        <form onSubmit={handleSave} className="space-y-4 text-xs">
          {isAdmin && (
            <div className="rounded-2xl border border-blue-200 bg-blue-50/50 p-4 space-y-3">
              <p className="text-xs font-bold uppercase tracking-wide text-blue-900">1. Assignment (Manager → Department → Specialization → Team)</p>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <Select label="Reporting Manager" value={form.reporting_manager_id} onChange={(e) => handleManagerChange(e.target.value)}>
                  <option value="">Select Manager to load teams</option>
                  {opts.managers.map((m) => (
                    <option key={m.id} value={m.id}>{m.full_name} — {m.department_name} ({m.teams_count} teams)</option>
                  ))}
                </Select>
                <Select label="Department" value={form.department_id} onChange={(e) => setForm({ ...form, department_id: e.target.value })}>
                  <option value="">Select department</option>
                  {opts.departments.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
                </Select>
              </div>
              {selectedManager && (
                <div className="bg-white border border-blue-200 rounded-xl p-3 flex items-center gap-3">
                  {selectedManager.avatar_url ? (
                    <img src={selectedManager.avatar_url} alt={selectedManager.full_name} className="w-10 h-10 rounded-full object-cover border shrink-0" />
                  ) : (
                    <div className="w-10 h-10 rounded-full bg-brand-50 text-brand-600 flex items-center justify-center shrink-0"><UserCircle className="w-6 h-6" /></div>
                  )}
                  <div className="text-xs">
                    <p className="font-bold text-slate-900">{selectedManager.full_name}</p>
                    <p className="text-slate-600">{selectedManager.designation} • {selectedManager.department_name}</p>
                    <p className="text-brand-700 font-semibold flex items-center gap-1"><UsersRound className="w-3.5 h-3.5" /> Manages {selectedManager.teams_count} team(s)</p>
                  </div>
                </div>
              )}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <Select label="Job Specialization" value={form.specialization} onChange={(e) => setForm({ ...form, specialization: e.target.value })}>
                  <option value="">Select specialization</option>
                  {opts.specializations.map((sp) => <option key={sp} value={sp}>{sp}</option>)}
                </Select>
                <Select label="Team / Group" value={form.team_id} onChange={(e) => setForm({ ...form, team_id: e.target.value })} disabled={!selectedManager}>
                  <option value="">{selectedManager ? 'Select compatible team' : 'Select a Manager first'}</option>
                  {compatibleTeams.map((t) => <option key={t.id} value={t.id}>{t.name} — {t.members_count} members</option>)}
                </Select>
              </div>
            </div>
          )}

          {!isAdmin && (
            <div className="rounded-xl bg-amber-50 border border-amber-200 p-3 text-amber-900 text-[11px]">
              Manager edit mode: Employee ID, department, team, reporting Manager, salary, banking, and employment status are protected and can only be modified by Admin.
            </div>
          )}

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <Input label="Full Name *" required value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} />
            {isAdmin && (
              <>
                <Input label="Official Email *" type="email" required disabled={!!editingId} value={form.company_email} onChange={(e) => setForm({ ...form, company_email: e.target.value })} />
                <Input label="Designation *" required value={form.designation} onChange={(e) => setForm({ ...form, designation: e.target.value })} />
                <Input label="Joining Date *" type="date" required disabled={!!editingId} value={form.joining_date} onChange={(e) => setForm({ ...form, joining_date: e.target.value })} />
                <Input label="Annual CTC (INR)" type="number" value={form.annual_ctc} onChange={(e) => setForm({ ...form, annual_ctc: e.target.value })} />
              </>
            )}
            <Input label="Personal Email" type="email" value={form.personal_email} onChange={(e) => setForm({ ...form, personal_email: e.target.value })} />
            <Input label="Mobile Number" value={form.phone} onChange={(e) => setForm({ ...form, phone: e.target.value })} />
            <Input label="Alternate Phone" value={form.alt_phone} onChange={(e) => setForm({ ...form, alt_phone: e.target.value })} />
            <Input label="Date of Birth" type="date" value={form.date_of_birth} onChange={(e) => setForm({ ...form, date_of_birth: e.target.value })} />
            <Select label="Gender" value={form.gender} onChange={(e) => setForm({ ...form, gender: e.target.value })}>
              <option value="">Not specified</option>
              <option value="Male">Male</option><option value="Female">Female</option><option value="Other">Other</option>
            </Select>
            <Select label="Marital Status" value={form.marital_status} onChange={(e) => setForm({ ...form, marital_status: e.target.value })}>
              <option value="">Not specified</option>
              <option value="Single">Single</option><option value="Married">Married</option><option value="Divorced">Divorced</option><option value="Widowed">Widowed</option>
            </Select>
            <Input label="Nationality" value={form.nationality} onChange={(e) => setForm({ ...form, nationality: e.target.value })} />
            <Input label="Emergency Contact Name" value={form.emergency_contact_name} onChange={(e) => setForm({ ...form, emergency_contact_name: e.target.value })} />
            <Input label="Emergency Contact Phone" value={form.emergency_contact_phone} onChange={(e) => setForm({ ...form, emergency_contact_phone: e.target.value })} />
            <Input label="Current Address" value={form.address} onChange={(e) => setForm({ ...form, address: e.target.value })} />
            {isAdmin && <Input label="Permanent Address" value={form.permanent_address} onChange={(e) => setForm({ ...form, permanent_address: e.target.value })} />}
            <Input label="Education" value={form.education} onChange={(e) => setForm({ ...form, education: e.target.value })} />
            <Input label="Qualifications" value={form.qualifications} onChange={(e) => setForm({ ...form, qualifications: e.target.value })} />
            <Input label="Skills (comma-separated)" value={form.skills} onChange={(e) => setForm({ ...form, skills: e.target.value })} />
            <Input label="Certifications" value={form.certifications} onChange={(e) => setForm({ ...form, certifications: e.target.value })} />
          </div>
          <Textarea label="Previous Experience" value={form.previous_experience} onChange={(e) => setForm({ ...form, previous_experience: e.target.value })} />
          <Textarea label="Professional Biography" value={form.bio} onChange={(e) => setForm({ ...form, bio: e.target.value })} />

          {isAdmin && (
            <div className="rounded-2xl border border-slate-200 bg-slate-50 p-4 space-y-3">
              <p className="text-xs font-bold uppercase tracking-wide text-slate-600">Banking & Identity (Admin-only)</p>
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <Input label="Bank Name" value={form.bank_name} onChange={(e) => setForm({ ...form, bank_name: e.target.value })} />
                <Input label="Account Holder" value={form.account_holder_name} onChange={(e) => setForm({ ...form, account_holder_name: e.target.value })} />
                <Input label="Account Number" value={form.account_number} onChange={(e) => setForm({ ...form, account_number: e.target.value })} />
                <Input label="IFSC Code" value={form.ifsc_code} onChange={(e) => setForm({ ...form, ifsc_code: e.target.value })} />
                <Input label="PAN" value={form.pan_number} onChange={(e) => setForm({ ...form, pan_number: e.target.value })} />
                <Input label="UAN" value={form.uan_number} onChange={(e) => setForm({ ...form, uan_number: e.target.value })} />
              </div>
            </div>
          )}

          <div className="flex justify-end gap-2">
            <Button type="button" variant="secondary" onClick={() => setCreateOpen(false)}>Cancel</Button>
            <Button type="submit">{editingId ? 'Save Changes' : 'Save Employee'}</Button>
          </div>
        </form>
      </Modal>

      {/* Complete Employee Profile Modal */}
      <Modal open={!!detailEmp} onClose={() => setDetailEmp(null)} title={detailEmp ? `${detailEmp.employee.full_name} — ${detailEmp.employee.employee_id}` : ''} maxWidth="max-w-3xl">
        {detailEmp && (
          <div className="space-y-4 text-xs">
            <div className="flex flex-wrap items-center gap-4 p-4 rounded-xl bg-slate-50 border border-slate-200">
              {detailEmp.employee.photo_url ? (
                <img src={detailEmp.employee.photo_url} alt={detailEmp.employee.full_name} className="w-16 h-16 rounded-full object-cover border-2 border-white shadow" />
              ) : (
                <div className="w-16 h-16 rounded-full bg-brand-100 text-brand-700 flex items-center justify-center text-xl font-bold">{detailEmp.employee.full_name[0]}</div>
              )}
              <div className="flex-1 min-w-[200px]">
                <h4 className="text-base font-bold text-slate-900">{detailEmp.employee.full_name}</h4>
                <p className="font-mono text-brand-700 font-semibold">{detailEmp.employee.employee_id}</p>
                <p className="text-slate-600">{detailEmp.employee.designation} • {detailEmp.employee.department_name || 'Unassigned'} • {detailEmp.employee.team_name || 'No Team'}</p>
              </div>
              <div className="flex flex-wrap gap-2">
                {canEditPhoto && (
                  <label className="cursor-pointer inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl border border-slate-300 bg-white font-semibold text-slate-700 hover:bg-slate-50">
                    <Camera className="w-3.5 h-3.5" /> {detailEmp.employee.photo_url ? 'Replace Photo' : 'Upload Photo'}
                    <input type="file" accept="image/jpeg,image/png,image/webp" className="hidden" onChange={(e) => handlePhotoUpload(detailEmp.employee.id, e.target.files?.[0])} />
                  </label>
                )}
                {isAdmin && detailEmp.employee.photo_url && (
                  <button type="button" onClick={() => handlePhotoRemove(detailEmp.employee.id)} className="inline-flex items-center gap-1 px-3 py-1.5 rounded-xl border border-rose-200 text-rose-600 font-semibold hover:bg-rose-50">
                    <Trash2 className="w-3.5 h-3.5" /> Remove
                  </button>
                )}
                {canEditMgr && (
                  <Button size="sm" variant="secondary" onClick={() => openEdit(detailEmp.employee)}><Pencil className="w-3.5 h-3.5" /> Edit</Button>
                )}
              </div>
            </div>

            <div className="flex flex-wrap gap-1.5 border-b pb-2">
              {[
                ['personal', 'Personal'],
                ['employment', 'Employment & Team'],
                ['professional', 'Education & Skills'],
                ['work', 'Attendance & Tasks'],
                ['documents', `Documents (${empDocs.length})`],
                ...(isAdmin ? [['restricted', 'Admin Restricted & Audit']] : []),
              ].map(([id, label]) => (
                <button key={id} onClick={() => setDetailTab(id)} className={`px-3 py-1.5 rounded-lg font-semibold ${detailTab === id ? 'bg-brand-600 text-white' : 'text-slate-600 hover:bg-slate-100'}`}>
                  {label}
                </button>
              ))}
            </div>

            {detailTab === 'personal' && (
              <div className="grid grid-cols-2 gap-3 bg-white p-4 rounded-xl border">
                <div><span className="text-slate-400">Official Email</span><p className="font-semibold">{show(detailEmp.employee.company_email)}</p></div>
                <div><span className="text-slate-400">Personal Email</span><p className="font-semibold">{show(detailEmp.employee.personal_email)}</p></div>
                <div><span className="text-slate-400">Phone</span><p className="font-semibold">{show(detailEmp.employee.phone)}</p></div>
                <div><span className="text-slate-400">Alternate Phone</span><p className="font-semibold">{show(detailEmp.employee.alt_phone)}</p></div>
                <div><span className="text-slate-400">Gender</span><p className="font-semibold">{show(detailEmp.employee.gender)}</p></div>
                <div><span className="text-slate-400">Date of Birth</span><p className="font-semibold">{detailEmp.employee.date_of_birth ? formatDateIST(detailEmp.employee.date_of_birth) : 'Not provided'}</p></div>
                <div><span className="text-slate-400">Marital Status</span><p className="font-semibold">{show(detailEmp.employee.marital_status)}</p></div>
                <div><span className="text-slate-400">Nationality</span><p className="font-semibold">{show(detailEmp.employee.nationality)}</p></div>
                <div className="col-span-2"><span className="text-slate-400">Address</span><p className="font-semibold">{show(detailEmp.employee.address)}</p></div>
                <div><span className="text-slate-400">Emergency Contact</span><p className="font-semibold">{show(detailEmp.employee.emergency_contact_name)}</p></div>
                <div><span className="text-slate-400">Emergency Phone</span><p className="font-semibold">{show(detailEmp.employee.emergency_contact_phone)}</p></div>
              </div>
            )}

            {detailTab === 'employment' && (
              <div className="space-y-3">
                <div className="grid grid-cols-2 gap-3 bg-white p-4 rounded-xl border">
                  <div><span className="text-slate-400">Department</span><p className="font-semibold">{show(detailEmp.employee.department_name)}</p></div>
                  <div><span className="text-slate-400">Team</span><p className="font-semibold">{show(detailEmp.employee.team_name)}</p></div>
                  <div><span className="text-slate-400">Reporting Manager</span><p className="font-semibold">{show(detailEmp.employee.reporting_manager_name)}</p></div>
                  <div><span className="text-slate-400">Joining Date</span><p className="font-semibold">{formatDateIST(detailEmp.employee.joining_date)}</p></div>
                  <div><span className="text-slate-400">Employment Type</span><p className="font-semibold">{show(detailEmp.employee.employment_type)}</p></div>
                  <div><span className="text-slate-400">Status</span><p><Badge>{detailEmp.employee.employment_status}</Badge></p></div>
                  <div><span className="text-slate-400">Probation Status</span><p className="font-semibold">{show(detailEmp.employee.probation_status)}</p></div>
                  <div><span className="text-slate-400">Work Location</span><p className="font-semibold">{show(detailEmp.employee.work_location)}</p></div>
                </div>
                <div className="border rounded-xl p-3 space-y-1.5">
                  <p className="font-bold text-slate-800">Team Membership History</p>
                  {(detailEmp.team_history || []).map((tm) => (
                    <div key={tm.id} className="flex justify-between items-center py-1 border-t first:border-t-0">
                      <span><b>{tm.team_name}</b> • Joined {formatDateIST(tm.joined_at)}{tm.left_at ? ` • Left ${formatDateIST(tm.left_at)}` : ''}</span>
                      <Badge variant={tm.is_active ? 'success' : 'default'}>{tm.is_active ? 'ACTIVE' : 'HISTORICAL'}</Badge>
                    </div>
                  ))}
                  {(!detailEmp.team_history || detailEmp.team_history.length === 0) && <p className="text-slate-400">No team history recorded.</p>}
                </div>
              </div>
            )}

            {detailTab === 'professional' && (
              <div className="grid grid-cols-1 gap-3 bg-white p-4 rounded-xl border">
                <div><span className="text-slate-400">Education</span><p className="font-semibold">{show(detailEmp.employee.education)}</p></div>
                <div><span className="text-slate-400">Qualifications</span><p className="font-semibold">{show(detailEmp.employee.qualifications)}</p></div>
                <div><span className="text-slate-400">Previous Experience</span><p className="font-semibold">{show(detailEmp.employee.previous_experience)}</p></div>
                <div><span className="text-slate-400">Skills</span><p className="font-semibold">{show(detailEmp.employee.skills)}</p></div>
                <div><span className="text-slate-400">Certifications</span><p className="font-semibold">{show(detailEmp.employee.certifications)}</p></div>
                <div><span className="text-slate-400">Biography</span><p className="font-semibold">{show(detailEmp.employee.bio)}</p></div>
              </div>
            )}

            {detailTab === 'work' && (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div className="border rounded-xl p-3 space-y-1.5">
                  <p className="font-bold text-slate-800">Recent Attendance</p>
                  {(detailEmp.attendance_recent || []).map((a) => (
                    <div key={a.id} className="flex justify-between py-1 border-t first:border-t-0">
                      <span>{formatDateIST(a.attendance_date)}</span>
                      <Badge>{a.status}</Badge>
                    </div>
                  ))}
                  {(!detailEmp.attendance_recent || detailEmp.attendance_recent.length === 0) && <p className="text-slate-400">No attendance recorded.</p>}
                </div>
                <div className="border rounded-xl p-3 space-y-1.5">
                  <p className="font-bold text-slate-800">Assigned Tasks</p>
                  {(detailEmp.tasks || []).map((t) => (
                    <div key={t.id} className="flex justify-between py-1 border-t first:border-t-0">
                      <span className="truncate pr-2">{t.title}</span>
                      <Badge>{t.status}</Badge>
                    </div>
                  ))}
                  {(!detailEmp.tasks || detailEmp.tasks.length === 0) && <p className="text-slate-400">No assigned tasks.</p>}
                </div>
              </div>
            )}

            {detailTab === 'documents' && (
              <div className="space-y-2 border rounded-xl p-3">
                {empDocs.length === 0 ? (
                  <p className="py-6 text-center text-slate-400">No documents uploaded for this employee yet.</p>
                ) : (
                  <div className="divide-y">
                    {empDocs.map((d) => (
                      <div key={d.id} className="py-2.5 flex justify-between items-center gap-2">
                        <div>
                          <b>{d.title}</b> <span className="text-slate-400">v{d.version_number}</span>
                          <div className="text-[11px] text-slate-500">{d.category} • {d.document_type || 'Document'} • Uploaded {formatDateIST(d.created_at)}</div>
                        </div>
                        <div className="flex items-center gap-2 shrink-0">
                          <Badge>{d.verification_status}</Badge>
                          <Button size="sm" variant="secondary" onClick={() => handleEmpDocDownload(d)}>Download</Button>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}

            {detailTab === 'restricted' && isAdmin && (
              <div className="space-y-3">
                <div className="grid grid-cols-2 gap-3 bg-amber-50/40 p-4 rounded-xl border border-amber-200">
                  <div><span className="text-slate-500 block">Bank Name</span><b>{detailEmp.employee.bank_name || 'Not provided'}</b></div>
                  <div><span className="text-slate-500 block">Account Holder</span><b>{detailEmp.employee.account_holder_name || 'Not provided'}</b></div>
                  <div><span className="text-slate-500 block">Account Number</span><b>{detailEmp.employee.account_number || 'Not provided'}</b></div>
                  <div><span className="text-slate-500 block">IFSC</span><b>{detailEmp.employee.ifsc_code || 'Not provided'}</b></div>
                  <div><span className="text-slate-500 block">PAN</span><b>{detailEmp.employee.pan_number || 'Not provided'}</b></div>
                  <div><span className="text-slate-500 block">UAN</span><b>{detailEmp.employee.uan_number || 'Not provided'}</b></div>
                </div>
                <div className="border rounded-xl p-3 space-y-1.5 max-h-48 overflow-y-auto">
                  <p className="font-bold text-slate-800">Audit History</p>
                  {(detailEmp.audit_history || []).map((a) => (
                    <div key={a.id} className="py-1 border-t first:border-t-0 flex justify-between gap-2">
                      <span><b>{a.action}</b> • {a.details}</span>
                      <span className="text-slate-400 shrink-0">{formatDateTimeIST(a.created_at)}</span>
                    </div>
                  ))}
                  {(!detailEmp.audit_history || detailEmp.audit_history.length === 0) && <p className="text-slate-400">No audit entries yet.</p>}
                </div>
              </div>
            )}
          </div>
        )}
      </Modal>

      {/* Exit / Resignation Modal */}
      <Modal open={!!resignEmp} onClose={() => setResignEmp(null)} title={`Update Employment Status — ${resignEmp?.full_name || ''}`}>
        <form onSubmit={handleResignSubmit} className="space-y-4">
          <Select label="New Status" value={resignForm.employment_status} onChange={(e) => setResignForm({ ...resignForm, employment_status: e.target.value })}>
            <option value="ON_NOTICE_PERIOD">On Notice Period</option>
            <option value="RESIGNED">Resigned</option>
            <option value="TERMINATED">Terminated</option>
            <option value="INACTIVE">Inactive</option>
            <option value="ACTIVE">Active (Restore)</option>
          </Select>
          <div className="grid grid-cols-2 gap-3">
            <Input label="Resignation Date" type="date" value={resignForm.resignation_date} onChange={(e) => setResignForm({ ...resignForm, resignation_date: e.target.value })} />
            <Input label="Last Working Day" type="date" value={resignForm.exit_date} onChange={(e) => setResignForm({ ...resignForm, exit_date: e.target.value })} />
          </div>
          <Textarea label="Reason / Remarks" value={resignForm.reason} onChange={(e) => setResignForm({ ...resignForm, reason: e.target.value })} />
          <div className="flex justify-end gap-2">
            <Button type="button" variant="secondary" onClick={() => setResignEmp(null)}>Cancel</Button>
            <Button type="submit" variant="danger">Update Status</Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
