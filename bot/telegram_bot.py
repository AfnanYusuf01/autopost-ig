"""
Telegram Remote Control Bot for IG Reels Studio.
Strictly locked to ADMIN_TELEGRAM_ID — ignores all unauthorized chats.
Supports:
- /riset [topik]         -> live GitHub Trending / HN / Search research + inline pick buttons
- /buat [topik]          -> Indonesian FYP script + style auto-selection + approve/render/swap style
- /gaya [style]          -> set default style (auto | saas_editorial | neo_brutalist | dark_terminal)
- Voice Note reply       -> turns user's own voice note into a full synced 1080x1920 Reels!
- /stats                 -> live Instagram Insights
- /auto_dm KEYWORD PESAN -> add/update keyword Auto-DM rule
- /auto_dm_list          -> list Auto-DM rules
- /queue                 -> job & schedule status
- Background scheduler   -> auto-publishes due scheduled Reels & optional morning digest
"""
import asyncio
import time
from pathlib import Path

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from bot.config import load_config
from bot.db import StudioDB
from bot.skills.copywriter import VALID_STYLES, generate_director_job
from bot.skills.ig_manager import get_ig_driver
from bot.skills.research import run_research
from bot.skills.video_producer import make_telegram_preview, produce_video

cfg = load_config()
db = StudioDB(cfg.db_path)

STATE = {
    "preferred_style": "auto",
    "last_pitches": [],
    "pending_voice_job_id": None,
}


def _is_admin(update: Update) -> bool:
    uid = update.effective_user.id if update.effective_user else 0
    return cfg.admin_telegram_id == 0 or uid == cfg.admin_telegram_id


async def _deny(update: Update) -> None:
    if update.effective_message:
        await update.effective_message.reply_text("⛔ Akses ditolak. Bot ini pribadi.")


def _format_draft_msg(job_id: int, dj: dict) -> str:
    lines = [
        f"🎬 *Draft #{job_id}* — Gaya: `{dj['style']}`",
        f"*Topik:* {dj['topic']}",
        f"*Keyword Auto-DM:* `{dj['dmKeyword']}`",
        "",
        "*Alur Adegan:*",
    ]
    for sc in dj["scenes"]:
        lines.append(f"• `{sc['id']}` ({sc['cardType']}): {sc['narration'][:85]}")
    lines.extend(["", f"*Caption:*\n{dj.get('caption', '')}", " ".join(dj.get("hashtags", []))])
    return "\n".join(lines)[:3900]


def _draft_keyboard(job_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("✅ Render AI Voice", callback_data=f"render:{job_id}")],
        [
            InlineKeyboardButton("🎨 SaaS", callback_data=f"style:{job_id}:saas_editorial"),
            InlineKeyboardButton("🟨 Brutalist", callback_data=f"style:{job_id}:neo_brutalist"),
            InlineKeyboardButton("💻 Terminal", callback_data=f"style:{job_id}:dark_terminal"),
        ],
        [InlineKeyboardButton("🎙️ Pakai Voice Note Sendiri", callback_data=f"voice:{job_id}")],
    ])


def _post_keyboard(job_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("🚀 Post Sekarang", callback_data=f"post:{job_id}"),
            InlineKeyboardButton("📅 Jadwalkan +2 Jam", callback_data=f"sched:{job_id}"),
        ],
        [InlineKeyboardButton("❌ Batal", callback_data=f"cancel:{job_id}")],
    ])


async def cmd_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not _is_admin(update):
        return await _deny(update)
    msg = (
        f"👋 *IG Reels Studio aktif!* (`{cfg.brand_handle}`)\n"
        f"Driver IG: `{cfg.ig_driver}` | Gaya default: `{STATE['preferred_style']}`\n\n"
        "*Perintah:*\n"
        "• `/riset [topik]` — Cari ide viral nyata (GitHub + HN)\n"
        "• `/buat [topik]` — Bikin naskah FYP + pilih gaya\n"
        "• `/gaya [auto|saas_editorial|neo_brutalist|dark_terminal]`\n"
        "• `/stats` — Insights akun Instagram\n"
        "• `/auto_dm KEYWORD Pesan DM` — Atur Auto-DM komen\n"
        "• `/auto_dm_list` — Lihat rule Auto-DM\n"
        "• `/queue` — Lihat antrean & riwayat render"
    )
    await update.message.reply_text(msg, parse_mode="Markdown")


async def cmd_gaya(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not _is_admin(update):
        return await _deny(update)
    arg = (ctx.args[0].lower() if ctx.args else "").strip()
    if arg in ("auto", *VALID_STYLES):
        STATE["preferred_style"] = arg
        await update.message.reply_text(f"✅ Gaya default diubah ke: `{arg}`", parse_mode="Markdown")
    else:
        await update.message.reply_text("Pilih salah satu: `auto`, `saas_editorial`, `neo_brutalist`, `dark_terminal`", parse_mode="Markdown")


async def cmd_riset(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not _is_admin(update):
        return await _deny(update)
    topic = " ".join(ctx.args or []).strip()
    await update.message.reply_text(f"🔎 Meriset tren nyata ({topic or 'hari ini'})...")
    try:
        pitches = await asyncio.to_thread(run_research, cfg, db, topic)
        STATE["last_pitches"] = pitches
        lines = ["🔥 *4 Ide Reels Viral Terverifikasi:*\n"]
        btns = []
        for p in pitches:
            lines.append(f"*{p['id']}. {p['title']}* (`{p['recommended_style']}`)\nHook: _{p['hook']}_\n")
            btns.append(InlineKeyboardButton(f"Pilih #{p['id']}", callback_data=f"pick:{p['id']}"))
        await update.message.reply_text("\n".join(lines)[:3900], parse_mode="Markdown", reply_markup=InlineKeyboardMarkup([btns[:2], btns[2:]]))
    except Exception as exc:
        await update.message.reply_text(f"❌ Riset gagal: {exc}")


async def cmd_buat(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not _is_admin(update):
        return await _deny(update)
    topic = " ".join(ctx.args or []).strip()
    if not topic:
        return await update.message.reply_text("Contoh: `/buat 5 repo GitHub AI gratis untuk developer`", parse_mode="Markdown")
    await update.message.reply_text(f"✍️ Menyusun naskah & storyboard untuk: *{topic}*...", parse_mode="Markdown")
    try:
        dj = await asyncio.to_thread(generate_director_job, cfg, topic, None, STATE["preferred_style"])
        jid = db.create_job(dj["topic"], dj["style"], dj, f"{dj['caption']}\n\n{' '.join(dj['hashtags'])}")
        await update.message.reply_text(_format_draft_msg(jid, dj), parse_mode="Markdown", reply_markup=_draft_keyboard(jid))
    except Exception as exc:
        await update.message.reply_text(f"❌ Gagal bikin naskah: {exc}")


async def on_callback(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not _is_admin(update):
        return
    q = update.callback_query
    await q.answer()
    parts = q.data.split(":")
    action = parts[0]

    if action == "pick":
        idx = int(parts[1]) - 1
        pitches = STATE["last_pitches"]
        if 0 <= idx < len(pitches):
            p = pitches[idx]
            await q.message.reply_text(f"✍️ Membuat naskah untuk *{p['title']}*...", parse_mode="Markdown")
            dj = await asyncio.to_thread(
                generate_director_job,
                cfg,
                p["title"],
                p["verified_facts"],
                p["recommended_style"] if STATE["preferred_style"] == "auto" else STATE["preferred_style"],
            )
            jid = db.create_job(dj["topic"], dj["style"], dj, f"{dj['caption']}\n\n{' '.join(dj['hashtags'])}")
            await q.message.reply_text(_format_draft_msg(jid, dj), parse_mode="Markdown", reply_markup=_draft_keyboard(jid))

    elif action == "style":
        jid, new_style = int(parts[1]), parts[2]
        job = db.get_job(jid)
        if job and new_style in VALID_STYLES:
            dj = job["director"]
            dj["style"] = new_style
            if new_style == "dark_terminal":
                for sc in dj["scenes"]:
                    sc["mode"] = "dark"
            db.update_job(jid, style=new_style, director=dj)
            await q.message.edit_text(_format_draft_msg(jid, dj), parse_mode="Markdown", reply_markup=_draft_keyboard(jid))

    elif action == "voice":
        jid = int(parts[1])
        STATE["pending_voice_job_id"] = jid
        await q.message.reply_text(f"🎙️ Silakan *kirim Voice Note* sekarang membacakan naskah Draft #{jid}. Begitu masuk langsung saya render!", parse_mode="Markdown")

    elif action == "render":
        jid = int(parts[1])
        await _run_render_and_send(q.message, jid, voice_file=None)

    elif action == "post":
        jid = int(parts[1])
        job = db.get_job(jid)
        if not job or not job["mp4_path"]:
            return await q.message.reply_text("Video belum siap dipost.")
        await q.message.reply_text(f"🚀 Mengupload Reels #{jid} ke Instagram (`{cfg.ig_driver}`)...", parse_mode="Markdown")
        try:
            driver = get_ig_driver(cfg, db)
            res = await asyncio.to_thread(driver.publish_reel, Path(job["mp4_path"]), job["caption"])
            db.update_job(jid, status="published", ig_media_id=str(res.get("media_id", "")))
            await q.message.reply_text(f"✅ *Berhasil tayang!* Media ID: `{res.get('media_id')}`", parse_mode="Markdown")
        except Exception as exc:
            await q.message.reply_text(f"❌ Upload gagal: {exc}")

    elif action == "sched":
        jid = int(parts[1])
        ts = time.time() + 7200
        db.update_job(jid, status="scheduled", scheduled_at=ts)
        await q.message.reply_text(f"📅 Reels #{jid} dijadwalkan tayang 2 jam lagi (`{time.strftime('%H:%M', time.localtime(ts))}`).", parse_mode="Markdown")

    elif action == "cancel":
        jid = int(parts[1])
        db.update_job(jid, status="cancelled")
        await q.message.reply_text(f"🗑️ Draft #{jid} dibatalkan.")


async def on_voice(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not _is_admin(update):
        return await _deny(update)
    jid = STATE.get("pending_voice_job_id")
    if not jid:
        return await update.message.reply_text("Pilih dulu draft dengan tombol *Pakai Voice Note Sendiri*, baru kirim Voice Note-nya ya.", parse_mode="Markdown")
    f = await update.message.voice.get_file()
    voice_path = cfg.data_dir / f"voice_job_{jid}.ogg"
    await f.download_to_drive(str(voice_path))
    STATE["pending_voice_job_id"] = None
    await _run_render_and_send(update.message, jid, voice_file=voice_path)


async def _run_render_and_send(message, jid: int, voice_file: Path | None):
    job = db.get_job(jid)
    if not job:
        return await message.reply_text("Draft tidak ditemukan.")
    db.update_job(jid, status="rendering")
    await message.reply_text(f"⚙️ Merender Reels #{jid} gaya `{job['style']}` (±3-5 menit di VPS)...", parse_mode="Markdown")
    try:
        res = await asyncio.to_thread(produce_video, cfg, job["director"], None, voice_file)
        mp4 = Path(res["mp4_path"])
        db.update_job(jid, status="ready", mp4_path=str(mp4))
        tg_file = await asyncio.to_thread(make_telegram_preview, mp4)
        with open(tg_file, "rb") as vf:
            await message.reply_video(
                video=vf,
                caption=f"✅ *Reels #{jid} siap!* ({res['duration_s']}s · {res['size_mb']} MB · voice: `{res['voice_used']}`)",
                parse_mode="Markdown",
                reply_markup=_post_keyboard(jid),
            )
    except Exception as exc:
        db.update_job(jid, status="failed")
        await message.reply_text(f"❌ Render gagal: {exc}")


async def cmd_stats(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not _is_admin(update):
        return await _deny(update)
    try:
        info = await asyncio.to_thread(get_ig_driver(cfg, db).get_insights)
        await update.message.reply_text(
            f"📊 *Instagram Insights* (`{cfg.ig_driver}`)\nAkun: `@{info.get('username')}`\nFollower: *{info.get('followers', 0):,}*\nTotal Post: *{info.get('media_count', 0)}*",
            parse_mode="Markdown",
        )
    except Exception as exc:
        await update.message.reply_text(f"⚠️ Gagal ambil Insights: {exc}")


async def cmd_auto_dm(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not _is_admin(update):
        return await _deny(update)
    if not ctx.args or len(ctx.args) < 2:
        return await update.message.reply_text("Format: `/auto_dm REPO Ini link 5 repo-nya: https://...`", parse_mode="Markdown")
    kw = ctx.args[0].upper()
    dm_text = " ".join(ctx.args[1:])
    db.upsert_dm_rule(kw, dm_text)
    await update.message.reply_text(f"✅ Auto-DM aktif untuk kata kunci `{kw}`.", parse_mode="Markdown")


async def cmd_auto_dm_list(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not _is_admin(update):
        return await _deny(update)
    rules = db.list_dm_rules()
    if not rules:
        return await update.message.reply_text("Belum ada rule Auto-DM. Tambah via `/auto_dm KEYWORD Pesan`.", parse_mode="Markdown")
    lines = ["📩 *Daftar Rule Auto-DM:*"]
    for r in rules:
        lines.append(f"• `{r['keyword']}` (hit: {r['hit_count']}) → {r['dm_text'][:60]}")
    await update.message.reply_text("\n".join(lines), parse_mode="Markdown")


async def cmd_queue(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not _is_admin(update):
        return await _deny(update)
    jobs = db.list_jobs(10)
    if not jobs:
        return await update.message.reply_text("Belum ada job render.")
    lines = ["📋 *Riwayat & Antrean Job:*"]
    for j in jobs:
        lines.append(f"• `#{j['id']}` [{j['status']}] `{j['style']}` — {j['topic'][:40]}")
    await update.message.reply_text("\n".join(lines), parse_mode="Markdown")


async def _scheduler_loop(app: Application):
    last_refresh_check = 0.0
    while True:
        await asyncio.sleep(60)
        # Weekly automatic Meta Graph API token refresh check (keeps 60-day token alive on VPS)
        if cfg.ig_driver == "graph_api" and cfg.meta_app_id and cfg.meta_app_secret and (time.time() - last_refresh_check > 7 * 86400):
            last_refresh_check = time.time()
            try:
                from bot.skills.ig_manager import GraphApiDriver
                res = await asyncio.to_thread(GraphApiDriver(cfg, db).refresh_long_lived_token)
                if cfg.admin_telegram_id and res.get("ok"):
                    await app.bot.send_message(cfg.admin_telegram_id, f"🔄 Token Instagram Graph API otomatis diperpanjang (~{res.get('expires_in_days')} hari).")
            except Exception as exc:
                print(f"[Token refresh] skipped: {exc}")

        for job in db.get_due_scheduled_jobs():
            try:
                driver = get_ig_driver(cfg, db)
                res = await asyncio.to_thread(driver.publish_reel, Path(job["mp4_path"]), job["caption"])
                db.update_job(job["id"], status="published", ig_media_id=str(res.get("media_id", "")))
                if cfg.admin_telegram_id:
                    await app.bot.send_message(cfg.admin_telegram_id, f"🚀 Jadwal Reels #{job['id']} otomatis tayang! ID: `{res.get('media_id')}`", parse_mode="Markdown")
            except Exception as exc:
                db.update_job(job["id"], status="failed")
                if cfg.admin_telegram_id:
                    await app.bot.send_message(cfg.admin_telegram_id, f"❌ Jadwal Reels #{job['id']} gagal tayang: {exc}")


async def _post_init(app: Application):
    asyncio.create_task(_scheduler_loop(app))


def run_bot() -> None:
    if not cfg.telegram_bot_token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN belum diisi di .env")
    app = Application.builder().token(cfg.telegram_bot_token).post_init(_post_init).build()
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("help", cmd_start))
    app.add_handler(CommandHandler("gaya", cmd_gaya))
    app.add_handler(CommandHandler("riset", cmd_riset))
    app.add_handler(CommandHandler("buat", cmd_buat))
    app.add_handler(CommandHandler("stats", cmd_stats))
    app.add_handler(CommandHandler("auto_dm", cmd_auto_dm))
    app.add_handler(CommandHandler("auto_dm_list", cmd_auto_dm_list))
    app.add_handler(CommandHandler("queue", cmd_queue))
    app.add_handler(CallbackQueryHandler(on_callback))
    app.add_handler(MessageHandler(filters.VOICE, on_voice))
    print(f"Telegram bot listening (admin={cfg.admin_telegram_id}, driver={cfg.ig_driver})...")
    app.run_polling()
