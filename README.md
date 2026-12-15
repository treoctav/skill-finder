# 🔎 Skill Finder — Skill yang Mencari Skill

**Skill Finder** adalah *meta-skill* untuk AI agent (Claude Code, Claude.ai, Codex, Gemini CLI, dll).
Setiap kali AI menerima tugas, skill ini otomatis:

1. **Menganalisis tugas** → apa output-nya, domainnya, tool/file apa yang terlibat.
2. **Mencari skill yang sudah terpasang** → memberi skor relevansi lalu memuat yang paling cocok.
3. **Kalau tidak ada yang cocok** → mencari skill publik di GitHub (repo resmi `anthropics/skills` diprioritaskan).
4. **Memasang skill baru dengan aman** → diunduh ke folder karantina, dicek polanya yang berbahaya, baru diaktifkan.
5. **Mengerjakan tugas** dengan skill yang tepat.

> *A meta-skill that automatically finds, ranks, and (safely) installs the right skill for any task.*

---

## 📁 Struktur

```
skill-finder/
├── SKILL.md                  # instruksi untuk AI (wajib)
├── scripts/
│   ├── find_skills.py        # cari & ranking skill yang terpasang (lokal)
│   ├── search_github.py      # cari skill publik di GitHub
│   └── install_skill.py      # unduh → karantina → cek keamanan → aktifkan
├── README.md
└── LICENSE
```

Tanpa dependensi tambahan — cukup **Python 3.8+**.

---

## ⚙️ Instalasi

### Claude Code (personal, berlaku di semua project)
```bash
git clone https://github.com/<username-anda>/skill-finder.git ~/.claude/skills/skill-finder
```

### Claude Code (khusus satu project)
```bash
git clone https://github.com/<username-anda>/skill-finder.git .claude/skills/skill-finder
```

### Claude.ai / Claude app
Zip folder `skill-finder` lalu unggah di **Settings → Capabilities → Skills**.

### Agent lain (Codex, Gemini CLI, dll.)
Salin folder ke direktori skill agent tersebut (mis. `~/.codex/skills/`), atau tempel isi `SKILL.md` ke `AGENTS.md` / `GEMINI.md`.

### Supaya benar-benar otomatis
Tambahkan satu baris ini ke `CLAUDE.md` (atau `AGENTS.md`) Anda:

```markdown
Sebelum mengerjakan tugas apa pun, jalankan skill `skill-finder` untuk memilih skill yang tepat.
```

---

## 🚀 Cara pakai manual (opsional)

```bash
# 1. Cari skill terpasang yang cocok
python3 scripts/find_skills.py "buatkan presentasi ppt penjualan Q3" --top 5

# 2. Lihat semua skill yang terpasang
python3 scripts/find_skills.py --list

# 3. Cari skill di GitHub
python3 scripts/search_github.py "pdf form filling" --top 5

# 4. Pasang (masuk karantina dulu + laporan keamanan)
python3 scripts/install_skill.py anthropics/skills skills/pdf

# 5. Aktifkan setelah direview
python3 scripts/install_skill.py anthropics/skills skills/pdf --activate
```

Contoh output `find_skills.py`:
```json
{
  "verdict": "strong_match",
  "matches": [
    { "name": "pptx", "score": 0.408, "path": "~/.claude/skills/pptx/SKILL.md" }
  ]
}
```

| Skor | Arti | Yang dilakukan AI |
|------|------|------------------|
| ≥ 0.35 | `strong_match` | langsung muat skill |
| 0.15 – 0.35 | `possible_match` | baca 2–3 deskripsi teratas, pilih yang pas |
| < 0.15 | `no_local_match` | cari di GitHub |

Pencarian mendukung kata kunci **Bahasa Indonesia** sederhana (presentasi → pptx, naskah → script, iklan → ads, dll.). Tambah sinonim sendiri di `SYNONYMS` dalam `find_skills.py`.

---

## 🔐 Keamanan

Skill dari internet bisa berisi script atau instruksi berbahaya, jadi:

- Skill baru **selalu masuk karantina dulu** (`~/.claude/skills-quarantine/`).
- `install_skill.py` memindai pola berisiko: `curl | sh`, `rm -rf`, `eval`, akses kredensial/token, request jaringan, dan frasa *prompt injection* ("ignore previous instructions").
- Skill yang punya script atau tanda bahaya → AI **wajib minta izin Anda** sebelum mengaktifkan.
- Script dari skill unduhan **tidak pernah dijalankan** sebelum diaktifkan.
- Batas ukuran: maks 200 file / 5 MB.

### Token GitHub (disarankan)
Tanpa token, API GitHub dibatasi 60 request/jam. Set token agar lebih stabil:
```bash
export GITHUB_TOKEN=ghp_xxxxxxxx   # token read-only, tanpa scope tambahan
```

---

## 🛠️ Kustomisasi

- **Folder skill tambahan:** `export SKILL_PATHS="/path/a:/path/b"` atau `--path /folder`.
- **Repo terpercaya:** edit `TRUSTED_REPOS` di `search_github.py`.
- **Ambang skor:** ubah angka 0.35 / 0.15 di `find_skills.py` dan `SKILL.md`.

---

## 📄 Lisensi
MIT — bebas dipakai, dimodifikasi, dan dibagikan.
