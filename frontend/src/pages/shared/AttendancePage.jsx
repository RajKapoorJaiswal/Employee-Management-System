import { useCallback, useEffect, useState } from 'react';
import { CheckCircle2, Users, Save } from 'lucide-react';
import api from '../../api/client';
import { useAuth } from '../../context/AuthContext';
import { useToast } from '../../context/ToastContext';
import { Badge, Button, Card, LoadingRows, PageHeader, StatCard, TableWrap } from '../../components/ui';
import { formatDateIST } from '../../utils/format';

const STATUS_OPTS = [
  ['PRESENT', 'Present', 'bg-emerald-600 border-emerald-600 text-white'],
  ['ABSENT', 'Absent', 'bg-rose-600 border-rose-600 text-white'],
  ['PAID_LEAVE', 'Paid Leave', 'bg-blue-600 border-blue-600 text-white'],
  ['UNPAID_LEAVE', 'Unpaid Leave', 'bg-orange-600 border-orange-600 text-white'],
  ['SICK_LEAVE', 'Sick Leave', 'bg-amber-500 border-amber-500 text-white'],
  ['HALF_DAY', 'Half Day', 'bg-indigo-600 border-indigo-600 text-white'],
  ['HOLIDAY', 'Holiday', 'bg-teal-600 border-teal-600 text-white'],
];

export default function AttendancePage({ defaultTab = 'mark' }) {
  const { user, hasPermission } = useAuth();
  const isAdmin = user?.role === 'ADMIN';
  const canMark = isAdmin || hasPermission('attendance.manage') || hasPermission('attendance.mark') || hasPermission('attendance.view');
  const canCorrect = isAdmin || hasPermission('attendance.correct');
  const toast = useToast();
  const [tab, setTab] = useState(canMark ? defaultTab : 'history');
  const [teams, setTeams] = useState([]);
  const [teamFilter, setTeamFilter] = useState('');
  const [targetDate, setTargetDate] = useState(new Date().toISOString().slice(0, 10));
  const [reportMonth, setReportMonth] = useState(new Date().toISOString().slice(0, 7));
  const [employees, setEmployees] = useState([]);
  const [marks, setMarks] = useState({});
  const [existingMarks, setExistingMarks] = useState({});
  const [notes, setNotes] = useState({});
  const [summary, setSummary] = useState(null);
  const [records, setRecords] = useState([]);
  const [monthly, setMonthly] = useState([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [yy, mm] = reportMonth.split('-').map(Number);
      const empParams = { page_size: 100 };
      if (teamFilter) empParams.team_id = teamFilter;
      const sumParams = { attendance_date: targetDate };
      if (teamFilter) sumParams.team_id = teamFilter;
      const monParams = { year: yy, month: mm };
      if (teamFilter) monParams.team_id = teamFilter;

      const [tRes, eRes, sRes, rRes, mRes] = await Promise.all([
        api.get('/api/organization/teams'),
        api.get('/api/employees', { params: empParams }),
        api.get('/api/attendance/team-summary', { params: sumParams }),
        api.get('/api/attendance/records', { params: { date_from: targetDate, date_to: targetDate } }),
        api.get('/api/attendance/monthly-report', { params: monParams }),
      ]);
      setTeams(tRes.data);
      setEmployees(eRes.data.items || []);
      setSummary(sRes.data);
      setRecords(rRes.data);
      setMonthly(mRes.data);

      const m = {};
      const n = {};
      for (const rec of rRes.data) {
        m[rec.employee_id] = rec.status;
        if (rec.notes) n[rec.employee_id] = rec.notes;
      }
      setMarks(m);
      setExistingMarks(m);
      setNotes(n);
    } catch (e) {
      toast.error(e.friendlyMessage);
    } finally {
      setLoading(false);
    }
  }, [teamFilter, targetDate, reportMonth, toast]);

  useEffect(() => { load(); }, [load]);

  const handleBulkSave = async () => {
    const entries = employees
      .filter((e) => marks[e.id])
      .filter((e) => !existingMarks[e.id] || canCorrect || marks[e.id] === existingMarks[e.id])
      .map((e) => ({ employee_id: e.id, status: marks[e.id], notes: notes[e.id] || null }));
    if (entries.length === 0) {
      toast.info('Mark status for at least one employee first.');
      return;
    }
    setSaving(true);
    try {
      const { data } = await api.post('/api/attendance/bulk-mark', { attendance_date: targetDate, entries });
      toast.success(data.message);
      load();
    } catch (e) {
      toast.error(e.friendlyMessage);
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-5">
      <PageHeader
        title="Attendance Management"
        subtitle={
          isAdmin
            ? 'Admin final attendance submission & override across all departments and teams'
            : canCorrect
              ? 'Mark and correct attendance for your assigned team members only'
              : 'Mark attendance for your assigned team members (corrections require Admin permission)'
        }
        actions={
          canMark && tab === 'mark' && (
            <Button onClick={handleBulkSave} disabled={saving || employees.length === 0}>
              <Save className="w-4 h-4" /> {saving ? 'Submitting…' : isAdmin ? 'Submit Final Attendance' : 'Save Team Attendance'}
            </Button>
          )
        }
      />

      {summary && (
        <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-8 gap-2.5">
          <StatCard label="Total" value={summary.total} icon={Users} color="slate" />
          <StatCard label="Present" value={summary.present} color="emerald" />
          <StatCard label="Absent" value={summary.absent} color="rose" />
          <StatCard label="Paid Leave" value={summary.paid_leave || 0} color="blue" />
          <StatCard label="Unpaid" value={summary.unpaid_leave || 0} color="amber" />
          <StatCard label="Sick Leave" value={summary.sick_leave || 0} color="amber" />
          <StatCard label="Unmarked" value={summary.unmarked || 0} color="indigo" />
          <StatCard label="Rate %" value={`${summary.attendance_percentage}%`} icon={CheckCircle2} color="emerald" />
        </div>
      )}

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex gap-2">
          {[...(canMark ? [['mark', 'Mark Attendance']] : []), ['history', 'Daily Records'], ['monthly', 'Monthly Report']].map(([id, label]) => (
            <button key={id} onClick={() => setTab(id)} className={`px-4 py-2 rounded-xl text-xs font-semibold border transition ${tab === id ? 'bg-brand-600 text-white border-brand-600' : 'bg-white text-slate-600 border-slate-200'}`}>
              {label}
            </button>
          ))}
        </div>
        <div className="flex flex-wrap gap-2">
          <select value={teamFilter} onChange={(e) => setTeamFilter(e.target.value)} className="rounded-xl border border-slate-300 px-3 py-2 text-xs bg-white">
            <option value="">All Authorized Teams</option>
            {teams.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
          </select>
          {tab === 'monthly' ? (
            <input type="month" value={reportMonth} onChange={(e) => setReportMonth(e.target.value)} className="rounded-xl border border-slate-300 px-3 py-2 text-xs bg-white" />
          ) : (
            <input type="date" value={targetDate} onChange={(e) => setTargetDate(e.target.value)} className="rounded-xl border border-slate-300 px-3 py-2 text-xs bg-white" />
          )}
        </div>
      </div>

      {loading ? <Card><LoadingRows /></Card> : tab === 'mark' && canMark ? (
        <Card>
          <TableWrap>
            <table className="w-full text-left text-xs min-w-[940px]">
              <thead className="bg-slate-50 border-b text-[11px] font-bold uppercase text-slate-500">
                <tr><th className="px-4 py-3">Employee</th><th className="px-4 py-3">Designation / Team</th><th className="px-4 py-3">Marked</th><th className="px-4 py-3">Status</th><th className="px-4 py-3">Remarks</th></tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {employees.map((e) => {
                  const alreadyMarked = Boolean(existingMarks[e.id]);
                  const locked = alreadyMarked && !canCorrect;
                  return (
                    <tr key={e.id}>
                      <td className="px-4 py-3"><b>{e.full_name}</b> <span className="font-mono text-slate-400">{e.employee_id}</span></td>
                      <td className="px-4 py-3 text-slate-600">{e.designation || '—'}<div className="text-[11px] text-slate-400">{e.team_name || 'Unassigned'}</div></td>
                      <td className="px-4 py-3">
                        <Badge variant={alreadyMarked ? 'success' : 'warning'}>{alreadyMarked ? 'MARKED' : 'NOT MARKED'}</Badge>
                      </td>
                      <td className="px-4 py-3">
                        <div className="flex flex-wrap gap-1">
                          {STATUS_OPTS.map(([code, label, activeCls]) => (
                            <button
                              key={code}
                              type="button"
                              disabled={locked}
                              onClick={() => setMarks((prev) => ({ ...prev, [e.id]: code }))}
                              className={`px-2 py-1 rounded-lg text-[10px] font-semibold border transition ${marks[e.id] === code ? activeCls : 'bg-white text-slate-600 border-slate-200 hover:bg-slate-50'} ${locked ? 'opacity-60 cursor-not-allowed' : ''}`}
                            >
                              {label}
                            </button>
                          ))}
                        </div>
                      </td>
                      <td className="px-4 py-3">
                        <input
                          disabled={locked}
                          value={notes[e.id] || ''}
                          onChange={(ev) => setNotes((prev) => ({ ...prev, [e.id]: ev.target.value }))}
                          placeholder={locked ? 'Correction locked' : 'Optional remark'}
                          className="w-full rounded-lg border border-slate-200 px-2.5 py-1 text-xs disabled:bg-slate-50"
                        />
                      </td>
                    </tr>
                  );
                })}
                {employees.length === 0 && (
                  <tr><td colSpan={5} className="px-4 py-8 text-center text-slate-400">No employees found in your authorized team scope.</td></tr>
                )}
              </tbody>
            </table>
          </TableWrap>
        </Card>
      ) : tab === 'monthly' ? (
        <Card>
          <TableWrap>
            <table className="w-full text-left text-xs min-w-[760px]">
              <thead className="bg-slate-50 border-b text-[11px] font-bold uppercase text-slate-500">
                <tr>
                  <th className="px-4 py-3">Employee</th><th className="px-4 py-3">Present</th><th className="px-4 py-3">Absent</th>
                  <th className="px-4 py-3">Paid Leave</th><th className="px-4 py-3">Unpaid</th><th className="px-4 py-3">Sick</th>
                  <th className="px-4 py-3">Half Day</th><th className="px-4 py-3">Holiday</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {monthly.map((m) => (
                  <tr key={m.employee_id}>
                    <td className="px-4 py-2.5"><b>{m.full_name}</b> <span className="font-mono text-slate-400">{m.employee_code}</span></td>
                    <td className="px-4 py-2.5 font-semibold text-emerald-700">{m.present}</td>
                    <td className="px-4 py-2.5 font-semibold text-rose-600">{m.absent}</td>
                    <td className="px-4 py-2.5">{m.paid_leave}</td>
                    <td className="px-4 py-2.5 text-orange-700">{m.unpaid_leave}</td>
                    <td className="px-4 py-2.5">{m.sick_leave}</td>
                    <td className="px-4 py-2.5">{m.half_day}</td>
                    <td className="px-4 py-2.5">{m.holiday}</td>
                  </tr>
                ))}
                {monthly.length === 0 && (
                  <tr><td colSpan={8} className="px-4 py-8 text-center text-slate-400">No monthly records available for this scope.</td></tr>
                )}
              </tbody>
            </table>
          </TableWrap>
        </Card>
      ) : (
        <Card>
          <TableWrap>
            <table className="w-full text-left text-xs min-w-[640px]">
              <thead className="bg-slate-50 border-b text-[11px] font-bold uppercase text-slate-500">
                <tr><th className="px-4 py-3">Date</th><th className="px-4 py-3">Employee</th><th className="px-4 py-3">Status</th><th className="px-4 py-3">Source</th><th className="px-4 py-3">Remarks</th></tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {records.map((r) => (
                  <tr key={r.id}>
                    <td className="px-4 py-3">{formatDateIST(r.attendance_date)}</td>
                    <td className="px-4 py-3"><b>{r.employee_name}</b> <span className="text-slate-400">{r.employee_code}</span></td>
                    <td className="px-4 py-3"><Badge>{r.status}</Badge></td>
                    <td className="px-4 py-3">{r.source}</td>
                    <td className="px-4 py-3 text-slate-500">{r.notes || '—'}</td>
                  </tr>
                ))}
                {records.length === 0 && (
                  <tr><td colSpan={5} className="px-4 py-8 text-center text-slate-400">No attendance records marked for this date.</td></tr>
                )}
              </tbody>
            </table>
          </TableWrap>
        </Card>
      )}
    </div>
  );
}
