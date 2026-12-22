import { useEffect, useMemo, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import {
  FolderGit2,
  GitBranch,
  GitCommit,
  Users,
  Calendar,
  ExternalLink,
  ArrowRight,
  Search,
  Plus,
  CheckCircle2,
} from 'lucide-react';
import { PageHeader } from '../../components/common/PageHeader';
import { EthicalNoticeCard } from '../../components/common/EthicalNoticeCard';
import { Card, CardContent } from '../../components/ui/Card';
import { Badge } from '../../components/ui/Badge';
import { Button } from '../../components/ui/Button';
import { LoadingIndicator } from '../../components/ui/LoadingIndicator';
import { repositoryService } from '../../services/repositoryService';
import { Repository } from '../../types';

export function RepositoriesListPage() {
  const navigate = useNavigate();
  const [repositories, setRepositories] = useState<Repository[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [searchQuery, setSearchQuery] = useState('');

  useEffect(() => {
    let isMounted = true;

    async function loadRepositories() {
      try {
        setIsLoading(true);
        const data = await repositoryService.getRepositories();
        if (isMounted) {
          setRepositories(data);
        }
      } catch (err) {
        console.error('Gagal memuat daftar repository:', err);
      } finally {
        if (isMounted) {
          setIsLoading(false);
        }
      }
    }

    loadRepositories();
    return () => {
      isMounted = false;
    };
  }, []);

  const filteredRepositories = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    if (!q) return repositories;
    return repositories.filter(
      (repo) =>
        repo.name.toLowerCase().includes(q) ||
        (repo.fullName || '').toLowerCase().includes(q) ||
        (repo.url || '').toLowerCase().includes(q)
    );
  }, [repositories, searchQuery]);

  const formatDate = (iso?: string) => {
    if (!iso) return '—';
    try {
      return new Date(iso).toLocaleString('id-ID', {
        day: 'numeric',
        month: 'short',
        year: 'numeric',
        hour: '2-digit',
        minute: '2-digit',
      });
    } catch {
      return iso;
    }
  };

  if (isLoading) {
    return (
      <div className="py-24">
        <LoadingIndicator text="Memuat daftar hasil analisis repository..." />
      </div>
    );
  }

  return (
    <div className="space-y-6 animate-fadeIn pb-12">
      <PageHeader
        title="Hasil Analisis Repository"
        description="Daftar repository GitHub yang telah selesai dianalisis. Pilih repository untuk melihat detail commit, klasifikasi ML YES/NO, dan ringkasan kontributor."
        actions={
          <Button
            variant="primary"
            size="sm"
            onClick={() => navigate('/analysis')}
            leftIcon={<Plus className="w-4 h-4" />}
          >
            Analisis Repository Baru
          </Button>
        }
      />

      <EthicalNoticeCard />

      {/* Toolbar Pencarian */}
      {repositories.length > 0 && (
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="relative w-full sm:w-80">
            <Search className="w-4 h-4 text-app-text-secondary absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Cari nama atau URL repository..."
              aria-label="Cari repository"
              className="w-full h-9 pl-9 pr-3 rounded-md bg-app-card border border-app-border text-xs text-app-text-primary placeholder:text-app-text-secondary/60 focus:outline-none focus:ring-1 focus:ring-app-accent-primary transition-colors"
            />
          </div>
          <span className="text-xs text-app-text-secondary">
            Menampilkan <strong className="text-app-text-primary">{filteredRepositories.length}</strong> dari{' '}
            <strong className="text-app-text-primary">{repositories.length}</strong> repository
          </span>
        </div>
      )}

      {/* Empty State */}
      {repositories.length === 0 ? (
        <Card className="p-10 text-center border-dashed border-app-border">
          <div className="w-12 h-12 rounded-full bg-app-secondary border border-app-border flex items-center justify-center text-app-text-secondary mx-auto mb-3">
            <FolderGit2 className="w-6 h-6" />
          </div>
          <h3 className="text-base font-semibold text-app-text-primary">
            Belum Ada Hasil Analisis
          </h3>
          <p className="text-xs text-app-text-secondary max-w-md mx-auto mt-1 mb-5">
            Belum ada repository GitHub yang dianalisis. Jalankan analisis pertama untuk melihat ringkasan kontribusi di sini.
          </p>
          <Button
            variant="primary"
            size="sm"
            onClick={() => navigate('/analysis')}
            leftIcon={<Plus className="w-4 h-4" />}
          >
            Mulai Analisis Repository
          </Button>
        </Card>
      ) : filteredRepositories.length === 0 ? (
        <Card className="p-8 text-center border-dashed border-app-border">
          <p className="text-sm text-app-text-secondary">
            Tidak ada repository yang cocok dengan pencarian &ldquo;{searchQuery}&rdquo;.
          </p>
        </Card>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          {filteredRepositories.map((repo) => {
            const repoSlug = encodeURIComponent(repo.name);
            return (
              <Card
                key={repo.id}
                className="flex flex-col justify-between hover:border-app-accent-primary/40 transition-colors"
              >
                <CardContent className="p-5 space-y-4">
                  <div className="flex items-start justify-between gap-3">
                    <div className="min-w-0 space-y-1">
                      <div className="flex items-center gap-2 flex-wrap">
                        <FolderGit2 className="w-4 h-4 text-app-accent-primary shrink-0" />
                        <Link
                          to={`/repositories/${repoSlug}`}
                          className="text-base font-semibold text-app-text-primary hover:text-app-accent-primary hover:underline truncate"
                        >
                          {repo.name}
                        </Link>
                        <Badge variant="outline" size="sm" className="font-mono text-[10px]">
                          <GitBranch className="w-2.5 h-2.5 mr-1 inline" />
                          {repo.defaultBranch || 'main'}
                        </Badge>
                      </div>
                      <p className="text-xs text-app-text-secondary truncate">
                        {repo.fullName || repo.name}
                      </p>
                    </div>
                    <Badge variant="success" size="sm" dot>
                      <CheckCircle2 className="w-3 h-3 mr-1 inline" />
                      Selesai
                    </Badge>
                  </div>

                  <div className="grid grid-cols-3 gap-2 p-3 rounded-md bg-app-secondary/40 border border-app-border text-xs">
                    <div>
                      <span className="text-[11px] text-app-text-secondary flex items-center gap-1">
                        <GitCommit className="w-3 h-3 text-app-accent-primary" /> Commit
                      </span>
                      <span className="font-mono font-semibold text-app-text-primary">
                        {repo.stats?.totalCommits ?? 0}
                      </span>
                    </div>
                    <div>
                      <span className="text-[11px] text-app-text-secondary flex items-center gap-1">
                        <Users className="w-3 h-3 text-app-accent-secondary" /> Kontributor
                      </span>
                      <span className="font-mono font-semibold text-app-text-primary">
                        {repo.stats?.totalContributors ?? 0} mhs
                      </span>
                    </div>
                    <div>
                      <span className="text-[11px] text-app-text-secondary flex items-center gap-1">
                        <Calendar className="w-3 h-3" /> Dianalisis
                      </span>
                      <span className="text-[11px] font-medium text-app-text-primary block truncate">
                        {formatDate(repo.lastAnalyzedAt || repo.createdAt)}
                      </span>
                    </div>
                  </div>

                  <div className="flex items-center justify-between gap-2 pt-1">
                    <a
                      href={repo.url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center gap-1 text-xs text-app-accent-primary hover:underline truncate max-w-[200px]"
                    >
                      <ExternalLink className="w-3 h-3 shrink-0" />
                      <span className="truncate">Buka di GitHub</span>
                    </a>

                    <Button
                      variant="primary"
                      size="sm"
                      onClick={() => navigate(`/repositories/${repoSlug}`)}
                      rightIcon={<ArrowRight className="w-3.5 h-3.5" />}
                    >
                      Lihat Hasil Lengkap
                    </Button>
                  </div>
                </CardContent>
              </Card>
            );
          })}
        </div>
      )}
    </div>
  );
}

export default RepositoriesListPage;
