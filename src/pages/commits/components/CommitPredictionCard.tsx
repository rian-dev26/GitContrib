import {
  CheckCircle2,
  XCircle,
  Cpu,
  Info,
  Layers,
  Sparkles,
} from 'lucide-react';
import { ClassificationResult } from '../../../types';
import { Card, CardHeader, CardTitle, CardContent } from '../../../components/ui/Card';
import { Badge } from '../../../components/ui/Badge';
import { cn } from '../../../utils/cn';

interface CommitPredictionCardProps {
  classification?: ClassificationResult;
}

const FEATURE_LABELS: Record<string, string> = {
  code_churn: 'Jumlah baris berubah',
  file_diversity: 'Variasi jenis file',
  message_clarity: 'Kejelasan pesan commit',
  diff_entropy: 'Tingkat kerumitan perubahan',
  lines_added: 'Baris ditambahkan',
  lines_deleted: 'Baris dihapus',
  files_changed: 'Jumlah file diubah',
  msg_length: 'Panjang pesan commit',
  is_merge: 'Status merge commit',
  has_generated_files: 'File hasil generate / lockfile',
  is_whitespace_or_comment_only: 'Hanya spasi atau komentar',
};

function formatFeatureLabel(key: string): string {
  if (FEATURE_LABELS[key]) return FEATURE_LABELS[key];
  return key
    .replace(/_/g, ' ')
    .replace(/\b\w/g, (c) => c.toUpperCase());
}

function getConfidenceLevel(percent: number): {
  label: string;
  desc: string;
  colorClass: string;
} {
  if (percent >= 80) {
    return {
      label: 'Tinggi',
      desc: 'Model sangat yakin dengan hasil penilaian ini.',
      colorClass: 'text-emerald-600 dark:text-emerald-400',
    };
  }
  if (percent >= 60) {
    return {
      label: 'Sedang',
      desc: 'Model cukup yakin, namun tetap baik untuk dicek sekilas.',
      colorClass: 'text-amber-600 dark:text-amber-400',
    };
  }
  return {
    label: 'Rendah',
    desc: 'Hasilnya kurang pasti, disarankan untuk ditinjau manual.',
    colorClass: 'text-rose-600 dark:text-rose-400',
  };
}

export function CommitPredictionCard({ classification }: CommitPredictionCardProps) {
  const isYes = classification?.label === 'YES';
  const confidencePercent = typeof classification?.confidence === 'number'
    ? Math.round(classification.confidence * 100)
    : null;
  const confidenceInfo = confidencePercent !== null
    ? getConfidenceLevel(confidencePercent)
    : {
        label: 'Belum tersedia',
        desc: 'Model belum mengirim skor keyakinan untuk commit ini.',
        colorClass: 'text-app-text-secondary',
      };

  const modelVersion = classification?.metadata?.modelVersion || 'v1.0-rf';
  const algorithm =
    classification?.metadata?.algorithm || 'Random Forest';
  const evaluatedAt = classification?.metadata?.evaluatedAt
    ? new Date(classification.metadata.evaluatedAt).toLocaleDateString('id-ID', {
        day: 'numeric',
        month: 'short',
        year: 'numeric',
      })
    : '25 Okt 2024';

  const featuresUsed = classification?.metadata?.featuresUsed || [
    'code_churn',
    'file_diversity',
    'message_clarity',
    'diff_entropy',
  ];

  return (
    <Card className="overflow-hidden border-app-border shadow-sm">
      <CardHeader className="pb-3 border-b border-app-border/60">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <div className="w-9 h-9 rounded-lg bg-app-accent-primary/10 border border-app-accent-primary/20 flex items-center justify-center text-app-accent-primary">
              <Cpu className="w-4 h-4" />
            </div>
            <div>
              <CardTitle className="text-base font-semibold">
                Hasil Penilaian Commit (AI)
              </CardTitle>
              <p className="text-xs text-app-text-secondary">
                Menilai apakah commit ini termasuk perubahan bermakna atau ringan
              </p>
            </div>
          </div>

          <Badge variant="primary" className="text-xs">
            <Sparkles className="w-3 h-3 mr-1 inline" />
            Otomatis
          </Badge>
        </div>
      </CardHeader>

      <CardContent className="pt-5 space-y-4">
        {/* Ringkasan Utama: Hasil, Keyakinan, Info Model */}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          {/* Verdict */}
          <div
            className={cn(
              'p-4 rounded-xl border flex flex-col justify-between items-center text-center',
              isYes
                ? 'bg-emerald-500/10 border-emerald-500/25 text-emerald-700 dark:text-emerald-300'
                : 'bg-rose-500/10 border-rose-500/25 text-rose-700 dark:text-rose-300'
            )}
          >
            <span className="text-[11px] font-medium uppercase tracking-wider opacity-80">
              Kesimpulan
            </span>
            <div className="my-2 flex flex-col items-center gap-1">
              <div className="flex items-center justify-center gap-2">
                {isYes ? (
                  <CheckCircle2 className="w-7 h-7 text-emerald-500 stroke-[2.5]" />
                ) : (
                  <XCircle className="w-7 h-7 text-rose-500 stroke-[2.5]" />
                )}
                <span
                  className={cn(
                    'text-2xl font-extrabold',
                    isYes
                      ? 'text-emerald-600 dark:text-emerald-400'
                      : 'text-rose-600 dark:text-rose-400'
                  )}
                >
                  {isYes ? 'YES' : 'NO'}
                </span>
              </div>
              <span className="text-sm font-semibold">
                {isYes ? 'Perubahan Bermakna' : 'Perubahan Ringan'}
              </span>
            </div>
            <p className="text-[11px] leading-relaxed opacity-90">
              {isYes
                ? 'Ada dampak nyata pada fitur, perbaikan bug, atau logika proyek.'
                : 'Perubahan kecil seperti typo, format, komentar, atau file otomatis.'}
            </p>
          </div>

          {/* Tingkat Keyakinan */}
          <div className="p-4 rounded-xl border border-app-border bg-app-secondary/30 flex flex-col justify-between">
            <div className="flex items-center justify-between gap-2">
              <span className="text-xs font-medium text-app-text-secondary">
                Tingkat Keyakinan
              </span>
              <span className={cn('text-xs font-semibold', confidenceInfo.colorClass)}>
                {confidenceInfo.label}
              </span>
            </div>

            <div className="my-2">
              <div className="flex items-baseline justify-between mb-1.5">
                <span className="text-2xl font-bold text-app-text-primary tabular-nums">
                  {confidencePercent !== null ? `${confidencePercent}%` : '—'}
                </span>
              </div>
              <div className="w-full bg-app-border/60 rounded-full h-2.5 overflow-hidden">
                <div
                  className={cn(
                    'h-full rounded-full transition-all duration-500',
                    confidencePercent === null
                      ? 'bg-app-border'
                      : isYes
                      ? 'bg-emerald-500'
                      : 'bg-rose-500'
                  )}
                  style={{ width: `${confidencePercent ?? 0}%` }}
                />
              </div>
            </div>

            <p className="text-[11px] text-app-text-secondary leading-relaxed">
              {confidenceInfo.desc}
            </p>
          </div>

          {/* Info Singkat Model */}
          <div className="p-4 rounded-xl border border-app-border bg-app-secondary/30 flex flex-col justify-between space-y-2 text-xs">
            <span className="text-xs font-medium text-app-text-secondary">
              Info Model
            </span>
            <div className="space-y-2 text-xs">
              <div className="flex items-center justify-between gap-2">
                <span className="text-app-text-secondary">Metode</span>
                <span className="font-medium text-app-text-primary text-right truncate max-w-[160px]" title={algorithm}>
                  {algorithm}
                </span>
              </div>
              <div className="flex items-center justify-between gap-2">
                <span className="text-app-text-secondary">Versi</span>
                <span className="font-medium text-app-text-primary">{modelVersion}</span>
              </div>
              <div className="flex items-center justify-between gap-2">
                <span className="text-app-text-secondary">Terakhir diuji</span>
                <span className="font-medium text-app-text-primary">{evaluatedAt}</span>
              </div>
            </div>
          </div>
        </div>

        {/* Dasar Penilaian */}
        <div className="p-3.5 bg-app-secondary/40 border border-app-border rounded-xl text-xs space-y-2.5">
          <div className="flex items-center gap-2 text-app-text-primary font-medium">
            <Layers className="w-3.5 h-3.5 text-app-accent-primary" />
            <span>Yang dilihat oleh model saat menilai commit ini:</span>
          </div>
          <div className="flex flex-wrap gap-2">
            {featuresUsed.map((feat) => (
              <span
                key={feat}
                className="text-xs px-2.5 py-1 rounded-full bg-app-card border border-app-border text-app-text-primary"
                title={feat}
              >
                {formatFeatureLabel(feat)}
              </span>
            ))}
          </div>
        </div>

        {/* Catatan Singkat */}
        <div className="p-3 bg-amber-500/10 border border-amber-500/20 rounded-xl flex items-start gap-2.5 text-xs text-amber-800 dark:text-amber-300">
          <Info className="w-4 h-4 shrink-0 mt-0.5 text-amber-600 dark:text-amber-400" />
          <p className="leading-relaxed text-xs">
            Hasil ini dibuat otomatis oleh AI sebagai bahan bantu tinjauan, bukan penilaian mutlak.
          </p>
        </div>
      </CardContent>
    </Card>
  );
}
