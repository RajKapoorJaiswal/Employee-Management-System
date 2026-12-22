import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Users, UserCheck, UserX, Shield, Building2, UsersRound,
  CalendarClock, AlertCircle, IndianRupee, UserPlus, Clock,
} from 'lucide-react';
import {
  ResponsiveContainer, BarChart, Bar, XAxis, YAxis, Tooltip, CartesianGrid,
  LineChart, Line, PieChart, Pie, Cell,
} from 'recharts';
import api from '../../api/client';
import { Badge, Card, LoadingRows, PageHeader, StatCard } from '../../components/ui';
import { formatDateIST, formatDateTimeIST, formatINR } from '../../utils/format';

const COLORS = ['#2563EB', '#0EA5E9', '#6366F1', '#10B981', '#F59E0B', '#EC4899', '#8B5CF6', '#64748B'];

export default function AdminDashboardPage() {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const navigate = useNavigate();

  useEffect(() => {
    api
      .get('/api/dashboard/admin')
      .then((r) => setData(r.data))
      .catch((e) => setError(e.friendlyMessage || 'Failed to load dashboard'))
      .finally(() => setLoading(false));
  }, []);

  if (loading) {
    return (
      <div>
        <PageHeader title="Admin Dashboard" subtitle="Loading live metrics from MySQL…" />
        <Card><LoadingRows count={6} /></Card>
      </div>
    );
  }
  if (error || !data) {
    return (
      <div>
        <PageHeader title="Admin Dashboard" />
        <Card className="p-6 text-rose-700 text-sm">{error || 'Unable to load dashboard.'}</Card>
      </div>
    );
  }

  const s = data.stats;
  const c = data.charts;
  const sec = data.sections;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Admin Dashboard"
        subtitle="Rajevo Private Limited • Bengaluru Office — Live Database Overview"
      />

      {/* Primary KPI Grid */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard label="Total Employees" value={s.total_employees} hint={`${s.active_employees} active • ${s.inactive_employees} inactive`} icon={Users} color="blue" onClick={() => navigate('/admin/employees')} />
        <StatCard label="Present Today" value={s.present_today} hint={`${s.late_arrivals} late • ${s.absent_today} absent`} icon={UserCheck} color="emerald" onClick={() => navigate('/admin/attendance')} />
        <StatCard label="Pending Leave" value={s.pending_leave_requests} hint={`${s.employees_on_leave} on leave today`} icon={CalendarClock} color="amber" onClick={() => navigate('/admin/leave')} />
        <StatCard label="Monthly Payroll" value={formatINR(s.monthly_payroll_amount)} hint={`${s.pending_payroll_approvals} awaiting approval`} icon={IndianRupee} color="indigo" onClick={() => navigate('/admin/payroll')} />
      </div>

      {/* Secondary KPI Grid */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
        <StatCard label="Managers" value={s.total_managers} icon={Shield} color="blue" onClick={() => navigate('/admin/managers')} />
        <StatCard label="Departments" value={s.total_departments} icon={Building2} color="slate" onClick={() => navigate('/admin/departments')} />
        <StatCard label="Teams" value={s.total_teams} icon={UsersRound} color="indigo" onClick={() => navigate('/admin/teams')} />
        <StatCard label="Corrections" value={s.pending_attendance_corrections} icon={Clock} color="amber" onClick={() => navigate('/admin/attendance')} />
        <StatCard label="New Joiners" value={s.new_joiners} hint="Last 30 days" icon={UserPlus} color="emerald" onClick={() => navigate('/admin/employees')} />
        <StatCard label="Lifecycle" value={`${s.onboarding_count} / ${s.offboarding_count}`} hint="On / Offboarding" icon={UserX} color="rose" onClick={() => navigate('/admin/lifecycle')} />
      </div>

      {/* Charts Row 1 */}
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-5">
        <Card className="p-5">
          <h3 className="text-sm font-bold text-slate-900 mb-4">Department-wise Headcount</h3>
          <div className="h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={c.department_headcount} margin={{ left: -16, right: 8 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis dataKey="name" tick={{ fontSize: 11 }} interval={0} angle={-20} textAnchor="end" height={60} />
                <YAxis tick={{ fontSize: 11 }} allowDecimals={false} />
                <Tooltip />
                <Bar dataKey="value" fill="#2563EB" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>

        <Card className="p-5">
          <h3 className="text-sm font-bold text-slate-900 mb-4">Payroll Trend (INR)</h3>
          <div className="h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={c.payroll_trend} margin={{ left: 8, right: 12 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis dataKey="label" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} tickFormatter={(v) => `₹${Math.round(v / 1000)}k`} />
                <Tooltip formatter={(v) => formatINR(v)} />
                <Line type="monotone" dataKey="gross" stroke="#2563EB" strokeWidth={2.5} name="Gross" />
                <Line type="monotone" dataKey="net" stroke="#10B981" strokeWidth={2.5} name="Net" />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </Card>
      </div>

      {/* Charts Row 2 */}
      <div className="grid grid-cols-1 xl:grid-cols-3 gap-5">
        <Card className="p-5">
          <h3 className="text-sm font-bold text-slate-900 mb-4">Attendance Trend</h3>
          <div className="h-56 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={c.attendance_trend} margin={{ left: -18 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis dataKey="label" tick={{ fontSize: 10 }} />
                <YAxis tick={{ fontSize: 10 }} allowDecimals={false} />
                <Tooltip />
                <Bar dataKey="present" stackId="a" fill="#10B981" name="Present" />
                <Bar dataKey="late" stackId="a" fill="#F59E0B" name="Late" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>

        <Card className="p-5">
          <h3 className="text-sm font-bold text-slate-900 mb-4">Team Distribution</h3>
          <div className="h-56 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie data={c.team_headcount} dataKey="value" nameKey="name" cx="50%" cy="50%" innerRadius={48} outerRadius={80} paddingAngle={2}>
                  {c.team_headcount.map((_, idx) => (
                    <Cell key={idx} fill={COLORS[idx % COLORS.length]} />
                  ))}
                </Pie>
                <Tooltip />
              </PieChart>
            </ResponsiveContainer>
          </div>
        </Card>

        <Card className="p-5">
          <h3 className="text-sm font-bold text-slate-900 mb-4">Project Progress</h3>
          <div className="space-y-3 mt-2">
            {c.project_progress.length === 0 ? (
              <p className="text-xs text-slate-500">No active projects yet.</p>
            ) : (
              c.project_progress.map((p) => (
                <div key={p.name} className="space-y-1">
                  <div className="flex justify-between text-xs font-medium">
                    <span className="text-slate-700 truncate">{p.name}</span>
                    <span className="text-slate-500 tabular-nums">{p.progress}%</span>
                  </div>
                  <div className="h-2 rounded-full bg-slate-100 overflow-hidden">
                    <div className="h-full bg-brand-600 rounded-full" style={{ width: `${p.progress}%` }} />
                  </div>
                </div>
              ))
            )}
          </div>
        </Card>
      </div>

      {/* Operational Sections */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <Card className="p-5">
          <div className="flex items-center justify-between mb-3">
            <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
              <AlertCircle className="w-4 h-4 text-rose-500" /> Overdue Tasks
            </h3>
            <button onClick={() => navigate('/admin/projects')} className="text-xs font-semibold text-brand-600 hover:underline">View all</button>
          </div>
          {sec.overdue_tasks.length === 0 ? (
            <p className="text-xs text-slate-500 py-4">No overdue tasks.</p>
          ) : (
            <div className="divide-y divide-slate-100">
              {sec.overdue_tasks.map((t) => (
                <div key={t.id} className="py-2.5 flex items-center justify-between gap-2 text-xs">
                  <div className="min-w-0">
                    <p className="font-semibold text-slate-800 truncate">{t.title}</p>
                    <p className="text-slate-500">{t.assignee} • Due {formatDateIST(t.deadline)}</p>
                  </div>
                  <Badge>{t.priority}</Badge>
                </div>
              ))}
            </div>
          )}
        </Card>

        <Card className="p-5">
          <div className="flex items-center justify-between mb-3">
            <h3 className="text-sm font-bold text-slate-900">Recent Audit Activity</h3>
            <button onClick={() => navigate('/admin/audit-logs')} className="text-xs font-semibold text-brand-600 hover:underline">View all</button>
          </div>
          <div className="divide-y divide-slate-100">
            {sec.recent_activities.slice(0, 6).map((a) => (
              <div key={a.id} className="py-2 flex items-start justify-between gap-3 text-xs">
                <div className="min-w-0">
                  <p className="font-semibold text-slate-800 truncate">{a.action.replaceAll('_', ' ')}</p>
                  <p className="text-slate-500 truncate">{a.actor_email || 'System'} • {a.details || a.entity_type}</p>
                </div>
                <span className="text-[11px] text-slate-400 shrink-0">{formatDateTimeIST(a.created_at)}</span>
              </div>
            ))}
          </div>
        </Card>
      </div>
    </div>
  );
}
