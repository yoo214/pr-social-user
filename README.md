# PRSOCIAL — Aplikasi User

Aplikasi khusus pengguna: daftar sendiri, 1 slot session misi pr.social,
jalan pakai voucher masa aktif (jam). Admin hanya generate voucher dan
lihat daftar pengguna, tidak punya session di aplikasi ini.

## Deploy di SSH (VPS user, port 8080)

```bash
mkdir -p ~/prsocial && cd ~/prsocial
# upload bot.py + .env.example ke folder ini, lalu buat file .env SEKALI:
cp .env.example .env
nano .env   # ganti ADMIN_PASSWORD jadi password admin pilihanmu
pip install instagrapi --break-system-packages
nohup python3 bot.py > bot.log 2>&1 &
```

File `.env` isinya (format `KEY=VALUE` per baris):

```
ADMIN_USERNAME=admin
ADMIN_PASSWORD=ganti-password-admin
PORT=8080
```

Sesudah `.env` dibuat, redeploy/restart cukup:
`nohup python3 bot.py > bot.log 2>&1 &` — tidak usah input env lagi.
Env dari shell tetap bisa dipakai dan menang atas `.env` kalau diisi.

Cek jalan: `curl http://127.0.0.1:8080/` harus balas halaman PRSOCIAL.
Domain `https://vps-resta.tokenkoding.xyz` diarahkan ke port 8080 VPS ini.

Catatan:
- `ADMIN_PASSWORD` di `.env` wajib diganti, jangan pakai password yang sama
  dengan aplikasi admin lama. File `.env` jangan di-upload ke GitHub
  (sudah masuk `.gitignore`).
- Data tersimpan otomatis: `prsocial.db` (akun, voucher, masa aktif) dan
  folder `data/<username>/` (token pr, sessionid IG tiap pengguna).
  Jangan hapus dua itu kalau tidak mau data pengguna hilang.
- Update backend: ganti `bot.py`, lalu restart prosesnya. Database dan
  folder `data/` tetap, tidak ikut terhapus.
- Mesin Instagram memakai **instagrapi**.

## APK

`apk/PRSOCIAL.apk` — WebView ke https://vps-resta.tokenkoding.xyz/,
izin INTERNET + POST_NOTIFICATIONS, ada Pulihkan IG dan notif session berhenti.
Source APK ada di folder `app-src/`.

## Voucher

- Admin login di aplikasi (username admin), isi nominal jam + jumlah kode,
  pencet Generate Voucher, salin kodenya buat dikasih ke pengguna.
- Pengguna redeem kode di dashboard-nya. Masa aktif berjalan terus sejak
  redeem (bukan kepotong saat session jalan), sisa waktu tampil hitung mundur.
  Redeem lagi menambah dari sisa masa aktif yang ada.
- Masa aktif habis: session tidak bisa Jalan, dan session yang lagi jalan
  berhenti otomatis.
