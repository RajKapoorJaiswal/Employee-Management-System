import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Building2, UsersRound, Users, UserCheck, CalendarClock, CheckSquare, AlertCircle, GitPullRequest,
} from 'lucide-react';
import api from '../../api/client';
import { useAuth } from '../../context/AuthContext';
import { Badge, Card, LoadingRows, PageHeader, StatCard } from '../../components/ui';
import { formatDateIST } from '../../utils/format';

export default function ManagerDashboardPage() {
  const { user } = useAuth();
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const navigate = useNavigate();

  useEffect(() => {
    api.get('/api/dashboard/manager').then((r) => setData(r.data)).finally(() => setLoading(false));
  }, []);

  if (loading) {
    return (
      <div>
        <PageHeader title="Manager Dashboard" subtitle="Loading your assigned workspace…" />
        <Card><LoadingRows count={5} /></Card>
      </div>
    );
  }
  const s = data?.stats || {};
  const sec = data?.sections || { overdue_tasks: [], announcements: [], upcoming_training: [], recent_requests: [] };

  return (
    <div className="space-y-6">
      <PageHeader
        title={`Welcome, ${user?.full_name?.split(' ')[0] || 'Manager'}`}
        subtitle={`${user?.designation || 'Manager'} • Strictly scoped to your assigned departments, teams, and employees`}
      />

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard label="Assigned Employees" value={s.assigned_employees || 0} hint={`${s.assigned_teams || 0} teams • ${s.assigned_departments || 0} depts`} icon={Users} color="blue" onClick={() => navigate('/manager/employees')} />
        <StatCard label="Present Today" value={s.present_today || 0} hint={`${s.absent_today || 0} absent • ${s.employees_on_leave || 0} on leave`} icon={UserCheck} color="emerald" onClick={() => navigate('/manager/attendance')} />
        <StatCard label="Pending Tasks" value={(s.total_tasks || 0) - (s.completed_tasks || 0)} hint={`${s.completed_tasks || 0} completed • ${s.overdue_tasks_count || 0} overdue`} icon={CheckSquare} color="indigo" onClick={() => navigate('/manager/tasks')} />
        <StatCard label="Team Requests" value={sec.recent_requests.filter((r) => r.status === 'PENDING').length} hint="Awaiting Admin approval" icon={GitPullRequest} color="amber" onClick={() => navigate('/manager/requests')} />
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <StatCard label="Assigned Departments" value={s.assigned_departments || 0} icon={Building2} color="slate" onClick={() => navigate('/manager/teams')} />
        <StatCard label="Assigned Teams" value={s.assigned_teams || 0} icon={UsersRound} color="blue" onClick={() => navigate('/manager/teams')} />
        <StatCard label="Leave Requests" value={s.pending_leave_requests || 0} icon={CalendarClock} color="amber" onClick={() => navigate('/manager/attendance')} />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <Card className="p-5">
          <h3 className="text-sm font-bold text-slate-900 mb-3 flex items-center gap-2">
            <AlertCircle className="w-4 h-4 text-rose-500" /> Overdue Tasks
          </h3>
          {sec.overdue_tasks.length === 0 ? (
            <p className="text-xs text-slate-500 py-4">No overdue tasks in your scope.</p>
          ) : (
            <div className="divide-y divide-slate-100">
              {sec.overdue_tasks.map((t) => (
                <div key={t.id} className="py-2.5 flex items-center justify-between gap-2 text-xs">
                  <div>
                    <p className="font-semibold text-slate-800">{t.title}</p>
                    <p className="text-slate-500">{t.assignee} • Due {formatDateIST(t.deadline)}</p>
                  </div>
                  <Badge>{t.priority}</Badge>
                </div>
              ))}
            </div>
          )}
        </Card>

        <Card className="p-5">
          <h3 className="text-sm font-bold text-slate-900 mb-3">My Team Requests</h3>
          {sec.recent_requests.length === 0 ? (
            <p className="text-xs text-slate-500 py-4">No team requests submitted yet.</p>
          ) : (
            <div className="divide-y divide-slate-100">
              {sec.recent_requests.map((r) => (
                <div key={r.id} className="py-2.5 flex items-center justify-between gap-2 text-xs">
                  <div className="min-w-0">
                    <p className="font-semibold text-slate-800 truncate">{r.title}</p>
                    <p className="text-slate-500">{r.request_type.replaceAll('_', ' ')}</p>
                  </div>
                  <Badge>{r.status}</Badge>
                </div>
              ))}
            </div>
          )}
        </Card>
      </div>
    </div>
  );
}
