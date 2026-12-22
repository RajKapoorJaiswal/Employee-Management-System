import { useCallback, useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Clock, CalendarClock, CheckSquare, LogIn, LogOut, IdCard } from 'lucide-react';
import api from '../../api/client';
import { useToast } from '../../context/ToastContext';
import { Badge, Button, Card, LoadingRows, PageHeader, StatCard } from '../../components/ui';
import { formatDateIST, formatDateTimeIST } from '../../utils/format';

export default function EmployeeDashboardPage() {
  const navigate = useNavigate();
  const toast = useToast();
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => {
    setLoading(true);
    api
      .get('/api/employee/dashboard')
      .then((r) => setData(r.data))
      .catch((e) => toast.error(e.friendlyMessage))
      .finally(() => setLoading(false));
  }, [toast]);

  useEffect(() => { load(); }, [load]);

  const handleAttendance = async (action) => {
    setBusy(true);
    try {
      const endpoint = action === 'in' ? '/api/employee/attendance/check-in' : '/api/employee/attendance/check-out';
      const { data: res } = await api.post(endpoint, {});
      toast.success(res.message);
      load();
    } catch (err) {
      toast.error(err.friendlyMessage);
    } finally {
      setBusy(false);
    }
  };

  if (loading) {
    return (
      <div>
        <PageHeader title="Employee Dashboard" />
        <Card><LoadingRows count={5} /></Card>
      </div>
    );
  }
  if (!data) {
    return <Card className="p-6 text-sm text-rose-700">Unable to load employee dashboard.</Card>;
  }

  const emp = data.employee;
  const att = data.today_attendance;

  return (
    <div className="space-y-6">
      <PageHeader
        title={`Welcome, ${emp.full_name}`}
        subtitle={`${emp.employee_id} • ${emp.designation} • ${emp.department_name} (${emp.team_name})`}
        actions={
          !att.check_in_at ? (
            <Button onClick={() => handleAttendance('in')} disabled={busy}>
              <LogIn className="w-4 h-4" /> Check In
            </Button>
          ) : !att.check_out_at ? (
            <Button variant="navy" onClick={() => handleAttendance('out')} disabled={busy}>
              <LogOut className="w-4 h-4" /> Check Out
            </Button>
          ) : (
            <Badge variant="success">Completed Today ({att.working_hours}h)</Badge>
          )
        }
      />

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard label="Today's Status" value={att.status.replaceAll('_', ' ')} hint={att.check_in_at ? `In: ${formatDateTimeIST(att.check_in_at)}` : 'Not checked in yet'} icon={Clock} color="emerald" onClick={() => navigate('/employee/attendance')} />
        <StatCard label="Leave Balance" value={`${data.leave_summary.total_available} days`} hint="Available this year" icon={CalendarClock} color="amber" onClick={() => navigate('/employee/leave')} />
        <StatCard label="Pending Tasks" value={data.pending_tasks_count} hint={`${data.projects.length} active project(s)`} icon={CheckSquare} color="blue" onClick={() => navigate('/employee/tasks')} />
        <StatCard label="Employee ID" value={emp.employee_id} hint={`Manager: ${emp.manager_name}`} icon={IdCard} color="indigo" onClick={() => navigate('/employee/profile')} />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <Card className="p-5">
          <h3 className="text-sm font-bold text-slate-900 mb-3">My Pending Tasks</h3>
          {data.pending_tasks.length === 0 ? (
            <p className="text-xs text-slate-500 py-4">You have no pending tasks.</p>
          ) : (
            <div className="divide-y divide-slate-100 text-xs">
              {data.pending_tasks.map((t) => (
                <div key={t.id} className="py-2.5 flex items-center justify-between gap-2">
                  <div>
                    <p className="font-semibold text-slate-800">{t.title}</p>
                    <p className="text-slate-500">Due: {formatDateIST(t.deadline)} • {t.progress}% complete</p>
                  </div>
                  <Badge>{t.priority}</Badge>
                </div>
              ))}
            </div>
          )}
        </Card>

        <Card className="p-5">
          <h3 className="text-sm font-bold text-slate-900 mb-3">Company Announcements</h3>
          <div className="divide-y divide-slate-100 text-xs">
            {data.announcements.map((a) => (
              <div key={a.id} className="py-2.5 flex items-center justify-between gap-2">
                <div>
                  <p className="font-semibold text-slate-800">{a.title}</p>
                  <p className="text-slate-500">{formatDateIST(a.publish_date)}</p>
                </div>
                <Badge variant="info">{a.category}</Badge>
              </div>
            ))}
          </div>
        </Card>
      </div>
    </div>
  );
}
