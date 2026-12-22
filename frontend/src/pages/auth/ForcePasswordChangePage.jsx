import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { ShieldAlert, Lock, Eye, EyeOff } from 'lucide-react';
import api from '../../api/client';
import { useAuth } from '../../context/AuthContext';
import { useToast } from '../../context/ToastContext';
import { Button } from '../../components/ui';
import BrandLogo from '../../components/ui/BrandLogo';

export default function ForcePasswordChangePage() {
  const { user, refreshUser, logout } = useAuth();
  const toast = useToast();
  const navigate = useNavigate();
  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [showPwd, setShowPwd] = useState(false);
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    if (newPassword.length < 8) {
      setError('New password must be at least 8 characters long.');
      return;
    }
    if (newPassword !== confirmPassword) {
      setError('New passwords do not match.');
      return;
    }
    if (newPassword === currentPassword) {
      setError('Please choose a different password than your temporary password.');
      return;
    }
    setSaving(true);
    try {
      await api.post('/api/auth/change-password', {
        current_password: currentPassword,
        new_password: newPassword,
      });
      await refreshUser();
      toast.success('Password updated! Temporary password has been invalidated.');
      navigate(user?.role === 'ADMIN' ? '/admin/dashboard' : '/manager/dashboard', { replace: true });
    } catch (err) {
      setError(err.friendlyMessage || 'Failed to update password.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center bg-slate-50 p-6">
      <div className="w-full max-w-md space-y-6">
        <div className="text-center"><BrandLogo variant="light" size="lg" /></div>
        <div className="bg-white rounded-2xl border border-amber-200 shadow-sm p-6 sm:p-8 space-y-5">
          <div className="flex items-start gap-3 rounded-xl bg-amber-50 border border-amber-200 p-3.5 text-xs text-amber-900">
            <ShieldAlert className="w-5 h-5 text-amber-600 shrink-0 mt-0.5" />
            <div>
              <p className="font-bold">Mandatory Password Change</p>
              <p className="mt-0.5">You signed in with a temporary password. You must set a new secure password before accessing the portal.</p>
            </div>
          </div>

          {error && <div className="rounded-xl bg-rose-50 border border-rose-200 p-3 text-xs text-rose-700 font-medium">{error}</div>}

          <form onSubmit={handleSubmit} className="space-y-4">
            <label className="block space-y-1">
              <span className="text-xs font-semibold text-slate-700">Temporary Password</span>
              <div className="relative">
                <input type={showPwd ? 'text' : 'password'} required value={currentPassword} onChange={(e) => setCurrentPassword(e.target.value)} className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 pr-10 text-sm" />
                <button type="button" onClick={() => setShowPwd((v) => !v)} className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-700">
                  {showPwd ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                </button>
              </div>
            </label>
            <label className="block space-y-1">
              <span className="text-xs font-semibold text-slate-700">New Password (min 8 chars)</span>
              <div className="relative">
                <Lock className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
                <input type={showPwd ? 'text' : 'password'} required minLength={8} value={newPassword} onChange={(e) => setNewPassword(e.target.value)} className="w-full rounded-xl border border-slate-300 pl-10 pr-3.5 py-2.5 text-sm" />
              </div>
            </label>
            <label className="block space-y-1">
              <span className="text-xs font-semibold text-slate-700">Confirm New Password</span>
              <input type={showPwd ? 'text' : 'password'} required value={confirmPassword} onChange={(e) => setConfirmPassword(e.target.value)} className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm" />
            </label>
            <Button type="submit" disabled={saving} className="w-full py-2.5">{saving ? 'Updating…' : 'Set New Password & Continue'}</Button>
          </form>
          <button onClick={() => { logout(); navigate('/login'); }} className="w-full text-xs text-slate-500 hover:text-slate-800 font-medium">
            Sign out
          </button>
        </div>
      </div>
    </div>
  );
}
