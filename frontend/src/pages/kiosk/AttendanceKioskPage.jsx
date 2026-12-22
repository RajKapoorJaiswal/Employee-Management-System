import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { MapPin, Clock, CheckCircle2, AlertTriangle, LogIn, LogOut, ArrowLeft, Building2 } from 'lucide-react';
import api from '../../api/client';
import { Button } from '../../components/ui';
import { formatDateTimeIST } from '../../utils/format';

export default function AttendanceKioskPage() {
  const [status, setStatus] = useState(null);
  const [employeeId, setEmployeeId] = useState('');
  const [pin, setPin] = useState('');
  const [coords, setCoords] = useState(null);
  const [gpsError, setGpsError] = useState('');
  const [locating, setLocating] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [result, setResult] = useState(null);

  useEffect(() => {
    api.get('/api/attendance/kiosk/status').then((r) => setStatus(r.data)).catch(() => {});
  }, []);

  const captureGps = () => {
    setGpsError('');
    setResult(null);
    if (!navigator.geolocation) {
      setGpsError('Geolocation is not supported by this browser.');
      return;
    }
    setLocating(true);
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setCoords({
          latitude: pos.coords.latitude,
          longitude: pos.coords.longitude,
          accuracy_meters: pos.coords.accuracy,
        });
        setLocating(false);
      },
      (err) => {
        setGpsError(err.message || 'Location permission denied. GPS verification is required.');
        setLocating(false);
      },
      { enableHighAccuracy: true, timeout: 15000, maximumAge: 0 }
    );
  };

  const submitAction = async (type) => {
    setResult(null);
    if (!employeeId.trim() || !pin.trim()) {
      setResult({ ok: false, message: 'Enter both your Employee ID and Attendance PIN.' });
      return;
    }
    setSubmitting(true);
    try {
      const endpoint = type === 'in' ? '/api/attendance/kiosk/check-in' : '/api/attendance/kiosk/check-out';
      const { data } = await api.post(endpoint, {
        employee_id: employeeId.trim().toUpperCase(),
        pin: pin.trim(),
        latitude: coords?.latitude ?? null,
        longitude: coords?.longitude ?? null,
        accuracy_meters: coords?.accuracy_meters ?? null,
      });
      setResult({ ok: true, message: data.message, details: data });
      setPin('');
    } catch (err) {
      setResult({ ok: false, message: err.friendlyMessage || 'Attendance action rejected.' });
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen bg-navy-900 flex flex-col items-center justify-center p-4 sm:p-6">
      <div className="w-full max-w-md space-y-5">
        <div className="text-center space-y-2 text-white">
          <div className="w-12 h-12 rounded-2xl bg-brand-600 flex items-center justify-center mx-auto shadow-lg">
            <Building2 className="w-6 h-6" />
          </div>
          <h1 className="text-2xl font-bold tracking-tight">Attendance Kiosk</h1>
          <p className="text-xs text-blue-200">Rajevo Private Limited • Bengaluru, India</p>
        </div>

        <div className="bg-white rounded-2xl shadow-2xl p-6 space-y-5">
          {status && (
            <div className="rounded-xl bg-slate-50 border border-slate-200 p-3.5 text-xs space-y-1">
              <p className="font-semibold text-slate-800 flex items-center gap-1.5">
                <MapPin className="w-3.5 h-3.5 text-brand-600" />
                {status.geofence_enabled ? `Geofence Active (${status.radius_meters}m radius)` : 'Geofence Disabled by Admin'}
              </p>
              <p className="text-slate-500">{status.office_address}</p>
              {status.geofence_enabled && !status.coordinates_configured && (
                <p className="text-amber-700 font-medium pt-1">
                  Note: Office GPS coordinates await Admin verification in Office Location Settings.
                </p>
              )}
            </div>
          )}

          <div className="space-y-3">
            <label className="block space-y-1">
              <span className="text-xs font-semibold text-slate-700">Employee ID</span>
              <input
                value={employeeId}
                onChange={(e) => setEmployeeId(e.target.value)}
                placeholder="e.g. RJ-EMP-1001"
                className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm uppercase focus:border-brand-600 focus:outline-none focus:ring-2 focus:ring-brand-500/20"
              />
            </label>
            <label className="block space-y-1">
              <span className="text-xs font-semibold text-slate-700">Attendance PIN</span>
              <input
                type="password"
                inputMode="numeric"
                value={pin}
                onChange={(e) => setPin(e.target.value)}
                placeholder="Enter your PIN"
                className="w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm focus:border-brand-600 focus:outline-none focus:ring-2 focus:ring-brand-500/20"
              />
            </label>
          </div>

          <div className="rounded-xl border border-slate-200 p-3.5 space-y-2.5">
            <div className="flex items-center justify-between gap-2">
              <span className="text-xs font-semibold text-slate-700 flex items-center gap-1.5">
                <Clock className="w-3.5 h-3.5 text-slate-500" />
                Browser GPS Verification
              </span>
              <Button type="button" size="sm" variant="secondary" onClick={captureGps} disabled={locating}>
                {locating ? 'Locating…' : coords ? 'Refresh GPS' : 'Capture GPS'}
              </Button>
            </div>
            {coords && (
              <p className="text-[11px] text-emerald-700 bg-emerald-50 border border-emerald-200 rounded-lg px-2.5 py-1.5 font-medium">
                GPS ready • Accuracy: ±{Math.round(coords.accuracy_meters)}m
              </p>
            )}
            {gpsError && (
              <p className="text-[11px] text-rose-700 bg-rose-50 border border-rose-200 rounded-lg px-2.5 py-1.5 font-medium">
                {gpsError}
              </p>
            )}
          </div>

          <div className="grid grid-cols-2 gap-3">
            <Button type="button" onClick={() => submitAction('in')} disabled={submitting}>
              <LogIn className="w-4 h-4" />
              Check In
            </Button>
            <Button type="button" variant="navy" onClick={() => submitAction('out')} disabled={submitting}>
              <LogOut className="w-4 h-4" />
              Check Out
            </Button>
          </div>

          {result && (
            <div
              className={`rounded-xl border p-3.5 text-xs space-y-1 ${
                result.ok ? 'bg-emerald-50 border-emerald-200 text-emerald-800' : 'bg-rose-50 border-rose-200 text-rose-800'
              }`}
            >
              <p className="font-semibold flex items-center gap-1.5">
                {result.ok ? <CheckCircle2 className="w-4 h-4" /> : <AlertTriangle className="w-4 h-4" />}
                {result.message}
              </p>
              {result.details?.check_in_at && <p>Time: {formatDateTimeIST(result.details.check_in_at)}</p>}
              {result.details?.check_out_at && <p>Time: {formatDateTimeIST(result.details.check_out_at)}</p>}
              {result.details?.distance_meters != null && <p>Distance from office: {Math.round(result.details.distance_meters)}m</p>}
              {result.details?.working_hours != null && <p>Working hours: {result.details.working_hours}h</p>}
            </div>
          )}

          <p className="text-[11px] text-slate-400 text-center">
            This kiosk is strictly limited to attendance check-in/check-out. Salary, leave, documents and profile data are never exposed here.
          </p>
        </div>

        <div className="text-center">
          <Link to="/login" className="inline-flex items-center gap-1.5 text-xs text-blue-300 hover:text-white font-medium">
            <ArrowLeft className="w-3.5 h-3.5" />
            Back to Admin / Manager Login
          </Link>
        </div>
      </div>
    </div>
  );
}
