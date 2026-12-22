import { useEffect, useState } from 'react';
import { Building2, Mail, MapPin, Pencil, Phone, Shield, UsersRound } from 'lucide-react';
import api from '../../api/client';
import { useAuth } from '../../context/AuthContext';
import { useToast } from '../../context/ToastContext';
import { Badge, Button, Card, Input, Modal, PageHeader, Select, Textarea } from '../../components/ui';
import { formatDateIST, formatDateTimeIST } from '../../utils/format';

const show = (val) => (val !== null && val !== undefined && String(val).trim() !== '' ? val : 'Not provided');

export default function ProfilePage() {
  const { user, refreshUser } = useAuth();
  const toast = useToast();
  const [profile, setProfile] = useState(null);
  const [editOpen, setEditOpen] = useState(false);
  const [saving, setSaving] = useState(false);
  const [form, setForm] = useState({});
  const [pwd, setPwd] = useState({ current_password: '', new_password: '' });
  const [history, setHistory] = useState([]);

  const loadProfile = async () => {
    try {
      const [pRes, hRes] = await Promise.all([
        api.get('/api/auth/profile-full'),
        api.get('/api/auth/login-history'),
      ]);
      setProfile(pRes.data);
      setHistory(hRes.data || []);
    } catch (err) {
      toast.error(err.friendlyMessage);
    }
  };

  useEffect(() => { loadProfile(); }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const openEditModal = () => {
    const p = profile || user || {};
    setForm({
      full_name: p.full_name || '',
      email: p.email || '',
      personal_email: p.personal_email || '',
      phone: p.phone || '',
      alt_phone: p.alt_phone || '',
      date_of_birth: p.date_of_birth || '',
      gender: p.gender || '',
      marital_status: p.marital_status || '',
      nationality: p.nationality || '',
      address: p.address || '',
      city: p.city || '',
      state: p.state || '',
      country: p.country || '',
      designation: p.designation || '',
      education: p.education || '',
      qualifications: p.qualifications || '',
      skills: p.skills || '',
      certifications: p.certifications || '',
      experience: p.previous_experience || '',
      bio: p.bio || '',
      emergency_contact_name: p.emergency_contact_name || '',
      emergency_contact_phone: p.emergency_contact_phone || '',
    });
    setEditOpen(true);
  };

  const handleSaveProfile = async (e) => {
    e.preventDefault();
    setSaving(true);
    try {
      const payload = { ...form };
      if (!payload.date_of_birth) payload.date_of_birth = null;
      if ((profile?.role || user?.role) !== 'ADMIN') {
        delete payload.email;
        delete payload.designation;
      }
      const { data } = await api.put('/api/auth/me', payload);
      setProfile(data);
      await refreshUser();
      setEditOpen(false);
      toast.success('Profile updated successfully');
    } catch (err) {
      toast.error(err.friendlyMessage);
    } finally {
      setSaving(false);
    }
  };

  const handleAvatarUpload = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const fd = new FormData();
    fd.append('file', file);
    try {
      await api.post('/api/auth/me/avatar', fd, { headers: { 'Content-Type': 'multipart/form-data' } });
      await refreshUser();
      await loadProfile();
      toast.success('Profile photo updated');
    } catch (err) { toast.error(err.friendlyMessage); }
  };

  const changePassword = async (e) => {
    e.preventDefault();
    try {
      await api.post('/api/auth/change-password', pwd);
      toast.success('Password changed successfully');
      setPwd({ current_password: '', new_password: '' });
    } catch (err) { toast.error(err.friendlyMessage); }
  };

  const isAdmin = (profile?.role || user?.role) === 'ADMIN';
  const locText = [profile?.city, profile?.state, profile?.country].filter(Boolean).join(', ')
    || profile?.office_location
    || 'Bengaluru, Karnataka, India';

  return (
    <div className="space-y-5">
      <PageHeader
        title="My Profile & Security"
        subtitle={`${profile?.email || user?.email} • ${user?.role} Portal • Rajevo Private Limited`}
        actions={
          <Button onClick={openEditModal}>
            <Pencil className="w-4 h-4" /> Edit Profile
          </Button>
        }
      />

      {/* Profile Overview Card */}
      <Card className="p-6">
        <div className="flex flex-wrap items-center gap-5">
          {profile?.avatar_url || user?.avatar_url ? (
            <img src={profile?.avatar_url || user?.avatar_url} alt={user?.full_name} className="w-20 h-20 rounded-full object-cover border-2 border-slate-200" />
          ) : (
            <div className="w-20 h-20 rounded-full bg-brand-50 text-brand-700 flex items-center justify-center text-2xl font-bold border-2 border-brand-100">
              {(profile?.full_name || user?.full_name || 'U')[0]}
            </div>
          )}
          <div className="flex-1 min-w-[220px] space-y-1">
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-xl font-bold text-slate-900">{profile?.full_name || user?.full_name}</h2>
              <Badge variant={isAdmin ? 'info' : 'success'}>{profile?.role || user?.role}</Badge>
              <Badge>{profile?.employment_status || 'ACTIVE'}</Badge>
            </div>
            <p className="text-sm text-slate-600">{show(profile?.designation)} {profile?.employee_code ? `• ${profile.employee_code}` : ''}</p>
            <div className="flex flex-wrap gap-x-5 gap-y-1 text-xs text-slate-500 pt-1">
              <span className="inline-flex items-center gap-1"><Mail className="w-3.5 h-3.5" /> Official: <b className="text-slate-700">{profile?.email || user?.email}</b></span>
              <span className="inline-flex items-center gap-1"><Phone className="w-3.5 h-3.5" /> Phone: <b className="text-slate-700">{show(profile?.phone)}</b></span>
              <span className="inline-flex items-center gap-1"><Phone className="w-3.5 h-3.5" /> Alt: <b className="text-slate-700">{show(profile?.alt_phone)}</b></span>
              <span className="inline-flex items-center gap-1"><Building2 className="w-3.5 h-3.5" /> {show(profile?.department_name)}</span>
              <span className="inline-flex items-center gap-1"><MapPin className="w-3.5 h-3.5" /> {locText}</span>
            </div>
          </div>
          <label className="cursor-pointer inline-flex items-center px-3.5 py-2 rounded-xl border border-slate-300 text-xs font-semibold text-slate-700 hover:bg-slate-50">
            Change Photo
            <input type="file" accept="image/png,image/jpeg,image/webp" onChange={handleAvatarUpload} className="hidden" />
          </label>
        </div>

        {isAdmin && profile?.admin_stats && (
          <div className="grid grid-cols-2 sm:grid-cols-5 gap-3 mt-5 pt-5 border-t border-slate-100 text-center text-xs">
            <div className="p-3 rounded-xl bg-slate-50"><b className="block text-base text-slate-900">{profile.admin_stats.total_employees}</b><span className="text-slate-500">Total Employees</span></div>
            <div className="p-3 rounded-xl bg-slate-50"><b className="block text-base text-slate-900">{profile.admin_stats.active_employees}</b><span className="text-slate-500">Active Employees</span></div>
            <div className="p-3 rounded-xl bg-slate-50"><b className="block text-base text-slate-900">{profile.admin_stats.total_managers}</b><span className="text-slate-500">Active Managers</span></div>
            <div className="p-3 rounded-xl bg-slate-50"><b className="block text-base text-slate-900">{profile.admin_stats.total_departments}</b><span className="text-slate-500">Departments</span></div>
            <div className="p-3 rounded-xl bg-slate-50"><b className="block text-base text-slate-900">{profile.admin_stats.total_teams}</b><span className="text-slate-500">Teams</span></div>
          </div>
        )}
      </Card>

      {/* Complete Personal & Professional Details */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <Card className="p-6 space-y-3 text-xs">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2"><Shield className="w-4 h-4 text-brand-600" /> Personal & Professional Details</h3>
            <button onClick={openEditModal} className="text-brand-600 font-semibold hover:underline inline-flex items-center gap-1"><Pencil className="w-3 h-3" /> Edit</button>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div><span className="text-slate-400">Linked Employee ID</span><p className="font-semibold text-slate-800">{show(profile?.employee_code)}</p></div>
            <div><span className="text-slate-400">Personal Email</span><p className="font-semibold text-slate-800">{show(profile?.personal_email)}</p></div>
            <div><span className="text-slate-400">Gender</span><p className="font-semibold text-slate-800">{show(profile?.gender)}</p></div>
            <div><span className="text-slate-400">Date of Birth</span><p className="font-semibold text-slate-800">{profile?.date_of_birth ? formatDateIST(profile.date_of_birth) : 'Not provided'}</p></div>
            <div><span className="text-slate-400">Marital Status</span><p className="font-semibold text-slate-800">{show(profile?.marital_status)}</p></div>
            <div><span className="text-slate-400">Nationality</span><p className="font-semibold text-slate-800">{show(profile?.nationality)}</p></div>
            <div><span className="text-slate-400">Joining Date</span><p className="font-semibold text-slate-800">{profile?.joining_date ? formatDateIST(profile.joining_date) : 'Not provided'}</p></div>
            <div><span className="text-slate-400">Last Login</span><p className="font-semibold text-slate-800">{profile?.last_login_at ? formatDateTimeIST(profile.last_login_at) : 'Not provided'}</p></div>
            <div className="col-span-2"><span className="text-slate-400">Address</span><p className="font-semibold text-slate-800">{show(profile?.address)}</p></div>
            <div><span className="text-slate-400">Emergency Contact</span><p className="font-semibold text-slate-800">{show(profile?.emergency_contact_name)}</p></div>
            <div><span className="text-slate-400">Emergency Phone</span><p className="font-semibold text-slate-800">{show(profile?.emergency_contact_phone)}</p></div>
            <div className="col-span-2"><span className="text-slate-400">Education</span><p className="font-semibold text-slate-800">{show(profile?.education)}</p></div>
            <div className="col-span-2"><span className="text-slate-400">Qualifications</span><p className="font-semibold text-slate-800">{show(profile?.qualifications)}</p></div>
            <div className="col-span-2"><span className="text-slate-400">Experience</span><p className="font-semibold text-slate-800">{show(profile?.previous_experience)}</p></div>
            <div className="col-span-2"><span className="text-slate-400">Skills</span><p className="font-semibold text-slate-800">{show(profile?.skills)}</p></div>
            <div className="col-span-2"><span className="text-slate-400">Certifications</span><p className="font-semibold text-slate-800">{show(profile?.certifications)}</p></div>
            <div className="col-span-2"><span className="text-slate-400">Professional Biography</span><p className="font-semibold text-slate-800">{show(profile?.bio)}</p></div>
          </div>
        </Card>

        <Card className="p-6 space-y-3 text-xs">
          <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2"><UsersRound className="w-4 h-4 text-brand-600" /> {isAdmin ? 'Recent Administrative Activities' : 'Managed Teams & Responsibilities'}</h3>
          {!isAdmin && (
            <>
              <div className="p-3 rounded-xl bg-slate-50 border">
                <span className="text-slate-400">Responsibilities</span>
                <p className="font-medium text-slate-800 mt-0.5">{show(profile?.responsibilities)}</p>
              </div>
              <div className="space-y-2">
                {(profile?.managed_teams || []).map((t) => (
                  <div key={t.id} className="p-3 rounded-xl border flex justify-between items-center">
                    <div>
                      <p className="font-bold text-slate-900">{t.name} <Badge variant={t.role_type === 'PRIMARY' ? 'info' : 'default'}>{t.role_type}</Badge></p>
                      <p className="text-slate-500">{t.department_name}</p>
                    </div>
                    <Badge variant="success">{t.members_count} members</Badge>
                  </div>
                ))}
                {(!profile?.managed_teams || profile.managed_teams.length === 0) && (
                  <p className="text-slate-400 py-4 text-center">No teams currently assigned.</p>
                )}
              </div>
            </>
          )}
          <div className="divide-y divide-slate-100 max-h-72 overflow-y-auto pt-1">
            {(profile?.recent_activities || []).map((a) => (
              <div key={a.id} className="py-2 flex justify-between gap-2">
                <div><b>{a.action}</b> <span className="text-slate-500">{a.entity_type}</span>{a.details ? <span className="text-slate-400"> • {a.details}</span> : null}</div>
                <span className="text-slate-400 shrink-0">{formatDateTimeIST(a.created_at)}</span>
              </div>
            ))}
            {(!profile?.recent_activities || profile.recent_activities.length === 0) && (
              <p className="text-slate-400 py-3 text-center">No recent recorded activity.</p>
            )}
          </div>
        </Card>
      </div>

      {/* Security & Login History */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <Card className="p-6">
          <h3 className="text-sm font-bold text-slate-900 mb-4">Change Password</h3>
          <form onSubmit={changePassword} className="space-y-4">
            <Input label="Current Password" type="password" required value={pwd.current_password} onChange={(e) => setPwd({ ...pwd, current_password: e.target.value })} />
            <Input label="New Password (min 8 chars)" type="password" required minLength={8} value={pwd.new_password} onChange={(e) => setPwd({ ...pwd, new_password: e.target.value })} />
            <Button type="submit">Update Password</Button>
          </form>
        </Card>
        <Card className="p-6">
          <h3 className="text-sm font-bold text-slate-900 mb-3">Recent Login History</h3>
          <div className="divide-y divide-slate-100 text-xs max-h-60 overflow-y-auto">
            {history.map((h) => (
              <div key={h.id} className="py-2 flex justify-between gap-2">
                <div><b>{h.email_attempted}</b> • <span className="text-slate-500">{h.reason}</span></div>
                <div className="flex items-center gap-2 shrink-0">
                  <Badge variant={h.success ? 'success' : 'danger'}>{h.success ? 'SUCCESS' : 'FAILED'}</Badge>
                  <span className="text-slate-400">{formatDateTimeIST(h.created_at)}</span>
                </div>
              </div>
            ))}
          </div>
        </Card>
      </div>

      {/* Edit Profile Modal */}
      <Modal open={editOpen} onClose={() => setEditOpen(false)} title="Edit Profile" maxWidth="max-w-3xl">
        <form onSubmit={handleSaveProfile} className="space-y-4 text-xs">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <Input label="Full Name *" required value={form.full_name || ''} onChange={(e) => setForm({ ...form, full_name: e.target.value })} />
            <Input label="Designation" disabled={!isAdmin} value={form.designation || ''} onChange={(e) => setForm({ ...form, designation: e.target.value })} />
            <Input label="Official Email" type="email" disabled={!isAdmin} value={form.email || ''} onChange={(e) => setForm({ ...form, email: e.target.value })} />
            <Input label="Personal Email" type="email" value={form.personal_email || ''} onChange={(e) => setForm({ ...form, personal_email: e.target.value })} />
            <Input label="Phone Number" value={form.phone || ''} onChange={(e) => setForm({ ...form, phone: e.target.value })} />
            <Input label="Alternate Phone Number" value={form.alt_phone || ''} onChange={(e) => setForm({ ...form, alt_phone: e.target.value })} />
            <Input label="Date of Birth" type="date" value={form.date_of_birth || ''} onChange={(e) => setForm({ ...form, date_of_birth: e.target.value })} />
            <Select label="Gender" value={form.gender || ''} onChange={(e) => setForm({ ...form, gender: e.target.value })}>
              <option value="">Not specified</option>
              <option value="Male">Male</option>
              <option value="Female">Female</option>
              <option value="Other">Other</option>
              <option value="Prefer not to say">Prefer not to say</option>
            </Select>
            <Select label="Marital Status" value={form.marital_status || ''} onChange={(e) => setForm({ ...form, marital_status: e.target.value })}>
              <option value="">Not specified</option>
              <option value="Single">Single</option>
              <option value="Married">Married</option>
              <option value="Divorced">Divorced</option>
              <option value="Widowed">Widowed</option>
              <option value="Prefer not to disclose">Prefer not to disclose</option>
            </Select>
            <Input label="Nationality" value={form.nationality || ''} onChange={(e) => setForm({ ...form, nationality: e.target.value })} />
            <Input label="City" value={form.city || ''} onChange={(e) => setForm({ ...form, city: e.target.value })} />
            <Input label="State" value={form.state || ''} onChange={(e) => setForm({ ...form, state: e.target.value })} />
            <Input label="Country" value={form.country || ''} onChange={(e) => setForm({ ...form, country: e.target.value })} />
            <Input label="Emergency Contact Name" value={form.emergency_contact_name || ''} onChange={(e) => setForm({ ...form, emergency_contact_name: e.target.value })} />
            <Input label="Emergency Contact Phone" value={form.emergency_contact_phone || ''} onChange={(e) => setForm({ ...form, emergency_contact_phone: e.target.value })} />
          </div>
          <Input label="Address" value={form.address || ''} onChange={(e) => setForm({ ...form, address: e.target.value })} />
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <Input label="Education" value={form.education || ''} onChange={(e) => setForm({ ...form, education: e.target.value })} />
            <Input label="Qualifications" value={form.qualifications || ''} onChange={(e) => setForm({ ...form, qualifications: e.target.value })} />
            <Input label="Skills (comma-separated)" value={form.skills || ''} onChange={(e) => setForm({ ...form, skills: e.target.value })} />
            <Input label="Certifications" value={form.certifications || ''} onChange={(e) => setForm({ ...form, certifications: e.target.value })} />
          </div>
          <Textarea label="Work Experience" value={form.experience || ''} onChange={(e) => setForm({ ...form, experience: e.target.value })} />
          <Textarea label="Professional Biography" value={form.bio || ''} onChange={(e) => setForm({ ...form, bio: e.target.value })} />
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="secondary" onClick={() => setEditOpen(false)}>Cancel</Button>
            <Button type="submit" disabled={saving}>{saving ? 'Saving…' : 'Save Changes'}</Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
