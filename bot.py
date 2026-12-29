#!/usr/bin/env python3
"""PRSOCIAL — aplikasi user pr.social, 1 session per pengguna, voucher masa aktif.
Konfigurasi dari file .env di folder yang sama (ADMIN_USERNAME, ADMIN_PASSWORD,
PORT) atau env shell; env shell menang atas .env.
Jalan: pip install instagrapi --break-system-packages, buat .env sekali, lalu
nohup python3 bot.py > bot.log 2>&1 &
Data: prsocial.db (SQLite) + folder data/<username>/ per pengguna.
"""
import base64, hashlib, hmac, json, math, os, re, secrets, sqlite3, threading, time
import urllib.request, urllib.error
from datetime import datetime, timezone, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

WIB = timezone(timedelta(hours=7))
BASE = "https://pr.social"

def _baca_dotenv():
    """Baca .env di folder bot.py (KEY=VALUE per baris, # komentar, kutip boleh).
    Env asli dari shell tetap menang: yang sudah ada di os.environ tidak ditimpa."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
    try:
        with open(path, encoding="utf-8") as f:
            baris_list = f.read().splitlines()
    except OSError:
        return
    for baris in baris_list:
        baris = baris.strip()
        if not baris or baris.startswith("#") or "=" not in baris:
            continue
        kunci, _, nilai = baris.partition("=")
        kunci, nilai = kunci.strip(), nilai.strip()
        if len(nilai) >= 2 and nilai[0] == nilai[-1] and nilai[0] in "'\"":
            nilai = nilai[1:-1]
        if kunci and kunci not in os.environ:
            os.environ[kunci] = nilai

_baca_dotenv()
ADMIN_USER = os.environ.get("ADMIN_USERNAME", "admin")
ADMIN_PASS = os.environ["ADMIN_PASSWORD"]
PORT = int(os.environ.get("PORT", "8080"))
FRONTEND = '<!DOCTYPE html><html lang="id"><head><meta charset="utf-8">\n<meta name="viewport" content="width=device-width,initial-scale=1">\n<title>PRSOCIAL</title>\n<style>\n*{box-sizing:border-box}body{margin:0;font-family:system-ui,sans-serif;background:#0f1220;color:#eef}\nheader{padding:14px 16px;background:#171b31;display:flex;justify-content:space-between;align-items:center;position:sticky;top:0}\nh1{font-size:19px;margin:0}.wrap{padding:14px;max-width:760px;margin:auto}\n.card{background:#1b2038;border-radius:14px;padding:14px;margin-bottom:12px}\ninput,button{width:100%;padding:12px;border-radius:10px;border:1px solid #333a5e;margin:6px 0;background:#12162a;color:#eef;font-size:15px}\nbutton{background:#4f6bff;border:0;font-weight:600;cursor:pointer}\nbutton.abu{background:#2a3050}button.merah{background:#c0392b}button.hijau{background:#1e9e62}\nbutton.wd{width:auto;padding:9px 16px;border-radius:99px;background:#1e9e62;font-size:14px}\n.row{display:flex;gap:8px}.row>*{flex:1}\n.badge{display:inline-block;padding:3px 10px;border-radius:99px;font-size:12px;background:#2a3050}\n.jalan{background:#14532d}.berhenti{background:#4a2030}\n.log{background:#0a0d1a;border-radius:12px;padding:12px;height:280px;overflow:auto;font-family:monospace;font-size:13px;white-space:pre-wrap}\nsmall{color:#9aa3c7}.saldo{color:#78ffaa;font-weight:700}.proses{color:#ffc864;font-weight:700}\n.sisa{font-size:34px;font-weight:800;text-align:center;letter-spacing:1px}\ntable{width:100%;border-collapse:collapse}td{padding:7px 2px;vertical-align:top}\n.spin{display:inline-block;width:14px;height:14px;border:2px solid #fff;border-top-color:transparent;border-radius:50%;animation:putar .7s linear infinite;vertical-align:-2px}\n@keyframes putar{to{transform:rotate(360deg)}}button:disabled{opacity:.6}\n#toast{position:fixed;left:50%;bottom:40px;transform:translateX(-50%);background:#1e9e62;color:#fff;padding:12px 20px;border-radius:99px;display:none;z-index:9;font-weight:600;max-width:92%;text-align:center}\n.logo{width:110px;height:110px;border-radius:24px;display:block;margin:8px auto}\n.kode{font-family:monospace;background:#0a0d1a;padding:8px;border-radius:8px;word-break:break-all}\n</style></head><body>\n<header><h1>⚡ PRSOCIAL</h1><span class="badge jalan" id="konek">● Realtime</span></header>\n<div class="wrap">\n<div class="card" id="loginBox" style="text-align:center">\n<img class="logo" src="/logo.png" alt="PRSOCIAL">\n<b id="judulAuth">Masuk</b>\n<input id="user" placeholder="Username" autocomplete="username">\n<input id="pass" type="password" placeholder="Password" autocomplete="current-password">\n<button id="btnAuth" onclick="auth()">Masuk</button>\n<button class="abu" id="btnGanti" onclick="gantiMode()">Belum punya akun? Daftar</button>\n<small id="loginErr"></small></div>\n\n<div id="appUser" style="display:none">\n <div class="card"><b>⏳ Sisa Masa Aktif</b>\n  <div class="sisa" id="sisaWaktu">00:00:00</div>\n  <div style="text-align:center"><small id="berlakuSampai">Masa aktif habis, redeem voucher dulu bro</small></div>\n  <input id="kodeVoucher" placeholder="Kode voucher">\n  <button class="hijau" onclick="redeem(this)">🎟️ Redeem Voucher</button>\n  <small>Masa aktif jalan terus sejak redeem, walau session berhenti. Redeem lagi nambah dari sisa yang ada.</small></div>\n <div class="card"><b>Saldo</b> <span class="saldo" id="saldoKu" style="float:right">$0.0000</span>\n  <div id="wdStatus"></div>\n  <div class="row"><button class="hijau" onclick="aksi(\'/wd_manual\',this)">💸 WD Manual</button>\n  <button onclick="cekSaldo(this)">🔄 Cek jumlah saldo</button></div></div>\n <div class="card"><b>📱 Session Saya</b> <span class="badge berhenti" id="badgeJalan">Berhenti</span>\n  <div><small>Instagram</small> @<span id="igKu">-</span><br><small>PrSocial</small> @<span id="prKu">-</span></div>\n  <div class="row"><button class="hijau" onclick="aksi(\'/jalan\',this)">▶ Jalan</button>\n  <button class="merah" onclick="aksi(\'/stop\',this)">⏹ Stop</button></div>\n  <button onclick="aksi(\'/cek_instagram\',this)">🔎 Cek Instagram</button>\n  <button class="abu" onclick="pulihkan(this)">🛟 Pulihkan IG</button>\n  <input id="tok" placeholder="Token pr.social">\n  <button class="abu" onclick="kirim(\'/token\',\'tok\',this)">Simpan Token</button>\n  <input id="ses" placeholder="Sessionid Instagram">\n  <button class="abu" onclick="kirim(\'/session\',\'ses\',this)">Simpan Session</button>\n  <button class="merah" id="btnHapus" onclick="hapusSession(this)">🗑 Hapus Session</button>\n  <b>Output</b> <span class="badge berhenti" id="badgeLive">● OFF</span>\n  <span style="float:right;cursor:pointer" onclick="hapusLog()">🗑</span>\n  <div class="log" id="log0"></div></div>\n <div class="card"><b>🔔 Notifikasi Aplikasi</b><br>\n  <small>Session yang tadinya jalan terus berhenti, notif ⚠️ langsung muncul di HP. Izinkan notifikasi pas pertama buka aplikasi.</small></div>\n <button class="abu" onclick="logout()">Logout</button>\n</div>\n\n<div id="appAdmin" style="display:none">\n <div class="card"><b>🎟️ Generate Voucher</b>\n  <input id="vJam" type="number" min="1" placeholder="Nominal jam (mis. 24)">\n  <input id="vJumlah" type="number" min="1" max="100" placeholder="Jumlah kode (mis. 5)">\n  <button class="hijau" onclick="generateVoucher(this)">Generate Voucher</button>\n  <div id="voucherBaru"></div></div>\n <div class="card"><b>Daftar Voucher</b><table id="tabelVoucher"></table></div>\n <div class="card"><b>Pengguna Terdaftar</b><table id="tabelUser"></table></div>\n <button class="abu" onclick="logout()">Logout</button>\n</div>\n</div>\n<div id="toast"></div>\n<script>\nlet S=location.origin.startsWith(\'http\')?location.origin:\'https://vps-resta.tokenkoding.xyz\';\nlet T=localStorage.getItem(\'token\')||\'\',role=localStorage.getItem(\'role\')||\'\',mode=\'masuk\';\nlet masaAktifSampai=0,logArr=[],logId=new Set(),dari=0,lokalKe=0,cekProses=false,yakinHapus=0;\nfunction toast(t){const el=document.getElementById(\'toast\');el.textContent=t;el.style.display=\'block\';setTimeout(()=>el.style.display=\'none\',2600)}\nfunction gantiMode(){mode=mode==\'masuk\'?\'daftar\':\'masuk\';\n judulAuth.textContent=mode==\'masuk\'?\'Masuk\':\'Daftar Akun Baru\';\n btnAuth.textContent=mode==\'masuk\'?\'Masuk\':\'Daftar\';\n btnGanti.textContent=mode==\'masuk\'?\'Belum punya akun? Daftar\':\'Sudah punya akun? Masuk\';loginErr.textContent=\'\'}\nasync function api(path,opt={}){opt.headers={...(opt.headers||{}),\'Content-Type\':\'application/json\',Authorization:\'Bearer \'+T};\n const ac=new AbortController();opt.signal=ac.signal;setTimeout(()=>ac.abort(),15000);\n const r=await fetch(S+path,opt);const d=await r.json().catch(()=>({}));\n if(r.status==401&&path!=\'/login\'&&path!=\'/daftar\'){localStorage.clear();location.reload();throw \'login\'}\n if(!r.ok)throw d.error||\'gagal\';return d}\nasync function auth(){try{const d=await api(mode==\'masuk\'?\'/login\':\'/daftar\',{method:\'POST\',\n body:JSON.stringify({username:user.value.trim(),password:pass.value})});\n T=d.token;role=d.role;localStorage.setItem(\'token\',T);localStorage.setItem(\'role\',role);\n if(window.Android&&Android.simpanToken)Android.simpanToken(T);mulai()}\n catch(e){loginErr.textContent=\'Gagal: \'+e}}\nfunction logout(){api(\'/logout\',{method:\'POST\',body:\'{}\'}).catch(()=>{});\n localStorage.clear();if(window.Android&&Android.simpanToken)Android.simpanToken(\'\');location.reload()}\nfunction sibuk(btn,on){if(!btn)return;if(on){btn.disabled=true;btn.dataset.asli=btn.innerHTML;\n btn.innerHTML=\'<span class="spin"></span> Memproses...\'}else{btn.disabled=false;btn.innerHTML=btn.dataset.asli}}\nfunction keterangan(teks){const jam=new Date().toTimeString().slice(0,8);\n tambahLog(\'L\'+(++lokalKe),Date.now()/1000,\'[\'+jam+\'] \'+teks+\'\\n\');gambarLog()}\nasync function aksi(path,btn){if(btn&&btn.disabled)return;sibuk(btn,true);\n keterangan(path==\'/jalan\'?\'▶ Jalan diminta...\':path==\'/stop\'?\'Stop diminta, misi yang lagi dikerjakan diselesaikan dulu baru berhenti\':\n path==\'/cek_instagram\'?\'Lagi cek Instagram...\':path==\'/wd_manual\'?\'💸 WD manual diminta...\':\'Memproses...\');\n try{await api(path,{method:\'POST\',body:\'{}\'});toast(\'✅ Berhasil\');status();log()}\n catch(e){toast(\'❌ \'+e)}finally{sibuk(btn,false)}}\nasync function kirim(path,id,btn){const el=document.getElementById(id),v=el.value.trim();\n if(!v){toast(\'Isi dulu bro\');return}if(btn.disabled)return;sibuk(btn,true);\n keterangan(path==\'/token\'?\'🔑 Token pr disimpan, lagi cek username...\':\'📱 Sessionid IG disimpan, lagi cek username...\');\n try{await api(path,{method:\'POST\',body:JSON.stringify({value:v})});el.value=\'\';toast(\'✅ Berhasil tersimpan\');status();log()}\n catch(e){toast(\'❌ \'+e)}finally{sibuk(btn,false)}}\nasync function redeem(btn){const v=kodeVoucher.value.trim();if(!v){toast(\'Isi kode voucher dulu bro\');return}\n if(btn.disabled)return;sibuk(btn,true);\n try{const d=await api(\'/redeem\',{method:\'POST\',body:JSON.stringify({kode:v})});\n  kodeVoucher.value=\'\';toast(\'🎟️ Voucher berhasil, masa aktif +\'+d.jam+\' jam\');status()}\n catch(e){toast(\'❌ \'+e)}finally{sibuk(btn,false)}}\nasync function cekSaldo(btn){if(btn.disabled)return;sibuk(btn,true);cekProses=true;gambarSaldo(null);\n try{await api(\'/cek_saldo\',{method:\'POST\',body:\'{}\'});toast(\'✅ Berhasil\')}\n catch(e){toast(\'❌ \'+e)}finally{cekProses=false;sibuk(btn,false);status()}}\nasync function pulihkan(btn){if(btn.disabled)return;sibuk(btn,true);\n try{const d=await api(\'/pulihkan\',{method:\'POST\',body:\'{}\'});\n  if(d.sessionid&&window.Android&&Android.pulihkan)Android.pulihkan(d.sessionid);\n  else toast(\'Update APK dulu bro buat fitur ini\')}\n catch(e){toast(\'❌ \'+e)}finally{sibuk(btn,false)}}\nfunction hapusSession(btn){if(Date.now()-yakinHapus<5000){yakinHapus=0;aksi(\'/hapus_session\',btn)}\n else{yakinHapus=Date.now();btn.textContent=\'⚠️ Yakin hapus? Pencet lagi\';btn.style.background=\'#e67e22\';\n  setTimeout(()=>{btn.textContent=\'🗑 Hapus Session\';btn.style.background=\'\'},5000)}}\nasync function hapusLog(){await api(\'/hapus_log\',{method:\'POST\',body:\'{}\'});logArr=[];logId.clear();gambarLog()}\nfunction tambahLog(id,ts,teks){if(logId.has(id))return;logId.add(id);logArr.push({ts,teks});\n logArr.sort((a,b)=>a.ts-b.ts);if(logArr.length>1000)logArr=logArr.slice(-1000)}\nfunction gambarLog(){const el=document.getElementById(\'log0\');if(!el)return;\n const isi=logArr.map(l=>l.teks).join(\'\');if(el.textContent!=isi){el.textContent=isi;el.scrollTop=el.scrollHeight}}\nfunction gambarSaldo(s){if(cekProses){saldoKu.innerHTML=\'<span class="proses">Process</span>\';\n wdStatus.innerHTML=\'<span class="proses">Process</span>\';return}\n if(!s)return;saldoKu.textContent=\'$\'+(s.saldo||0).toFixed(4);\n wdStatus.innerHTML=s.wd_antre===null||s.wd_antre===undefined?\'\':s.wd_antre?\n  \'<span class="proses">⏳ Antre \'+s.wd_antre+\'</span>\':\'<span class="saldo">✅ Bisa WD</span>\'}\nfunction hitungSisa(){const sisa=Math.max(0,Math.floor(masaAktifSampai-Date.now()/1000));\n const j=String(Math.floor(sisa/3600)).padStart(2,\'0\'),m=String(Math.floor(sisa%3600/60)).padStart(2,\'0\'),\n d=String(sisa%60).padStart(2,\'0\');sisaWaktu.textContent=j+\':\'+m+\':\'+d;\n berlakuSampai.textContent=sisa>0?\'Berlaku sampai \'+new Date(masaAktifSampai*1000).toLocaleString(\'id-ID\'):\n  \'Masa aktif habis, redeem voucher dulu bro\'}\nasync function status(){try{const d=await api(\'/status\');\n if(d.role==\'admin\'){gambarAdmin(d);return}\n masaAktifSampai=d.masa_aktif_sampai||0;hitungSisa();gambarSaldo(d);\n igKu.textContent=d.instagram;prKu.textContent=d.prsocial;\n badgeJalan.textContent=d.jalan?(d.stop?\'Mau berhenti\':\'Jalan\'):\'Berhenti\';\n badgeJalan.className=\'badge \'+(d.jalan?\'jalan\':\'berhenti\');\n badgeLive.textContent=d.jalan?\'● LIVE\':\'● OFF\';\n badgeLive.className=\'badge \'+(d.jalan?\'jalan\':\'berhenti\')}catch(e){}}\nfunction sisaTeks(sampai){const sisa=Math.max(0,Math.floor(sampai-Date.now()/1000));\n if(!sisa)return \'<span class="proses">habis</span>\';\n return Math.floor(sisa/3600)+\'j \'+Math.floor(sisa%3600/60)+\'m\'}\nfunction gambarAdmin(d){\n tabelVoucher.innerHTML=d.voucher.map(v=>\'<tr><td><div class="kode">\'+v.kode+\'</div><small>\'+v.jam+\' jam · \'+\n  (v.status==\'belum\'?\'Belum dipakai\':\'Sudah diredeem\'+(v.oleh?\' oleh \'+v.oleh:\'\'))+\'</small></td>\'+\n  \'<td style="text-align:right"><button class="wd" onclick="salin(\\\'\'+v.kode+\'\\\')">Salin</button></td></tr>\').join(\'\')||\n  \'<tr><td><small>Belum ada voucher</small></td></tr>\';\n tabelUser.innerHTML=d.pengguna.map(u=>\'<tr><td><b>\'+u.username+\'</b><br><small>IG @\'+u.instagram+\n  \' · \'+(u.jalan?\'Jalan\':\'Berhenti\')+\'</small></td><td style="text-align:right">Sisa \'+sisaTeks(u.masa_aktif_sampai)+\'</td></tr>\').join(\'\')||\n  \'<tr><td><small>Belum ada pengguna</small></td></tr>\'}\nfunction salin(kode){if(navigator.clipboard)navigator.clipboard.writeText(kode);toast(\'📋 Kode tersalin\')}\nasync function generateVoucher(btn){const jam=parseInt(vJam.value),jumlah=parseInt(vJumlah.value)||1;\n if(!jam||jam<1){toast(\'Isi nominal jam dulu bro\');return}if(btn.disabled)return;sibuk(btn,true);\n try{const d=await api(\'/admin/voucher\',{method:\'POST\',body:JSON.stringify({jam,jumlah})});\n  voucherBaru.innerHTML=d.kode.map(k=>\'<div class="kode" style="margin:6px 0">\'+k+\n   \' <button class="wd" style="float:right" onclick="salin(\\\'\'+k+\'\\\')">Salin</button></div>\').join(\'\');\n  toast(\'🎟️ \'+d.kode.length+\' voucher dibuat\');status()}\n catch(e){toast(\'❌ \'+e)}finally{sibuk(btn,false)}}\nasync function log(){try{const d=await api(\'/log?dari=\'+dari);\n if(d.total<dari){dari=0;return}\n d.log.forEach(l=>tambahLog(l.id,l.ts||0,\'[\'+l.waktu+\'] \'+l.teks+\'\\n\'));\n dari=Math.max(dari,d.total);gambarLog()}catch(e){}}\nlet es=null;\nfunction stream(){if(es)es.close();\n es=new EventSource(S+\'/stream?dari=\'+dari+\'&token=\'+encodeURIComponent(T));\n es.onopen=()=>konek.textContent=\'● Realtime\';\n es.onmessage=e=>{try{const l=JSON.parse(e.data);tambahLog(l.id,l.ts||0,\'[\'+l.waktu+\'] \'+l.teks+\'\\n\');\n  dari=Math.max(dari,l.id);gambarLog()}catch(_){}};\n es.onerror=()=>{konek.textContent=\'○ Nyambung ulang...\';es.close();setTimeout(stream,2000)}}\ndocument.addEventListener(\'visibilitychange\',()=>{if(!document.hidden){log();status()}});\nfunction mulai(){loginBox.style.display=\'none\';\n if(role==\'admin\'){appAdmin.style.display=\'block\';status();setInterval(status,5000)}\n else{appUser.style.display=\'block\';status();log().then(stream);\n  setInterval(status,5000);setInterval(hitungSisa,1000)}}\nif(T&&role){if(window.Android&&Android.simpanToken)Android.simpanToken(T);mulai()}\n</script></body></html>\n'
LOGO_B64 = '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'

# ---------- Database ----------
DB_LOCK = threading.RLock()
def db():
    c = sqlite3.connect("prsocial.db"); c.row_factory = sqlite3.Row
    return c
def init_db():
    with DB_LOCK, db() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS users(
          username TEXT PRIMARY KEY, password_hash TEXT NOT NULL,
          masa_aktif_sampai REAL NOT NULL DEFAULT 0, dibuat REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS vouchers(
          kode TEXT PRIMARY KEY, jam INTEGER NOT NULL,
          status TEXT NOT NULL DEFAULT 'belum',
          diredeem_oleh TEXT, waktu_redeem REAL, dibuat REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS login_tokens(
          token TEXT PRIMARY KEY, username TEXT NOT NULL,
          role TEXT NOT NULL, dibuat REAL NOT NULL);
        """)
def hash_password(password, salt=None):
    salt = salt or secrets.token_hex(16)
    h = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 200_000).hex()
    return f"pbkdf2${salt}${h}"
def cek_password(password, tersimpan):
    try:
        _, salt, _ = tersimpan.split("$")
        return hmac.compare_digest(hash_password(password, salt), tersimpan)
    except Exception:
        return False
def masa_aktif_sampai(username):
    with DB_LOCK, db() as c:
        r = c.execute("SELECT masa_aktif_sampai FROM users WHERE username=?", (username,)).fetchone()
    return r["masa_aktif_sampai"] if r else 0
def masa_aktif_habis(username):
    return masa_aktif_sampai(username) <= time.time()

# ---------- State per pengguna ----------
def folder_user(username):
    d = os.path.join("data", username); os.makedirs(d, exist_ok=True); return d
def berkas(username, nama):
    return os.path.join(folder_user(username), nama)
def baca_berkas(username, nama, bawaan="-"):
    p = berkas(username, nama)
    return open(p).read().strip() if os.path.exists(p) and open(p).read().strip() else bawaan

AKUN = {}   # username -> state session
LOG = []; LOG_SEQ = 0; LOG_COND = threading.Condition()
NOTIF = {}; NOTIF_SEQ = 0
def state(username):
    if username not in AKUN:
        AKUN[username] = {"jalan": False, "stop": False, "wd_jalan": False, "total": 0,
                          "saldo": 0, "wd_antre": None,
                          "username": baca_berkas(username, "username.txt"),
                          "pr_username": baca_berkas(username, "pr_username.txt")}
    return AKUN[username]

def kirim(username, text):
    global LOG_SEQ
    with LOG_COND:
        LOG_SEQ += 1
        LOG.append({"id": LOG_SEQ, "ts": time.time(), "user": username,
                    "waktu": datetime.now(WIB).strftime("%H:%M:%S"), "teks": text})
        del LOG[:-2000]; LOG_COND.notify_all()
    if any(k in text for k in ("STOP butuh verifikasi", "Gagal mulai", "Berhenti",
                               "Masa aktif habis")):
        rendah = text.lower()
        if any(k in rendah for k in ("suspended", "account_disabled")):
            isi = "IG suspend, pencet 🛟 Pulihkan IG"
        elif any(k in rendah for k in ("challenge", "checkpoint", "manual verification")):
            isi = "IG minta verifikasi, pencet 🛟 Pulihkan IG"
        elif "login_required" in rendah or "login ulang" in rendah:
            isi = "session mati, ambil sessionid baru"
        elif "masa aktif habis" in rendah:
            isi = "masa aktif habis, redeem voucher lagi"
        elif "gagal mulai" in rendah:
            isi = "gagal mulai, cek output lalu Jalan lagi"
        else:
            isi = "berhenti sesuai perintah"
        catat_notif(username, "⚠️ Session berhenti",
                    f"IG @{state(username).get('username','-')} · {isi}")
def catat_notif(username, judul, isi):
    global NOTIF_SEQ
    NOTIF_SEQ += 1
    NOTIF.setdefault(username, []).append(
        {"id": NOTIF_SEQ, "judul": judul, "isi": isi,
         "waktu": datetime.now(WIB).strftime("%H:%M")})
    del NOTIF[username][:-50]

# ---------- pr.social (stdlib saja) ----------
class Balasan:
    def __init__(self, status_code, text):
        self.status_code = status_code; self.text = text
    def json(self):
        return json.loads(self.text)
class PrSession:
    def __init__(self, username):
        self.token = open(berkas(username, "pr_token.txt")).read().strip()
    def _minta(self, metode, url, data=None):
        headers = {"User-Agent": "Mozilla/5.0 (Linux; Android 13) Chrome/120 Mobile",
                   "Referer": BASE + "/tasks",
                   "Cookie": f"token={self.token}; door=new"}
        body = None
        if data is not None:
            body = json.dumps(data).encode(); headers["Content-Type"] = "application/json"
        req = urllib.request.Request(url, data=body, headers=headers, method=metode)
        try:
            with urllib.request.urlopen(req, timeout=25) as r:
                return Balasan(r.status, r.read().decode("utf-8", "replace"))
        except urllib.error.HTTPError as e:
            return Balasan(e.code, e.read().decode("utf-8", "replace"))
    def get(self, url, timeout=25):
        return self._minta("GET", url)
    def post(self, url, json=None, timeout=25):
        return self._minta("POST", url, json if json is not None else {})

def cek_pr_username(s, username):
    try:
        html = s.get(BASE + "/tasks?net=instagram").text
        for pola in (r'"username"\s*:\s*"([A-Za-z0-9._-]+)"',
                     r'"user_name"\s*:\s*"([A-Za-z0-9._-]+)"',
                     r'data-username="([A-Za-z0-9._-]+)"',
                     r'href="/(?:profile|user)/([A-Za-z0-9._-]+)"'):
            m = re.search(pola, html)
            if m:
                state(username)["pr_username"] = m.group(1)
                open(berkas(username, "pr_username.txt"), "w").write(m.group(1))
                return m.group(1)
    except Exception:
        pass
    return None

# ---------- Instagram: instagrapi ----------
def ig_client(username):
    from instagrapi import Client
    cl = Client(); cl.delay_range = [2, 5]; cl.request_timeout = 20
    sj = berkas(username, "session.json")
    if os.path.exists(sj):
        cl.load_settings(sj); cl.get_timeline_feed()
    else:
        cl.login_by_sessionid(open(berkas(username, "sessionid.txt")).read().strip())
        cl.dump_settings(sj); os.chmod(sj, 0o600)
    try:
        nama = cl.username or cl.account_info().username
        if nama:
            state(username)["username"] = nama
            open(berkas(username, "username.txt"), "w").write(nama)
    except Exception:
        pass
    return cl
def cek_username(username, sessionid):
    from instagrapi import Client
    cl = Client(); cl.delay_range = [2, 5]; cl.request_timeout = 20
    cl.login_by_sessionid(sessionid)
    nama = cl.username or cl.account_info().username
    sj = berkas(username, "session.json")
    cl.dump_settings(sj); os.chmod(sj, 0o600)
    return nama
def cari_uid(cl, handle):
    try:
        return cl.user_id_from_username(handle)
    except Exception:
        return str(cl.user_info_by_username_v1(handle).pk)
def aktivitas_normal(cl, username, st):
    if time.time() - st.get("feed_terakhir", 0) < 60:
        return
    st["feed_terakhir"] = time.time()
    try:
        cl.get_timeline_feed(); kirim(username, "Aktivitas normal IG, lihat feed")
    except Exception:
        pass
def tidur(st, detik):
    akhir = time.time() + detik
    while time.time() < akhir and not st["stop"]:
        time.sleep(min(1, akhir - time.time()))
def check_atau_cancel(s, username, tid):
    try:
        r = s.post(f"{BASE}/api/tasks/{tid}/api-check", json={})
        if r.status_code < 400:
            kirim(username, "Check misi sebelumnya terkirim"); return True
    except Exception:
        pass
    try: s.post(f"{BASE}/api/tasks/{tid}/cancel", json={})
    except Exception: pass
    kirim(username, "Misi sebelumnya dibatalkan"); return False

# ---------- Loop misi (logika sama aplikasi lama, per pengguna) ----------
def loop(username):
    st = state(username)
    try:
        s = PrSession(username); cek_pr_username(s, username); cl = ig_client(username)
    except Exception as e:
        st["jalan"] = False; st["stop"] = False
        kirim(username, f"Gagal mulai: {e!r}"); return
    pend = berkas(username, "pending.txt")
    if os.path.exists(pend):
        sisa = open(pend).read().strip()
        if sisa.isdigit(): check_atau_cancel(s, username, sisa)
        try: os.remove(pend)
        except Exception: pass
    kirim(username, "Nonstop mulai")
    error_beruntun = 0; perlu_restart = False
    tid_terakhir = None; sudah_dibereskan = set(); gagal_start = 0
    pending = None
    while not st["stop"] or pending:
        if not pending and masa_aktif_habis(username):
            kirim(username, "⏳ Masa aktif habis, session berhenti otomatis. Redeem voucher lagi buat lanjut")
            break
        tid = None; sudah_follow = False
        try:
            if perlu_restart:
                try:
                    s = PrSession(username); cek_pr_username(s, username); cl = ig_client(username)
                    perlu_restart = False; error_beruntun = 0
                    kirim(username, "Restart otomatis berhasil, lanjut jalan")
                except Exception as e:
                    rendah = repr(e).lower()
                    if any(k in rendah for k in ("challengerequired", "manual verification", "checkpoint",
                                                   "challenge", "login_required", "suspended", "account_disabled")):
                        st["stop"] = True
                        kirim(username, f"STOP butuh verifikasi/login ulang: {e!r}"); break
                    kirim(username, f"Gagal restart otomatis, coba lagi 60s: {e!r}")
                    tidur(st, 60); continue
            if pending:
                tid, handle, reward = pending; sudah_follow = True
                r = s.post(f"{BASE}/api/tasks/{tid}/api-check", json={})
                pending = None
                st["total"] += 1; error_beruntun = 0
                kirim(username, f"@{handle} {'OK' if r.status_code < 400 else 'GAGAL'} +${reward} | Total {st['total']}")
                if not st["stop"]:
                    kirim(username, "Cooldown script 30s"); tidur(st, 30)
                continue
            r = s.get(BASE + "/tasks?net=instagram")
            kandidat = re.findall(r'\{"id":(\d+),"platform":"instagram","action":"follow"[^}]*"target":"@([A-Za-z0-9._]+)","reward":([\d.]+)', r.text)
            if not kandidat:
                if time.time() - st.get("pool_terakhir", 0) >= 60:
                    st["pool_terakhir"] = time.time()
                    kirim(username, "Pool kering, cari lagi 5s")
                aktivitas_normal(cl, username, st); tidur(st, 5); continue
            mulai = False
            for tid, handle, reward in kandidat[:20]:
                if st["stop"]: break
                r = s.post(f"{BASE}/api/tasks/{tid}/start", json={})
                if r.status_code == 429:
                    w = re.search(r'"wait_sec":(\d+)', r.text)
                    tunggu = int(w.group(1)) + 1 if w else 5
                    kirim(username, f"Cooldown pr.social {tunggu}s")
                    aktivitas_normal(cl, username, st); tidur(st, tunggu); break
                if r.status_code < 400:
                    mulai = True; break
            if not mulai:
                if r.status_code != 429:
                    if tid_terakhir and tid_terakhir not in sudah_dibereskan:
                        sudah_dibereskan.add(tid_terakhir)
                        kirim(username, "Semua misi gagal start, bereskan misi sebelumnya dulu")
                        check_atau_cancel(s, username, tid_terakhir)
                    else:
                        gagal_start += 1
                        if gagal_start == 1 or gagal_start % 12 == 0:
                            kirim(username, f"Semua misi gagal start (HTTP {r.status_code}), cari lagi 5s")
                    aktivitas_normal(cl, username, st); tidur(st, 5)
                continue
            gagal_start = 0; tid_terakhir = tid
            open(pend, "w").write(str(tid))
            uid = cari_uid(cl, handle)
            if not cl.user_follow(uid):
                s.post(f"{BASE}/api/tasks/{tid}/cancel", json={})
                try: os.remove(pend)
                except Exception: pass
                kirim(username, f"@{handle} GAGAL follow, task dibatalkan"); continue
            sudah_follow = True
            pending = (tid, handle, reward)
            time.sleep(3)
            r = s.post(f"{BASE}/api/tasks/{tid}/api-check", json={})
            pending = None
            try: os.remove(pend)
            except Exception: pass
            if r.status_code >= 400:
                try: s.post(f"{BASE}/api/tasks/{tid}/cancel", json={})
                except Exception: pass
                kirim(username, f"@{handle} GAGAL check, task dibatalkan"); continue
            st["total"] += 1; error_beruntun = 0
            kirim(username, f"@{handle} OK +${reward} | Total {st['total']}")
            if not st["stop"]:
                kirim(username, "Cooldown script 30s"); tidur(st, 30)
        except Exception as e:
            if tid and not sudah_follow:
                try: s.post(f"{BASE}/api/tasks/{tid}/cancel", json={})
                except Exception: pass
                try: os.remove(pend)
                except Exception: pass
            rendah = repr(e).lower()
            if "growth_friction_dialog" in rendah:
                kirim(username, "IG rem pertumbuhan, diam 60s lanjut lagi")
                tidur(st, 60); continue
            if any(k in rendah for k in ("challenge_required", "checkpoint_required", "challengerequired",
                                           "manual verification", "checkpoint", "challenge",
                                           "login_required", "suspended", "account_disabled")):
                st["stop"] = True
                kirim(username, f"STOP butuh verifikasi/login ulang: {e!r}"); break
            if "feedback_required" in rendah:
                kirim(username, "IG membatasi aksi, diam 30 menit lalu coba lagi sendiri")
                tidur(st, 1800); continue
            error_beruntun += 1
            tunggu = min(15 * (2 ** min(error_beruntun - 1, 3)), 120)
            perlu_restart = True
            kirim(username, f"Error sementara, task dibatalkan, restart otomatis {tunggu}s: {e!r}")
            tidur(st, tunggu); continue
    st["jalan"] = False; st["stop"] = False
    kirim(username, "Berhenti")

# ---------- Saldo & WD ----------
def saldo_pr(s):
    html = s.get(BASE + "/wallet").text
    m = re.findall(r'"balance"\s*:\s*([0-9]+(?:\.[0-9]+)?)', html) or re.findall(r'\$([0-9]+\.[0-9]{2,4})', html)
    return float(m[0]) if m else None
def antre_wd(s):
    daftar = s.get(BASE + "/api/wallet/withdrawals").json()
    hasil = []
    def cek(o):
        if isinstance(o, dict):
            status = str(o.get("status", ""))
            if any(k in status.lower() for k in ("pending", "queue", "hold", "processing", "waiting")):
                hasil.append((status, o.get("amount") or o.get("value") or o.get("sum")))
            for v in o.values(): cek(v)
        elif isinstance(o, list):
            for v in o: cek(v)
    cek(daftar)
    return hasil[0] if hasil else None
def cek_wd(username, manual=False):
    label = "WD manual" if manual else "WD otomatis"
    lagi = "" if manual else ", cek lagi 20 menit lagi"
    if not os.path.exists(berkas(username, "pr_token.txt")):
        kirim(username, f"{label}: belum ada token pr"); return
    try:
        s = PrSession(username); saldo = saldo_pr(s)
        if saldo is None:
            kirim(username, f"{label}: saldo tidak kebaca{lagi}"); return
        bisa = math.floor(saldo * 100) / 100
        if bisa < 0.10:
            kirim(username, f"{label}: saldo ${saldo:.4f} belum cukup{lagi}"); return
        try:
            antre = antre_wd(s)
            if antre:
                kirim(username, f"{label}: WD sebelumnya masih antre ({antre[0]}), dilewati{lagi}"); return
        except Exception:
            pass
        addr = ""
        for url in (BASE + "/api/wallet/withdraw-info", BASE + "/wallet"):
            try:
                m = re.search(r"0x[a-fA-F0-9]{40}", s.get(url).text)
                if m: addr = m.group(0); break
            except Exception:
                pass
        if not addr:
            kirim(username, f"{label} gagal: alamat tersimpan tidak ketemu"); return
        r = s.post(BASE + "/api/wallet/withdraw",
                   json={"amount": bisa, "wallet_address": addr, "method": "usdt_bep20"})
        if r.status_code < 400:
            kirim(username, f"{label} ${bisa:.2f} USDT BSC terkirim")
        else:
            kirim(username, f"{label} gagal: {r.status_code} {r.text[:200]}")
    except Exception as e:
        kirim(username, f"{label} error{lagi}: {e!r}")
def cek_saldo(username):
    st = state(username)
    try:
        if not os.path.exists(berkas(username, "pr_token.txt")):
            st["saldo"] = 0; st["wd_antre"] = None
        else:
            s = PrSession(username); saldo = saldo_pr(s)
            if saldo is not None: st["saldo"] = saldo
            try:
                antre = antre_wd(s)
                st["wd_antre"] = (f"${float(antre[1]):.2f}" if antre and antre[1] is not None
                                  else "" if not antre else "")
            except Exception:
                pass
    except Exception:
        pass
    kirim(username, "Cek jumlah saldo selesai")
def wd_otomatis(username):
    st = state(username); st["wd_jalan"] = True
    try:
        while st["jalan"] and not st["stop"]:
            for _ in range(240):
                if not st["jalan"] or st["stop"]: return
                time.sleep(5)
            if not st["jalan"] or st["stop"]: return
            cek_wd(username)
    finally:
        st["wd_jalan"] = False
def jalan(username):
    st = state(username)
    if masa_aktif_habis(username):
        kirim(username, "⏳ Masa aktif habis, redeem voucher dulu baru bisa Jalan")
        return False
    if not st["jalan"]:
        st["jalan"] = True; st["stop"] = False
        threading.Thread(target=loop, daemon=True, args=(username,)).start()
        if not st["wd_jalan"]:
            threading.Thread(target=wd_otomatis, daemon=True, args=(username,)).start()
    elif st["stop"]:
        st["stop"] = False
        kirim(username, "Stop dibatalkan, lanjut jalan")
    return True
def minta_stop(username):
    st = state(username)
    if st["jalan"]:
        st["stop"] = True
        kirim(username, "Stop diminta, misi yang lagi dikerjakan diselesaikan dulu baru berhenti")
    else:
        kirim(username, "Sudah berhenti")
def cek_instagram(username):
    st = state(username)
    if st["jalan"]:
        kirim(username, "🔎 Session lagi jalan, cek Instagram dilewati"); return
    if not os.path.exists(berkas(username, "session.json")) and \
       not os.path.exists(berkas(username, "sessionid.txt")):
        kirim(username, "🔎 Belum ada session IG"); return
    try:
        from instagrapi import Client
        cl = Client(); cl.delay_range = [2, 5]; cl.request_timeout = 20
        sj = berkas(username, "session.json")
        if os.path.exists(sj): cl.load_settings(sj)
        else: cl.login_by_sessionid(open(berkas(username, "sessionid.txt")).read().strip())
        info = cl.account_info()
        nama = getattr(info, "username", None) or st["username"]
        kirim(username, f"🔎 Cek Instagram\n📱 @{nama} • ✅ Bisa login, normal")
    except Exception as e:
        rendah = repr(e).lower()
        if any(k in rendah for k in ("suspended", "account_disabled", "disabled")):
            hasil = "⛔ Masih suspend"
        elif any(k in rendah for k in ("challenge_required", "checkpoint_required", "challenge")):
            hasil = "⚠️ Kena verifikasi/challenge"
        elif "login_required" in rendah:
            hasil = "🔑 Session mati, perlu login ulang"
        elif "feedback_required" in rendah:
            hasil = "⚠️ IG membatasi aksi akun ini"
        else:
            hasil = f"❓ Error cek: {e!r}"[:200]
        kirim(username, f"🔎 Cek Instagram\n📱 @{st['username']} • {hasil}")
def penjaga_masa_aktif():
    # Session jalan tapi masa aktif habis di tengah jalan: berhenti otomatis.
    while True:
        time.sleep(10)
        for username, st in list(AKUN.items()):
            if st["jalan"] and not st["stop"] and masa_aktif_habis(username):
                st["stop"] = True
                kirim(username, "⏳ Masa aktif habis, session berhenti otomatis. Redeem voucher lagi buat lanjut")

# ---------- Server ----------
def buat_token(username, role):
    token = secrets.token_hex(32)
    with DB_LOCK, db() as c:
        c.execute("INSERT INTO login_tokens VALUES (?,?,?,?)",
                  (token, username, role, time.time()))
    return token
def siapa(token):
    if not token: return None
    with DB_LOCK, db() as c:
        r = c.execute("SELECT username, role FROM login_tokens WHERE token=?",
                      (token,)).fetchone()
    return (r["username"], r["role"]) if r else None

def main():
    init_db()
    threading.Thread(target=penjaga_masa_aktif, daemon=True).start()
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a): pass
        def balas(self, kode, obj):
            body = json.dumps(obj).encode()
            self.send_response(kode)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers(); self.wfile.write(body)
        def body(self):
            try: return json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            except Exception: return {}
        def auth(self):
            h = self.headers.get("Authorization", "")
            return siapa(h[7:] if h.startswith("Bearer ") else "")
        def do_GET(self):
            u = urlparse(self.path); q = parse_qs(u.query)
            if u.path == "/":
                body = FRONTEND.encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers(); self.wfile.write(body); return
            if u.path == "/logo.png":
                body = base64.b64decode(LOGO_B64)
                self.send_response(200)
                self.send_header("Content-Type", "image/png")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers(); self.wfile.write(body); return
            if u.path == "/stream":
                s = siapa(q.get("token", [""])[0])
                if not s or s[1] != "user":
                    return self.balas(401, {"error": "login dulu"})
                username = s[0]; dari = int(q.get("dari", ["0"])[0])
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Cache-Control", "no-cache")
                self.send_header("X-Accel-Buffering", "no")
                self.end_headers()
                try:
                    while True:
                        with LOG_COND:
                            baru = [l for l in LOG if l["id"] > dari and l["user"] == username]
                            if not baru:
                                LOG_COND.wait(10)
                                baru = [l for l in LOG if l["id"] > dari and l["user"] == username]
                        if baru:
                            for l in baru:
                                self.wfile.write(f"data: {json.dumps(l)}\n\n".encode())
                                dari = l["id"]
                        else:
                            self.wfile.write(b": ping\n\n")
                        self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError):
                    pass
                return
            s = self.auth()
            if not s: return self.balas(401, {"error": "login dulu"})
            username, role = s
            if u.path == "/status":
                if role == "admin":
                    with DB_LOCK, db() as c:
                        v = [dict(r) for r in c.execute(
                            "SELECT kode, jam, status, diredeem_oleh AS oleh FROM vouchers ORDER BY dibuat DESC LIMIT 200")]
                        pengguna = []
                        for r in c.execute("SELECT username, masa_aktif_sampai FROM users ORDER BY dibuat"):
                            st = state(r["username"])
                            pengguna.append({"username": r["username"],
                                             "masa_aktif_sampai": r["masa_aktif_sampai"],
                                             "instagram": st["username"], "jalan": st["jalan"]})
                    return self.balas(200, {"role": "admin", "voucher": v, "pengguna": pengguna})
                st = state(username)
                return self.balas(200, {"role": "user", "username": username,
                    "masa_aktif_sampai": masa_aktif_sampai(username),
                    "jalan": st["jalan"], "stop": st["stop"],
                    "instagram": st["username"], "prsocial": st["pr_username"],
                    "saldo": st["saldo"], "wd_antre": st["wd_antre"]})
            if role != "user": return self.balas(403, {"error": "khusus pengguna"})
            if u.path == "/notif":
                dari = int(q.get("dari", ["0"])[0])
                return self.balas(200, {"notif": [x for x in NOTIF.get(username, [])
                                                  if x["id"] > dari],
                                        "total": NOTIF_SEQ})
            if u.path == "/log":
                dari = int(q.get("dari", ["0"])[0])
                return self.balas(200, {"log": [l for l in LOG
                                                if l["id"] > dari and l["user"] == username],
                                        "total": LOG_SEQ})
            return self.balas(404, {"error": "tidak ada"})
        def do_POST(self):
            u = urlparse(self.path); b = self.body()
            if u.path in ("/daftar", "/login"):
                username = str(b.get("username", "")).strip().lower()
                password = str(b.get("password", ""))
                if username == ADMIN_USER.lower():
                    if u.path == "/login" and hmac.compare_digest(password, ADMIN_PASS):
                        return self.balas(200, {"token": buat_token(ADMIN_USER, "admin"),
                                                "role": "admin"})
                    return self.balas(401, {"error": "username/password salah"})
                if not re.fullmatch(r"[a-z0-9_]{3,24}", username):
                    return self.balas(400, {"error": "username 3-24 huruf kecil/angka/underscore"})
                if len(password) < 6:
                    return self.balas(400, {"error": "password minimal 6 karakter"})
                with DB_LOCK, db() as c:
                    r = c.execute("SELECT password_hash FROM users WHERE username=?",
                                  (username,)).fetchone()
                    if u.path == "/daftar":
                        if r: return self.balas(400, {"error": "username sudah dipakai"})
                        c.execute("INSERT INTO users VALUES (?,?,0,?)",
                                  (username, hash_password(password), time.time()))
                    elif not r or not cek_password(password, r["password_hash"]):
                        return self.balas(401, {"error": "username/password salah"})
                folder_user(username); state(username)
                return self.balas(200, {"token": buat_token(username, "user"), "role": "user"})
            s = self.auth()
            if not s: return self.balas(401, {"error": "login dulu"})
            username, role = s
            if u.path == "/logout":
                token = self.headers.get("Authorization", "")[7:]
                with DB_LOCK, db() as c:
                    c.execute("DELETE FROM login_tokens WHERE token=?", (token,))
                return self.balas(200, {"ok": True})
            if u.path == "/admin/voucher":
                if role != "admin": return self.balas(403, {"error": "khusus admin"})
                try:
                    jam = int(b.get("jam")); jumlah = int(b.get("jumlah", 1))
                except Exception:
                    return self.balas(400, {"error": "nominal jam tidak valid"})
                if jam < 1 or jam > 8760 or jumlah < 1 or jumlah > 100:
                    return self.balas(400, {"error": "jam 1-8760, jumlah 1-100"})
                kode = []
                with DB_LOCK, db() as c:
                    while len(kode) < jumlah:
                        k = "PR-" + "-".join(secrets.token_hex(2).upper() for _ in range(3))
                        try:
                            c.execute("INSERT INTO vouchers VALUES (?,?,'belum',NULL,NULL,?)",
                                      (k, jam, time.time()))
                            kode.append(k)
                        except sqlite3.IntegrityError:
                            continue
                return self.balas(200, {"ok": True, "kode": kode})
            if role != "user": return self.balas(403, {"error": "khusus pengguna"})
            st = state(username)
            if u.path == "/redeem":
                kode = str(b.get("kode", "")).strip().upper()
                with DB_LOCK, db() as c:
                    r = c.execute("SELECT jam, status FROM vouchers WHERE kode=?",
                                  (kode,)).fetchone()
                    if not r: return self.balas(400, {"error": "voucher tidak ketemu"})
                    if r["status"] != "belum":
                        return self.balas(400, {"error": "voucher sudah dipakai"})
                    sekarang = time.time()
                    baru = max(sekarang, masa_aktif_sampai(username)) + r["jam"] * 3600
                    c.execute("UPDATE vouchers SET status='sudah', diredeem_oleh=?, "
                              "waktu_redeem=? WHERE kode=?", (username, sekarang, kode))
                    c.execute("UPDATE users SET masa_aktif_sampai=? WHERE username=?",
                              (baru, username))
                kirim(username, f"🎟️ Voucher {r['jam']} jam berhasil diredeem")
                return self.balas(200, {"ok": True, "jam": r["jam"],
                                        "masa_aktif_sampai": baru})
            elif u.path == "/jalan":
                if not jalan(username):
                    return self.balas(400, {"error": "masa aktif habis, redeem voucher dulu bro"})
            elif u.path == "/stop":
                minta_stop(username)
            elif u.path == "/token":
                p = berkas(username, "pr_token.txt")
                open(p, "w").write(str(b.get("value", "")).strip()); os.chmod(p, 0o600)
                kirim(username, "Token pr tersimpan")
                threading.Thread(target=lambda: cek_pr_username(PrSession(username), username),
                                 daemon=True).start()
            elif u.path == "/session":
                sid = str(b.get("value", "")).strip()
                p = berkas(username, "sessionid.txt")
                open(p, "w").write(sid); os.chmod(p, 0o600)
                sj = berkas(username, "session.json")
                if os.path.exists(sj): os.remove(sj)
                kirim(username, "Session IG tersimpan, lagi cek username...")
                def cek():
                    try:
                        nama = cek_username(username, sid)
                        st["username"] = nama
                        open(berkas(username, "username.txt"), "w").write(nama)
                        kirim(username, f"Username IG @{nama} tersimpan")
                    except Exception as e:
                        kirim(username, f"Gagal cek username IG, session tetap tersimpan: {e!r}")
                threading.Thread(target=cek, daemon=True).start()
            elif u.path == "/hapus_session":
                if st["jalan"]: minta_stop(username)
                for nama in ("pr_token.txt", "sessionid.txt", "session.json",
                             "username.txt", "pr_username.txt", "pending.txt"):
                    p = berkas(username, nama)
                    if os.path.exists(p): os.remove(p)
                st["username"] = "-"; st["pr_username"] = "-"
                kirim(username, "Session dihapus")
            elif u.path == "/hapus_log":
                with LOG_COND:
                    LOG[:] = [l for l in LOG if l["user"] != username]
            elif u.path == "/wd_manual":
                threading.Thread(target=cek_wd, daemon=True, args=(username, True)).start()
            elif u.path == "/pulihkan":
                p = berkas(username, "sessionid.txt")
                sid = open(p).read().strip() if os.path.exists(p) else ""
                kirim(username, "🛟 Pemulihan IG dibuka pakai sessionid kamu")
                return self.balas(200, {"ok": bool(sid), "sessionid": sid})
            elif u.path == "/cek_saldo":
                cek_saldo(username)
            elif u.path == "/cek_instagram":
                threading.Thread(target=cek_instagram, daemon=True, args=(username,)).start()
            else:
                return self.balas(404, {"error": "tidak ada"})
            return self.balas(200, {"ok": True})
    print(f"PRSOCIAL siap di port {PORT}")
    ThreadingHTTPServer(("0.0.0.0", PORT), H).serve_forever()

if __name__ == "__main__":
    main()
