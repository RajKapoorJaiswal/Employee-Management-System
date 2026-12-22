import { useCallback, useEffect, useState } from 'react';
import { Plus, GraduationCap, Megaphone, BookOpen } from 'lucide-react';
import api from '../../api/client';
import { useAuth } from '../../context/AuthContext';
import { useToast } from '../../context/ToastContext';
import { Badge, Button, Card, Input, LoadingRows, Modal, PageHeader, Select, Textarea } from '../../components/ui';
import { formatDateIST } from '../../utils/format';

export default function EngagementPage({ defaultTab = 'training' }) {
  const { user, hasPermission } = useAuth();
  const toast = useToast();
  const isAdmin = user?.role === 'ADMIN';
  const [tab, setTab] = useState(defaultTab);
  const [training, setTraining] = useState([]);
  const [announcements, setAnnouncements] = useState([]);
  const [knowledge, setKnowledge] = useState([]);
  const [loading, setLoading] = useState(true);
  const [annOpen, setAnnOpen] = useState(false);
  const [annForm, setAnnForm] = useState({ title: '', description: '', category: 'COMPANY', publish_date: new Date().toISOString().slice(0, 10) });

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [trRes, anRes, kRes] = await Promise.all([
        api.get('/api/engagement/training'),
        api.get('/api/engagement/announcements'),
        api.get('/api/engagement/knowledge'),
      ]);
      setTraining(trRes.data);
      setAnnouncements(anRes.data);
      setKnowledge(kRes.data);
    } catch (e) { toast.error(e.friendlyMessage); }
    finally { setLoading(false); }
  }, [toast]);

  useEffect(() => { load(); }, [load]);

  const handleCreateAnn = async (e) => {
    e.preventDefault();
    try {
      await api.post('/api/engagement/announcements', annForm);
      toast.success('Announcement published');
      setAnnOpen(false);
      setAnnForm({ title: '', description: '', category: 'COMPANY', publish_date: new Date().toISOString().slice(0, 10) });
      load();
    } catch (err) { toast.error(err.friendlyMessage); }
  };

  return (
    <div className="space-y-5">
      <PageHeader
        title="Training, Announcements & Knowledge"
        subtitle="Skill development plans, company updates, and policy handbook"
        actions={(isAdmin || hasPermission('announcements.publish')) && (
          <Button onClick={() => setAnnOpen(true)}><Plus className="w-4 h-4" /> Publish Announcement</Button>
        )}
      />

      <div className="flex flex-wrap gap-2">
        {[['training', 'Training Programs', GraduationCap], ['announcements', 'Announcements', Megaphone], ['knowledge', 'Knowledge Base', BookOpen]].map(([id, label, Icon]) => (
          <button key={id} onClick={() => setTab(id)} className={`inline-flex items-center gap-2 px-4 py-2 rounded-xl text-sm font-semibold border transition ${tab === id ? 'bg-brand-600 text-white border-brand-600' : 'bg-white text-slate-600 border-slate-200'}`}>
            <Icon className="w-4 h-4" /> {label}
          </button>
        ))}
      </div>

      {loading ? <Card><LoadingRows /></Card> : tab === 'training' ? (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {training.map((t) => (
            <Card key={t.id} className="p-5 space-y-2">
              <div className="flex justify-between items-start gap-2">
                <h3 className="text-sm font-bold text-slate-900">{t.title}</h3>
                <Badge>{t.status}</Badge>
              </div>
              <p className="text-xs text-slate-600">{t.description}</p>
              <p className="text-xs text-slate-500">Trainer: <b>{t.trainer_name || 'TBD'}</b> • {t.enrolled_count} enrolled</p>
              <p className="text-[11px] text-slate-400">Starts: {formatDateIST(t.start_date)}</p>
            </Card>
          ))}
        </div>
      ) : tab === 'announcements' ? (
        <div className="space-y-3">
          {announcements.map((a) => (
            <Card key={a.id} className="p-5 space-y-1.5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="text-sm font-bold text-slate-900">{a.title}</h3>
                <div className="flex items-center gap-2">
                  <Badge variant="info">{a.category}</Badge>
                  <span className="text-xs text-slate-400">{formatDateIST(a.publish_date)}</span>
                </div>
              </div>
              <p className="text-xs text-slate-600 leading-relaxed">{a.description}</p>
            </Card>
          ))}
        </div>
      ) : (
        <div className="space-y-3">
          {knowledge.map((k) => (
            <Card key={k.id} className="p-5 space-y-2">
              <div className="flex justify-between"><h3 className="text-sm font-bold">{k.title}</h3><Badge variant="info">{k.category}</Badge></div>
              <p className="text-xs text-slate-600 leading-relaxed">{k.content}</p>
            </Card>
          ))}
        </div>
      )}

      <Modal open={annOpen} onClose={() => setAnnOpen(false)} title="Publish Announcement">
        <form onSubmit={handleCreateAnn} className="space-y-4">
          <Input label="Title *" required value={annForm.title} onChange={(e) => setAnnForm({ ...annForm, title: e.target.value })} />
          <Select label="Category" value={annForm.category} onChange={(e) => setAnnForm({ ...annForm, category: e.target.value })}>
            <option value="COMPANY">Company</option><option value="DEPARTMENT">Department</option><option value="TEAM">Team</option>
            <option value="TRAINING">Training</option><option value="HOLIDAY">Holiday</option><option value="POLICY">Policy</option>
          </Select>
          <Input label="Publish Date" type="date" required value={annForm.publish_date} onChange={(e) => setAnnForm({ ...annForm, publish_date: e.target.value })} />
          <Textarea label="Description *" required value={annForm.description} onChange={(e) => setAnnForm({ ...annForm, description: e.target.value })} />
          <div className="flex justify-end gap-2">
            <Button type="button" variant="secondary" onClick={() => setAnnOpen(false)}>Cancel</Button>
            <Button type="submit">Publish</Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
