import { useCallback, useEffect, useState } from 'react';
import api from '../../api/client';
import { useToast } from '../../context/ToastContext';
import { Badge, Card, LoadingRows, PageHeader, TableWrap } from '../../components/ui';
import { formatDateIST, formatINR } from '../../utils/format';

export default function RecruitmentLifecyclePage({ mode = 'recruitment' }) {
  const toast = useToast();
  const [jobs, setJobs] = useState([]);
  const [candidates, setCandidates] = useState([]);
  const [onboarding, setOnboarding] = useState([]);
  const [offboarding, setOffboarding] = useState([]);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      if (mode === 'recruitment') {
        const [jRes, cRes] = await Promise.all([api.get('/api/operations/jobs'), api.get('/api/operations/candidates')]);
        setJobs(jRes.data);
        setCandidates(cRes.data);
      } else {
        const [onRes, offRes] = await Promise.all([api.get('/api/lifecycle/onboarding'), api.get('/api/lifecycle/offboarding')]);
        setOnboarding(onRes.data);
        setOffboarding(offRes.data);
      }
    } catch (e) { toast.error(e.friendlyMessage); }
    finally { setLoading(false); }
  }, [mode, toast]);

  useEffect(() => { load(); }, [load]);

  const moveCandidate = async (id, stage) => {
    try {
      await api.post(`/api/operations/candidates/${id}/stage`, { stage });
      toast.success(`Candidate moved to ${stage}`);
      load();
    } catch (err) { toast.error(err.friendlyMessage); }
  };

  if (loading) return <Card><LoadingRows /></Card>;

  if (mode === 'recruitment') {
    return (
      <div className="space-y-5">
        <PageHeader title="Internal Recruitment Tracker" subtitle="Job openings, candidates, and one-click conversion to onboarding" />
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {jobs.map((j) => (
            <Card key={j.id} className="p-5 space-y-1.5">
              <div className="flex justify-between"><span className="text-[11px] font-mono text-slate-400">{j.code}</span><Badge>{j.status}</Badge></div>
              <h3 className="text-sm font-bold text-slate-900">{j.title}</h3>
              <p className="text-xs text-slate-500">{j.department_name || '—'} • {j.openings_count} opening(s) • {j.candidates_count} candidate(s)</p>
            </Card>
          ))}
        </div>
        <Card>
          <div className="px-5 py-3 border-b border-slate-200"><h3 className="text-sm font-bold">Candidates</h3></div>
          <TableWrap>
            <table className="w-full text-left text-xs min-w-[650px]">
              <thead className="bg-slate-50 border-b border-slate-200 uppercase text-[11px] font-bold text-slate-500">
                <tr>
                  <th className="px-4 py-3">Candidate</th><th className="px-4 py-3">Role</th><th className="px-4 py-3">Expected CTC</th><th className="px-4 py-3">Stage</th><th className="px-4 py-3 text-right">Move</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {candidates.map((c) => (
                  <tr key={c.id}>
                    <td className="px-4 py-3"><b>{c.full_name}</b><br /><span className="text-slate-400">{c.email}</span></td>
                    <td className="px-4 py-3">{c.job_title}</td>
                    <td className="px-4 py-3">{c.expected_ctc ? formatINR(c.expected_ctc) : '—'}</td>
                    <td className="px-4 py-3"><Badge>{c.stage}</Badge></td>
                    <td className="px-4 py-3 text-right space-x-2">
                      {c.stage !== 'ONBOARDING' && <button onClick={() => moveCandidate(c.id, 'ONBOARDING')} className="text-brand-600 font-semibold hover:underline">Convert to Onboarding</button>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </TableWrap>
        </Card>
      </div>
    );
  }

  return (
    <div className="space-y-5">
      <PageHeader title="Onboarding & Offboarding" subtitle="Lifecycle checklists, asset returns, access revocation, and settlement tracking" />
      <Card>
        <div className="px-5 py-3 border-b border-slate-200"><h3 className="text-sm font-bold">Onboarding ({onboarding.length})</h3></div>
        <TableWrap>
          <table className="w-full text-left text-xs min-w-[600px]">
            <thead className="bg-slate-50 border-b text-[11px] font-bold uppercase text-slate-500">
              <tr><th className="px-4 py-3">Name</th><th className="px-4 py-3">Joining</th><th className="px-4 py-3">Offer</th><th className="px-4 py-3">Docs</th><th className="px-4 py-3">Status</th></tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {onboarding.map((r) => (
                <tr key={r.id}>
                  <td className="px-4 py-3"><b>{r.full_name}</b><br /><span className="text-slate-400">{r.email}</span></td>
                  <td className="px-4 py-3">{formatDateIST(r.joining_date)}</td>
                  <td className="px-4 py-3"><Badge>{r.offer_status}</Badge></td>
                  <td className="px-4 py-3">{r.documents_verified ? 'Verified' : 'Pending'}</td>
                  <td className="px-4 py-3"><Badge>{r.status}</Badge></td>
                </tr>
              ))}
            </tbody>
          </table>
        </TableWrap>
      </Card>
      <Card>
        <div className="px-5 py-3 border-b border-slate-200"><h3 className="text-sm font-bold">Offboarding ({offboarding.length})</h3></div>
        <TableWrap>
          <table className="w-full text-left text-xs min-w-[600px]">
            <thead className="bg-slate-50 border-b text-[11px] font-bold uppercase text-slate-500">
              <tr><th className="px-4 py-3">Employee</th><th className="px-4 py-3">Resignation</th><th className="px-4 py-3">Last Working</th><th className="px-4 py-3">Settlement</th><th className="px-4 py-3">Status</th></tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {offboarding.map((r) => (
                <tr key={r.id}>
                  <td className="px-4 py-3 font-semibold">{r.employee_name}</td>
                  <td className="px-4 py-3">{formatDateIST(r.resignation_date)}</td>
                  <td className="px-4 py-3">{formatDateIST(r.last_working_date)}</td>
                  <td className="px-4 py-3"><Badge>{r.final_settlement_status}</Badge></td>
                  <td className="px-4 py-3"><Badge>{r.status}</Badge></td>
                </tr>
              ))}
            </tbody>
          </table>
        </TableWrap>
      </Card>
    </div>
  );
}
