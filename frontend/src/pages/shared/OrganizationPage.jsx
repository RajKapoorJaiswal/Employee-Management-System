import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Plus, Building2, UsersRound, Pencil, Trash2, UserPlus, Eye, ShieldCheck,
  Search, History, UserMinus,
} from 'lucide-react';
import api from '../../api/client';
import { useAuth } from '../../context/AuthContext';
import { useToast } from '../../context/ToastContext';
import { Badge, Button, Card, Input, LoadingRows, Modal, PageHeader, Select } from '../../components/ui';
import { formatDateIST } from '../../utils/format';

export default function OrganizationPage({ defaultTab = 'departments' }) {
  const { user } = useAuth();
  const toast = useToast();
  const isAdmin = user?.role === 'ADMIN';
  const empBasePath = isAdmin ? '/admin/employees' : '/manager/employees';
  const [tab, setTab] = useState(defaultTab);
  const [depts, setDepts] = useState([]);
  const [teams, setTeams] = useState([]);
  const [managers, setManagers] = useState([]);
  const [hierarchy, setHierarchy] = useState(null);
  const [loading, setLoading] = useState(true);

  const [deptOpen, setDeptOpen] = useState(false);
  const [editingDeptId, setEditingDeptId] = useState(null);
  const [deptForm, setDeptForm] = useState({ code: '', name: '', description: '', head_manager_id: '', is_active: true });

  const [teamOpen, setTeamOpen] = useState(false);
  const [editingTeamId, setEditingTeamId] = useState(null);
  const [teamForm, setTeamForm] = useState({ code: '', name: '', department_id: '', manager_user_id: '', description: '', is_active: true });

  // Department Details modal
  const [deptDetails, setDeptDetails] = useState(null);
  const [deptEmpSearch, setDeptEmpSearch] = useState('');
  const [deptEmpStatus, setDeptEmpStatus] = useState('ALL');

  // Team Details / Members / History modal
  const [teamDetails, setTeamDetails] = useState(null);
  const [teamDetailTab, setTeamDetailTab] = useState('members');
  const [teamHistory, setTeamHistory] = useState([]);

  // Manage Managers modal
  const [mgrTeam, setMgrTeam] = useState(null);
  const [mgrForm, setMgrForm] = useState({
    manager_user_id: '',
    role_type: 'ADDITIONAL',
    can_edit_team: false,
    can_manage_members: false,
    can_view_attendance: true,
    can_assign_tasks: false,
  });

  // Searchable Add Employee modal (backend paginated search)
  const [assignTeam, setAssignTeam] = useState(null);
  const [empSearch, setEmpSearch] = useState('');
  const [empPage, setEmpPage] = useState(1);
  const [eligibleData, setEligibleData] = useState({ items: [], total: 0, page: 1, page_size: 8 });
  const [searchingEmps, setSearchingEmps] = useState(false);
  const [pendingAssign, setPendingAssign] = useState(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const reqs = [
        api.get('/api/organization/departments'),
        api.get('/api/organization/teams'),
        api.get('/api/organization/hierarchy'),
      ];
      if (isAdmin) {
        reqs.push(api.get('/api/managers'));
      }
      const [dRes, tRes, hRes, mRes] = await Promise.all(reqs);
      setDepts(dRes.data);
      setTeams(tRes.data);
      setHierarchy(hRes.data);
      if (mRes?.data) setManagers(mRes.data);
    } catch (e) {
      toast.error(e.friendlyMessage);
    } finally {
      setLoading(false);
    }
  }, [isAdmin, toast]);

  useEffect(() => { load(); }, [load]);

  const openDeptDetails = async (deptId) => {
    try {
      const { data } = await api.get(`/api/organization/departments/${deptId}/details`);
      setDeptEmpSearch('');
      setDeptEmpStatus('ALL');
      setDeptDetails(data);
    } catch (err) { toast.error(err.friendlyMessage); }
  };

  const openTeamDetails = async (teamId, initialTab = 'members') => {
    try {
      const [dRes, hRes] = await Promise.all([
        api.get(`/api/organization/teams/${teamId}/details`),
        api.get(`/api/organization/teams/${teamId}/history`).catch(() => ({ data: [] })),
      ]);
      setTeamDetails(dRes.data);
      setTeamHistory(hRes.data || []);
      setTeamDetailTab(initialTab);
    } catch (err) { toast.error(err.friendlyMessage); }
  };

  const openManageManagers = async (t) => {
    try {
      const { data } = await api.get(`/api/organization/teams/${t.id}/details`);
      setTeamDetails(data);
      setMgrTeam(t);
      setMgrForm({
        manager_user_id: '',
        role_type: 'ADDITIONAL',
        can_edit_team: false,
        can_manage_members: false,
        can_view_attendance: true,
        can_assign_tasks: false,
      });
    } catch (err) { toast.error(err.friendlyMessage); }
  };

  const fetchEligible = useCallback(async (teamId, query, pageNum) => {
    setSearchingEmps(true);
    try {
      const { data } = await api.get(`/api/organization/teams/${teamId}/eligible-employees`, {
        params: { search: query, page: pageNum, page_size: 8 },
      });
      setEligibleData(data);
    } catch (err) {
      toast.error(err.friendlyMessage);
    } finally {
      setSearchingEmps(false);
    }
  }, [toast]);

  useEffect(() => {
    if (!assignTeam) return;
    const timer = setTimeout(() => {
      fetchEligible(assignTeam.id, empSearch, empPage);
    }, 250);
    return () => clearTimeout(timer);
  }, [assignTeam, empSearch, empPage, fetchEligible]);

  const handleSaveDept = async (e) => {
    e.preventDefault();
    const payload = {
      code: deptForm.code, name: deptForm.name, description: deptForm.description || null,
      head_manager_id: deptForm.head_manager_id ? Number(deptForm.head_manager_id) : null,
      is_active: deptForm.is_active,
    };
    try {
      if (editingDeptId) {
        await api.put(`/api/organization/departments/${editingDeptId}`, payload);
        toast.success('Department updated');
      } else {
        await api.post('/api/organization/departments', payload);
        toast.success('Department created');
      }
      setDeptOpen(false);
      setEditingDeptId(null);
      load();
    } catch (err) { toast.error(err.friendlyMessage); }
  };

  const handleDeleteDept = async (d) => {
    if (!window.confirm(`Delete unused department "${d.name}"?`)) return;
    try {
      await api.delete(`/api/organization/departments/${d.id}`);
      toast.success(`Deleted ${d.name}`);
      load();
    } catch (err) { toast.error(err.friendlyMessage); }
  };

  const handleSaveTeam = async (e) => {
    e.preventDefault();
    const payload = {
      code: teamForm.code, name: teamForm.name, description: teamForm.description || null,
      department_id: Number(teamForm.department_id),
      manager_user_id: teamForm.manager_user_id ? Number(teamForm.manager_user_id) : null,
      is_active: teamForm.is_active,
    };
    try {
      if (editingTeamId) {
        await api.put(`/api/organization/teams/${editingTeamId}`, payload);
        toast.success('Team updated');
      } else {
        await api.post('/api/organization/teams', payload);
        toast.success('Team created');
      }
      setTeamOpen(false);
      setEditingTeamId(null);
      load();
    } catch (err) { toast.error(err.friendlyMessage); }
  };

  const handleAssignSelected = async (emp, transfer = false) => {
    try {
      const { data } = await api.post(`/api/organization/teams/${assignTeam.id}/assign-employee`, {
        employee_id: emp.id,
        transfer,
      });
      toast.success(data.message);
      setPendingAssign(null);
      fetchEligible(assignTeam.id, empSearch, empPage);
      load();
      if (teamDetails?.team?.id === assignTeam.id) {
        openTeamDetails(assignTeam.id, teamDetailTab);
      }
    } catch (err) {
      toast.error(err.friendlyMessage);
    }
  };

  const handleRemoveMember = async (teamId, emp) => {
    if (!window.confirm(`Remove ${emp.full_name} from this team? Their history will be preserved.`)) return;
    try {
      const { data } = await api.delete(`/api/organization/teams/${teamId}/members/${emp.id}`);
      toast.success(data.message);
      openTeamDetails(teamId, teamDetailTab);
      load();
    } catch (err) { toast.error(err.friendlyMessage); }
  };

  const handleAssignTeamManager = async (e) => {
    e.preventDefault();
    try {
      const { data } = await api.post(`/api/organization/teams/${mgrTeam.id}/managers`, {
        ...mgrForm,
        manager_user_id: Number(mgrForm.manager_user_id),
      });
      toast.success(data.message);
      const res = await api.get(`/api/organization/teams/${mgrTeam.id}/details`);
      setTeamDetails(res.data);
      setMgrForm({ ...mgrForm, manager_user_id: '' });
      load();
    } catch (err) { toast.error(err.friendlyMessage); }
  };

  const handleRemoveTeamManager = async (teamId, managerUserId) => {
    try {
      const { data } = await api.delete(`/api/organization/teams/${teamId}/managers/${managerUserId}`);
      toast.success(data.message);
      const res = await api.get(`/api/organization/teams/${teamId}/details`);
      setTeamDetails(res.data);
      load();
    } catch (err) { toast.error(err.friendlyMessage); }
  };

  const filteredDeptEmployees = (deptDetails?.employees || []).filter((e) => {
    const q = deptEmpSearch.trim().toLowerCase();
    const matchText = !q || [e.full_name, e.employee_id, e.designation, e.team_name, e.category_name]
      .some((v) => String(v || '').toLowerCase().includes(q));
    const matchStatus = deptEmpStatus === 'ALL'
      || (deptEmpStatus === 'ACTIVE' && e.is_active)
      || (deptEmpStatus === 'INACTIVE' && !e.is_active);
    return matchText && matchStatus;
  });

  const totalEligiblePages = Math.max(1, Math.ceil((eligibleData.total || 0) / (eligibleData.page_size || 8)));

  return (
    <div className="space-y-5">
      <PageHeader
        title="Organization Structure"
        subtitle="Rajevo Private Limited • Departments, Teams, Manager Ownership & Strict One-Team Membership"
        actions={
          isAdmin && (
            <>
              <Button variant="secondary" onClick={() => { setEditingDeptId(null); setDeptForm({ code: '', name: '', description: '', head_manager_id: '', is_active: true }); setDeptOpen(true); }}><Plus className="w-4 h-4" /> New Department</Button>
              <Button onClick={() => { setEditingTeamId(null); setTeamForm({ code: '', name: '', department_id: '', manager_user_id: '', description: '', is_active: true }); setTeamOpen(true); }}><Plus className="w-4 h-4" /> New Team</Button>
            </>
          )
        }
      />

      <div className="flex flex-wrap gap-2">
        {[['departments', 'Departments', Building2], ['teams', 'Teams', UsersRound]].map(([id, label, Icon]) => (
          <button key={id} onClick={() => setTab(id)} className={`inline-flex items-center gap-2 px-4 py-2 rounded-xl text-sm font-semibold border transition ${tab === id ? 'bg-brand-600 text-white border-brand-600' : 'bg-white text-slate-600 border-slate-200 hover:bg-slate-50'}`}>
            <Icon className="w-4 h-4" /> {label}
          </button>
        ))}
      </div>

      {loading ? <Card><LoadingRows /></Card> : tab === 'departments' ? (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
          {depts.map((d) => (
            <Card key={d.id} className="p-5 space-y-2.5">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <span className="text-[11px] font-mono text-slate-400">{d.code}</span>
                  <h3 className="text-base font-bold text-slate-900">{d.name}</h3>
                </div>
                <Badge>{d.is_active ? 'ACTIVE' : 'INACTIVE'}</Badge>
              </div>
              <p className="text-xs text-slate-500">{d.description || 'Department'}</p>
              <div className="grid grid-cols-3 gap-2 pt-2 border-t border-slate-100 text-center text-[11px]">
                <div className="rounded-lg bg-slate-50 py-1.5"><b className="block text-slate-900 text-xs">{d.employees_count}</b><span className="text-slate-500">Employees</span></div>
                <div className="rounded-lg bg-slate-50 py-1.5"><b className="block text-slate-900 text-xs">{d.managers_count ?? 0}</b><span className="text-slate-500">Managers</span></div>
                <div className="rounded-lg bg-slate-50 py-1.5"><b className="block text-slate-900 text-xs">{d.teams_count}</b><span className="text-slate-500">Teams</span></div>
              </div>
              <div className="flex items-center justify-between text-xs text-slate-600 pt-1">
                <span>Head: <b>{d.head_manager_name || 'Unassigned'}</b></span>
                <span className="text-[11px] text-emerald-700">{d.active_employees_count ?? d.employees_count} active • {d.inactive_employees_count ?? 0} inactive</span>
              </div>
              <div className="flex justify-end gap-3 pt-1 text-xs">
                <button onClick={() => openDeptDetails(d.id)} className="font-semibold text-brand-700 hover:underline inline-flex items-center gap-1"><Eye className="w-3.5 h-3.5" /> View Details</button>
                {isAdmin && (
                  <>
                    <button onClick={() => { setEditingDeptId(d.id); setDeptForm({ code: d.code, name: d.name, description: d.description || '', head_manager_id: d.head_manager_id ? String(d.head_manager_id) : '', is_active: d.is_active }); setDeptOpen(true); }} className="font-semibold text-slate-600 hover:underline inline-flex items-center gap-1"><Pencil className="w-3 h-3" /> Edit</button>
                    <button onClick={() => handleDeleteDept(d)} className="font-semibold text-rose-600 hover:underline inline-flex items-center gap-1"><Trash2 className="w-3 h-3" /> Delete</button>
                  </>
                )}
              </div>
            </Card>
          ))}
        </div>
      ) : tab === 'teams' ? (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
          {teams.map((t) => (
            <Card key={t.id} className="p-5 space-y-2.5">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <span className="text-[11px] font-mono text-slate-400">{t.code}</span>
                  <h3 className="text-base font-bold text-slate-900">{t.name}</h3>
                </div>
                <Badge variant="info">{t.members_count} members</Badge>
              </div>
              <p className="text-xs text-slate-600">Dept: <b>{t.department_name}</b></p>
              <p className="text-xs text-slate-500">Manager: <b>{t.manager_name || 'Unassigned'}</b></p>
              <div className="flex flex-wrap justify-end gap-3 pt-2 border-t border-slate-100 text-xs">
                <button onClick={() => openTeamDetails(t.id)} className="font-semibold text-brand-700 hover:underline inline-flex items-center gap-1"><Eye className="w-3.5 h-3.5" /> Members</button>
                <button onClick={() => { setAssignTeam(t); setEmpSearch(''); setEmpPage(1); setPendingAssign(null); }} className="font-semibold text-emerald-700 hover:underline inline-flex items-center gap-1"><UserPlus className="w-3.5 h-3.5" /> Add Employee</button>
                {isAdmin && (
                  <>
                    <button onClick={() => openManageManagers(t)} className="font-semibold text-indigo-700 hover:underline inline-flex items-center gap-1"><ShieldCheck className="w-3.5 h-3.5" /> Managers</button>
                    <button onClick={() => { setEditingTeamId(t.id); setTeamForm({ code: t.code, name: t.name, department_id: String(t.department_id), manager_user_id: t.manager_user_id ? String(t.manager_user_id) : '', description: t.description || '', is_active: t.is_active }); setTeamOpen(true); }} className="font-semibold text-slate-600 hover:underline inline-flex items-center gap-1"><Pencil className="w-3 h-3" /> Edit</button>
                  </>
                )}
              </div>
            </Card>
          ))}
        </div>
      ) : (
        <Card className="p-6 space-y-5">
          <div className="text-center pb-4 border-b border-slate-200">
            <div className="inline-block px-5 py-3 rounded-2xl bg-navy-900 text-white shadow">
              <p className="text-xs text-blue-300 font-semibold">{hierarchy?.company}</p>
              <p className="text-sm font-bold">Admin • {hierarchy?.admins?.[0]?.full_name || 'Administrator'}</p>
            </div>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {hierarchy?.departments?.map((d) => (
              <div key={d.id} className="rounded-xl border border-slate-200 p-4 bg-slate-50/50 space-y-2">
                <div className="flex justify-between items-center">
                  <h4 className="font-bold text-sm text-slate-900">{d.name}</h4>
                  <span className="text-[11px] text-slate-500">Head: {d.head_manager_name || '—'}</span>
                </div>
                {d.teams.map((t) => (
                  <div key={t.id} className="bg-white border border-slate-200 rounded-lg p-3 text-xs space-y-1">
                    <p className="font-semibold text-brand-700">{t.name} <span className="text-slate-400 font-normal">({t.members.length})</span></p>
                    <p className="text-[11px] text-slate-500">Manager: {t.manager_name || '—'}</p>
                    <p className="text-[11px] text-slate-600">{t.members.map((m) => m.full_name).join(', ') || 'No members assigned'}</p>
                  </div>
                ))}
              </div>
            ))}
          </div>
        </Card>
      )}

      {/* Create / Edit Department */}
      <Modal open={deptOpen} onClose={() => setDeptOpen(false)} title={editingDeptId ? 'Edit Department' : 'Create Department'}>
        <form onSubmit={handleSaveDept} className="space-y-4">
          <Input label="Department Code *" required value={deptForm.code} onChange={(e) => setDeptForm({ ...deptForm, code: e.target.value })} />
          <Input label="Department Name *" required value={deptForm.name} onChange={(e) => setDeptForm({ ...deptForm, name: e.target.value })} />
          <Select label="Department Head (Manager)" value={deptForm.head_manager_id} onChange={(e) => setDeptForm({ ...deptForm, head_manager_id: e.target.value })}>
            <option value="">Unassigned</option>
            {managers.map((m) => <option key={m.id} value={m.id}>{m.full_name} ({m.designation})</option>)}
          </Select>
          <Input label="Description" value={deptForm.description} onChange={(e) => setDeptForm({ ...deptForm, description: e.target.value })} />
          <div className="flex justify-end gap-2">
            <Button type="button" variant="secondary" onClick={() => setDeptOpen(false)}>Cancel</Button>
            <Button type="submit">{editingDeptId ? 'Save Changes' : 'Create Department'}</Button>
          </div>
        </form>
      </Modal>

      {/* Create / Edit Team */}
      <Modal open={teamOpen} onClose={() => setTeamOpen(false)} title={editingTeamId ? 'Edit Team & Assign Manager' : 'Create Team'}>
        <form onSubmit={handleSaveTeam} className="space-y-4">
          <Input label="Team Code *" required value={teamForm.code} onChange={(e) => setTeamForm({ ...teamForm, code: e.target.value })} />
          <Input label="Team Name *" required value={teamForm.name} onChange={(e) => setTeamForm({ ...teamForm, name: e.target.value })} />
          <Select label="Department *" required value={teamForm.department_id} onChange={(e) => setTeamForm({ ...teamForm, department_id: e.target.value })}>
            <option value="">Select department</option>
            {depts.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
          </Select>
          <Select label="Assigned Manager" value={teamForm.manager_user_id} onChange={(e) => setTeamForm({ ...teamForm, manager_user_id: e.target.value })}>
            <option value="">Unassigned</option>
            {managers.map((m) => <option key={m.id} value={m.id}>{m.full_name} ({m.designation})</option>)}
          </Select>
          <Input label="Description" value={teamForm.description} onChange={(e) => setTeamForm({ ...teamForm, description: e.target.value })} />
          <div className="flex justify-end gap-2">
            <Button type="button" variant="secondary" onClick={() => setTeamOpen(false)}>Cancel</Button>
            <Button type="submit">{editingTeamId ? 'Save Changes' : 'Create Team'}</Button>
          </div>
        </form>
      </Modal>

      {/* Department Details Modal */}
      <Modal open={!!deptDetails} onClose={() => setDeptDetails(null)} title={`${deptDetails?.department?.name || ''} — Department Directory`} wide>
        {deptDetails && (
          <div className="space-y-4 text-xs">
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
              <div className="p-3 rounded-xl bg-slate-50 border"><span className="text-slate-500">Department Head</span><p className="font-bold text-slate-900 mt-0.5">{deptDetails.department.head_manager_name || 'Unassigned'}</p></div>
              <div className="p-3 rounded-xl bg-slate-50 border"><span className="text-slate-500">Total Employees</span><p className="font-bold text-slate-900 mt-0.5">{deptDetails.stats.total_employees}</p></div>
              <div className="p-3 rounded-xl bg-emerald-50 border border-emerald-100"><span className="text-emerald-700">Active</span><p className="font-bold text-emerald-900 mt-0.5">{deptDetails.stats.active_employees}</p></div>
              <div className="p-3 rounded-xl bg-slate-50 border"><span className="text-slate-500">Teams</span><p className="font-bold text-slate-900 mt-0.5">{deptDetails.stats.teams_count}</p></div>
            </div>
            <div className="flex flex-wrap gap-2">
              <div className="relative flex-1 min-w-[200px]">
                <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-2.5" />
                <input
                  value={deptEmpSearch}
                  onChange={(e) => setDeptEmpSearch(e.target.value)}
                  placeholder="Search name, ID, designation, team, category..."
                  className="w-full pl-8 pr-3 py-2 rounded-xl border border-slate-300 text-xs"
                />
              </div>
              <select value={deptEmpStatus} onChange={(e) => setDeptEmpStatus(e.target.value)} className="rounded-xl border border-slate-300 px-3 py-2 text-xs bg-white">
                <option value="ALL">All Statuses</option>
                <option value="ACTIVE">Active</option>
                <option value="INACTIVE">Inactive</option>
              </select>
            </div>
            <div className="max-h-72 overflow-y-auto border rounded-xl">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 border-b text-[10px] uppercase text-slate-500">
                  <tr><th className="px-3 py-2">Employee ID</th><th className="px-3 py-2">Name</th><th className="px-3 py-2">Designation</th><th className="px-3 py-2">Team</th><th className="px-3 py-2">Status</th></tr>
                </thead>
                <tbody className="divide-y">
                  {filteredDeptEmployees.map((e) => (
                    <tr key={e.id}>
                      <td className="px-3 py-2 font-mono"><Link to={empBasePath} className="text-brand-600 hover:underline">{e.employee_id}</Link></td>
                      <td className="px-3 py-2 font-semibold text-slate-900">{e.full_name}</td>
                      <td className="px-3 py-2 text-slate-600">{e.designation}</td>
                      <td className="px-3 py-2 text-slate-600">{e.team_name || 'Unassigned'}</td>
                      <td className="px-3 py-2"><Badge variant={e.is_active ? 'success' : 'default'}>{e.employment_status}</Badge></td>
                    </tr>
                  ))}
                  {filteredDeptEmployees.length === 0 && (
                    <tr><td colSpan={5} className="px-3 py-6 text-center text-slate-400">No employees match your filters.</td></tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </Modal>

      {/* Team Details / Members / History Modal */}
      <Modal open={!!teamDetails && !mgrTeam} onClose={() => setTeamDetails(null)} title={`${teamDetails?.team?.name || ''} — Team Overview`} wide>
        {teamDetails && (
          <div className="space-y-4 text-xs">
            <div className="flex flex-wrap gap-2 justify-between items-center p-3 rounded-xl bg-slate-50 border">
              <div>
                <p className="font-bold text-slate-900">{teamDetails.team.name} <span className="font-mono text-slate-400 font-normal">({teamDetails.team.code})</span></p>
                <p className="text-slate-600">Dept: <b>{teamDetails.team.department_name}</b> • Primary Manager: <b>{teamDetails.team.primary_manager_name || 'Unassigned'}</b></p>
              </div>
              <Button size="sm" onClick={() => { setAssignTeam(teamDetails.team); setEmpSearch(''); setEmpPage(1); setPendingAssign(null); }}>
                <UserPlus className="w-3.5 h-3.5" /> Add Employee
              </Button>
            </div>
            <div className="flex flex-wrap gap-1.5">
              {teamDetails.managers.map((m) => (
                <span key={m.id} className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-full border text-[11px] font-medium ${m.role_type === 'PRIMARY' ? 'bg-brand-50 border-brand-200 text-brand-700' : 'bg-slate-50 border-slate-200 text-slate-700'}`}>
                  {m.full_name} ({m.role_type})
                </span>
              ))}
            </div>
            <div className="flex gap-2 border-b pb-2">
              <button onClick={() => setTeamDetailTab('members')} className={`px-3 py-1 rounded-lg font-semibold ${teamDetailTab === 'members' ? 'bg-brand-600 text-white' : 'text-slate-600 hover:bg-slate-100'}`}>Members ({teamDetails.members.length})</button>
              <button onClick={() => setTeamDetailTab('history')} className={`px-3 py-1 rounded-lg font-semibold inline-flex items-center gap-1 ${teamDetailTab === 'history' ? 'bg-brand-600 text-white' : 'text-slate-600 hover:bg-slate-100'}`}><History className="w-3.5 h-3.5" /> Transfer History ({teamHistory.length})</button>
            </div>
            {teamDetailTab === 'members' ? (
              <div className="max-h-72 overflow-y-auto border rounded-xl">
                <table className="w-full text-left text-xs">
                  <thead className="bg-slate-50 border-b text-[10px] uppercase text-slate-500">
                    <tr><th className="px-3 py-2">Employee ID</th><th className="px-3 py-2">Name</th><th className="px-3 py-2">Designation</th><th className="px-3 py-2">Category</th><th className="px-3 py-2">Status</th><th className="px-3 py-2 text-right">Action</th></tr>
                  </thead>
                  <tbody className="divide-y">
                    {teamDetails.members.map((m) => (
                      <tr key={m.id}>
                        <td className="px-3 py-2 font-mono"><Link to={empBasePath} className="text-brand-600 hover:underline">{m.employee_id}</Link></td>
                        <td className="px-3 py-2 font-semibold">{m.full_name}</td>
                        <td className="px-3 py-2 text-slate-600">{m.designation}</td>
                        <td className="px-3 py-2 text-slate-600">{m.category_name || '—'}</td>
                        <td className="px-3 py-2"><Badge variant={m.is_active ? 'success' : 'default'}>{m.employment_status}</Badge></td>
                        <td className="px-3 py-2 text-right">
                          <button onClick={() => handleRemoveMember(teamDetails.team.id, m)} className="text-rose-600 hover:underline inline-flex items-center gap-1"><UserMinus className="w-3.5 h-3.5" /> Remove</button>
                        </td>
                      </tr>
                    ))}
                    {teamDetails.members.length === 0 && (
                      <tr><td colSpan={6} className="px-3 py-6 text-center text-slate-400">No members in this team yet.</td></tr>
                    )}
                  </tbody>
                </table>
              </div>
            ) : (
              <div className="max-h-72 overflow-y-auto border rounded-xl divide-y">
                {teamHistory.map((h) => (
                  <div key={h.id} className="p-3 flex justify-between gap-2">
                    <div>
                      <p className="font-semibold text-slate-900">{h.employee_name} <span className="font-mono text-slate-400 font-normal">{h.employee_code}</span></p>
                      <p className="text-slate-500">
                        Joined: {formatDateIST(h.joined_at)} {h.left_at ? `• Left: ${formatDateIST(h.left_at)}` : '• Active'}
                        {h.previous_manager_name ? ` • Prev Mgr: ${h.previous_manager_name}` : ''}
                        {h.new_manager_name ? ` → New Mgr: ${h.new_manager_name}` : ''}
                      </p>
                    </div>
                    <Badge variant={h.is_active ? 'success' : 'default'}>{h.is_active ? 'ACTIVE' : 'HISTORICAL'}</Badge>
                  </div>
                ))}
                {teamHistory.length === 0 && <p className="p-6 text-center text-slate-400">No membership history recorded yet.</p>}
              </div>
            )}
          </div>
        )}
      </Modal>

      {/* Manage Team Managers Modal (Admin) */}
      <Modal open={!!mgrTeam} onClose={() => { setMgrTeam(null); setTeamDetails(null); }} title={`Manage Managers — ${mgrTeam?.name || ''}`}>
        {mgrTeam && teamDetails && (
          <div className="space-y-4 text-xs">
            <div className="divide-y border rounded-xl">
              {teamDetails.managers.map((m) => (
                <div key={m.id} className="p-3 flex items-center justify-between gap-2">
                  <div>
                    <p className="font-semibold text-slate-900">{m.full_name} <Badge variant={m.role_type === 'PRIMARY' ? 'info' : 'default'}>{m.role_type}</Badge></p>
                    <p className="text-slate-500">{m.email}</p>
                  </div>
                  {m.role_type !== 'PRIMARY' && (
                    <button onClick={() => handleRemoveTeamManager(mgrTeam.id, m.manager_user_id)} className="text-rose-600 font-semibold hover:underline">Remove</button>
                  )}
                </div>
              ))}
            </div>
            <form onSubmit={handleAssignTeamManager} className="space-y-3 border-t pt-3">
              <p className="font-bold text-slate-800">Assign / Update Manager</p>
              <Select label="Manager *" required value={mgrForm.manager_user_id} onChange={(e) => setMgrForm({ ...mgrForm, manager_user_id: e.target.value })}>
                <option value="">Select Manager</option>
                {managers.map((m) => <option key={m.id} value={m.id}>{m.full_name} ({m.designation})</option>)}
              </Select>
              <Select label="Role Type" value={mgrForm.role_type} onChange={(e) => setMgrForm({ ...mgrForm, role_type: e.target.value })}>
                <option value="ADDITIONAL">Additional Authorized Manager</option>
                <option value="PRIMARY">Primary Team Owner (Replaces Current)</option>
              </Select>
              <div className="grid grid-cols-2 gap-2">
                {[['can_manage_members', 'Manage members'], ['can_view_attendance', 'View/Mark attendance'], ['can_assign_tasks', 'Assign tasks'], ['can_edit_team', 'Edit team info']].map(([k, lbl]) => (
                  <label key={k} className="flex items-center gap-2 text-slate-700">
                    <input type="checkbox" checked={mgrForm[k]} onChange={(e) => setMgrForm({ ...mgrForm, [k]: e.target.checked })} />
                    {lbl}
                  </label>
                ))}
              </div>
              <div className="flex justify-end gap-2">
                <Button type="button" variant="secondary" onClick={() => { setMgrTeam(null); setTeamDetails(null); }}>Close</Button>
                <Button type="submit">Save Manager</Button>
              </div>
            </form>
          </div>
        )}
      </Modal>

      {/* Searchable Add Employee to Team Modal */}
      <Modal open={!!assignTeam} onClose={() => { setAssignTeam(null); setPendingAssign(null); }} title={`Add Employee to ${assignTeam?.name || ''}`} wide>
        {assignTeam && (
          <div className="space-y-4 text-xs">
            <div className="relative">
              <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
              <input
                value={empSearch}
                onChange={(e) => { setEmpSearch(e.target.value); setEmpPage(1); }}
                placeholder="Search by Employee ID, name, designation, department or category..."
                className="w-full pl-9 pr-3 py-2 rounded-xl border border-slate-300 text-xs"
              />
            </div>

            {pendingAssign && (
              <div className="p-3 rounded-xl bg-amber-50 border border-amber-200 flex flex-wrap items-center justify-between gap-2">
                <div>
                  <p className="font-semibold text-amber-900">
                    {pendingAssign.availability === 'ALREADY_ASSIGNED'
                      ? `Transfer ${pendingAssign.full_name} from "${pendingAssign.current_team_name}"${pendingAssign.current_manager_name ? ` (Manager: ${pendingAssign.current_manager_name})` : ''} to "${assignTeam.name}"?`
                      : `Add ${pendingAssign.full_name} (${pendingAssign.employee_id}) to "${assignTeam.name}"?`}
                  </p>
                  <p className="text-[11px] text-amber-800">
                    {pendingAssign.availability === 'ALREADY_ASSIGNED'
                      ? 'Their previous team membership will be closed and preserved in history.'
                      : 'Employee will be assigned to this single active team.'}
                  </p>
                </div>
                <div className="flex gap-2">
                  <Button size="sm" variant="secondary" onClick={() => setPendingAssign(null)}>Cancel</Button>
                  <Button size="sm" onClick={() => handleAssignSelected(pendingAssign, pendingAssign.availability === 'ALREADY_ASSIGNED')}>
                    Confirm {pendingAssign.availability === 'ALREADY_ASSIGNED' ? 'Transfer' : 'Add'}
                  </Button>
                </div>
              </div>
            )}

            <div className="border rounded-xl overflow-hidden">
              {searchingEmps ? <LoadingRows /> : (
                <table className="w-full text-left text-xs">
                  <thead className="bg-slate-50 border-b text-[10px] uppercase text-slate-500">
                    <tr><th className="px-3 py-2">Employee</th><th className="px-3 py-2">Dept / Category</th><th className="px-3 py-2">Current Team</th><th className="px-3 py-2">Status</th><th className="px-3 py-2 text-right">Action</th></tr>
                  </thead>
                  <tbody className="divide-y">
                    {eligibleData.items.map((e) => (
                      <tr key={e.id}>
                        <td className="px-3 py-2"><b>{e.full_name}</b> <span className="font-mono text-slate-400">{e.employee_id}</span><div className="text-[11px] text-slate-500">{e.designation}</div></td>
                        <td className="px-3 py-2 text-slate-600">{e.department_name || '—'}<div className="text-[11px] text-slate-400">{e.category_name || '—'}</div></td>
                        <td className="px-3 py-2 text-slate-600">{e.current_team_name || 'Unassigned'}{e.current_manager_name && e.current_team_name ? <div className="text-[11px] text-slate-400">Mgr: {e.current_manager_name}</div> : null}</td>
                        <td className="px-3 py-2">
                          <Badge variant={e.availability === 'AVAILABLE' ? 'success' : e.availability === 'IN_THIS_TEAM' ? 'info' : 'warning'}>
                            {e.availability === 'AVAILABLE' ? 'AVAILABLE' : e.availability === 'IN_THIS_TEAM' ? 'IN TEAM' : 'ASSIGNED'}
                          </Badge>
                        </td>
                        <td className="px-3 py-2 text-right">
                          {e.availability === 'IN_THIS_TEAM' ? (
                            <span className="text-slate-400">Member</span>
                          ) : e.availability === 'ALREADY_ASSIGNED' && !isAdmin ? (
                            <span className="text-slate-400" title="Only Admin can transfer across teams">Admin only</span>
                          ) : (
                            <Button size="sm" variant={e.availability === 'ALREADY_ASSIGNED' ? 'secondary' : 'primary'} onClick={() => setPendingAssign(e)}>
                              {e.availability === 'ALREADY_ASSIGNED' ? 'Transfer' : 'Add'}
                            </Button>
                          )}
                        </td>
                      </tr>
                    ))}
                    {eligibleData.items.length === 0 && (
                      <tr><td colSpan={5} className="px-3 py-6 text-center text-slate-400">No matching active employees found.</td></tr>
                    )}
                  </tbody>
                </table>
              )}
            </div>

            <div className="flex items-center justify-between text-[11px] text-slate-500">
              <span>Showing {eligibleData.items.length} of {eligibleData.total} matching employees</span>
              <div className="flex gap-2">
                <Button size="sm" variant="secondary" disabled={empPage <= 1} onClick={() => setEmpPage((p) => p - 1)}>Prev</Button>
                <span className="py-1.5">Page {empPage} / {totalEligiblePages}</span>
                <Button size="sm" variant="secondary" disabled={empPage >= totalEligiblePages} onClick={() => setEmpPage((p) => p + 1)}>Next</Button>
              </div>
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
}
