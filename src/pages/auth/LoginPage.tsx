import { useState, useId, useEffect } from 'react';
import { useNavigate, useLocation } from 'react-router-dom';
import {
  LogIn,
  Eye,
  EyeOff,
  Mail,
  Lock,
  AlertCircle,
  Loader2,
  HelpCircle,
  X,
  Building2,
} from 'lucide-react';
import { useAuth } from '../../contexts/AuthContext';
import { cn } from '../../utils/cn';
import gitContribLogo from '../../assets/Git Contrib Logo.png';

const GOOGLE_CLIENT_ID =
  import.meta.env.VITE_GOOGLE_CLIENT_ID ||
  '317705711877-nt8oc76b799ok9qt9a6n22maupqfqfnc.apps.googleusercontent.com';

declare global {
  interface Window {
    google?: {
      accounts?: {
        oauth2?: {
          initTokenClient: (config: {
            client_id: string;
            scope: string;
            callback: (response: { access_token?: string; error?: string }) => void;
            error_callback?: (error: { type?: string; message?: string }) => void;
          }) => {
            requestAccessToken: (overrideConfig?: { prompt?: string }) => void;
          };
        };
      };
    };
  }
}

// ─── Validation ───────────────────────────────────────────────────────────────

function validateEmail(email: string): string | null {
  if (!email.trim()) return 'Email tidak boleh kosong.';
  const emailRegex = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
  if (!emailRegex.test(email.trim())) return 'Format email tidak valid.';
  return null;
}

function validatePassword(password: string): string | null {
  if (!password) return 'Kata sandi tidak boleh kosong.';
  if (password.length < 6) return 'Kata sandi minimal 6 karakter.';
  return null;
}

// ─── LoginPage ────────────────────────────────────────────────────────────────

export function LoginPage() {
  const navigate = useNavigate();
  const location = useLocation();
  const { login, loginWithGoogle, isLoading, isAuthenticated } = useAuth();
  const emailId = useId();
  const passwordId = useId();

  // Redirect jika sudah login
  useEffect(() => {
    if (isAuthenticated) {
      navigate('/dashboard', { replace: true });
    }
  }, [isAuthenticated, navigate]);

  const [email, setEmail] = useState('dosen@polibatam.ac.id');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [showForgotModal, setShowForgotModal] = useState(false);
  const [touched, setTouched] = useState({ email: false, password: false });
  const [serverError, setServerError] = useState<string | null>(null);
  const [submitted, setSubmitted] = useState(false);
  const [emailLoading, setEmailLoading] = useState(false);
  const [googleLoading, setGoogleLoading] = useState(false);

  const emailError = (touched.email || submitted) ? validateEmail(email) : null;
  const passwordError = (touched.password || submitted) ? validatePassword(password) : null;
  const isFormValid = !validateEmail(email) && !validatePassword(password);

  const from = (location.state as { from?: { pathname: string } })?.from?.pathname || '/dashboard';

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitted(true);
    setServerError(null);

    if (!isFormValid) return;

    setEmailLoading(true);
    try {
      const result = await login(email, password);
      if (result.success) {
        navigate(from, { replace: true });
      } else {
        setServerError(result.error ?? 'Login gagal. Coba lagi.');
      }
    } finally {
      setEmailLoading(false);
    }
  };

  const handleGoogleLogin = () => {
    setServerError(null);
    const oauth2 = window.google?.accounts?.oauth2;
    if (!oauth2) {
      setServerError('Layanan Google Sign-In belum termuat. Periksa koneksi internet Anda lalu coba lagi.');
      return;
    }

    setGoogleLoading(true);
    let settled = false;
    let callbackStarted = false;

    const finishLoading = () => {
      if (!settled) {
        settled = true;
        setGoogleLoading(false);
        window.removeEventListener('focus', onWindowFocus);
      }
    };

    // Safeguard: hanya reset jika popup ditutup sebelum Google mengirim callback
    const onWindowFocus = () => {
      setTimeout(() => {
        if (!settled && !callbackStarted) {
          finishLoading();
        }
      }, 2500);
    };
    window.addEventListener('focus', onWindowFocus);

    try {
      const tokenClient = oauth2.initTokenClient({
        client_id: GOOGLE_CLIENT_ID,
        scope: 'openid email profile',
        callback: async (tokenResponse) => {
          callbackStarted = true;
          try {
            if (tokenResponse.error || !tokenResponse.access_token) {
              setServerError('Autentikasi Google dibatalkan atau gagal.');
              return;
            }
            const result = await loginWithGoogle(tokenResponse.access_token);
            if (result.success) {
              navigate(from, { replace: true });
            } else {
              setServerError(result.error ?? 'Login Google gagal. Coba lagi.');
            }
          } finally {
            finishLoading();
          }
        },
        error_callback: () => {
          finishLoading();
          setServerError('Popup login Google ditutup atau diblokir browser.');
        },
      });
      tokenClient.requestAccessToken({ prompt: 'select_account' });
    } catch {
      finishLoading();
      setServerError('Gagal memulai proses login Google.');
    }
  };

  return (
    <div className="w-full flex items-center justify-center">
      {/* ── Focused Single Form Card (Transparan pas: nampak sedikit BG Polibatam) ── */}
      <div className="w-full max-w-md rounded-3xl overflow-hidden shadow-[0_25px_70px_-15px_rgba(0,0,0,0.85)] border border-white/20 bg-slate-950/60 backdrop-blur-xl p-8 sm:p-10 text-white relative animate-fadeIn">
        
        {/* Brand & Institution Header */}
        <div className="flex flex-col items-center text-center mb-6">
          <img src={gitContribLogo} alt="GitContrib" className="w-16 h-16 object-contain mb-3 drop-shadow-md" />
          <h1 className="text-xl font-extrabold tracking-wider text-white uppercase drop-shadow-sm">
            GitContrib
          </h1>
          <p className="text-xs text-slate-300 font-medium mt-0.5">
            Portal Masuk Dosen • Politeknik Negeri Batam
          </p>
        </div>

        {/* Server Error Alert */}
        {serverError && (
          <div className="p-3 mb-4 rounded-xl bg-rose-500/20 border border-rose-500/40 flex items-center gap-2.5 text-xs text-rose-300 font-medium animate-fadeIn">
            <AlertCircle className="w-4 h-4 shrink-0" />
            <span>{serverError}</span>
          </div>
        )}

        {/* Form */}
        <form onSubmit={handleSubmit} noValidate className="space-y-4">
          {/* Email / Username */}
          <div className="space-y-1.5">
            <label
              htmlFor={emailId}
              className="block text-xs font-medium text-slate-200"
            >
              Email Institusi / Akun Dosen
            </label>
            <div className="relative">
              <span className="absolute left-3.5 top-1/2 -translate-y-1/2 text-slate-400 pointer-events-none">
                <Mail className="w-4 h-4" />
              </span>
              <input
                id={emailId}
                type="email"
                autoComplete="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                onBlur={() => setTouched((p) => ({ ...p, email: true }))}
                placeholder="nama@polibatam.ac.id"
                className={cn(
                  'w-full pl-10 pr-4 py-3 rounded-xl text-sm bg-slate-900/70 border text-white placeholder:text-slate-500',
                  'focus:outline-none focus:ring-2 transition-all duration-150',
                  emailError
                    ? 'border-rose-500/60 focus:ring-rose-500/30'
                    : 'border-white/15 focus:ring-indigo-500/50 focus:border-indigo-400 focus:bg-slate-900/90'
                )}
              />
            </div>
            {emailError && (
              <p className="text-[11px] text-rose-400 font-medium pl-1">
                {emailError}
              </p>
            )}
          </div>

          {/* Password */}
          <div className="space-y-1.5">
            <div className="flex items-center justify-between">
              <label
                htmlFor={passwordId}
                className="block text-xs font-medium text-slate-200"
              >
                Kata Sandi
              </label>
              <button
                type="button"
                onClick={() => setShowForgotModal(true)}
                className="text-[11px] text-indigo-400 hover:text-indigo-300 transition-colors cursor-pointer font-medium"
              >
                Lupa kata sandi?
              </button>
            </div>
            <div className="relative">
              <span className="absolute left-3.5 top-1/2 -translate-y-1/2 text-slate-400 pointer-events-none">
                <Lock className="w-4 h-4" />
              </span>
              <input
                id={passwordId}
                type={showPassword ? 'text' : 'password'}
                autoComplete="current-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                onBlur={() => setTouched((p) => ({ ...p, password: true }))}
                placeholder="Masukkan kata sandi"
                className={cn(
                  'w-full pl-10 pr-10 py-3 rounded-xl text-sm bg-slate-900/70 border text-white placeholder:text-slate-500',
                  'focus:outline-none focus:ring-2 transition-all duration-150',
                  passwordError
                    ? 'border-rose-500/60 focus:ring-rose-500/30'
                    : 'border-white/15 focus:ring-indigo-500/50 focus:border-indigo-400 focus:bg-slate-900/90'
                )}
              />
              <button
                type="button"
                onClick={() => setShowPassword((p) => !p)}
                aria-label={showPassword ? 'Sembunyikan kata sandi' : 'Tampilkan kata sandi'}
                className="absolute right-3.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-white transition-colors"
              >
                {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
              </button>
            </div>
            {passwordError && (
              <p className="text-[11px] text-rose-400 font-medium pl-1">
                {passwordError}
              </p>
            )}
          </div>

          {/* Submit Button */}
          <button
            type="submit"
            disabled={isLoading || emailLoading || googleLoading}
            className={cn(
              'w-full flex items-center justify-center gap-2 py-3 px-5 rounded-xl text-sm font-semibold cursor-pointer',
              'bg-gradient-to-r from-indigo-600 via-indigo-500 to-blue-600 text-white shadow-lg shadow-indigo-600/30 border-t border-white/20',
              'hover:brightness-110 active:scale-[0.99] transition-all duration-150',
              'focus:outline-none focus:ring-2 focus:ring-indigo-400/50',
              'disabled:opacity-60 disabled:cursor-not-allowed disabled:active:scale-100',
              'mt-4'
            )}
          >
            {emailLoading ? (
              <>
                <Loader2 className="w-4 h-4 animate-spin" />
                <span>Memverifikasi...</span>
              </>
            ) : (
              <>
                <LogIn className="w-4 h-4" />
                <span>Masuk ke Dashboard</span>
              </>
            )}
          </button>
        </form>

        {/* Divider */}
        <div className="my-4 flex items-center gap-3">
          <div className="h-px flex-1 bg-white/15" />
          <span className="text-[11px] font-medium uppercase tracking-wider text-slate-400">atau</span>
          <div className="h-px flex-1 bg-white/15" />
        </div>

        {/* Continue with Google Button */}
        <button
          type="button"
          onClick={handleGoogleLogin}
          disabled={isLoading || googleLoading}
          className={cn(
            'w-full flex items-center justify-center gap-2.5 py-3 px-5 rounded-xl text-sm font-semibold cursor-pointer',
            'bg-white text-slate-800 shadow-md border border-white/80',
            'hover:bg-slate-100 active:scale-[0.99] transition-all duration-150',
            'focus:outline-none focus:ring-2 focus:ring-white/60',
            'disabled:opacity-60 disabled:cursor-not-allowed disabled:active:scale-100'
          )}
        >
          {googleLoading ? (
            <>
              <Loader2 className="w-4 h-4 animate-spin text-slate-700" />
              <span>Menghubungkan ke Google...</span>
            </>
          ) : (
            <>
              <svg className="w-4 h-4 shrink-0" viewBox="0 0 24 24" aria-hidden="true">
                <path
                  fill="#4285F4"
                  d="M23.745 12.27c0-.7-.06-1.4-.19-2.07H12v4.51h6.6c-.29 1.52-1.14 2.82-2.4 3.68v3.05h3.88c2.27-2.09 3.665-5.17 3.665-9.17Z"
                />
                <path
                  fill="#34A853"
                  d="M12 24c3.24 0 5.95-1.08 7.93-2.91l-3.88-3.05c-1.08.72-2.45 1.16-4.05 1.16-3.12 0-5.77-2.11-6.72-4.96H1.29v3.14C3.26 21.3 7.31 24 12 24Z"
                />
                <path
                  fill="#FBBC05"
                  d="M5.28 14.24c-.24-.72-.38-1.49-.38-2.24s.14-1.52.38-2.24V6.62H1.29C.47 8.24 0 10.06 0 12s.47 3.76 1.29 5.38l3.99-3.14Z"
                />
                <path
                  fill="#EA4335"
                  d="M12 4.75c1.77 0 3.35.61 4.6 1.8l3.42-3.42C17.95 1.19 15.24 0 12 0 7.31 0 3.26 2.7 1.29 6.62l3.99 3.14c.95-2.85 3.6-4.96 6.72-4.96Z"
                />
              </svg>
              <span>Continue with Google</span>
            </>
          )}
        </button>

        {/* Footer Security Note */}
        <div className="mt-6 pt-4 border-t border-white/10 flex items-center justify-between text-[11px] text-slate-400">
          <span className="flex items-center gap-1.5">
            <Building2 className="w-3.5 h-3.5 text-indigo-400" />
            Portal Evaluasi PBL
          </span>
        </div>

      </div>

      {/* ── Modal Lupa Kata Sandi ─────────────────────────────── */}
      {showForgotModal && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/70 backdrop-blur-sm animate-fadeIn"
          role="dialog"
          aria-modal="true"
        >
          <div className="w-full max-w-md bg-slate-900 border border-slate-700/80 rounded-2xl shadow-2xl p-6 text-white space-y-4">
            <div className="flex items-center justify-between pb-3 border-b border-slate-800">
              <div className="flex items-center gap-2.5 text-indigo-400">
                <HelpCircle className="w-5 h-5" />
                <h3 className="text-sm font-bold text-white">Bantuan Lupa Kata Sandi</h3>
              </div>
              <button
                type="button"
                onClick={() => setShowForgotModal(false)}
                className="text-slate-400 hover:text-white transition-colors"
                aria-label="Tutup dialog"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="text-xs text-slate-300 leading-relaxed space-y-3">
              <p>
                Akun GitContrib terintegrasi dengan kredensial Dosen internal Politeknik Negeri Batam.
              </p>
              <div className="p-3 rounded-xl bg-slate-800/80 border border-slate-700/60 text-slate-300 space-y-1.5">
                <p className="font-semibold text-white flex items-center gap-1.5">
                  <Building2 className="w-4 h-4 text-indigo-400" />
                  Prosedur Reset Kata Sandi:
                </p>
                <ul className="list-disc list-inside space-y-1 pl-1 text-[11px] text-slate-300">
                  <li>Hubungi Unit Layanan TIK / Admin Jurusan Teknik Informatika.</li>
                  <li>Kirim permohonan melalui email resmi ke: <strong className="text-indigo-400">admin@polibatam.ac.id</strong></li>
                  <li>Sertakan nama lengkap dan alamat email institusi Anda.</li>
                </ul>
              </div>
            </div>

            <div className="pt-2 flex justify-end">
              <button
                type="button"
                onClick={() => setShowForgotModal(false)}
                className="px-4 py-2 rounded-full text-xs font-semibold bg-indigo-600 hover:bg-indigo-500 text-white transition-colors"
              >
                Mengerti
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
