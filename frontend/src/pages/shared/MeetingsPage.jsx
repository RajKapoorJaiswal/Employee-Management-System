import { useCallback, useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { Plus, Video, MapPin, Calendar, ExternalLink, XCircle, Radio, Copy, Search, X } from 'lucide-react';
import api from '../../api/client';
import { useAuth } from '../../context/AuthContext';
import { useToast } from '../../context/ToastContext';
import { Badge, Button, Card, Input, LoadingRows, Modal, PageHeader, Select, Textarea } from '../../components/ui';
import { formatDateTimeIST } from '../../utils/format';
import LiveMeetingRoom from './LiveMeetingRoom';

export default function MeetingsPage() {
  const { user } = useAuth();
  const isAdmin = user?.role === 'ADMIN';
  const toast = useToast();
  const [searchParams, setSearchParams] = useSearchParams();

  const [meetings, setMeetings] = useState([]);
  const [teams, setTeams] = useState([]);
  const [loading, setLoading] = useState(true);
  const [open, setOpen] = useState(false);
  const [liveMeeting, setLiveMeeting] = useState(null);
  const [tab, setTab] = useState('upcoming');

  // Searchable multi-Manager picker (Admin)
  const [mgrQuery, setMgrQuery] = useState('');
  const [mgrResults, setMgrResults] = useState([]);
  const [selectedMgrs, setSelectedMgrs] = useState([]);

  const [form, setForm] = useState({
    title: '',
    agenda: '',
    meeting_type: 'INSTANT',
    team_id: '',
    scheduled_at: new Date().toISOString().slice(0, 16),
    duration_minutes: 45,
    meeting_url: '',
    location: '',
  });

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [mRes, tRes] = await Promise.all([api.get('/api/engagement/meetings'), api.get('/api/organization/teams')]);
      setMeetings(mRes.data);
      setTeams(tRes.data);
    } catch (e) { toast.error(e.friendlyMessage); }
    finally { setLoading(false); }
  }, [toast]);

  useEffect(() => { load(); }, [load]);

  // Handle ?join=<id> invitation link with backend RBAC check
  useEffect(() => {
    const joinId = searchParams.get('join');
    if (!joinId) return;
    (async () => {
      try {
        const { data } = await api.post(`/api/engagement/meetings/${joinId}/join`);
        const found = meetings.find((m) => String(m.id) === String(joinId));
        setLiveMeeting(found || { id: data.meeting_id, title: data.title, status: data.status });
      } catch (err) {
        toast.error(err.friendlyMessage);
      } finally {
        setSearchParams({}, { replace: true });
      }
    })();
  }, [searchParams, meetings, toast, setSearchParams]);

  // Debounced Manager search for Admin meeting invitation picker
  useEffect(() => {
    if (!open || !isAdmin) return;
    const timer = setTimeout(async () => {
      try {
        const { data } = await api.get('/api/engagement/meetings/managers', { params: { search: mgrQuery } });
        setMgrResults(data || []);
      } catch { setMgrResults([]); }
    }, 200);
    return () => clearTimeout(timer);
  }, [open, isAdmin, mgrQuery]);

  const toggleManager = (mgr) => {
    setSelectedMgrs((prev) => (prev.some((x) => x.id === mgr.id) ? prev.filter((x) => x.id !== mgr.id) : [...prev, mgr]));
  };

  const visible = meetings.filter((m) => {
    const isEnded = m.status === 'CANCELLED' || m.status === 'ENDED';
    return tab === 'upcoming' ? !isEnded : isEnded;
  });

  const handleCreate = async (e) => {
    e.preventDefault();
    try {
      const isInstant = form.meeting_type === 'INSTANT';
      const { data } = await api.post('/api/engagement/meetings', {
        title: form.title,
        agenda: form.agenda || null,
        meeting_type: form.meeting_type,
        status: isInstant ? 'LIVE' : 'SCHEDULED',
        team_id: form.team_id ? Number(form.team_id) : null,
        scheduled_at: isInstant ? new Date().toISOString() : new Date(form.scheduled_at).toISOString(),
        duration_minutes: Number(form.duration_minutes || 45),
        meeting_url: form.meeting_url || null,
        location: form.location || null,
        participant_ids: selectedMgrs.map((m) => m.id).join(',') || null,
      });
      toast.success(isInstant ? `Live meeting started! Invitations sent to ${data.invited_count} Manager(s).` : 'Meeting scheduled');
      setOpen(false);
      setSelectedMgrs([]);
      setMgrQuery('');
      setForm({ title: '', agenda: '', meeting_type: 'INSTANT', team_id: '', scheduled_at: new Date().toISOString().slice(0, 16), duration_minutes: 45, meeting_url: '', location: '' });
      await load();
      if (isInstant) {
        setLiveMeeting({ id: data.id, title: form.title, status: 'LIVE' });
      }
    } catch (err) { toast.error(err.friendlyMessage); }
  };

  const handleCancel = async (id) => {
    try {
      await api.post(`/api/engagement/meetings/${id}/cancel`);
      toast.success('Meeting cancelled');
      load();
    } catch (err) { toast.error(err.friendlyMessage); }
  };

  const handleJoinLive = async (m) => {
    try {
      if (isAdmin && m.status !== 'LIVE') {
        await api.post(`/api/engagement/meetings/${m.id}/start`);
      } else {
        await api.post(`/api/engagement/meetings/${m.id}/join`);
      }
      setLiveMeeting(m);
    } catch (err) { toast.error(err.friendlyMessage); }
  };

  return (
    <div className="space-y-5">
      <PageHeader
        title="Live Meetings & Invitations"
        subtitle="Start instant live meetings or schedule meetings with searchable Manager invitations"
        actions={
          <Button onClick={() => { setSelectedMgrs([]); setMgrQuery(''); setOpen(true); }}>
            <Plus className="w-4 h-4" /> {isAdmin ? 'Start / Schedule Meeting' : 'Schedule Meeting'}
          </Button>
        }
      />

      <div className="flex gap-2">
        {[['upcoming', 'Live & Upcoming'], ['past', 'Ended / Cancelled']].map(([id, label]) => (
          <button key={id} onClick={() => setTab(id)} className={`px-4 py-2 rounded-xl text-sm font-semibold border transition ${tab === id ? 'bg-brand-600 text-white border-brand-600' : 'bg-white text-slate-600 border-slate-200'}`}>
            {label}
          </button>
        ))}
      </div>

      {loading ? <Card><LoadingRows /></Card> : visible.length === 0 ? (
        <Card className="p-8 text-center text-sm text-slate-500">No {tab} meetings found.</Card>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {visible.map((m) => (
            <Card key={m.id} className={`p-5 space-y-3 ${m.status === 'LIVE' ? 'border-emerald-300 ring-1 ring-emerald-200' : ''}`}>
              <div className="flex items-start justify-between gap-2">
                <div>
                  <h3 className="text-sm font-bold text-slate-900">{m.title}</h3>
                  <p className="text-xs text-slate-500 flex items-center gap-1.5 mt-1">
                    <Calendar className="w-3.5 h-3.5" /> {formatDateTimeIST(m.scheduled_at)} ({m.duration_minutes}m)
                  </p>
                </div>
                <div className="flex gap-1.5 shrink-0">
                  <Badge variant="info">{m.meeting_type}</Badge>
                  <Badge variant={m.status === 'LIVE' ? 'success' : m.status === 'ENDED' ? 'default' : 'warning'}>{m.status}</Badge>
                </div>
              </div>
              {m.agenda && <p className="text-xs text-slate-600">{m.agenda}</p>}
              <div className="text-xs text-slate-500 space-y-1">
                {m.invited_names?.length > 0 && <p>Invited: <b className="text-slate-700">{m.invited_names.join(', ')}</b></p>}
                {m.team_name && <p>Team: <b>{m.team_name}</b></p>}
                {m.location && <p className="flex items-center gap-1"><MapPin className="w-3.5 h-3.5" /> {m.location}</p>}
                <p>Host: {m.organized_by_name || 'Admin'}</p>
              </div>
              <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-slate-100">
                <div className="flex flex-wrap gap-2">
                  {m.status !== 'CANCELLED' && m.status !== 'ENDED' && (
                    <button onClick={() => handleJoinLive(m)} className="inline-flex items-center gap-1.5 text-xs font-semibold text-white bg-emerald-600 hover:bg-emerald-700 px-3 py-1.5 rounded-lg">
                      <Radio className="w-3.5 h-3.5" /> {isAdmin && m.status !== 'LIVE' ? 'Start Live Room' : 'Join Meeting'}
                    </button>
                  )}
                  {m.meeting_url && m.status !== 'CANCELLED' && (
                    <a href={m.meeting_url} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1.5 text-xs font-semibold text-white bg-brand-600 hover:bg-brand-700 px-3 py-1.5 rounded-lg">
                      <Video className="w-3.5 h-3.5" /> External Link <ExternalLink className="w-3 h-3" />
                    </a>
                  )}
                  <button
                    type="button"
                    onClick={() => {
                      navigator.clipboard?.writeText(`${window.location.origin}/manager/meetings?join=${m.id}`);
                      toast.success('Meeting invite link copied');
                    }}
                    className="inline-flex items-center gap-1.5 text-xs font-semibold text-slate-700 bg-slate-100 hover:bg-slate-200 px-3 py-1.5 rounded-lg"
                  >
                    <Copy className="w-3.5 h-3.5" /> Copy Invite
                  </button>
                </div>
                {isAdmin && m.status !== 'CANCELLED' && m.status !== 'ENDED' && (
                  <button onClick={() => handleCancel(m.id)} className="text-xs font-semibold text-rose-600 hover:underline inline-flex items-center gap-1">
                    <XCircle className="w-3.5 h-3.5" /> Cancel
                  </button>
                )}
              </div>
            </Card>
          ))}
        </div>
      )}

      <Modal open={open} onClose={() => setOpen(false)} title={form.meeting_type === 'INSTANT' ? 'Start Instant Live Meeting' : 'Schedule Meeting'} maxWidth="max-w-2xl">
        <form onSubmit={handleCreate} className="space-y-4 text-xs">
          <Input label="Meeting Title *" required value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} />
          <div className="grid grid-cols-2 gap-3">
            <Select label="Meeting Mode" value={form.meeting_type} onChange={(e) => setForm({ ...form, meeting_type: e.target.value })}>
              <option value="INSTANT">Instant Live Meeting</option>
              <option value="ONLINE">Scheduled Online</option>
              <option value="OFFLINE">Offline</option>
              <option value="HYBRID">Hybrid</option>
            </Select>
            <Input label="Duration (minutes)" type="number" min={10} value={form.duration_minutes} onChange={(e) => setForm({ ...form, duration_minutes: e.target.value })} />
          </div>

          {isAdmin && (
            <div className="p-3 rounded-xl bg-slate-50 border space-y-2">
              <label className="block font-bold text-slate-700">Invite Managers (leave empty to invite all active Managers)</label>
              {selectedMgrs.length > 0 && (
                <div className="flex flex-wrap gap-1.5 pb-1">
                  {selectedMgrs.map((m) => (
                    <span key={m.id} className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-brand-50 text-brand-700 border border-brand-200 font-semibold">
                      {m.full_name}
                      <button type="button" onClick={() => toggleManager(m)}><X className="w-3 h-3" /></button>
                    </span>
                  ))}
                </div>
              )}
              <div className="relative">
                <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-2.5" />
                <input
                  value={mgrQuery}
                  onChange={(e) => setMgrQuery(e.target.value)}
                  placeholder="Search Manager by name, email, or department..."
                  className="w-full pl-8 pr-3 py-2 rounded-xl border border-slate-300 bg-white"
                />
              </div>
              <div className="max-h-36 overflow-y-auto divide-y bg-white border rounded-xl">
                {mgrResults.map((m) => {
                  const picked = selectedMgrs.some((x) => x.id === m.id);
                  return (
                    <button key={m.id} type="button" onClick={() => toggleManager(m)} className={`w-full text-left px-3 py-2 flex items-center justify-between hover:bg-brand-50 ${picked ? 'bg-brand-50/70' : ''}`}>
                      <div className="flex items-center gap-2.5">
                        {m.avatar_url ? (
                          <img src={m.avatar_url} alt={m.full_name} className="w-7 h-7 rounded-full object-cover border" />
                        ) : (
                          <div className="w-7 h-7 rounded-full bg-brand-100 text-brand-700 font-bold flex items-center justify-center">{m.full_name[0]}</div>
                        )}
                        <div>
                          <p className="font-bold text-slate-900">{m.full_name}</p>
                          <p className="text-[11px] text-slate-500">{m.department_name} • {m.designation}</p>
                        </div>
                      </div>
                      <Badge variant={picked ? 'success' : 'default'}>{picked ? 'SELECTED' : 'INVITE'}</Badge>
                    </button>
                  );
                })}
                {mgrResults.length === 0 && <p className="p-3 text-center text-slate-400">No matching Managers found.</p>}
              </div>
            </div>
          )}

          {form.meeting_type !== 'INSTANT' && (
            <div className="grid grid-cols-2 gap-3">
              <Input label="Date & Start Time *" type="datetime-local" required value={form.scheduled_at} onChange={(e) => setForm({ ...form, scheduled_at: e.target.value })} />
              <Select label="Team (optional)" value={form.team_id} onChange={(e) => setForm({ ...form, team_id: e.target.value })}>
                <option value="">All / General</option>
                {teams.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
              </Select>
            </div>
          )}
          <Textarea label="Agenda / Description" value={form.agenda} onChange={(e) => setForm({ ...form, agenda: e.target.value })} />
          <div className="flex justify-end gap-2">
            <Button type="button" variant="secondary" onClick={() => setOpen(false)}>Cancel</Button>
            <Button type="submit">{form.meeting_type === 'INSTANT' ? 'Start Meeting Now' : 'Schedule Meeting'}</Button>
          </div>
        </form>
      </Modal>

      {liveMeeting && (
        <LiveMeetingRoom
          meeting={liveMeeting}
          isAdmin={isAdmin}
          onClose={() => { setLiveMeeting(null); load(); }}
        />
      )}
    </div>
  );
}
