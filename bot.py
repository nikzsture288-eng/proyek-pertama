"""ANANTHA BOT — bot Discord game & leveling.

Fitur:
- XP otomatis setiap kali anggota mengirim pesan (dengan jeda 60 detik).
- Level, papan peringkat, dan profil pemain.
- Koin: hadiah harian, lempar koin, slot, dan dadu.
- Race hewan multipemain (maks 15) dan mode sedekah (maks 20,
  taruhan 100 sampai 500.000.000), hadiah dibagi juara 1/2/3.

Jalankan:
    python bot.py

Token dibaca dari variabel lingkungan DISCORD_TOKEN (file .env).
Jangan pernah menulis token langsung di kode ini.
Data pemain disimpan di SQLite (levels.db).
"""

import asyncio
import os
import random
import sqlite3
import time
from pathlib import Path

import discord
from discord import app_commands
from dotenv import load_dotenv

load_dotenv()

TOKEN = os.getenv("DISCORD_TOKEN")
NAMA_BOT = os.getenv("BOT_NAME", "ANANTHA BOT")
NAMA_DEVELOPER = os.getenv("DEVELOPER_NAME", "ZAVIRA")
DB_PATH = Path(os.getenv("DATABASE_PATH", "levels.db"))

XP_MIN, XP_MAX = 15, 25
XP_COOLDOWN_DETIK = 60
HADIAH_HARIAN = 100
SEHARI_DETIK = 24 * 60 * 60

# Race hewan
RACE_NORMAL_MAKS_PEMAIN = 15
RACE_NORMAL_TARUHAN_MIN = 10
RACE_NORMAL_TARUHAN_MAKS = 10_000
RACE_SEDEKAH_MAKS_PEMAIN = 20
RACE_SEDEKAH_TARUHAN_MIN = 100
RACE_SEDEKAH_TARUHAN_MAKS = 500_000_000  # 500m
RACE_GARIS_FINIS = 30
# Pembagian hadiah dari total taruhan: juara 1, 2, dan 3.
RACE_BAGI_HADIAH = (50, 30, 20)
# XP bonus race supaya leveling dan race saling terhubung dalam satu bot.
RACE_XP_JUARA = (100, 60, 30)
RACE_XP_PESERTA = 10
HEWAN = [
    ("🐎", "Kuda"), ("🐆", "Cheetah"), ("🐢", "Kura-kura"),
    ("🐇", "Kelinci"), ("🦊", "Rubah"), ("🐺", "Serigala"),
    ("🦁", "Singa"), ("🐘", "Gajah"), ("🦒", "Jerapah"),
    ("🐧", "Penguin"), ("🦉", "Burung Hantu"), ("🐸", "Katak"),
    ("🦄", "Unicorn"), ("🐉", "Naga"), ("🦋", "Kupu-kupu"),
    ("🐬", "Lumba-lumba"), ("🦅", "Elang"), ("🐙", "Gurita"),
    ("🦩", "Flamingo"), ("🐌", "Siput"),
]


# ---------------------------------------------------------------------------
# Database
# ---------------------------------------------------------------------------

def koneksi() -> sqlite3.Connection:
    # Di Railway, DATABASE_PATH menunjuk ke volume (/data/levels.db).
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def buat_tabel() -> None:
    with koneksi() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS pemain (
                guild_id    INTEGER NOT NULL,
                user_id     INTEGER NOT NULL,
                xp          INTEGER NOT NULL DEFAULT 0,
                koin        INTEGER NOT NULL DEFAULT 0,
                xp_terakhir REAL    NOT NULL DEFAULT 0,
                harian_terakhir REAL NOT NULL DEFAULT 0,
                race_ikut   INTEGER NOT NULL DEFAULT 0,
                race_menang INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (guild_id, user_id)
            )
            """
        )
        # Migrasi untuk database lama yang belum punya kolom statistik race.
        kolom = {
            row["name"]
            for row in conn.execute("PRAGMA table_info(pemain)").fetchall()
        }
        for nama in ("race_ikut", "race_menang"):
            if nama not in kolom:
                conn.execute(
                    f"ALTER TABLE pemain ADD COLUMN {nama} "
                    "INTEGER NOT NULL DEFAULT 0"
                )


def ambil_pemain(guild_id: int, user_id: int) -> sqlite3.Row:
    with koneksi() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO pemain (guild_id, user_id) VALUES (?, ?)",
            (guild_id, user_id),
        )
        return conn.execute(
            "SELECT * FROM pemain WHERE guild_id = ? AND user_id = ?",
            (guild_id, user_id),
        ).fetchone()


def ubah_pemain(guild_id: int, user_id: int, **kolom: object) -> None:
    ambil_pemain(guild_id, user_id)
    assignments = ", ".join(f"{nama} = ?" for nama in kolom)
    with koneksi() as conn:
        conn.execute(
            f"UPDATE pemain SET {assignments} WHERE guild_id = ? AND user_id = ?",
            (*kolom.values(), guild_id, user_id),
        )


# ---------------------------------------------------------------------------
# Level
# ---------------------------------------------------------------------------

def xp_untuk_level(level: int) -> int:
    """Total XP yang dibutuhkan untuk mencapai level tertentu.

    Level 1 = 100 XP, level 2 = 300 XP, level 3 = 600 XP, dan seterusnya.
    """
    return 50 * level * (level + 1)


def level_dari_xp(xp: int) -> int:
    level = 0
    while xp >= xp_untuk_level(level + 1):
        level += 1
    return level


# ---------------------------------------------------------------------------
# Bot
# ---------------------------------------------------------------------------

class BotDiscord(discord.Client):
    def __init__(self) -> None:
        super().__init__(intents=discord.Intents.default())
        self.tree = app_commands.CommandTree(self)

    async def setup_hook(self) -> None:
        buat_tabel()
        await self.tree.sync()

    async def on_ready(self) -> None:
        print(f"{NAMA_BOT} aktif sebagai {self.user} (ID: {self.user.id})")
        await self.change_presence(
            activity=discord.Game(name=f"{NAMA_BOT} | /race /level")
        )

    async def on_message(self, message: discord.Message) -> None:
        if message.author.bot or message.guild is None:
            return

        pemain = ambil_pemain(message.guild.id, message.author.id)
        sekarang = time.time()
        if sekarang - pemain["xp_terakhir"] < XP_COOLDOWN_DETIK:
            return

        level_lama = level_dari_xp(pemain["xp"])
        xp_baru = pemain["xp"] + random.randint(XP_MIN, XP_MAX)
        level_baru = level_dari_xp(xp_baru)
        ubah_pemain(
            message.guild.id,
            message.author.id,
            xp=xp_baru,
            xp_terakhir=sekarang,
        )

        if level_baru > level_lama:
            await message.channel.send(
                f"🎉 Selamat {message.author.mention}, kamu naik ke "
                f"**level {level_baru}**!"
            )


bot = BotDiscord()


def wajib_di_server(interaction: discord.Interaction) -> bool:
    return interaction.guild is not None


async def tolak_di_dm(interaction: discord.Interaction) -> None:
    await interaction.response.send_message(
        "Perintah ini hanya bisa dipakai di dalam server.", ephemeral=True
    )


# ---------------------------------------------------------------------------
# Perintah umum
# ---------------------------------------------------------------------------

@bot.tree.command(name="ping", description="Cek apakah bot aktif")
async def ping(interaction: discord.Interaction) -> None:
    latensi_ms = round(bot.latency * 1000)
    await interaction.response.send_message(f"Pong! Latensi: {latensi_ms} ms")


@bot.tree.command(name="halo", description="Sapa bot")
async def halo(interaction: discord.Interaction) -> None:
    await interaction.response.send_message(
        f"Halo, {interaction.user.mention}! Aku {NAMA_BOT}, "
        f"bot yang dibuat oleh developer **{NAMA_DEVELOPER}**. "
        "Senang bertemu denganmu."
    )


@bot.tree.command(name="developer", description="Siapa developer ANANTHA BOT?")
async def developer(interaction: discord.Interaction) -> None:
    embed = discord.Embed(
        title=f"Developer {NAMA_BOT}: {NAMA_DEVELOPER}",
        description="INI LOH DEVELOPERKU YANG MANIS IMUT CANTII HEHEE",
        color=discord.Color.purple(),
    )
    if bot.user is not None:
        embed.set_thumbnail(url=bot.user.display_avatar.url)
    embed.set_footer(text=f"{NAMA_BOT} • Developer: {NAMA_DEVELOPER}")

    foto = Path(__file__).parent / "assets" / "developer-zavira.png"
    if foto.exists():
        embed.set_image(url="attachment://developer-zavira.png")
        await interaction.response.send_message(
            embed=embed, file=discord.File(foto, filename="developer-zavira.png")
        )
    else:
        await interaction.response.send_message(embed=embed)


# ---------------------------------------------------------------------------
# Leveling
# ---------------------------------------------------------------------------

@bot.tree.command(name="level", description="Lihat level dan XP kamu atau anggota lain")
@app_commands.describe(anggota="Anggota yang ingin dilihat (kosongkan untuk dirimu)")
async def level(
    interaction: discord.Interaction, anggota: discord.Member | None = None
) -> None:
    if not wajib_di_server(interaction):
        await tolak_di_dm(interaction)
        return

    target = anggota or interaction.user
    pemain = ambil_pemain(interaction.guild.id, target.id)
    lvl = level_dari_xp(pemain["xp"])
    xp_level_ini = xp_untuk_level(lvl)
    xp_level_berikut = xp_untuk_level(lvl + 1)
    progres = pemain["xp"] - xp_level_ini
    dibutuhkan = xp_level_berikut - xp_level_ini

    embed = discord.Embed(
        title=f"Level {target.display_name}", color=discord.Color.blurple()
    )
    embed.set_thumbnail(url=target.display_avatar.url)
    embed.add_field(name="Level", value=str(lvl))
    embed.add_field(name="Total XP", value=str(pemain["xp"]))
    embed.add_field(name="Koin", value=f"🪙 {pemain['koin']}")
    if "race_ikut" in pemain.keys():
        embed.add_field(
            name="Race",
            value=f"Ikut {pemain['race_ikut']}x • Menang {pemain['race_menang']}x",
        )
    embed.set_footer(text=f"{NAMA_BOT} • Developer: {NAMA_DEVELOPER}")
    embed.add_field(
        name="Progres ke level berikutnya",
        value=f"{progres}/{dibutuhkan} XP",
        inline=False,
    )
    await interaction.response.send_message(embed=embed)


@bot.tree.command(name="leaderboard", description="Lihat 10 pemain dengan XP tertinggi")
async def leaderboard(interaction: discord.Interaction) -> None:
    if not wajib_di_server(interaction):
        await tolak_di_dm(interaction)
        return

    with koneksi() as conn:
        baris = conn.execute(
            "SELECT user_id, xp FROM pemain WHERE guild_id = ? "
            "ORDER BY xp DESC LIMIT 10",
            (interaction.guild.id,),
        ).fetchall()

    if not baris:
        await interaction.response.send_message(
            "Belum ada data. Ayo mulai mengobrol untuk mendapatkan XP!"
        )
        return

    medali = ["🥇", "🥈", "🥉"]
    daftar = []
    for i, row in enumerate(baris):
        tanda = medali[i] if i < len(medali) else f"**{i + 1}.**"
        daftar.append(
            f"{tanda} <@{row['user_id']}> — level {level_dari_xp(row['xp'])} "
            f"({row['xp']} XP)"
        )

    embed = discord.Embed(
        title="🏆 Papan Peringkat",
        description="\n".join(daftar),
        color=discord.Color.gold(),
    )
    embed.set_footer(text=f"{NAMA_BOT} • Developer: {NAMA_DEVELOPER}")
    await interaction.response.send_message(embed=embed)


# ---------------------------------------------------------------------------
# Koin & game
# ---------------------------------------------------------------------------

@bot.tree.command(name="harian", description="Ambil hadiah koin harian")
async def harian(interaction: discord.Interaction) -> None:
    if not wajib_di_server(interaction):
        await tolak_di_dm(interaction)
        return

    pemain = ambil_pemain(interaction.guild.id, interaction.user.id)
    sekarang = time.time()
    sisa = SEHARI_DETIK - (sekarang - pemain["harian_terakhir"])
    if sisa > 0:
        jam, menit = divmod(int(sisa) // 60, 60)
        await interaction.response.send_message(
            f"Hadiah harianmu sudah diambil. Coba lagi dalam {jam} jam {menit} menit.",
            ephemeral=True,
        )
        return

    koin_baru = pemain["koin"] + HADIAH_HARIAN
    ubah_pemain(
        interaction.guild.id,
        interaction.user.id,
        koin=koin_baru,
        harian_terakhir=sekarang,
    )
    await interaction.response.send_message(
        f"Kamu menerima 🪙 {HADIAH_HARIAN} koin. Saldo sekarang: 🪙 {koin_baru}."
    )


def cek_taruhan(interaction: discord.Interaction, taruhan: int) -> str | None:
    """Kembalikan pesan error, atau None kalau taruhan valid."""
    if taruhan <= 0:
        return "Taruhan harus lebih dari 0 koin."
    pemain = ambil_pemain(interaction.guild.id, interaction.user.id)
    if taruhan > pemain["koin"]:
        return (
            f"Koinmu tidak cukup. Saldo kamu 🪙 {pemain['koin']}, "
            "ambil dulu hadiah dengan `/harian`."
        )
    return None


@bot.tree.command(name="koin", description="Tebak sisi koin dan menangkan taruhanmu")
@app_commands.describe(
    pilihan="Sisi koin pilihanmu", taruhan="Jumlah koin yang dipertaruhkan"
)
@app_commands.choices(
    pilihan=[
        app_commands.Choice(name="Kepala", value="kepala"),
        app_commands.Choice(name="Ekor", value="ekor"),
    ]
)
async def koin(
    interaction: discord.Interaction,
    pilihan: app_commands.Choice[str],
    taruhan: int,
) -> None:
    if not wajib_di_server(interaction):
        await tolak_di_dm(interaction)
        return
    if (error := cek_taruhan(interaction, taruhan)) is not None:
        await interaction.response.send_message(error, ephemeral=True)
        return

    pemain = ambil_pemain(interaction.guild.id, interaction.user.id)
    hasil = random.choice(["kepala", "ekor"])
    menang = hasil == pilihan.value
    koin_baru = pemain["koin"] + taruhan if menang else pemain["koin"] - taruhan
    ubah_pemain(interaction.guild.id, interaction.user.id, koin=koin_baru)

    emoji = "🪙" if hasil == "kepala" else "🎯"
    pesan = (
        f"{emoji} Hasilnya **{hasil}**! "
        + (f"Kamu menang 🪙 {taruhan}." if menang else f"Kamu kalah 🪙 {taruhan}.")
        + f" Saldo sekarang: 🪙 {koin_baru}."
    )
    await interaction.response.send_message(pesan)


@bot.tree.command(name="slot", description="Putar mesin slot, tiga simbol sama = jackpot")
@app_commands.describe(taruhan="Jumlah koin yang dipertaruhkan")
async def slot(interaction: discord.Interaction, taruhan: int) -> None:
    if not wajib_di_server(interaction):
        await tolak_di_dm(interaction)
        return
    if (error := cek_taruhan(interaction, taruhan)) is not None:
        await interaction.response.send_message(error, ephemeral=True)
        return

    pemain = ambil_pemain(interaction.guild.id, interaction.user.id)
    simbol = ["🍒", "🍋", "🍇", "⭐", "💎"]
    hasil = [random.choice(simbol) for _ in range(3)]

    if hasil[0] == hasil[1] == hasil[2]:
        hadiah = taruhan * (10 if hasil[0] == "💎" else 5)
        pesan_hasil = f"🎰 JACKPOT! Kamu menang 🪙 {hadiah}."
    elif len(set(hasil)) == 2:
        hadiah = taruhan
        pesan_hasil = f"Dua simbol sama, taruhanmu kembali 🪙 {hadiah}."
    else:
        hadiah = -taruhan
        pesan_hasil = f"Belum beruntung, kamu kalah 🪙 {taruhan}."

    koin_baru = pemain["koin"] + hadiah
    ubah_pemain(interaction.guild.id, interaction.user.id, koin=koin_baru)
    await interaction.response.send_message(
        f"{' | '.join(hasil)}\n{pesan_hasil} Saldo sekarang: 🪙 {koin_baru}."
    )


@bot.tree.command(name="dadu", description="Lempar dadu, angka 6 memberi bonus koin")
async def dadu(interaction: discord.Interaction) -> None:
    if not wajib_di_server(interaction):
        await tolak_di_dm(interaction)
        return

    angka = random.randint(1, 6)
    wajah = ["⚀", "⚁", "⚂", "⚃", "⚄", "⚅"][angka - 1]
    pesan = f"{wajah} Kamu melempar dadu dan mendapat angka **{angka}**."
    if angka == 6:
        pemain = ambil_pemain(interaction.guild.id, interaction.user.id)
        koin_baru = pemain["koin"] + 25
        ubah_pemain(interaction.guild.id, interaction.user.id, koin=koin_baru)
        pesan += f" Bonus 🪙 25 koin! Saldo sekarang: 🪙 {koin_baru}."
    await interaction.response.send_message(pesan)


# ---------------------------------------------------------------------------
# Race hewan
# ---------------------------------------------------------------------------

def format_koin(jumlah: int) -> str:
    """Format angka gaya Indonesia: 500000000 -> 500.000.000."""
    return f"{jumlah:,}".replace(",", ".")


def bagi_hadiah(total: int, jumlah_pemenang: int) -> list[int]:
    """Bagi total taruhan untuk juara 1, 2, 3 (50% / 30% / 20%).

    Kalau pemainnya hanya 2, pembagiannya 70% / 30%. Sisa pembulatan
    diberikan ke juara 1 supaya totalnya pas.
    """
    if jumlah_pemenang <= 1:
        return [total]
    persen = (70, 30) if jumlah_pemenang == 2 else RACE_BAGI_HADIAH
    hadiah = [total * p // 100 for p in persen[:jumlah_pemenang]]
    hadiah[0] += total - sum(hadiah)
    return hadiah


def tambah_koin(guild_id: int, user_id: int, jumlah: int) -> int:
    """Tambah (atau kurangi, kalau negatif) koin pemain. Kembalikan saldo baru."""
    pemain = ambil_pemain(guild_id, user_id)
    saldo_baru = pemain["koin"] + jumlah
    ubah_pemain(guild_id, user_id, koin=saldo_baru)
    return saldo_baru


race_aktif: dict[int, "LobiRace"] = {}


class LobiRace(discord.ui.View):
    """Lobi race: pemain bergabung lewat tombol, tuan rumah memulai race."""

    def __init__(
        self,
        guild_id: int,
        channel_id: int,
        host_id: int,
        taruhan: int,
        mode: str,
    ) -> None:
        super().__init__(timeout=300)  # lobi kedaluwarsa setelah 5 menit
        self.guild_id = guild_id
        self.channel_id = channel_id
        self.host_id = host_id
        self.taruhan = taruhan
        self.mode = mode
        self.maks_pemain = (
            RACE_SEDEKAH_MAKS_PEMAIN if mode == "sedekah"
            else RACE_NORMAL_MAKS_PEMAIN
        )
        self.pemain: dict[int, tuple[str, str]] = {}
        self.hewan_tersedia = random.sample(HEWAN, len(HEWAN))
        self.dimulai = False
        self.pesan: discord.Message | None = None

    # -- bantuan -----------------------------------------------------------

    @property
    def judul(self) -> str:
        return "🤲 Race Sedekah" if self.mode == "sedekah" else "🏁 Race Hewan"

    @property
    def total_taruhan(self) -> int:
        return self.taruhan * len(self.pemain)

    def tambah_pemain(self, user_id: int) -> tuple[str, str]:
        hewan = self.hewan_tersedia.pop()
        self.pemain[user_id] = hewan
        return hewan

    def embed_lobi(self) -> discord.Embed:
        daftar = "\n".join(
            f"{emoji} **{nama}** — <@{user_id}>"
            for user_id, (emoji, nama) in self.pemain.items()
        )
        embed = discord.Embed(
            title=self.judul,
            description=(
                f"Taruhan per pemain: 🪙 {format_koin(self.taruhan)}\n"
                f"Pemain: {len(self.pemain)}/{self.maks_pemain} • "
                f"Total hadiah: 🪙 {format_koin(self.total_taruhan)}\n"
                "Hadiah dibagi untuk juara 1, 2, 3 sebesar 50% / 30% / 20%.\n\n"
                f"{daftar}"
            ),
            color=discord.Color.green(),
        )
        embed.set_footer(
            text="Klik Ikut Race untuk bergabung. Tuan rumah menekan Mulai Race."
        )
        return embed

    def refund_semua(self) -> None:
        for user_id in self.pemain:
            tambah_koin(self.guild_id, user_id, self.taruhan)
        self.pemain.clear()

    def bersihkan(self) -> None:
        if race_aktif.get(self.channel_id) is self:
            del race_aktif[self.channel_id]

    async def on_timeout(self) -> None:
        if self.dimulai:
            return
        self.refund_semua()
        self.bersihkan()
        if self.pesan is not None:
            try:
                await self.pesan.edit(
                    embed=discord.Embed(
                        title=f"{self.judul} dibatalkan",
                        description="Lobi kedaluwarsa, semua taruhan dikembalikan.",
                        color=discord.Color.red(),
                    ),
                    view=None,
                )
            except discord.HTTPException:
                pass

    # -- tombol ------------------------------------------------------------

    @discord.ui.button(label="Ikut Race", style=discord.ButtonStyle.success)
    async def tombol_ikut(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        if interaction.user.id in self.pemain:
            await interaction.response.send_message(
                "Kamu sudah bergabung di race ini.", ephemeral=True
            )
            return
        if len(self.pemain) >= self.maks_pemain:
            await interaction.response.send_message(
                "Race sudah penuh.", ephemeral=True
            )
            return
        pemain = ambil_pemain(self.guild_id, interaction.user.id)
        if pemain["koin"] < self.taruhan:
            await interaction.response.send_message(
                f"Koinmu tidak cukup. Butuh 🪙 {format_koin(self.taruhan)}, "
                f"saldomu 🪙 {format_koin(pemain['koin'])}.",
                ephemeral=True,
            )
            return

        tambah_koin(self.guild_id, interaction.user.id, -self.taruhan)
        self.tambah_pemain(interaction.user.id)
        await interaction.response.edit_message(embed=self.embed_lobi(), view=self)

        if len(self.pemain) >= self.maks_pemain:
            await self.jalankan_race()

    @discord.ui.button(label="Keluar", style=discord.ButtonStyle.secondary)
    async def tombol_keluar(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        if interaction.user.id == self.host_id:
            await interaction.response.send_message(
                "Tuan rumah tidak bisa keluar. Gunakan Batalkan Race.",
                ephemeral=True,
            )
            return
        hewan = self.pemain.pop(interaction.user.id, None)
        if hewan is None:
            await interaction.response.send_message(
                "Kamu belum bergabung di race ini.", ephemeral=True
            )
            return
        self.hewan_tersedia.append(hewan)
        tambah_koin(self.guild_id, interaction.user.id, self.taruhan)
        await interaction.response.edit_message(embed=self.embed_lobi(), view=self)

    @discord.ui.button(label="Mulai Race", style=discord.ButtonStyle.primary)
    async def tombol_mulai(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        if interaction.user.id != self.host_id:
            await interaction.response.send_message(
                "Hanya tuan rumah yang bisa memulai race.", ephemeral=True
            )
            return
        if len(self.pemain) < 2:
            await interaction.response.send_message(
                "Race butuh minimal 2 pemain.", ephemeral=True
            )
            return
        await interaction.response.defer()
        await self.jalankan_race()

    @discord.ui.button(label="Batalkan", style=discord.ButtonStyle.danger)
    async def tombol_batal(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        if interaction.user.id != self.host_id:
            await interaction.response.send_message(
                "Hanya tuan rumah yang bisa membatalkan race.", ephemeral=True
            )
            return
        self.refund_semua()
        self.bersihkan()
        self.stop()
        await interaction.response.edit_message(
            embed=discord.Embed(
                title=f"{self.judul} dibatalkan",
                description="Semua taruhan dikembalikan.",
                color=discord.Color.red(),
            ),
            view=None,
        )

    # -- jalannya race -----------------------------------------------------

    def embed_race(
        self, progres: dict[int, int], finis: list[int]
    ) -> discord.Embed:
        baris = []
        urutan = sorted(
            self.pemain, key=lambda uid: progres[uid], reverse=True
        )
        for user_id in urutan:
            emoji, nama = self.pemain[user_id]
            posisi = min(progres[user_id], RACE_GARIS_FINIS)
            lintasan = "█" * posisi + "░" * (RACE_GARIS_FINIS - posisi)
            tanda = ""
            if user_id in finis:
                tanda = f" 🏆#{finis.index(user_id) + 1}"
            baris.append(f"{emoji} `{lintasan}` <@{user_id}>{tanda}")
        return discord.Embed(
            title=f"{self.judul} sedang berlangsung!",
            description="\n".join(baris),
            color=discord.Color.orange(),
        )

    async def jalankan_race(self) -> None:
        if self.dimulai or self.pesan is None:
            return
        self.dimulai = True
        self.stop()
        progres = {user_id: 0 for user_id in self.pemain}
        finis: list[int] = []
        target_finis = min(3, len(self.pemain))

        await self.pesan.edit(embed=self.embed_race(progres, finis), view=None)
        await asyncio.sleep(1)

        while len(finis) < target_finis:
            baru_finis = []
            for user_id in self.pemain:
                if user_id in finis:
                    continue
                progres[user_id] += random.randint(1, 5)
                if progres[user_id] >= RACE_GARIS_FINIS:
                    baru_finis.append(user_id)
            # Yang melaju paling jauh finis duluan; seri ditentukan acak.
            baru_finis.sort(
                key=lambda uid: (progres[uid], random.random()), reverse=True
            )
            finis.extend(baru_finis)
            await self.pesan.edit(embed=self.embed_race(progres, finis))
            if len(finis) < target_finis:
                await asyncio.sleep(1.1)

        pemenang = finis[:target_finis]
        hadiah = bagi_hadiah(self.total_taruhan, len(pemenang))
        medali = ["🥇", "🥈", "🥉"]
        baris_hasil = []
        for i, (user_id, jumlah) in enumerate(zip(pemenang, hadiah)):
            tambah_koin(self.guild_id, user_id, jumlah)
            # Juara juga dapat XP leveling dan catatan kemenangan race.
            pemain = ambil_pemain(self.guild_id, user_id)
            ubah_pemain(
                self.guild_id,
                user_id,
                xp=pemain["xp"] + RACE_XP_JUARA[i],
                race_ikut=pemain["race_ikut"] + 1,
                race_menang=pemain["race_menang"] + 1,
            )
            emoji, nama = self.pemain[user_id]
            baris_hasil.append(
                f"{medali[i]} {emoji} **{nama}** <@{user_id}> "
                f"menang 🪙 {format_koin(jumlah)} + {RACE_XP_JUARA[i]} XP"
            )
        # Peserta lain tetap dapat XP kecil dan catatan keikutsertaan.
        for user_id in self.pemain:
            if user_id in pemenang:
                continue
            pemain = ambil_pemain(self.guild_id, user_id)
            ubah_pemain(
                self.guild_id,
                user_id,
                xp=pemain["xp"] + RACE_XP_PESERTA,
                race_ikut=pemain["race_ikut"] + 1,
            )

        embed = discord.Embed(
            title=f"{self.judul} selesai!",
            description=(
                f"Total hadiah 🪙 {format_koin(self.total_taruhan)} "
                "dibagi untuk juara 1, 2, 3:\n\n" + "\n".join(baris_hasil)
            ),
            color=discord.Color.gold(),
        )
        embed.set_footer(text=f"{NAMA_BOT} • Developer: {NAMA_DEVELOPER}")
        await self.pesan.edit(embed=embed, view=None)
        self.bersihkan()


@bot.tree.command(name="race", description="Buat race hewan, maks 15 pemain")
@app_commands.describe(
    taruhan="Taruhan per pemain (10 sampai 10.000 koin)",
    mode="Mode race: normal (maks 15) atau sedekah (maks 20, taruhan 100-500m)",
)
@app_commands.choices(
    mode=[
        app_commands.Choice(name="Normal (maks 15 pemain)", value="normal"),
        app_commands.Choice(
            name="Sedekah (maks 20 pemain, taruhan 100-500m)", value="sedekah"
        ),
    ]
)
async def race(
    interaction: discord.Interaction,
    taruhan: int,
    mode: app_commands.Choice[str] | None = None,
) -> None:
    if not wajib_di_server(interaction):
        await tolak_di_dm(interaction)
        return

    mode_value = mode.value if mode is not None else "normal"
    if mode_value == "sedekah":
        batas_min, batas_maks = RACE_SEDEKAH_TARUHAN_MIN, RACE_SEDEKAH_TARUHAN_MAKS
    else:
        batas_min, batas_maks = RACE_NORMAL_TARUHAN_MIN, RACE_NORMAL_TARUHAN_MAKS
    if not batas_min <= taruhan <= batas_maks:
        await interaction.response.send_message(
            f"Taruhan mode {mode_value} harus antara 🪙 {format_koin(batas_min)} "
            f"sampai 🪙 {format_koin(batas_maks)}.",
            ephemeral=True,
        )
        return
    if interaction.channel_id in race_aktif:
        await interaction.response.send_message(
            "Masih ada race yang berjalan di channel ini.", ephemeral=True
        )
        return

    pemain = ambil_pemain(interaction.guild.id, interaction.user.id)
    if pemain["koin"] < taruhan:
        await interaction.response.send_message(
            f"Koinmu tidak cukup. Butuh 🪙 {format_koin(taruhan)}, "
            f"saldomu 🪙 {format_koin(pemain['koin'])}.",
            ephemeral=True,
        )
        return

    tambah_koin(interaction.guild.id, interaction.user.id, -taruhan)
    lobi = LobiRace(
        guild_id=interaction.guild.id,
        channel_id=interaction.channel_id,
        host_id=interaction.user.id,
        taruhan=taruhan,
        mode=mode_value,
    )
    lobi.tambah_pemain(interaction.user.id)
    race_aktif[interaction.channel_id] = lobi
    await interaction.response.send_message(embed=lobi.embed_lobi(), view=lobi)
    lobi.pesan = await interaction.original_response()


@bot.tree.command(
    name="tambahkoin", description="Tambah koin anggota (khusus admin server)"
)
@app_commands.describe(anggota="Anggota yang diberi koin", jumlah="Jumlah koin")
async def tambahkoin(
    interaction: discord.Interaction, anggota: discord.Member, jumlah: int
) -> None:
    if not wajib_di_server(interaction):
        await tolak_di_dm(interaction)
        return
    izin = getattr(interaction.user, "guild_permissions", None)
    if izin is None or not izin.manage_guild:
        await interaction.response.send_message(
            "Perintah ini khusus admin server (izin Manage Server).",
            ephemeral=True,
        )
        return
    if jumlah <= 0:
        await interaction.response.send_message(
            "Jumlah koin harus lebih dari 0.", ephemeral=True
        )
        return
    saldo = tambah_koin(interaction.guild.id, anggota.id, jumlah)
    await interaction.response.send_message(
        f"🪙 {format_koin(jumlah)} koin ditambahkan untuk {anggota.mention}. "
        f"Saldo sekarang: 🪙 {format_koin(saldo)}."
    )


def main() -> None:
    if not TOKEN:
        raise SystemExit(
            "DISCORD_TOKEN belum diatur. Salin .env.example menjadi .env "
            "lalu isi token bot dari Discord Developer Portal."
        )
    bot.run(TOKEN)


if __name__ == "__main__":
    main()
