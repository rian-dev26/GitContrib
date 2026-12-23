# Panduan Labeling Commit (YES / NO) — GitContrib

Dokumen ini menjadi acuan resmi aturan pelabelan commit untuk divalidasi ke dosen pembimbing (Pak Agung) sebelum pelabelan penuh. Disusun selaras dengan 50 kategori pada sheet `ide_commit_berguna` di `labels_dan_500_ide_commit.xlsx`.

## 1. Definisi Label Utama

| Label | Arti | Aturan Penilaian |
|---|---|---|
| `YES` | Ada **effort** dan **dampak nyata** pada produk, data, keandalan, keamanan, atau pemeliharaan | Nilai dari **isi diff**, bukan hanya pesan commit atau jumlah baris. Perbaikan bug 3 baris tetap `YES`. |
| `NO` | Effort kecil atau dampaknya hampir tidak ada | Perubahan kosmetik, file hasil generate/lockfile, merge kosong, checkpoint kosong, atau koreksi ejaan ringan tetap `NO`. |

> **Penting:** 500 ide di sheet `ide_commit_berguna` dipakai sebagai **rubrik pelabelan**, bukan dimasukkan langsung sebagai baris data latih `YES` tanpa fitur Git nyata.

---

## 2. Acuan 50 Kategori Commit `YES`

| Kelompok | Kategori (dari 50 kategori `ide_commit_berguna`) |
|---|---|
| **Produk & Fitur** | 1. Fitur pengguna, 2. Autentikasi, 3. Otorisasi, 4. Validasi input, 5. Penanganan error, 6. Perbaikan bug, 7. Keamanan, 8. Privasi data |
| **Backend & Data** | 9. API, 10. Skema database, 11. Query dan akses data, 12. Integrasi layanan luar, 13. Akun dan pengaturan, 14. Riwayat dan manajemen data |
| **Pipeline & AI GitContrib** | 15. Ekstraksi data Git, 16. Pembersihan data, 17. Feature engineering, 18. Dataset dan label, 19. Pemodelan ML, 20. Evaluasi model, 21. Integrasi model, 22. Analisis kontribusi, 23. Pencegahan manipulasi |
| **Frontend & UI** | 24. Komponen antarmuka, 25. Pengalaman pengguna, 26. Responsif dan aksesibilitas, 27. Visualisasi, 28. Laporan dan ekspor, 29. Lokalisasi, 30. Pencarian dan navigasi data |
| **Kualitas & Performa** | 31. Performa, 32. Keandalan, 33. Logging dan monitoring, 34. Unit test, 35. Pengujian lanjutan, 36. Refactoring, 37. Arsitektur, 38. Pemeliharaan |
| **Infra & Operasional** | 39. CI/CD, 40. Container, 41. Konfigurasi, 42. Dependensi, 43. Alat pengembang, 44. Kualitas repository, 45. Rilis, 46. Infrastruktur, 47. Pekerjaan terjadwal |
| **Dokumen & Etika** | 48. Dokumentasi teknis, 49. Dokumen pengguna dan proyek, 50. Etika dan kepatuhan |

---

## 3. Pasangan Contoh Kategori Commit `NO`

Daftar lengkap versi CSV tersedia di [contoh_commit_no.csv](file:///c:/xampp/htdocs/GitContrib/data/labeling/contoh_commit_no.csv) (siap diimpor sebagai sheet tambahan `contoh_commit_no` di Excel).

| Kategori `NO` | Contoh Commit |
|---|---|
| Commit kosong / checkpoint otomatis | `index on main: ...`, `cline checkpoint session=...`, commit tanpa diff |
| Merge commit kosong | Merge branch/PR tanpa penyelesaian konflik yang mengubah logika |
| File hasil generate / lockfile | Update `package-lock.json`, `yarn.lock`, `dist/`, `build/`, `*.min.js`, `*.pyc` |
| Format & spasi (whitespace) | Rapikan indentasi, trailing spaces, newline di akhir file, auto-format linter tanpa ubah logika |
| Komentar ringan | Tambah/ubah komentar singkat, hapus komentar usang tanpa ubah kode |
| Typo / ejaan | Perbaiki typo di README, label UI minor, atau komentar |
| Rename / pindah file tanpa ubah isi | Move/rename file tanpa perubahan kode atau impor yang bermakna |
| Dokumentasi sangat ringan | Tambah 1–5 baris deskripsi singkat di README |
| File biner / dump lokal tanpa konteks | Upload `.db` lokal atau gambar dokumentasi tanpa perubahan kode (tandai `needs_review=true`) |
| Perubahan coba-coba / revert diri sendiri | Tambah `console.log` sementara atau debug yang tidak memengaruhi produk |

---

## 4. Kasus Abu-abu (Perlu Kesepakatan Tim & Pak Agung)

Tandai dengan `needs_review=true` saat melabeli jika ragu:
- **Menyeragamkan penamaan** → `NO` jika sekadar kosmetik lokal; `YES` jika memperbaiki konsistensi API/kontrak lintas modul.
- **Menambah aturan `.gitignore` untuk secret** → `NO` jika 1–2 baris rutin; `YES` jika bagian dari mitigasi keamanan mencegah kebocoran rahasia.
- **Mengatur zona waktu server** → `NO` jika default ringan; `YES` jika memperbaiki bug perhitungan tanggal/laporan.
- **Menghapus kode mati** → `NO` jika beberapa baris tak terpakai; `YES` jika mengurangi kompleksitas/risiko pemeliharaan secara nyata.
- **Commit campuran (kode + lockfile)** → Nilai hanya bagian buatan manusia yang paling berarti.

---

## 5. Alur Kerja (6 Langkah)

### Langkah 1 — Export commit untuk dilabeli
```powershell
.\.venv\Scripts\python.exe scripts\export_commits_for_labeling.py --repo . --sqlite gitcontrib.db --sample-size 100 --output data\labeling\commits_to_label.csv
```

### Langkah 2 — Cek kesepakatan label (Cohen's kappa)
Duplikat 50 baris pertama untuk diisi terpisah (blind labeling tanpa melihat `gitbro_label`), lalu jalankan:
```powershell
.\.venv\Scripts\python.exe scripts\check_label_agreement.py --annotator-a data\labeling\labels_a.csv --annotator-b data\labeling\labels_b.csv --out-disagreements data\labeling\disagreements.csv
```
Target kappa ≥ `0.60`. Jika kurang, diskusikan baris di `disagreements.csv`.

### Langkah 3 — Pre-labeling lokal dengan GitBro (opsional)
```powershell
.\.venv\Scripts\python.exe scripts\gitbro_label.py --repo . --output gitbro\labels.csv
```

### Langkah 4 — Bangun dataset & latih model
```powershell
.\.venv\Scripts\python.exe scripts\build_dataset_from_gitbro.py --repo . --gitbro-csv gitbro\labels.csv --output data\labeling\commits_final_from_gitbro.csv
.\.venv\Scripts\python.exe scripts\train_commit_quality.py --data data\labeling\commits_final_from_gitbro.csv --models-dir models\artifacts
```

Output yang dihasilkan:
- `models/artifacts/commit_quality_classifier.joblib`
- `models/artifacts/commit_quality_model_metadata.json`
- `models/artifacts/commit_quality_mispredictions.csv`

### Langkah 5 — Error analysis
Periksa `models/artifacts/commit_quality_mispredictions.csv`, perbaiki aturan label atau fitur, lalu latih ulang.
