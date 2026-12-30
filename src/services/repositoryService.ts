import { Repository, Contributor, Commit } from '../types';

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000';

const STORAGE_KEYS = {
  REPOSITORIES: 'gitcontrib_repositories',
  CONTRIBUTORS: 'gitcontrib_contributors',
  COMMITS: 'gitcontrib_commits',
};

export function getCurrentUserId(): string {
  try {
    if (typeof window !== 'undefined' && window.sessionStorage) {
      const raw = sessionStorage.getItem('gitcontrib-auth-session');
      if (raw) {
        const parsed = JSON.parse(raw);
        if (parsed?.id) return String(parsed.id);
      }
    }
  } catch {
    // ignore
  }
  return 'anonymous';
}

export function getCurrentUserName(): string {
  try {
    if (typeof window !== 'undefined' && window.sessionStorage) {
      const raw = sessionStorage.getItem('gitcontrib-auth-session');
      if (raw) {
        const parsed = JSON.parse(raw);
        if (parsed?.name) return String(parsed.name);
      }
    }
  } catch {
    // ignore
  }
  return 'Dosen Pengampu';
}

export function getScopedStorageKey(baseKey: string): string {
  return `${baseKey}_${getCurrentUserId()}`;
}

export function getAuthHeaders(extra?: Record<string, string>): Record<string, string> {
  const headers: Record<string, string> = { ...(extra || {}) };
  try {
    if (typeof window !== 'undefined' && window.sessionStorage) {
      const token = sessionStorage.getItem('gitcontrib-auth-token');
      if (token) {
        headers.Authorization = `Bearer ${token}`;
      }
    }
  } catch {
    // ignore
  }
  return headers;
}

function getStorage<T>(key: string, fallback: T): T {
  try {
    if (typeof window !== 'undefined' && window.localStorage) {
      const data = localStorage.getItem(key);
      if (data) return JSON.parse(data);
    }
  } catch (e) {
    console.warn(`Error reading localStorage ${key}:`, e);
  }
  return fallback;
}

function setStorage<T>(key: string, value: T): void {
  try {
    if (typeof window !== 'undefined' && window.localStorage) {
      localStorage.setItem(key, JSON.stringify(value));
    }
  } catch (e) {
    console.warn(`Error writing localStorage ${key}:`, e);
  }
}

/**
 * Tipe respons dari backend untuk job analisis
 */
export interface AnalysisJobResponse {
  job_id: string;
  repo_url: string;
  repo_name: string;
  status: 'pending' | 'processing' | 'completed' | 'failed';
  progress: number;
  error_message?: string | null;
  created_at: string;
  completed_at?: string | null;
}

/**
 * Tipe respons dari backend untuk hasil analisis
 */
export interface AnalysisResultResponse {
  repo_name: string;
  summary: Record<string, unknown>;
  contributors: Array<{
    author_id: string;
    name: string;
    cluster: number;
    commits: number;
    lines_added?: number;
    lines_deleted?: number;
  }>;
  commits: Array<{
    sha: string;
    type: string;
    author: string;
    message?: string;
    lines_added?: number;
    lines_deleted?: number;
    commit_date?: string | null;
  }>;
}

/**
 * Repository Service
 * Mengelola interaksi data repository GitHub yang dianalisis oleh Dosen.
 */
export const repositoryService = {
  /**
   * Mengambil daftar repository yang pernah dianalisis
   */
  async getRepositories(): Promise<Repository[]> {
    const scopedKey = getScopedStorageKey(STORAGE_KEYS.REPOSITORIES);
    // 1. Coba ambil dari backend FastAPI (terfilter per user yang sedang login)
    try {
      const response = await fetch(`${API_BASE_URL}/api/repositories`, {
        headers: getAuthHeaders(),
      });
      if (response.ok) {
        const backendRepos: Repository[] = await response.json();
        if (Array.isArray(backendRepos)) {
          setStorage(scopedKey, backendRepos);
          return backendRepos;
        }
      }
    } catch (err) {
      console.warn('Backend /api/repositories tidak dapat dihubungi, fallback ke local storage:', err);
    }

    // 2. Fallback ke localStorage khusus user ini (kosong [] jika belum pernah analisis)
    return getStorage<Repository[]>(scopedKey, []);
  },

  /**
   * Mengambil detail repository berdasarkan ID
   */
  async getRepositoryById(id: string): Promise<Repository | null> {
    const scopedKey = getScopedStorageKey(STORAGE_KEYS.REPOSITORIES);
    const local = getStorage<Repository[]>(scopedKey, []);
    const existing = local.find((r) => r.id === id || r.name.toLowerCase() === id.toLowerCase());
    
    // Selalu coba sync detail terbaru dari backend jika id valid
    try {
      const response = await fetch(`${API_BASE_URL}/api/repositories/${id}`, {
        headers: getAuthHeaders(),
      });
      if (response.ok) {
        const data = await response.json();
        const commitsList = Array.isArray(data.commits) ? data.commits : [];
        const yesCount = commitsList.filter((c: any) => {
          if (c.quality_label === 'YES') return true;
          if (c.quality_label === 'NO') return false;
          const t = (c.type || '').toLowerCase();
          return ['feat', 'fix', 'refactor', 'test', 'perf'].includes(t);
        }).length;
        const yesRatio = commitsList.length > 0 ? Math.round((yesCount / commitsList.length) * 100) : 0;

        const repo: Repository = {
          id: data.id || id,
          name: data.name || id,
          fullName: data.fullName || `${data.name || id}`,
          url: data.url || `https://github.com/${data.name || id}`,
          defaultBranch: data.defaultBranch || 'main',
          description: `Repository ${data.name} berhasil dianalisis oleh model ML GitContrib.`,
          isPrivate: false,
          createdAt: data.createdAt || new Date().toISOString(),
          lastAnalyzedAt: data.lastAnalyzedAt || new Date().toISOString(),
          stats: data.stats || {
            totalCommits: commitsList.length,
            totalContributors: data.contributors?.length || 0,
            branchesCount: 1,
          },
          mlResults: {
            yesRatio,
            noRatio: commitsList.length > 0 ? 100 - yesRatio : 0,
            contributors: data.contributors || [],
            commitTypes: commitsList.map((c: any) => c.type),
          },
        };

        // Simpan data contributor & commit ke memory/local jika ada
        if (data.contributors && Array.isArray(data.contributors)) {
          this._syncBackendContributorsAndCommits(repo.id, data.contributors, data.commits || []);
        }

        return repo;
      }
    } catch (err) {
      console.warn(`Gagal fetch /api/repositories/${id} dari backend:`, err);
    }

    return existing ? { ...existing } : null;
  },

  /**
   * Helper internal untuk sinkronisasi kontributor dan commit ke cache
   */
  _syncBackendContributorsAndCommits(
    repoId: string,
    contributors: Array<any>,
    commits: Array<any>
  ) {
    const authorIdMap = new Map<string, string>();
    const formattedContributors: Contributor[] = [];
    const formattedCommits: Commit[] = [];

    contributors.forEach((c, idx) => {
      const uniqueId = String(c.id || `${repoId}_${c.author_id || idx + 1}`);
      authorIdMap.set(c.author_id, uniqueId);
      if (c.name) {
        authorIdMap.set(c.name, uniqueId);
        authorIdMap.set(c.name.toLowerCase(), uniqueId);
      }

      const totalCommits = c.commits ?? c.total_commits ?? 0;

      formattedContributors.push({
        id: uniqueId,
        name: c.name || c.author_id,
        username: c.author_id,
        email: c.email || `${c.author_id}@users.noreply.github.com`,
        repositoryId: repoId,
        metrics: {
          totalCommits,
          classifiedYesCount: 0,
          classifiedNoCount: 0,
          yesRatio: 0,
          firstCommitDate: c.first_commit_date || '',
          lastCommitDate: c.last_commit_date || '',
          totalAdditions: c.lines_added ?? 0,
          totalDeletions: c.lines_deleted ?? 0,
        },
      });
    });

    commits.forEach((cm, idx) => {
      const type = (cm.type || '').toLowerCase();
      const isYes = ['feat', 'fix', 'refactor', 'test', 'perf'].includes(type);
      const authorId =
        cm.contributorId ||
        authorIdMap.get(cm.author) ||
        authorIdMap.get(cm.author?.toLowerCase?.()) ||
        `${repoId}_unknown`;

      formattedCommits.push({
        id: cm.sha || `sha-${idx}`,
        shortSha: (cm.sha || `sha${idx}`).slice(0, 7),
        repositoryId: repoId,
        contributorId: authorId,
        contributorName: cm.author || 'Contributor',
        contributorEmail: `${cm.author || 'contributor'}@github.com`,
        message: cm.message || `${cm.type || 'commit'}: update repository code`,
        timestamp: cm.commit_date || cm.timestamp || '',
        stats: {
          additions: cm.lines_added ?? 0,
          deletions: cm.lines_deleted ?? 0,
          totalChanges: (cm.lines_added ?? 0) + (cm.lines_deleted ?? 0),
          filesChanged: typeof cm.files_changed === 'number' ? cm.files_changed : 0,
        },
        classification: {
          label: cm.quality_label === 'YES' || cm.quality_label === 'NO'
            ? cm.quality_label
            : (isYes ? 'YES' : 'NO'),
          confidence: typeof cm.confidence === 'number' ? cm.confidence : undefined,
          metadata: {
            modelVersion: cm.model_version || 'v1.0-conventional-ml',
            algorithm: cm.model_algorithm || 'Conventional Commit + ML Classifier',
            evaluatedAt: new Date().toISOString(),
            featuresUsed: ['commit_type', 'message_subject', 'code_churn'],
          },
        },
      });
    });

    // Hitung rasio YES/NO dan rentang tanggal commit aktual per kontributor
    formattedContributors.forEach((contrib) => {
      const contribCommits = formattedCommits.filter((cm) => cm.contributorId === contrib.id);
      if (contribCommits.length > 0) {
        const sampleYes = contribCommits.filter((cm) => cm.classification?.label === 'YES').length;
        const ratio = sampleYes / contribCommits.length;
        const total = contrib.metrics.totalCommits || contribCommits.length;
        const yesCount = contribCommits.length === total ? sampleYes : Math.round(total * ratio);
        contrib.metrics.classifiedYesCount = yesCount;
        contrib.metrics.classifiedNoCount = Math.max(0, total - yesCount);
        contrib.metrics.yesRatio = total > 0 ? yesCount / total : ratio;

        const validTimes = contribCommits
          .map((cm) => (cm.timestamp ? new Date(cm.timestamp).getTime() : NaN))
          .filter((t) => Number.isFinite(t));
        if (validTimes.length > 0) {
          contrib.metrics.firstCommitDate = new Date(Math.min(...validTimes)).toISOString();
          contrib.metrics.lastCommitDate = new Date(Math.max(...validTimes)).toISOString();
        }
      }
    });

    // Simpan ke localStorage khusus user ini
    const contribKey = getScopedStorageKey(STORAGE_KEYS.CONTRIBUTORS);
    const storedContribs = getStorage<Contributor[]>(contribKey, []);
    const otherContribs = storedContribs.filter((c) => c.repositoryId !== repoId);
    setStorage(contribKey, [...formattedContributors, ...otherContribs]);

    const commitKey = getScopedStorageKey(STORAGE_KEYS.COMMITS);
    const storedCommits = getStorage<Commit[]>(commitKey, []);
    const otherCommits = storedCommits.filter((c) => c.repositoryId !== repoId);
    setStorage(commitKey, [...formattedCommits, ...otherCommits]);
  },

  /**
   * Memulai analisis repository via backend FastAPI.
   * Mengirim POST /api/analyze dan mendapat job_id untuk polling.
   */
  async startAnalysis(repoUrl: string, limit: number = 0): Promise<AnalysisJobResponse> {
    const response = await fetch(`${API_BASE_URL}/api/analyze`, {
      method: 'POST',
      headers: getAuthHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({ repo_url: repoUrl, limit }),
    });

    if (!response.ok) {
      let errorDetail = response.statusText;
      try {
        const errorJson = await response.json();
        errorDetail = errorJson.detail || errorJson.message || errorDetail;
      } catch {
        // ignore json parse error
      }
      throw new Error(`Gagal memulai analisis: ${errorDetail}`);
    }

    return response.json();
  },

  /**
   * Polling status job analisis dari backend.
   * GET /api/jobs/{job_id}
   */
  async getJobStatus(jobId: string): Promise<AnalysisJobResponse> {
    const response = await fetch(`${API_BASE_URL}/api/jobs/${jobId}`, {
      headers: getAuthHeaders(),
    });

    if (!response.ok) {
      throw new Error('Gagal mengambil status analisis.');
    }

    return response.json();
  },

  /**
   * Mengambil hasil analisis setelah job selesai.
   * GET /api/results/{job_id}
   */
  async getAnalysisResults(jobId: string): Promise<AnalysisResultResponse> {
    const response = await fetch(`${API_BASE_URL}/api/results/${jobId}`, {
      headers: getAuthHeaders(),
    });

    if (!response.ok) {
      throw new Error('Gagal mengambil hasil analisis.');
    }

    return response.json();
  },

  /**
   * Mendaftarkan repository dan menunggu hasil analisis dari backend ML.
   * Ini menggabungkan startAnalysis + polling + getResults menjadi satu flow.
   * Callback onProgress dipanggil setiap kali progress berubah.
   */
  async registerRepository(
    repoUrl: string,
    defaultBranch: string = 'main',
    onProgress?: (job: AnalysisJobResponse) => void,
  ): Promise<Repository> {
    // 1. Mulai analisis di backend
    let job: AnalysisJobResponse;
    try {
      job = await this.startAnalysis(repoUrl);
    } catch (backendError) {
      console.warn('Backend tidak tersedia, menggunakan mode demo:', backendError);
      return this._registerRepositoryMock(repoUrl, defaultBranch);
    }

    // 2. Polling status job sampai selesai atau gagal
    const POLL_INTERVAL = 1500; // 1.5 detik
    const MAX_POLLS = 200; // maksimum ~5 menit
    let polls = 0;

    while (polls < MAX_POLLS) {
      await new Promise((resolve) => setTimeout(resolve, POLL_INTERVAL));
      polls++;

      try {
        job = await this.getJobStatus(job.job_id);
      } catch {
        continue;
      }

      if (onProgress) {
        onProgress(job);
      }

      if (job.status === 'completed') {
        break;
      }

      if (job.status === 'failed') {
        throw new Error(
          job.error_message || 'Analisis repository gagal di backend. Periksa log server.'
        );
      }
    }

    if (job.status !== 'completed') {
      throw new Error('Analisis timeout: proses melebihi batas waktu maksimum.');
    }

    // 3. Ambil hasil analisis dari backend
    let analysisResult: AnalysisResultResponse;
    try {
      analysisResult = await this.getAnalysisResults(job.job_id);
    } catch {
      throw new Error('Analisis selesai tetapi gagal mengambil hasilnya.');
    }

    // 4. Konversi hasil backend ke format Repository untuk frontend
    const cleaned = repoUrl
      .replace(/^https?:\/\/(www\.)?github\.com\//i, '')
      .replace(/\.git$/i, '')
      .replace(/\/$/, '');
    const parts = cleaned.split('/');
    const owner = parts[0] || 'owner';
    const name = parts[1] || 'repo-pbl';

    // Hitung rasio YES/NO dari hasil ML commit quality classifier (fallback ke commit type jika label tidak tersedia)
    const totalCommitsResult = analysisResult.commits?.length || 0;
    const yesCount = (analysisResult.commits || []).filter((c: any) => {
      if (c.quality_label === 'YES') return true;
      if (c.quality_label === 'NO') return false;
      const type = (c.type || '').toLowerCase();
      return ['feat', 'fix', 'refactor', 'test', 'perf'].includes(type);
    }).length;
    const yesRatio = totalCommitsResult > 0 ? Math.round((yesCount / totalCommitsResult) * 100) : 0;

    const repoId = `job-${job.job_id}`;

    const newRepo: Repository = {
      id: repoId,
      name: analysisResult.repo_name || name,
      fullName: `${owner}/${name}`,
      url: `https://github.com/${owner}/${name}`,
      defaultBranch: defaultBranch || 'main',
      description: `Repository ${name} berhasil dianalisis oleh model ML GitContrib.`,
      isPrivate: false,
      createdAt: job.created_at,
      lastAnalyzedAt: job.completed_at || new Date().toISOString(),
      stats: {
        totalCommits:
          totalCommitsResult ||
          (analysisResult.contributors || []).reduce((sum, c) => sum + c.commits, 0),
        totalContributors: (analysisResult.contributors || []).length,
        branchesCount: 1,
      },
      analysisJobId: job.job_id,
      mlResults: {
        yesRatio,
        noRatio: 100 - yesRatio,
        contributors: analysisResult.contributors || [],
        commitTypes: (analysisResult.commits || []).map((c) => c.type),
      },
    };

    // Sinkronkan contributors & commits
    this._syncBackendContributorsAndCommits(
      repoId,
      analysisResult.contributors || [],
      analysisResult.commits || []
    );

    // Simpan repo ke local storage khusus user ini
    const scopedKey = getScopedStorageKey(STORAGE_KEYS.REPOSITORIES);
    const stored = getStorage<Repository[]>(scopedKey, []);
    setStorage(scopedKey, [newRepo, ...stored.filter((r) => r.id !== newRepo.id)]);

    return newRepo;
  },

  /**
   * Fallback mock ketika backend tidak tersedia (mode demo/prototype).
   */
  _registerRepositoryMock(repoUrl: string, defaultBranch: string = 'main'): Repository {
    const lowerUrl = repoUrl.toLowerCase();

    if (lowerUrl.includes('private') || lowerUrl.includes('secret')) {
      throw new Error(
        'Repository bersifat privat atau memerlukan autentikasi khusus. GitContrib saat ini hanya mendukung repository GitHub publik.'
      );
    }

    if (lowerUrl.includes('404') || lowerUrl.includes('notfound') || lowerUrl.includes('tidakada')) {
      throw new Error(
        'Repository tidak dapat diakses atau tidak ditemukan di GitHub. Pastikan URL dan nama repository sudah tepat.'
      );
    }

    if (lowerUrl.includes('fail') || lowerUrl.includes('gagal')) {
      throw new Error(
        'Proses ekstraksi Git clone gagal: Koneksi remote timeout atau repository kosong.'
      );
    }

    const cleaned = repoUrl
      .replace(/^https?:\/\/(www\.)?github\.com\//i, '')
      .replace(/\.git$/i, '')
      .replace(/\/$/, '');
    const parts = cleaned.split('/');
    const owner = parts[0] || 'owner';
    const name = parts[1] || 'repo-pbl';

    const newRepo: Repository = {
      id: `repo-${Date.now()}`,
      name,
      fullName: `${owner}/${name}`,
      url: `https://github.com/${owner}/${name}`,
      defaultBranch: defaultBranch || 'main',
      description: `Repository proyek PBL ${name} (mode demo — backend tidak aktif).`,
      isPrivate: false,
      createdAt: new Date().toISOString(),
      lastAnalyzedAt: new Date().toISOString(),
      stats: {
        totalCommits: 84,
        totalContributors: 4,
        branchesCount: 2,
      },
    };

    const scopedKey = getScopedStorageKey(STORAGE_KEYS.REPOSITORIES);
    const stored = getStorage<Repository[]>(scopedKey, []);
    setStorage(scopedKey, [newRepo, ...stored]);
    return newRepo;
  },
};
