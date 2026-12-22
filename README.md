# ANANTHA BOT

<p align="center">
  <img src="assets/anantha-bot-logo.jpg" alt="Logo ANANTHA BOT" width="220">
</p>

Bot Discord **game & leveling** bernama **ANANTHA BOT**, dibuat dan
dikembangkan oleh **ZAVIRA**. yang dibuat dengan Python dan
[discord.py](https://discordpy.readthedocs.io/). Leveling dan race
hewan berjalan dalam **satu bot yang sama** dengan satu token dan
satu database SQLite: koin hasil race masuk ke saldo yang sama
dengan koin harian, juara race mendapat bonus XP leveling
(100/60/30 XP, peserta lain 10 XP), dan statistik race tampil
di perintah `/level`.

## Cara kerja leveling

- Setiap pesan yang dikirim anggota memberi **15–25 XP**, dengan jeda
  minimal 60 detik antar-pesan agar tidak bisa di-spam.
- Level 1 dicapai pada 100 XP, level 2 pada 300 XP, level 3 pada
  600 XP, dan seterusnya.
- Saat naik level, bot mengumumkannya di channel tersebut.

## Perintah

| Perintah | Fungsi |
| --- | --- |
| `/ping` | Cek apakah bot aktif dan lihat latensinya |
| `/halo` | Bot menyapa kamu dan memperkenalkan developernya, ZAVIRA |
| `/developer` | Menampilkan foto developer ANANTHA BOT, **ZAVIRA**, dengan teks "INI LOH DEVELOPERKU YANG MANIS IMUT CANTII HEHEE" |
| `/level [anggota]` | Lihat level, XP, progres, dan koin |
| `/leaderboard` | 10 pemain dengan XP tertinggi di server |
| `/harian` | Ambil hadiah 100 koin setiap 24 jam |
| `/koin pilihan taruhan` | Tebak kepala/ekor, menang dapat 2x taruhan |
| `/slot taruhan` | Mesin slot: tiga simbol sama = jackpot 5x (berlian 10x) |
| `/dadu` | Lempar dadu, angka 6 memberi bonus 25 koin |
| `/race taruhan [mode]` | Race hewan multipemain, lihat di bawah |
| `/tambahkoin anggota jumlah` | Tambah koin anggota (khusus admin server) |

## Race hewan

- `/race taruhan:1000` membuat lobi race **normal**: maksimal
  **15 pemain**, taruhan 10–10.000 koin per pemain.
- `/race taruhan:1000000 mode:Sedekah` membuat **race sedekah**:
  maksimal **20 pemain**, taruhan **100 sampai 500.000.000 (500m)**
  koin per pemain.
- Setiap pemain yang bergabung langsung membayar taruhan dan
  mendapat hewan acak yang berbeda-beda. Tuan rumah menekan
  **Mulai Race** (minimal 2 pemain), atau race otomatis mulai
  kalau lobi penuh.
- Hewan berlari secara acak dan lintasannya diperbarui langsung
  di pesan Discord sampai juara 1, 2, dan 3 finis.
- Total taruhan dibagi otomatis untuk juara 1, 2, 3 sebesar
  **50% / 30% / 20%** (kalau hanya 2 pemain: 70% / 30%).
- Pemain bisa keluar sebelum race mulai dan taruhannya kembali.
  Lobi yang tidak dimulai dalam 5 menit dibatalkan dan semua
  taruhan dikembalikan.

## Cara menjalankan

1. Buat aplikasi bot di
   [Discord Developer Portal](https://discord.com/developers/applications),
   lalu ambil token bot-nya.
2. Salin `.env.example` menjadi `.env` dan isi `DISCORD_TOKEN` dengan
   token tersebut.
3. Install dependensi:

   ```bash
   pip install -r requirements.txt
   ```

4. Jalankan bot:

   ```bash
   python bot.py
   ```

5. Undang bot ke server kamu melalui menu **OAuth2 → URL Generator**
   di Developer Portal (scope `bot` dan `applications.commands`,
   izin minimal *Send Messages* dan *Embed Links*).

## Deploy ke Railway

Konfigurasi deploy sudah disiapkan (`Dockerfile`, `railway.toml`,
`Procfile`), jadi bot berjalan sebagai worker 24 jam:

1. Buat project Railway dari repository ini, atau deploy dari
   folder ini dengan `railway up`.
2. Tambahkan **Volume** ke service dan mount ke `/data` supaya
   database SQLite tidak hilang saat redeploy.
3. Atur variabel di Railway:
   - `DISCORD_TOKEN` — token bot dari Discord Developer Portal
   - `DATABASE_PATH=/data/levels.db`
4. Deploy. Start command-nya `python bot.py` dan service akan
   restart otomatis kalau crash.
5. Terakhir, undang bot ke server Discord lewat tautan ini:
   https://discord.com/oauth2/authorize?client_id=1584895414295863338&permissions=19456&integration_type=0&scope=bot+applications.commands

## Keamanan

- Jangan pernah membagikan token bot atau meng-commit file `.env`.
- Kalau token bocor, segera reset di Developer Portal.
- File database `levels.db` juga tidak ikut ter-commit.
