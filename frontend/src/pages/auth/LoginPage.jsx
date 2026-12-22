import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Eye, EyeOff, Lock, Mail, ShieldCheck, Loader2, CheckCircle2, Sparkles } from 'lucide-react';
import { useAuth } from '../../context/AuthContext';
import BrandLogo from '../../components/ui/BrandLogo';

export default function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [rememberMe, setRememberMe] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    if (!email.trim() || !password) {
      setError('Please enter both your email address and password.');
      return;
    }
    setSubmitting(true);
    try {
      const data = await login(email.trim(), password, rememberMe);
      const fallback = data.user.role === 'ADMIN' ? '/admin/dashboard' : '/manager/dashboard';
      navigate(data.redirect_to || fallback);
    } catch (err) {
      setError(err.friendlyMessage || 'Unable to sign in. Please verify your credentials.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen w-full relative overflow-hidden bg-gradient-to-br from-[#050B16] via-[#0B162C] to-[#0D2137] text-white flex flex-col lg:flex-row">
      {/* Subtle Blue & Teal Ambient Glows */}
      <div className="pointer-events-none fixed -top-32 -left-32 w-[420px] h-[420px] rounded-full bg-blue-600/20 blur-[120px]" />
      <div className="pointer-events-none fixed -bottom-32 -right-32 w-[420px] h-[420px] rounded-full bg-teal-500/15 blur-[120px]" />

      {/* Left Branding & Workplace Photography Panel */}
      <div className="relative lg:w-[50%] flex flex-col justify-between p-8 sm:p-12 lg:p-16 overflow-hidden min-h-[260px] lg:min-h-screen border-b lg:border-b-0 lg:border-r border-white/10">
        <img
          src="/login-office.jpg"
          alt="Rajevo Private Limited engineering team collaborating"
          className="absolute inset-0 w-full h-full object-cover object-center opacity-30 mix-blend-luminosity"
        />
        <div className="absolute inset-0 bg-gradient-to-tr from-[#050B16]/95 via-[#0B162C]/80 to-teal-900/40" />

        <div className="relative z-10 flex items-center justify-between gap-3">
          <BrandLogo variant="dark" size="lg" />
        </div>

        <div className="relative z-10 my-8 lg:my-0 max-w-lg space-y-5">
          <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-teal-500/15 border border-teal-400/25 text-[11px] font-semibold text-teal-200 tracking-wide uppercase">
            <Sparkles className="w-3.5 h-3.5" />
            Enterprise SaaS Platform
          </div>
          <h1 className="text-3xl sm:text-4xl lg:text-[42px] font-extrabold leading-[1.15] tracking-tight text-white">
            Workforce clarity for modern teams.
          </h1>
          <p className="text-sm sm:text-base text-slate-300 leading-relaxed max-w-md">
            Three unified role-based workspaces for Administrators, Managers, and Employees — secure HR operations, attendance, leave, projects, and payroll.
          </p>
          <div className="hidden sm:grid grid-cols-1 gap-2.5 pt-3 text-xs text-slate-200">
            <div className="flex items-center gap-2.5">
              <CheckCircle2 className="w-4 h-4 text-teal-400 shrink-0" />
              <span>Argon2 password hashing & revocable JWT sessions</span>
            </div>
            <div className="flex items-center gap-2.5">
              <CheckCircle2 className="w-4 h-4 text-teal-400 shrink-0" />
              <span>Backend-enforced role & permission isolation</span>
            </div>
            <div className="flex items-center gap-2.5">
              <CheckCircle2 className="w-4 h-4 text-teal-400 shrink-0" />
              <span>No GPS or location prompt during sign-in</span>
            </div>
          </div>
        </div>

        <div className="relative z-10 flex flex-wrap items-center justify-between gap-3 text-xs text-slate-400 border-t border-white/10 pt-5">
          <span>© {new Date().getFullYear()} Rajevo Private Limited</span>
          <span className="inline-flex items-center gap-1.5 text-teal-300 font-medium">
            <ShieldCheck className="w-3.5 h-3.5" /> Encrypted Session
          </span>
        </div>
      </div>

      {/* Right Elevated Glass Login Panel */}
      <div className="relative z-10 flex-1 flex items-center justify-center p-6 sm:p-10 lg:p-12">
        <div className="w-full max-w-md">
          <div className="rounded-3xl bg-slate-900/70 backdrop-blur-xl border border-white/12 shadow-[0_24px_80px_-20px_rgba(0,0,0,0.65)] p-7 sm:p-9 space-y-6">
            <div className="space-y-1.5">
              <h2 className="text-2xl font-bold tracking-tight text-white">Welcome to Rajevo Private Limited</h2>
              <p className="text-sm text-slate-400">
                Sign in to Rajevo PeopleHub and access your workplace.
              </p>
            </div>

            {error && (
              <div
                role="alert"
                className="rounded-xl border border-rose-500/40 bg-rose-500/15 px-4 py-3 text-sm text-rose-200 font-medium"
              >
                {error}
              </div>
            )}

            <form onSubmit={handleSubmit} className="space-y-4">
              <label className="block space-y-1.5">
                <span className="text-xs font-semibold text-slate-300">Work Email</span>
                <div className="relative">
                  <Mail className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
                  <input
                    type="email"
                    autoComplete="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="name@company.com"
                    required
                    className="w-full rounded-xl border border-white/15 bg-slate-950/60 pl-10 pr-3.5 py-3 text-sm text-white placeholder:text-slate-500 focus:border-teal-400 focus:outline-none focus:ring-2 focus:ring-teal-400/25 transition"
                  />
                </div>
              </label>

              <label className="block space-y-1.5">
                <span className="text-xs font-semibold text-slate-300">Password</span>
                <div className="relative">
                  <Lock className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
                  <input
                    type={showPassword ? 'text' : 'password'}
                    autoComplete="current-password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="Enter your password"
                    required
                    className="w-full rounded-xl border border-white/15 bg-slate-950/60 pl-10 pr-11 py-3 text-sm text-white placeholder:text-slate-500 focus:border-teal-400 focus:outline-none focus:ring-2 focus:ring-teal-400/25 transition"
                  />
                  <button
                    type="button"
                    onClick={() => setShowPassword((v) => !v)}
                    className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-white transition p-1"
                    aria-label={showPassword ? 'Hide password' : 'Show password'}
                  >
                    {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                  </button>
                </div>
              </label>

              <div className="flex items-center justify-between pt-1 text-xs">
                <label className="inline-flex items-center gap-2 text-slate-300 cursor-pointer select-none">
                  <input
                    type="checkbox"
                    checked={rememberMe}
                    onChange={(e) => setRememberMe(e.target.checked)}
                    className="rounded border-white/20 bg-slate-950/60 text-teal-500 focus:ring-teal-400/30"
                  />
                  Remember me
                </label>
                <Link to="/forgot-password" className="font-semibold text-teal-300 hover:text-teal-200 transition">
                  Forgot Password?
                </Link>
              </div>

              <button
                type="submit"
                disabled={submitting}
                className="w-full inline-flex items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-blue-600 to-teal-500 hover:from-blue-500 hover:to-teal-400 text-white font-semibold text-sm py-3 mt-2 shadow-lg shadow-blue-900/40 transition disabled:opacity-60 disabled:cursor-not-allowed"
              >
                {submitting ? (
                  <>
                    <Loader2 className="w-4 h-4 animate-spin" />
                    Signing in…
                  </>
                ) : (
                  'Sign In'
                )}
              </button>
            </form>

            <p className="text-center text-[11px] text-slate-400 pt-1">
              Access is restricted to authorized Admin, Manager, and Employee accounts.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
