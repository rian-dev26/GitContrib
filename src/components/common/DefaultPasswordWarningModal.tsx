import { useState, useEffect } from 'react';
import { useNavigate, useLocation } from 'react-router-dom';
import { ShieldAlert, KeyRound, X } from 'lucide-react';
import { useAuth } from '../../contexts/AuthContext';

export function DefaultPasswordWarningModal() {
  const { user, isAuthenticated } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [temporarilyHidden, setTemporarilyHidden] = useState(false);

  // Muncul kembali setiap kali login atau pindah halaman (mis. kembali ke Dashboard)
  // selama kata sandi masih default (needsPasswordChange === true)
  useEffect(() => {
    if (!isAuthenticated || !user?.needsPasswordChange) {
      setTemporarilyHidden(false);
      return;
    }
    setTemporarilyHidden(false);
  }, [isAuthenticated, user?.id, user?.needsPasswordChange, location.pathname]);

  const shouldShow =
    isAuthenticated &&
    Boolean(user?.needsPasswordChange) &&
    location.pathname !== '/settings' &&
    !temporarilyHidden;

  if (!shouldShow || !user) return null;

  const handleDismiss = () => {
    setTemporarilyHidden(true);
  };

  const handleGoToSettings = () => {
    setTemporarilyHidden(true);
    navigate('/settings');
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/70 backdrop-blur-sm animate-fadeIn"
      role="dialog"
      aria-modal="true"
      aria-labelledby="default-pw-title"
    >
      <div className="w-full max-w-md rounded-2xl bg-white border border-slate-200 shadow-2xl p-6 text-slate-900 space-y-4">
        <div className="flex items-start justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-amber-100 border border-amber-200 flex items-center justify-center text-amber-600 shrink-0">
              <ShieldAlert className="w-5 h-5" />
            </div>
            <div>
              <h3 id="default-pw-title" className="text-sm font-bold text-slate-900">
                Peringatan Keamanan Akun
              </h3>
              <p className="text-xs text-amber-600 font-semibold">
                Kata sandi Anda masih menggunakan default
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={handleDismiss}
            className="text-slate-400 hover:text-slate-700 hover:bg-slate-100 transition-colors p-1 rounded-lg"
            aria-label="Tutup peringatan"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="text-xs text-slate-600 leading-relaxed space-y-2.5 bg-amber-50/80 border border-amber-200 rounded-xl p-3.5">
          <p>
            Anda masuk menggunakan akun <strong className="text-slate-900">{user.email}</strong>.
            Saat ini kata sandi akun Anda masih disetel default sama dengan alamat email Anda.
          </p>
          <p className="text-amber-800 font-medium">
            Demi keamanan, segera ubah kata sandi Anda melalui halaman <strong>Pengaturan → Keamanan Akun</strong>.
          </p>
        </div>

        <div className="flex items-center justify-end gap-2.5 pt-1">
          <button
            type="button"
            onClick={handleDismiss}
            className="px-4 py-2 rounded-xl text-xs font-medium text-slate-600 hover:text-slate-900 hover:bg-slate-100 transition-colors"
          >
            Nanti Saja
          </button>
          <button
            type="button"
            onClick={handleGoToSettings}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl text-xs font-semibold bg-amber-500 hover:bg-amber-600 text-white shadow-sm transition-colors"
          >
            <KeyRound className="w-3.5 h-3.5" />
            Ubah Password Sekarang
          </button>
        </div>
      </div>
    </div>
  );
}
