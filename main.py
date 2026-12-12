
import os
import random
import re
import time
import asyncio
from collections import Counter, defaultdict, deque
from datetime import datetime, timedelta, timezone
from typing import Literal

import discord
from discord import app_commands
from discord.ext import commands

# ===== MANUAL CONTROL - NOTHING HARDCODED - User sets all from Discord =====
# All values below are DEFAULTS only, change them with /bot_config, /setup, /ticket_text etc.
# No channel IDs are hardcoded - you choose them with /setup in Discord
PINK = 0xe66cb6  # Default color - change with /bot_config color:
TITLE = "CYBER HEAVEN"  # Default title - change with /bot_config title:
FOOTER = "CYBER HEAVEN - Welcome to the family"  # Default footer - change with /bot_config footer:
MAIN_IMAGE = ""  # Default image - EMPTY, you set it with /bot_config image:
WELCOME_CHANNEL_ID = 0  # NOT HARDCODED - set with /setup
RULES_CHANNEL_ID = 0  # NOT HARDCODED - set with /setup
LEVEL_UP_CHANNEL_ID = 0  # NOT HARDCODED - set with /setup
MANUAL = {"title": TITLE, "footer": FOOTER, "color": PINK, "image": MAIN_IMAGE}  # Live values edited from Discord

RULES = [
    "1. Respect kolchi, hna 3a2ila wa7da.",
    "2. No drama: ay mochkil kan7elouh b hdou2 f ticket.",
    "3. Bla spam, bla pub, bla invites.",
    "4. Bla alfaz khayba, 3onsoriya awla ihana.",
    "5. Kol channel w mawdou3o.",
    "6. Mamnou3 NSFW w ay content ma mnasbch.",
    "7. Sma3 l staff, 9rarathom nihaiya.",
    "8. Tsalya, l3ab, w 3ich f jaw dial l 3a2ila!",
]
LEVEL_ROLES = {5: "Active", 10: "VIP", 20: "Legend", 30: "Mythic"}

# ===== OWNER + ALLOWED ADMINS SYSTEM =====
OWNER_ID = 1396590553420005437  # EMRANE - Bot Owner, controls bot even if not server owner
ALLOWED_ADMINS = set()  # IDs added with /add_admin - can use bot commands in server

def is_bot_owner(uid):
    return uid == OWNER_ID

# ===== TICKET PANEL CONFIG - Full Control =====
TICKET_PANEL = {
    "title": "CYBER HEAVEN - Support",
    "description": "Marhba bik f CYBER HEAVEN! Bghiti mosa3ada?\n\n🔧 **Mosa3ada / Support** - 7taja lmosa3ada fchi moshkil\n📢 **Report** - bghiti treporti chi user\n🤝 **Partnership** - 7ab tkon partner m3ana\n✨ **Talab / Request** - 3ndek talab khass\n\nGhir khtar wa7ed men l options lteht bach t7el ticket jdid.",
    "image": "https://cdn.discordapp.com/attachments/1522319156614266890/1570902791667322960/903307255_1448823723986247_5560795212911455220_n.webp?ex=6af8c8bb&is=6af7773b&hm=c6365483f51bf48ef0afe790a2a3990236c2b6f702aa456835c80461f477224e&",
    "color": 0xe66cb6,
    "category": None,
    # FULL CONTROL: Button text + color per type
    "buttons": {
        "support": {"label": "Mosa3ada / Support", "emoji": "🔧", "style": "primary"},
        "report": {"label": "Report", "emoji": "📢", "style": "danger"},
        "partnership": {"label": "Partnership", "emoji": "🤝", "style": "success"},
        "request": {"label": "Talab / Request", "emoji": "✨", "style": "secondary"},
    },
    # FULL CONTROL: Category per ticket type - where each ticket goes
    "categories": {"support": None, "report": None, "partnership": None, "request": None},
}
STYLE_MAP = {"primary": 1, "success": 3, "danger": 4, "secondary": 2}  # discord ButtonStyle values
TICKET_OPEN = {}  # user_id -> channel_id

def is_allowed(uid):
    # Owner + Allowed Admins can use bot commands
    return uid == OWNER_ID or uid in ALLOWED_ADMINS

intents = discord.Intents.default()
intents.message_content = True
intents.members = True
intents.presences = True
bot = commands.Bot(command_prefix=commands.when_mentioned, intents=intents, help_command=None)
START = datetime.now(timezone.utc)

users = {}
afk = {}
cfg = {"log": None, "starboard": None, "suggest": None, "staff": None}
counting = {"channel": None, "current": 0}
tickets = {}
starred = set()
sent_ids = set()
replied = set()
public_def = set()
cooldowns = {}
spam = defaultdict(lambda: deque(maxlen=10))
xp_cd = {}
synced = False
INVITE_RE = re.compile(r"(discord\.gg|discord(app)?\.com/invite)/\w+", re.I)

def U(uid):
    if uid not in users:
        users[uid] = dict(money=500, bank=0, xp=0, level=1, streak=0, daily=None, inv=[], job=None, warns=[], work_last=0.0, rob_last=0.0, boost=0.0, rps=[0,0,0])
    return users[uid]

def need(level):
    return 100 + level * 40

def total_xp(u):
    return sum(need(l) for l in range(1, u["level"])) + u["xp"]

def bar(cur, tot, n=10):
    tot = max(tot, 1)
    f = int(n * min(cur, tot) / tot)
    return "█" * f + "░" * (n - f)

def fmt(n):
    return f"{n:,}"

def now():
    return datetime.now(timezone.utc)

def rank_of(uid):
    ordered = sorted(users, key=lambda k: (users[k]["level"], users[k]["xp"]), reverse=True)
    return (ordered.index(uid) + 1 if uid in ordered else len(ordered) + 1), max(len(ordered), 1)

def emb(desc=None, *, title=None, color=None, fields=None, image=None, thumb=None, author=None):
    # MANUAL: Use live Discord-set values if not given
    title = title if title is not None else MANUAL["title"]
    color = color if color is not None else MANUAL["color"]
    e = discord.Embed(title=title, description=desc, color=color)
    for f in (fields or []):
        e.add_field(name=f[0], value=f[1], inline=(f[2] if len(f) > 2 else True))
    if image:
        e.set_image(url=image)
    if thumb:
        e.set_thumbnail(url=thumb)
    if author:
        e.set_author(name=author[0], icon_url=author[1])
    e.set_footer(text=MANUAL["footer"])
    return e

def parse_color(s):
    try:
        s = (s or "").strip().lstrip("#")
        if s.lower().startswith("0x"):
            s = s[2:]
        v = int(s, 16)
        return v if 0 <= v <= 0xFFFFFF else PINK
    except Exception:
        return PINK

def is_staff(m):
    p = m.guild_permissions
    return p.administrator or p.manage_messages or p.manage_guild

async def rep(i, content=None, *, embed=None, view=None, ephemeral=False):
    replied.add(i.id)
    kw = {}
    if content:
        kw["content"] = content
    if embed is not None:
        kw["embed"] = embed
    if view is not None:
        kw["view"] = view
    return await i.followup.send(ephemeral=ephemeral, **kw)

async def fail(i, text):
    if i.id in public_def:
        public_def.discard(i.id)
        try:
            await i.delete_original_response()
        except Exception:
            pass
    replied.add(i.id)
    await i.followup.send(embed=emb(text), ephemeral=True)

def safe(eph=False, perm=None, owner=False, cd=True):
    def deco(fn):
        name = fn.__name__
        import functools
        @functools.wraps(fn)
        async def wrapper(interaction, *args, **kwargs):
            try:
                if interaction.id in sent_ids:
                    return
                sent_ids.add(interaction.id)
                if len(sent_ids) > 10000:
                    sent_ids.clear()
                if not interaction.guild:
                    await interaction.response.send_message(embed=emb("Had l command khdama ghir f server."), ephemeral=True)
                    return
                if cd:
                    key = (interaction.user.id, name)
                    t = time.time()
                    if t - cooldowns.get(key, 0) < 3:
                        await interaction.response.send_message(embed=emb("Hder chwiya! Tsenna 3 tawani w 3awd."), ephemeral=True)
                        return
                    cooldowns[key] = t
                if owner and not is_allowed(interaction.user.id):
                    await interaction.response.send_message(embed=emb("Ghir mol l bot (EMRANE) w li 3tahom l id9a9 y9edro yst3mlo had l command.\nSift l EMRANE bach yzidek b /add_admin."), ephemeral=True)
                    return
                if perm:
                    gp = interaction.user.guild_permissions
                    if not (gp.administrator or getattr(gp, perm, False)):
                        await interaction.response.send_message(embed=emb("Ma 3ndekch l sla7iya bach tdir hadchi."), ephemeral=True)
                        return
                e = eph or kwargs.get("show") == "private"
                await interaction.response.defer(ephemeral=e)
                if not e:
                    public_def.add(interaction.id)
                await fn(interaction, *args, **kwargs)
            except Exception as ex:
                print(f"[ERROR] /{name}: {ex!r}")
                try:
                    if interaction.response.is_done():
                        if interaction.id not in replied:
                            await fail(interaction, "Wa7ed l mochkil sra, 3awd jarreb mn ba3d.")
                    else:
                        await interaction.response.send_message(embed=emb("Wa7ed l mochkil sra, 3awd jarreb mn ba3d."), ephemeral=True)
                except Exception:
                    pass
            finally:
                public_def.discard(interaction.id)
                replied.discard(interaction.id)
        return wrapper
    return deco

def chan(guild, key, names=()):
    cid = cfg.get(key)
    c = guild.get_channel(cid) if cid else None
    if c is None:
        for n in names:
            c = discord.utils.get(guild.text_channels, name=n)
            if c:
                break
    if c is None and key in ("log", "staff"):
        c = guild.system_channel
    return c

async def send_log(guild, action, who, target=None, reason=None):
    try:
        ch = chan(guild, "log")
        if not ch:
            return
        fields = [("Action", action), ("Who", getattr(who, "mention", str(who)))]
        if target is not None:
            fields.append(("Target", getattr(target, "mention", str(target))))
        fields.append(("Reason", reason or "Bla sabab", False))
        fields.append(("Time", discord.utils.format_dt(now(), "F"), False))
        await ch.send(embed=emb(fields=fields))
    except Exception as ex:
        print(f"[LOG ERROR] {ex!r}")

async def dm(user, embed):
    try:
        await user.send(embed=embed)
        return True
    except Exception:
        return False

async def get_role(guild, name, create=True):
    r = discord.utils.get(guild.roles, name=name)
    if r is None and create:
        try:
            r = await guild.create_role(name=name, reason="CYBER HEAVEN bot")
        except Exception:
            r = None
    return r

def hier_error(i, target):
    if target.id == i.user.id:
        return "Ma tqdarch tdir hadchi f rassek."
    if target.id == i.guild.owner_id:
        return "Ma tqdarch tdir hadchi m3a mol l server."
    if i.user.id != i.guild.owner_id and target.top_role >= i.user.top_role:
        return "Role dyal had l member 3ali 3lik awla b7alk."
    if target.top_role >= i.guild.me.top_role:
        return "Role dyali sghir 3la had l member, 3ali l role dyal l bot."
    return None

async def sync_level_roles(member, level):
    target = None
    for lv in sorted(LEVEL_ROLES):
        if level >= lv:
            target = LEVEL_ROLES[lv]
    if not target:
        return
    role = await get_role(member.guild, target)
    if not role:
        return
    olds = [r for r in member.roles if r.name in LEVEL_ROLES.values() and r.name != target]
    if olds:
        await member.remove_roles(*olds, reason="Level up")
    if role not in member.roles:
        await member.add_roles(role, reason="Level up")

async def add_xp(member, amount, channel=None):
    u = U(member.id)
    if time.time() < u["boost"]:
        amount *= 2
    u["xp"] += amount
    up = False
    while u["xp"] >= need(u["level"]):
        u["xp"] -= need(u["level"])
        u["level"] += 1
        up = True
    if up:
        level_channel = member.guild.get_channel(LEVEL_UP_CHANNEL_ID) if member.guild else None
        target_channel = level_channel if level_channel else channel
        if target_channel:
            try:
                await target_channel.send(embed=emb(f"Mabrouk {member.mention}! Wslti l **level {u['level']}**"), delete_after=15)
            except Exception:
                pass
        try:
            await sync_level_roles(member, u["level"])
        except Exception:
            pass

def get_badges(m, u):
    b = []
    if m.id == m.guild.owner_id:
        b.append("Mol l server")
    if m.premium_since:
        b.append("Booster")
    if u["level"] >= 10:
        b.append("Level 10+")
    if u["streak"] >= 7:
        b.append("Streak 7+")
    if u["money"] + u["bank"] >= 10000:
        b.append("Ghani")
    if "VIP" in u["inv"]:
        b.append("VIP")
    return b or ["Bla badges"]

def welcome_embed(member=None):
    who = member.mention if member else "l member jdid"
    return emb(f"Mar7ba bik {who} f **CYBER HEAVEN**!\nHna kolna 3a2ila wa7da: nl3bo, nhedro, nderro chill w bla drama.\nKhod raha w ntiya f dar dialk.", image=MANUAL["image"] if MANUAL["image"] else None)

def rules_embed():
    return emb("**Qawanin dial CYBER HEAVEN**\n\n" + "\n".join(RULES) + f"\n\nChof dakchi f <#{RULES_CHANNEL_ID}>")

async def check_warn_thresholds(guild, member):
    n = len(U(member.id)["warns"])
    try:
        if n >= 5:
            await guild.ban(member, reason="5 warns")
            await send_log(guild, "Auto-Ban", bot.user, member, "5 warns")
            return "Auto-BAN (5 warns)"
        if n == 3:
            await member.kick(reason="3 warns")
            await send_log(guild, "Auto-Kick", bot.user, member, "3 warns")
            return "Auto-KICK (3 warns)"
    except Exception:
        return "Ma9dertch ndir l action automatique"
    return ""

async def auto_warn(message, reason, do_timeout=False):
    m = message.author
    U(m.id)["warns"].append(dict(reason=reason, by="AutoMod", level=1, time=now()))
    if do_timeout:
        try:
            await m.timeout(timedelta(minutes=1), reason=reason)
        except Exception:
            pass
    await send_log(message.guild, "AutoMod warn", bot.user, m, reason)
    try:
        await message.channel.send(embed=emb(f"{m.mention} t3ti warn: **{reason}**"), delete_after=8)
    except Exception:
        pass
    await check_warn_thresholds(message.guild, m)

class ConfirmView(discord.ui.View):
    def __init__(self, user_id, on_confirm):
        super().__init__(timeout=30)
        self.user_id = user_id
        self.on_confirm = on_confirm
        self.done = False
        self.message = None
    async def interaction_check(self, it):
        if it.user.id != self.user_id:
            await it.response.send_message(embed=emb("Hadchi machi dialk."), ephemeral=True)
            return False
        return True
    @discord.ui.button(label="Confirmer", style=discord.ButtonStyle.success)
    async def yes(self, it, button):
        if self.done:
            return await it.response.defer()
        self.done = True
        for c in self.children:
            c.disabled = True
        embed = await self.on_confirm()
        await it.response.edit_message(embed=embed, view=self)
        self.stop()
    @discord.ui.button(label="Annuler", style=discord.ButtonStyle.danger)
    async def no(self, it, button):
        if self.done:
            return await it.response.defer()
        self.done = True
        for c in self.children:
            c.disabled = True
        await it.response.edit_message(embed=emb("Tkanselat l 3amaliya."), view=self)
        self.stop()
    async def on_timeout(self):
        if self.done or not self.message:
            return
        for c in self.children:
            c.disabled = True
        try:
            await self.message.edit(embed=emb("Wa9t salla, tkanselat l 3amaliya."), view=self)
        except Exception:
            pass

@bot.event
async def on_ready():
    global synced
    print(f"Logged in as {bot.user} | servers: {len(bot.guilds)}")
    if not synced:
        synced = True
        try:
            cmds = await bot.tree.sync()
            print(f"Synced {len(cmds)} slash commands")
        except Exception as ex:
            print(f"[SYNC ERROR] {ex!r}")
    await bot.change_presence(activity=discord.Game("CYBER HEAVEN | /help"))

@bot.tree.error
async def on_tree_error(interaction, error):
    print(f"[TREE ERROR] {error!r}")
    try:
        e = emb("Wa7ed l mochkil sra, 3awd jarreb mn ba3d.")
        if interaction.response.is_done():
            await interaction.followup.send(embed=e, ephemeral=True)
        else:
            await interaction.response.send_message(embed=e, ephemeral=True)
    except Exception:
        pass

@bot.event
async def on_member_join(member):
    try:
        role = await get_role(member.guild, "Member", create=False)
        if role:
            await member.add_roles(role, reason="Auto role")
    except Exception as ex:
        print(f"[AUTOROLE] {ex!r}")
    await dm(member, welcome_embed(member))
    await dm(member, rules_embed())
    await send_log(member.guild, "Member joined", member, None, "Join")

@bot.event
async def on_member_remove(member):
    await send_log(member.guild, "Member left", member, None, "Leave")

@bot.event
async def on_message(message):
    if message.author.bot or not message.guild:
        return
    try:
        m = message.author
        admin = m.guild_permissions.administrator
        if not admin:
            if INVITE_RE.search(message.content):
                try:
                    await message.delete()
                except Exception:
                    pass
                await auto_warn(message, "Invite link ma m3roufch")
                return
            dq = spam[m.id]
            t = time.time()
            dq.append(t)
            if len([x for x in dq if t - x <= 5]) >= 5:
                dq.clear()
                try:
                    await message.channel.purge(limit=10, check=lambda x: x.author.id == m.id)
                except Exception:
                    pass
                await auto_warn(message, "Spam", do_timeout=True)
                return
        if counting["channel"] == message.channel.id:
            txt = message.content.strip()
            if txt.isdigit() and int(txt) == counting["current"] + 1:
                counting["current"] += 1
                try:
                    await message.add_reaction("✅")
                except Exception:
                    pass
            else:
                try:
                    await message.delete()
                except Exception:
                    pass
                counting["current"] = 0
                await message.channel.send(embed=emb(f"{m.mention} ghalat! L3d tbda mn **1**"), delete_after=6)
            return
        if m.id in afk:
            del afk[m.id]
            await message.channel.send(embed=emb(f"Mar7ba bik raja3ti {m.mention}, tm7a l AFK dialk."), delete_after=8)
        for mem in message.mentions:
            a = afk.get(mem.id)
            if a:
                if a["until"] and now() > a["until"]:
                    del afk[mem.id]
                    continue
                await message.channel.send(embed=emb(f"{mem.display_name} AFK daba: **{a['reason']}**"), delete_after=10)
        if time.time() - xp_cd.get(m.id, 0) >= 30:
            xp_cd[m.id] = time.time()
            await add_xp(m, random.randint(5, 15), message.channel)
    except Exception as ex:
        print(f"[ON_MESSAGE] {ex!r}")

HELP = {
    "3ama": ["`/help`", "`/ping`", "`/profile`", "`/avatar` `/banner`", "`/userinfo` `/serverinfo`", "`/top` `/rank`", "`/afk`", "`/ticket` `/suggest` `/report` `/remind` `/ask`"],
    "flous": ["`/daily` `/balance` `/deposit` `/withdraw` `/transfer`", "`/gamble` `/work` `/rob`", "`/shop` `/buy` `/inventory` `/use`"],
    "al3ab": ["`/8ball` `/rps` `/coinflip` `/dice` `/slot`", "`/truth` `/dare` `/joke` `/meme` `/ship` `/hug`", "`/quiz` `/giveaway` `/poll` `/counting_setup`"],
    "idara": ["`/kick` `/ban` `/unban` `/timeout` `/untimeout`", "`/warn` `/warnings` `/clearwarns`", "`/clear` `/lock` `/unlock` `/slowmode`", "`/send` `/send_rules` `/send_welcome` `/announce` `/setup`", "`/close_ticket` `/add_user`"],
}

@bot.tree.command(name="help", description="Chof ga3 l commands dial l bot")
@app_commands.describe(category="Khtar l9ism li bghiti")
@safe()
async def help_cmd(i: discord.Interaction, category: Literal['3ama', 'flous', 'al3ab', 'idara', 'kolchi'] = 'kolchi'):
    cats = list(HELP) if category == 'kolchi' else [category]
    fields = [(c.upper(), "\n".join(HELP[c]), False) for c in cats]
    await rep(i, embed=emb("Hado homa l commands dial **CYBER HEAVEN**", fields=fields, thumb=MANUAL["image"] if MANUAL["image"] else None))

@bot.tree.command(name="ping", description="Chof sor3a dial l bot")
@safe()
async def ping_cmd(i: discord.Interaction):
    up = int((now() - START).total_seconds())
    d, rem = divmod(up, 86400)
    h, rem = divmod(rem, 3600)
    mi, s = divmod(rem, 60)
    await rep(i, embed=emb(fields=[("Latency", f"{round(bot.latency * 1000)} ms"), ("Uptime", f"{d}d {h}h {mi}m {s}s"), ("Status", "Online"), ("Servers", str(len(bot.guilds)))]))

@bot.tree.command(name="profile", description="Chof profile dialek")
@safe()
async def profile_cmd(i: discord.Interaction, member: discord.Member = None):
    m = member or i.user
    u = U(m.id)
    nxt = need(u["level"])
    roles = [r.mention for r in reversed(m.roles) if r != i.guild.default_role][:10]
    await rep(i, embed=emb(f"Profile dial {m.mention}", thumb=m.display_avatar.url, fields=[("Flous", f"Wallet: **{fmt(u['money'])}**\nBank: **{fmt(u['bank'])}**"), ("Level", f"**{u['level']}**"), ("XP", f"{bar(u['xp'], nxt)} {u['xp']}/{nxt}", False), ("Warnings", str(len(u["warns"]))), ("Roles", " ".join(roles) or "Walo", False), ("Badges", " | ".join(get_badges(m, u)), False)]))

@bot.tree.command(name="avatar", description="Chof avatar dial chi wa7ed")
@safe()
async def avatar_cmd(i: discord.Interaction, member: discord.Member = None, size: Literal[128, 256, 512, 1024] = 512):
    m = member or i.user
    url = m.display_avatar.with_size(size).url
    view = discord.ui.View()
    view.add_item(discord.ui.Button(label="Download", url=url))
    await rep(i, embed=emb(f"Avatar dial {m.mention} ({size}px)", image=url), view=view)

@bot.tree.command(name="userinfo", description="Kol ma3lomat 3la chi member")
@safe()
async def userinfo_cmd(i: discord.Interaction, member: discord.Member = None):
    m = member or i.user
    await rep(i, embed=emb(f"Info dial {m.mention}", thumb=m.display_avatar.url, fields=[("ID", str(m.id)), ("Created", discord.utils.format_dt(m.created_at, "D")), ("Joined", discord.utils.format_dt(m.joined_at, "D") if m.joined_at else "?"), ("Highest role", m.top_role.mention), ("Status", str(m.status))]))

@bot.tree.command(name="serverinfo", description="Chof ma3lomat dial server")
@safe()
async def serverinfo_cmd(i: discord.Interaction):
    g = i.guild
    online = len([x for x in g.members if x.status != discord.Status.offline])
    bots = len([x for x in g.members if x.bot])
    await rep(i, embed=emb(f"**{g.name}**", thumb=g.icon.url if g.icon else None, fields=[("ID", str(g.id)), ("Owner", f"<@{g.owner_id}>"), ("Members", str(g.member_count)), ("Online", str(online)), ("Bots", str(bots)), ("Channels", str(len(g.channels))), ("Roles", str(len(g.roles)))]))

@bot.tree.command(name="top", description="Classement dial l members")
@safe()
async def top_cmd(i: discord.Interaction, type: Literal['level', 'flous', 'xp', 'warnings'] = 'level', limit: Literal[5, 10, 20] = 10):
    keyf = {"level": lambda u: (u["level"], u["xp"]), "flous": lambda u: u["money"] + u["bank"], "xp": total_xp, "warnings": lambda u: len(u["warns"])}[type]
    shown = {"level": lambda u: f"Level {u['level']}", "flous": lambda u: f"{fmt(u['money'] + u['bank'])} flous", "xp": lambda u: f"{fmt(total_xp(u))} XP", "warnings": lambda u: f"{len(u['warns'])} warns"}[type]
    ordered = sorted(users.items(), key=lambda kv: keyf(kv[1]), reverse=True)[:limit]
    if not ordered:
        return await rep(i, embed=emb("Ba9i walo f classement!"))
    lines = [f"**{n}.** <@{uid}> - {shown(u)}" for n, (uid, u) in enumerate(ordered, 1)]
    await rep(i, embed=emb(f"**Top {limit} - {type}**\n\n" + "\n".join(lines)))

@bot.tree.command(name="rank", description="Chof rank card dialek")
@safe()
async def rank_cmd(i: discord.Interaction):
    u = U(i.user.id)
    nxt = need(u["level"])
    pos, tot = rank_of(i.user.id)
    await rep(i, embed=emb(f"Rank dial {i.user.mention}", thumb=i.user.display_avatar.url, fields=[("Level", str(u["level"])), ("Rank", f"#{pos} / {tot}"), ("XP", f"{bar(u['xp'], nxt, 15)}\n{u['xp']}/{nxt}", False)]))

@bot.tree.command(name="afk", description="Dir rassek AFK")
@safe()
async def afk_cmd(i: discord.Interaction, reason: str = "Ma 3ndi sabab", duration: Literal['10min', '1h', '1day', 'custom'] = '1h', custom_minutes: app_commands.Range[int, 1, 10080] = 30):
    mins = {'10min': 10, '1h': 60, '1day': 1440, 'custom': custom_minutes}[duration]
    afk[i.user.id] = {"reason": reason, "until": now() + timedelta(minutes=mins)}
    await rep(i, embed=emb(f"{i.user.mention} daba AFK: **{reason}** ({mins} dqiqa)"))

JOBS = {"police": ["Mseki lik wa7ed hrami."], "doctor": ["3alajti 3 marda."], "teacher": ["Chr7ti dars."], "gamer": ["Rbe7ti tournoi."], "hacker": ["L9iti bug."], "streamer": ["Dert live."]}
SHOP = {"VIP": ("Role VIP", 5000, "Role VIP"), "Legend": ("Role Legend", 10000, "Role Legend"), "Color": ("Custom Color", 2000, "Color"), "XPBoost": ("XP Boost", 3000, "x2 XP 1h"), "Shield": ("Shield", 1500, "Anti-rob")}
ItemChoice = Literal['VIP', 'Legend', 'Color', 'XPBoost', 'Shield']

@bot.tree.command(name="kick", description="Tred chi member")
@app_commands.default_permissions(kick_members=True)
@safe(eph=True, perm="kick_members")
async def kick_cmd(i: discord.Interaction, member: discord.Member, reason: str = "Bla sabab"):
    err = hier_error(i, member)
    if err:
        return await fail(i, err)
    await member.kick(reason=reason)
    await send_log(i.guild, "Kick", i.user, member, reason)
    await rep(i, embed=emb(f"T kicka **{member}**"), ephemeral=True)

@bot.tree.command(name="ban", description="Bani chi member")
@app_commands.default_permissions(ban_members=True)
@safe(eph=True, perm="ban_members")
async def ban_cmd(i: discord.Interaction, member: discord.Member, reason: str = "Bla sabab"):
    err = hier_error(i, member)
    if err:
        return await fail(i, err)
    await i.guild.ban(member, reason=reason)
    await send_log(i.guild, "Ban", i.user, member, reason)
    await rep(i, embed=emb(f"T banna **{member}**"), ephemeral=True)

@bot.tree.command(name="unban", description="Fek l ban b ID")
@app_commands.default_permissions(ban_members=True)
@safe(eph=True, perm="ban_members")
async def unban_cmd(i: discord.Interaction, user_id: str):
    await i.guild.unban(discord.Object(id=int(user_id)))
    await rep(i, embed=emb(f"T fek l ban 3la <@{user_id}>"), ephemeral=True)

@bot.tree.command(name="timeout", description="Timeout")
@app_commands.default_permissions(moderate_members=True)
@safe(eph=True, perm="moderate_members")
async def timeout_cmd(i: discord.Interaction, member: discord.Member, duration: Literal['1min', '10min', '1h', '1day'], reason: str = "Bla sabab"):
    await member.timeout(timedelta(minutes=TO_MINS[duration]), reason=reason)
    await rep(i, embed=emb(f"{member.mention} f timeout l **{duration}**"), ephemeral=True)

@bot.tree.command(name="untimeout", description="Fek timeout")
@app_commands.default_permissions(moderate_members=True)
@safe(eph=True, perm="moderate_members")
async def untimeout_cmd(i: discord.Interaction, member: discord.Member):
    await member.timeout(None)
    await rep(i, embed=emb(f"T fek timeout 3la {member.mention}"), ephemeral=True)

@bot.tree.command(name="warn", description="Warn")
@app_commands.default_permissions(moderate_members=True)
@safe(eph=True, perm="moderate_members")
async def warn_cmd(i: discord.Interaction, member: discord.Member, reason: str):
    U(member.id)["warns"].append(dict(reason=reason, by=str(i.user), level=1, time=now()))
    await rep(i, embed=emb(f"{member.mention} t3ta warn. Total: {len(U(member.id)['warns'])}"), ephemeral=True)

@bot.tree.command(name="warnings", description="Chof warns")
@app_commands.default_permissions(moderate_members=True)
@safe(eph=True, perm="moderate_members")
async def warnings_cmd(i: discord.Interaction, member: discord.Member):
    w = U(member.id)["warns"]
    await rep(i, embed=emb(f"Warns dial {member.mention}: {len(w)}"), ephemeral=True)

@bot.tree.command(name="clearwarns", description="Mse7 warns")
@app_commands.default_permissions(moderate_members=True)
@safe(eph=True, perm="moderate_members")
async def clearwarns_cmd(i: discord.Interaction, member: discord.Member):
    U(member.id)["warns"].clear()
    await rep(i, embed=emb(f"T mse7o warns dial {member.mention}"), ephemeral=True)

@bot.tree.command(name="clear", description="Mse7 messages")
@app_commands.default_permissions(manage_messages=True)
@safe(eph=True, perm="manage_messages")
async def clear_cmd(i: discord.Interaction, amount: Literal[5, 10, 20, 50, 100]):
    deleted = await i.channel.purge(limit=amount)
    await rep(i, embed=emb(f"T mse7o **{len(deleted)}** message."), ephemeral=True)

@bot.tree.command(name="lock", description="Sed channel")
@app_commands.default_permissions(manage_channels=True)
@safe(eph=True, perm="manage_channels")
async def lock_cmd(i: discord.Interaction, channel: discord.TextChannel = None):
    ch = channel or i.channel
    ow = ch.overwrites_for(i.guild.default_role)
    ow.send_messages = False
    await ch.set_permissions(i.guild.default_role, overwrite=ow)
    await rep(i, embed=emb(f"T sedd {ch.mention}"), ephemeral=True)

@bot.tree.command(name="unlock", description="7ell channel")
@app_commands.default_permissions(manage_channels=True)
@safe(eph=True, perm="manage_channels")
async def unlock_cmd(i: discord.Interaction, channel: discord.TextChannel = None):
    ch = channel or i.channel
    ow = ch.overwrites_for(i.guild.default_role)
    ow.send_messages = None
    await ch.set_permissions(i.guild.default_role, overwrite=ow)
    await rep(i, embed=emb(f"T fte7 {ch.mention}"), ephemeral=True)

@bot.tree.command(name="slowmode", description="Slowmode")
@app_commands.default_permissions(manage_channels=True)
@safe(eph=True, perm="manage_channels")
async def slowmode_cmd(i: discord.Interaction, seconds: Literal[0, 5, 10, 30, 60], channel: discord.TextChannel = None):
    ch = channel or i.channel
    await ch.edit(slowmode_delay=seconds)
    await rep(i, embed=emb(f"Slowmode f {ch.mention}: **{seconds}s**"), ephemeral=True)

async def post_embed(room, message, color, image, title, ping, btn_text, btn_link):
    e = emb(message.replace("\\n", "\n"), title=title or TITLE, color=color)
    if image and image.strip().lower().startswith("http"):
        e.set_image(url=image.strip())
    kw = {"embed": e, "allowed_mentions": discord.AllowedMentions(everyone=True)}
    content = {"everyone": "|| @everyone ||", "here": "|| @here ||"}.get(ping)
    if content:
        kw["content"] = content
    if btn_text and btn_link and btn_link.strip().lower().startswith("http"):
        v = discord.ui.View()
        v.add_item(discord.ui.Button(label=btn_text[:80], url=btn_link.strip()))
        kw["view"] = v
    return await room.send(**kw)

@bot.tree.command(name="send", description="Sift embed (ghir mol server)")
@safe(eph=True, owner=True)
async def send_cmd(i: discord.Interaction, message: str, room: discord.TextChannel, couleur: str = "e66cb6", image_link: str = None, title: str = "CYBER HEAVEN", ping: Literal['none', 'everyone', 'here'] = 'none'):
    try:
        await post_embed(room, message, parse_color(couleur), image_link, title, ping, None, None)
    except discord.Forbidden:
        return await fail(i, "Ma 3ndich sla7iya.")
    await rep(i, embed=emb(f"Sift l message l #{room.name} - mra wahda safi!"), ephemeral=True)

@bot.tree.command(name="send_rules", description="Sift l qawanin + mention - ntaa khtar room w mention")
@discord.app_commands.describe(channel="Fin ghadi tsift l qawanin?", mention="Wach bghiti tmentionni kOLCHI? everyone / here / walou", title="3onwan l qawanin")
async def send_rules_cmd(i: discord.Interaction, channel: discord.TextChannel = None, mention: str = "everyone", title: str = None):
    if not is_allowed(i.user.id):
        await i.response.send_message(embed=emb("Ghir EMRANE w admins."), ephemeral=True)
        return
    await i.response.defer(ephemeral=True)
    ch = channel or i.guild.get_channel(RULES_CHANNEL_ID) or i.channel
    # MANUAL title
    e = rules_embed()
    if title:
        e.title = title
    # MENTION: ||@everyone|| hidden in spoiler, ping everyone
    content = None
    if mention:
        m = mention.lower().strip()
        if m in ("everyone", "@everyone", "all", "kolchi"):
            content = "||@everyone||"
        elif m in ("here", "@here"):
            content = "||@here||"
    await ch.send(content=content, embed=e, allowed_mentions=discord.AllowedMentions(everyone=True))
    await i.followup.send(embed=emb(f"Qawanin tsiftou l {ch.mention} ✅\n**Mention:** {content if content else 'Walou'}\n**Title:** {e.title}"), ephemeral=True)

@bot.tree.command(name="send_welcome", description="Sift welcome")
@app_commands.default_permissions(administrator=True)
@safe(eph=True, perm="administrator")
async def send_welcome_cmd(i: discord.Interaction):
    ch = i.guild.get_channel(WELCOME_CHANNEL_ID)
    if not ch:
        return await fail(i, "Ma l9itch channel dial welcome.")
    await ch.send(embed=welcome_embed())
    await rep(i, embed=emb(f"Sift welcome l #{ch.name}"), ephemeral=True)

@bot.tree.command(name="announce", description="Sift i3lan")
@app_commands.default_permissions(administrator=True)
@safe(eph=True, perm="administrator")
async def announce_cmd(i: discord.Interaction, message: str, room: discord.TextChannel, couleur: str = "e66cb6", image_link: str = None):
    await post_embed(room, message, parse_color(couleur), image_link, "ANNOUNCEMENT - CYBER HEAVEN", "everyone", None, None)
    await rep(i, embed=emb(f"Sift l i3lan l #{room.name}"), ephemeral=True)

@bot.tree.command(name="setup", description="7ded channel")
@app_commands.default_permissions(administrator=True)
@safe(eph=True, perm="administrator")
async def setup_cmd(i: discord.Interaction, type: Literal['log', 'starboard', 'suggest', 'staff'], channel: discord.TextChannel):
    cfg[type] = channel.id
    await rep(i, embed=emb(f"Channel dial **{type}** daba howa {channel.mention}"), ephemeral=True)

@bot.tree.command(name="ticket", description="7el ticket")
@safe(eph=True)
async def ticket_cmd(i: discord.Interaction, reason: Literal['support', 'report', 'suggestion', 'other'] = 'support'):
    for cid, t in tickets.items():
        if t["owner"] == i.user.id and i.guild.get_channel(cid):
            return await fail(i, f"3ndek ticket deja: <#{cid}>")
    ow = {i.guild.default_role: discord.PermissionOverwrite(view_channel=False), i.user: discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True), i.guild.me: discord.PermissionOverwrite(view_channel=True, send_messages=True, manage_channels=True)}
    name = re.sub(r"[^a-z0-9-]", "", i.user.name.lower()) or str(i.user.id)
    ch = await i.guild.create_text_channel(f"ticket-{name}", overwrites=ow, category=i.channel.category)
    tickets[ch.id] = {"owner": i.user.id, "claimed": None}
    await ch.send(content=i.user.mention, embed=emb(f"Mar7ba bik {i.user.mention}!\nSabab: **{reason}**"))
    await rep(i, embed=emb(f"T7ell ticket dialk: {ch.mention}"), ephemeral=True)

@bot.tree.command(name="close_ticket", description="Sed ticket")
@safe(eph=True)
async def close_ticket_cmd(i: discord.Interaction):
    t = tickets.get(i.channel.id)
    if not t:
        return await fail(i, "Hada machi ticket.")
    tickets.pop(i.channel.id, None)
    await i.channel.delete(reason="Ticket closed")

@bot.tree.command(name="add_user", description="Zid member l ticket")
@safe(eph=True)
async def add_user_cmd(i: discord.Interaction, member: discord.Member):
    await i.channel.set_permissions(member, view_channel=True, send_messages=True, read_message_history=True)
    await rep(i, embed=emb(f"T zad {member.mention} l ticket."), ephemeral=True)

@bot.tree.command(name="giveaway", description="Dir giveaway")
@app_commands.default_permissions(manage_guild=True)
@safe(eph=True, perm="manage_guild")
async def giveaway_cmd(i: discord.Interaction, prize: str, duration_minutes: Literal[5, 15, 60, 1440], winners: Literal[1, 2, 3] = 1):
    await rep(i, embed=emb(f"Giveaway lanca! Prize: **{prize}** - {winners} winner(s) - {duration_minutes} min"), ephemeral=True)

@bot.tree.command(name="poll", description="Dir sondage")
@app_commands.default_permissions(manage_messages=True)
@safe(eph=True, perm="manage_messages")
async def poll_cmd(i: discord.Interaction, question: str, option1: str, option2: str):
    await rep(i, embed=emb(f"**POLL**\n{question}\n\n1. {option1}\n2. {option2}"), ephemeral=True)

@bot.tree.command(name="counting_setup", description="Counting game")
@app_commands.default_permissions(manage_channels=True)
@safe(eph=True, perm="manage_channels")
async def counting_setup_cmd(i: discord.Interaction, channel: discord.TextChannel):
    counting["channel"] = channel.id
    counting["current"] = 0
    await channel.send(embed=emb("**Counting game!** Bda t3ed mn **1**."))
    await rep(i, embed=emb(f"Counting f {channel.mention} bda!"), ephemeral=True)

@bot.tree.command(name="suggest", description="Sift fikra")
@safe(eph=True)
async def suggest_cmd(i: discord.Interaction, idea: str):
    ch = chan(i.guild, "suggest", ("suggestions", "suggestion")) or i.channel
    await ch.send(embed=emb(f"**Suggestion jdida**\n\n{idea}", fields=[("Mn 3end", i.user.mention)]))
    await rep(i, embed=emb(f"Sift l fikra dialk l {ch.mention}"), ephemeral=True)

@bot.tree.command(name="report", description="Report b secret")
@safe(eph=True)
async def report_cmd(i: discord.Interaction, member: discord.Member, reason: str):
    ch = chan(i.guild, "staff", ("staff", "reports", "report")) or i.channel
    await ch.send(embed=emb("**Report jdid**", fields=[("Member", f"{member.mention}"), ("Sabab", reason, False)]))
    await rep(i, embed=emb("Sift l report l staff."), ephemeral=True)

@bot.tree.command(name="remind", description="Tfkerni")
@safe(eph=True)
async def remind_cmd(i: discord.Interaction, time: Literal['10min', '1h', '1day'], message: str):
    await rep(i, embed=emb(f"Ghadi nfkrek mn b3d **{time}**: {message}"), ephemeral=True)

@bot.tree.command(name="banner", description="Chof banner")
@safe()
async def banner_cmd(i: discord.Interaction, member: discord.Member = None):
    m = member or i.user
    u = await bot.fetch_user(m.id)
    if not u.banner:
        return await fail(i, "Ma 3ndoch banner.")
    await rep(i, embed=emb(f"Banner dial {m.mention}", image=u.banner.url))

# ================= OWNER-ONLY: ADD ADMIN =================

@bot.tree.command(name="add_admin", description="OWNER ONLY: Zid ID dyal chi wahed bach y9der yst3mel awamer l bot")
@discord.app_commands.describe(member="Chkon bghiti tzid?")
async def add_admin(interaction: discord.Interaction, member: discord.Member):
    # STRICT: Only real OWNER can add admins, allowed admins cannot add others
    if interaction.user.id != OWNER_ID:
        await interaction.response.send_message(embed=emb("Ghir EMRANE (mol l bot) y9der yzid admins."), ephemeral=True)
        return
    if member.id == OWNER_ID:
        await interaction.response.send_message(embed=emb("Hada howa mol l bot deja."), ephemeral=True)
        return
    ALLOWED_ADMINS.add(member.id)
    await interaction.response.send_message(embed=emb(f"Zedna {member.mention} (@{member.display_name})\nID: `{member.id}`\nDaba y9der yst3mel **kamel awamer l bot** f server.\n\nBach t7ydo: `/remove_admin`"), ephemeral=False)

@bot.tree.command(name="remove_admin", description="OWNER ONLY: 7yed chi wahed mn admins")
@discord.app_commands.describe(member="Chkon bghiti t7yed?")
async def remove_admin(interaction: discord.Interaction, member: discord.Member):
    if interaction.user.id != OWNER_ID:
        await interaction.response.send_message(embed=emb("Ghir EMRANE (mol l bot) y9der y7yed admins."), ephemeral=True)
        return
    if member.id in ALLOWED_ADMINS:
        ALLOWED_ADMINS.discard(member.id)
        await interaction.response.send_message(embed=emb(f"7yedna {member.mention} (@{member.display_name}) mn admins.\nDaba ma y9derch yst3mel awamer l bot."), ephemeral=False)
    else:
        await interaction.response.send_message(embed=emb(f"{member.mention} machi admin."), ephemeral=True)

@bot.tree.command(name="list_admins", description="Chof chkon 3ndo l id9a9 yst3mel l bot")
async def list_admins(interaction: discord.Interaction):
    if not is_allowed(interaction.user.id):
        await interaction.response.send_message(embed=emb("Ghir mol l bot w admins y9edro ychofo hadchi."), ephemeral=True)
        return
    if not ALLOWED_ADMINS:
        await interaction.response.send_message(embed=emb(f"**Bot Owner:** <@{OWNER_ID}> (@EMRANE)\n**Allowed Admins:** Walou - ghir ntaa bo7dek.\n\nBach tzid wahed: `/add_admin`"), ephemeral=True)
        return
    lines = [f"**Bot Owner:** <@{OWNER_ID}> (@EMRANE)"]
    for uid in ALLOWED_ADMINS:
        lines.append(f"- <@{uid}> - ID: `{uid}`")
    await interaction.response.send_message(embed=emb("\n".join(lines)), ephemeral=True)

# ================= END OWNER ADMIN =================


# ================= BOT LOOK - AVATAR / BANNER / NICK =================
# NOTE: Avatar + Banner are GLOBAL (same in all servers - Discord limit)
# Nick is PER-SERVER (different look per server)

@bot.tree.command(name="bot_avatar", description="OWNER: Bedel avatar dial l bot (global - f ga3 servers)")
@discord.app_commands.describe(image="Sift tswira awla 7et link")
async def bot_avatar(interaction: discord.Interaction, image: discord.Attachment = None, link: str = None):
    if interaction.user.id != OWNER_ID:
        await interaction.response.send_message(embed=emb("Ghir EMRANE y9der ybedel avatar dial l bot."), ephemeral=True)
        return
    await interaction.response.defer(ephemeral=True)
    try:
        data = None
        if image:
            data = await image.read()
        elif link:
            import aiohttp
            async with aiohttp.ClientSession() as s:
                async with s.get(link) as r:
                    if r.status != 200:
                        await interaction.followup.send(embed=emb("Link makhdamch."), ephemeral=True)
                        return
                    data = await r.read()
        else:
            await interaction.followup.send(embed=emb("Sift tswira (Attachment) wla Link.\nMital: `/bot_avatar image: [tswira]`"), ephemeral=True)
            return
        await bot.user.edit(avatar=data)
        await interaction.followup.send(embed=emb("Avatar dial l bot tbedel! ✅\nGhadi yban jdid f ga3 servers."), ephemeral=True)
    except Exception as ex:
        print(f"[AVATAR ERROR] {ex!r}")
        await interaction.followup.send(embed=emb("Ma 9dertch nbedel avatar. Tswira khasha tkon JPG/PNG w sghar mn 8MB."), ephemeral=True)

@bot.tree.command(name="bot_banner", description="OWNER: Bedel banner dial l bot (global)")
@discord.app_commands.describe(image="Sift tswira awla 7et link")
async def bot_banner(interaction: discord.Interaction, image: discord.Attachment = None, link: str = None):
    if interaction.user.id != OWNER_ID:
        await interaction.response.send_message(embed=emb("Ghir EMRANE y9der ybedel banner dial l bot."), ephemeral=True)
        return
    await interaction.response.defer(ephemeral=True)
    try:
        data = None
        if image:
            data = await image.read()
        elif link:
            import aiohttp
            async with aiohttp.ClientSession() as s:
                async with s.get(link) as r:
                    if r.status != 200:
                        await interaction.followup.send(embed=emb("Link makhdamch."), ephemeral=True)
                        return
                    data = await r.read()
        else:
            await interaction.followup.send(embed=emb("Sift tswira wla Link.\nMital: `/bot_banner image: [tswira]`"), ephemeral=True)
            return
        await bot.user.edit(banner=data)
        await interaction.followup.send(embed=emb("Banner dial l bot tbedel! ✅"), ephemeral=True)
    except Exception as ex:
        print(f"[BANNER ERROR] {ex!r}")
        await interaction.followup.send(embed=emb("Ma 9dertch nbedel banner. Khass l bot ykon 3ndo Nitro / Banner mftou7, w tswira sghar mn 8MB."), ephemeral=True)

@bot.tree.command(name="bot_nick", description="OWNER: Bedel smiya dial l bot ghir f HAD server")
@discord.app_commands.describe(nick="Smiya jdida dial l bot f had server")
async def bot_nick(interaction: discord.Interaction, nick: str):
    if not is_allowed(interaction.user.id):
        await interaction.response.send_message(embed=emb("Ghir EMRANE w admins y9edro ybedlo nick."), ephemeral=True)
        return
    try:
        await interaction.guild.me.edit(nick=nick)
        await interaction.response.send_message(embed=emb(f"Smiya dial l bot f **{interaction.guild.name}** wlat: **{nick}** ✅\nF servers lokhrin ghadi yb9a b smiyto l 9dima."), ephemeral=False)
    except Exception as ex:
        print(f"[NICK ERROR] {ex!r}")
        await interaction.response.send_message(embed=emb("Ma 9dertch nbedel nick. 3tini permission Change Nickname."), ephemeral=True)

@bot.tree.command(name="bot_nick_reset", description="Rje3 smiya l asliya dial l bot f had server")
async def bot_nick_reset(interaction: discord.Interaction):
    if not is_allowed(interaction.user.id):
        await interaction.response.send_message(embed=emb("Ghir EMRANE w admins."), ephemeral=True)
        return
    try:
        await interaction.guild.me.edit(nick=None)
        await interaction.response.send_message(embed=emb("Smiya rj3at l asliya: **CYBER HEAVEN** ✅"), ephemeral=False)
    except Exception:
        await interaction.response.send_message(embed=emb("Ma 9dertch."), ephemeral=True)

# ================= END BOT LOOK =================


# ================= TICKET PANEL SYSTEM =================

class TicketCloseView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
    @discord.ui.button(label="🔒 Close Ticket", style=discord.ButtonStyle.danger, custom_id="ticket_close")
    async def close_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not is_allowed(interaction.user.id) and interaction.user.id != interaction.channel.topic.split("|")[-1].strip() if interaction.channel.topic and "|" in interaction.channel.topic else False:
            # Allow ticket owner, staff, owner
            pass
        await interaction.response.send_message(embed=emb("Ticket ghadi ytsed f 5 tawani... Shukran!"), ephemeral=False)
        await asyncio.sleep(5)
        try:
            await interaction.channel.delete(reason="Ticket closed")
        except Exception:
            pass
    @discord.ui.button(label="📝 Transcript", style=discord.ButtonStyle.secondary, custom_id="ticket_transcript")
    async def transcript_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        msgs = []
        async for m in interaction.channel.history(limit=100):
            msgs.append(f"{m.author.display_name}: {m.content}")
        msgs.reverse()
        text = "\n".join(msgs) if msgs else "Walou"
        # Remove from open list
        for uid, cid in list(TICKET_OPEN.items()):
            if cid == interaction.channel.id:
                del TICKET_OPEN[uid]
        await interaction.response.send_message(f"**Transcript:**\n```\n{text[:1900]}\n```", ephemeral=True)

class TicketPanelView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
        # DYNAMIC: Build buttons from config - any number you choose!
        for kind, cfg in TICKET_PANEL["buttons"].items():
            btn = discord.ui.Button(
                label=cfg["label"],
                emoji=cfg["emoji"],
                style=discord.ButtonStyle(STYLE_MAP.get(cfg["style"], 2)),
                custom_id=f"ticket_{kind}"
            )
            # Closure to capture kind
            async def _cb(interaction: discord.Interaction, kind=kind, cfg=cfg):
                await self._create_ticket(interaction, kind, cfg["label"], cfg["emoji"])
            btn.callback = _cb
            self.add_item(btn)

    async def _create_ticket(self, interaction, kind, label, emoji):
        # 1 ticket per user
        if interaction.user.id in TICKET_OPEN:
            ch = interaction.guild.get_channel(TICKET_OPEN[interaction.user.id])
            if ch:
                await interaction.response.send_message(embed=emb(f"3ndek ticket ma7loul deja: {ch.mention}"), ephemeral=True)
                return
        await interaction.response.defer(ephemeral=True)
        overwrites = {
            interaction.guild.default_role: discord.PermissionOverwrite(view_channel=False),
            interaction.user: discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True),
            interaction.guild.me: discord.PermissionOverwrite(view_channel=True, send_messages=True, manage_channels=True),
        }
        staff_role = discord.utils.get(interaction.guild.roles, name="Staff")
        if staff_role:
            overwrites[staff_role] = discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True)
        cat_id = TICKET_PANEL["categories"].get(kind) or TICKET_PANEL.get("category")
        category = interaction.guild.get_channel(cat_id) if cat_id else None
        try:
            ch = await interaction.guild.create_text_channel(
                name=f"ticket-{kind}-{interaction.user.name}".lower()[:90],
                overwrites=overwrites, category=category,
                topic=f"Ticket {kind} | {interaction.user.id}",
                reason=f"Ticket {kind} by {interaction.user}"
            )
        except Exception as ex:
            await interaction.followup.send(embed=emb(f"Ma 9dertch n7el ticket: {ex}"), ephemeral=True)
            return
        TICKET_OPEN[interaction.user.id] = ch.id
        embed = emb(f"Marhba {interaction.user.mention} (@{interaction.user.display_name})!\n\n**No3:** {emoji} {label}\n\n3awd lina l moshkil dyalek f detail hna, Staff ghadi yjawbek f chwiya.\n\nBach tsed: wrek **🔒 Close Ticket** lteht.", title=f"🎫 Ticket - {label}")
        await ch.send(embed=embed, view=TicketCloseView())
        await interaction.followup.send(embed=emb(f"Ticket dyalek t7el: {ch.mention} ✅"), ephemeral=True)


@bot.tree.command(name="ticket_add_type", description="OWNER: Zid no3 ticket jdid - khtar ch7al men khana bghiti")
@discord.app_commands.describe(no3="Smiya code - mital: help, appeal, bug", label="Smiya li ghadi tban f زر - mital: Mosa3ada", emoji="Emoji", loun="Loun: primary, danger, success, secondary", category="Category fin ghadi ymchi had no3")
async def ticket_add_type(interaction: discord.Interaction, no3: str, label: str, emoji: str = "🎫", loun: str = "primary", category: discord.CategoryChannel = None):
    if not is_allowed(interaction.user.id):
        await interaction.response.send_message(embed=emb("Ghir EMRANE w admins."), ephemeral=True)
        return
    no3 = no3.lower().replace(" ", "_")
    if len(TICKET_PANEL["buttons"]) >= 10:
        await interaction.response.send_message(embed=emb("Wselti l max: 10 dyal l anwa3. 7yed chi wahed b `/ticket_remove_type`"), ephemeral=True)
        return
    TICKET_PANEL["buttons"][no3] = {"label": label, "emoji": emoji, "style": loun.lower() if loun.lower() in STYLE_MAP else "primary"}
    TICKET_PANEL["categories"][no3] = category.id if category else None
    await interaction.response.send_message(embed=emb(f"Zedna no3 jdid ✅\n**{emoji} {label}** (code: `{no3}`)\n**Loun:** {loun}\n**Category:** {category.name if category else 'Bla category'}\n**Daba 3ndek {len(TICKET_PANEL['buttons'])} dyal l anwa3**\n\nBach yban: 3awd sift panel b `/ticket_panel`"), ephemeral=True)

@bot.tree.command(name="ticket_remove_type", description="OWNER: 7yed no3 ticket - n9es men 3adad l khanat")
@discord.app_commands.describe(no3="Achmen no3 bghiti t7yed?")
async def ticket_remove_type(interaction: discord.Interaction, no3: str):
    if not is_allowed(interaction.user.id):
        await interaction.response.send_message(embed=emb("Ghir EMRANE w admins."), ephemeral=True)
        return
    no3 = no3.lower()
    if no3 not in TICKET_PANEL["buttons"]:
        await interaction.response.send_message(embed=emb(f"No3 `{no3}` makaynch."), ephemeral=True)
        return
    del TICKET_PANEL["buttons"][no3]
    TICKET_PANEL["categories"].pop(no3, None)
    await interaction.response.send_message(embed=emb(f"7yedna no3 **{no3}** ✅\nDaba b9aw **{len(TICKET_PANEL['buttons'])}** dyal l anwa3.\nBach yban: 3awd sift panel b `/ticket_panel`"), ephemeral=True)

@bot.tree.command(name="ticket_types", description="Chof ch7al men no3 3ndek daba")
async def ticket_types(interaction: discord.Interaction):
    if not is_allowed(interaction.user.id):
        await interaction.response.send_message(embed=emb("Ghir EMRANE w admins."), ephemeral=True)
        return
    lines = [f"**3adad l khanat: {len(TICKET_PANEL['buttons'])}**\n"]
    for kind, cfg in TICKET_PANEL["buttons"].items():
        cat_id = TICKET_PANEL["categories"].get(kind)
        cat = interaction.guild.get_channel(cat_id).name if cat_id and interaction.guild.get_channel(cat_id) else "Bla category"
        lines.append(f"{cfg['emoji']} **{cfg['label']}** - code: `{kind}` - loun: {cfg['style']} - category: {cat}")
    await interaction.response.send_message(embed=emb("\n".join(lines)), ephemeral=True)

@bot.tree.command(name="ticket_panel", description="OWNER: Sift Ticket Panel f had channel - Full Control")
@discord.app_commands.describe(title="3onwan l panel", description="Klam l panel", image="Link tswira", color="Loun hex - mital e66cb6")
async def ticket_panel(interaction: discord.Interaction, title: str = None, description: str = None, image: str = None, color: str = None, channel: discord.TextChannel = None):
    if not is_allowed(interaction.user.id):
        await interaction.response.send_message(embed=emb("Ghir EMRANE w admins."), ephemeral=True)
        return
    if title:
        TICKET_PANEL["title"] = title
    if description:
        TICKET_PANEL["description"] = description
    if image:
        TICKET_PANEL["image"] = image
    if color:
        TICKET_PANEL["color"] = parse_color(color)
    target = channel or interaction.channel
    e = discord.Embed(title=TICKET_PANEL["title"], description=TICKET_PANEL["description"], color=TICKET_PANEL["color"])
    if TICKET_PANEL["image"]:
        e.set_image(url=TICKET_PANEL["image"])
    e.set_footer(text=MANUAL["footer"])
    await target.send(embed=e, view=TicketPanelView())
    await interaction.response.send_message(embed=emb(f"Ticket Panel tsift l {target.mention} ✅\n**Title:** {TICKET_PANEL['title']}"), ephemeral=True)

@bot.tree.command(name="ticket_panel_config", description="Chof config dyal Ticket Panel")
async def ticket_panel_config(interaction: discord.Interaction):
    if not is_allowed(interaction.user.id):
        await interaction.response.send_message(embed=emb("Ghir EMRANE w admins."), ephemeral=True)
        return
    e = emb(f"**Title:** {TICKET_PANEL['title']}\n**Description:** {TICKET_PANEL['description'][:500]}\n**Image:** {TICKET_PANEL['image'][:80]}...\n**Color:** #{TICKET_PANEL['color']:06x}\n**Open Tickets:** {len(TICKET_OPEN)}", title="TICKET PANEL CONFIG")
    await interaction.response.send_message(embed=e, ephemeral=True)


@bot.tree.command(name="ticket_button", description="OWNER: Bedel smiya + loun + emoji dyal زر تيكت")
@discord.app_commands.describe(no3="Achmen no3?", label="Smiya jdida dyal زر - mital: Mosa3ada", loun="Loun: primary=زرق, danger=حمر, success=خضر, secondary=رمادي", emoji="Emoji jdida")
async def ticket_button(interaction: discord.Interaction, no3: str, label: str = None, loun: str = None, emoji: str = None):
    if not is_allowed(interaction.user.id):
        await interaction.response.send_message(embed=emb("Ghir EMRANE w admins."), ephemeral=True)
        return
    no3 = no3.lower()
    if no3 not in TICKET_PANEL["buttons"]:
        await interaction.response.send_message(embed=emb("No3 ghalet. Khtar: support, report, partnership, request"), ephemeral=True)
        return
    if label:
        TICKET_PANEL["buttons"][no3]["label"] = label
    if loun and loun.lower() in STYLE_MAP:
        TICKET_PANEL["buttons"][no3]["style"] = loun.lower()
    if emoji:
        TICKET_PANEL["buttons"][no3]["emoji"] = emoji
    b = TICKET_PANEL["buttons"][no3]
    await interaction.response.send_message(embed=emb(f"Button **{no3}** tbedel ✅\n**Smiya:** {b['emoji']} {b['label']}\n**Loun:** {b['style']}\n\nBach yban: 3awd sift panel b `/ticket_panel`"), ephemeral=True)

@bot.tree.command(name="ticket_category", description="OWNER: 7ded fin ghadi ymchi kol no3 ticket - Category khassa")
@discord.app_commands.describe(no3="Achmen no3?", category="Category fin ghadi ymchi had no3")
async def ticket_category(interaction: discord.Interaction, no3: str, category: discord.CategoryChannel):
    if not is_allowed(interaction.user.id):
        await interaction.response.send_message(embed=emb("Ghir EMRANE w admins."), ephemeral=True)
        return
    no3 = no3.lower()
    if no3 not in TICKET_PANEL["categories"]:
        await interaction.response.send_message(embed=emb("No3 ghalet. Khtar: support, report, partnership, request"), ephemeral=True)
        return
    TICKET_PANEL["categories"][no3] = category.id
    await interaction.response.send_message(embed=emb(f"Tickets dyal **{no3}** daba ghadi ymchiw l Category: **{category.name}** ✅\n\nMital: Report -> Category Reports, Support -> Category Support"), ephemeral=True)

@bot.tree.command(name="ticket_text", description="OWNER: Bedel klam l panel - Title + Description + Image + Color")
@discord.app_commands.describe(title="3onwan jdid", description="Klam jdid", image="Link tswira jdida", color="Loun hex")
async def ticket_text(interaction: discord.Interaction, title: str = None, description: str = None, image: str = None, color: str = None):
    if not is_allowed(interaction.user.id):
        await interaction.response.send_message(embed=emb("Ghir EMRANE w admins."), ephemeral=True)
        return
    if title:
        TICKET_PANEL["title"] = title
    if description:
        TICKET_PANEL["description"] = description
    if image:
        TICKET_PANEL["image"] = image
    if color:
        TICKET_PANEL["color"] = parse_color(color)
    await interaction.response.send_message(embed=emb(f"Panel tbedel ✅\n**Title:** {TICKET_PANEL['title']}\n**Color:** #{TICKET_PANEL['color']:06x}\n\nBach yban: 3awd sift panel b `/ticket_panel`"), ephemeral=True)

# ================= END TICKET PANEL =================


# ================= MANUAL CONTROL - BOT CONFIG =================

@bot.tree.command(name="bot_config", description="OWNER: Bedel Title / Footer / Color / Image dyal l bot mn Discord - MANUAL")
@discord.app_commands.describe(title="3onwan jdid - mital: CYBER HEAVEN", footer="Footer jdid - mital: Welcome to the family", color="Loun hex - mital: e66cb6", image="Link tswira jdida")
async def bot_config(interaction: discord.Interaction, title: str = None, footer: str = None, color: str = None, image: str = None):
    if not is_allowed(interaction.user.id):
        await interaction.response.send_message(embed=emb("Ghir EMRANE w admins."), ephemeral=True)
        return
    if title:
        MANUAL["title"] = title
    if footer:
        MANUAL["footer"] = footer
    if color:
        MANUAL["color"] = parse_color(color)
    if image:
        MANUAL["image"] = image
    e = emb(f"**Title:** {MANUAL['title']}\n**Footer:** {MANUAL['footer']}\n**Color:** #{MANUAL['color']:06x}\n**Image:** {'M7tota ✅' if MANUAL['image'] else 'Walou - 7et image b /bot_config'}\n\nDaba kOLCHI ghadi yban b hadchi jdid - Title, Footer, Color, Image.", title="BOT CONFIG - MANUAL")
    if MANUAL["image"]:
        e.set_image(url=MANUAL["image"])
    await interaction.response.send_message(embed=e, ephemeral=False)

@bot.tree.command(name="bot_config_show", description="Chof config dyalek daba")
async def bot_config_show(interaction: discord.Interaction):
    if not is_allowed(interaction.user.id):
        await interaction.response.send_message(embed=emb("Ghir EMRANE w admins."), ephemeral=True)
        return
    e = emb(f"**Title:** {MANUAL['title']}\n**Footer:** {MANUAL['footer']}\n**Color:** #{MANUAL['color']:06x}\n**Image:** {MANUAL['image'][:60] + '...' if MANUAL['image'] else 'Walou'}\n**Welcome:** {'Set ✅' if WELCOME_CHANNEL_ID else 'Mamsetich - /setup'}\n**Rules:** {'Set ✅' if RULES_CHANNEL_ID else 'Mamsetich - /setup'}\n**Level:** {'Set ✅' if LEVEL_UP_CHANNEL_ID else 'Mamsetich - /setup'}", title="BOT CONFIG DYALEK")
    await interaction.response.send_message(embed=e, ephemeral=True)

# ================= END MANUAL CONTROL =================


# ================= SIMPLE PANEL SYSTEM - ONE COMMAND, NO MESS =================
# Idea: /make_panel creates ONE panel in ONE room, with its OWN buttons.
# Old panels stay as they are, new panel does NOT affect old ones.
# No add/remove steps, no global config mess.

PANELS = {}  # message_id -> {buttons: {kind: {label, emoji, style}}, category_id}

class SimpleTicketView(discord.ui.View):
    def __init__(self, panel_id, buttons):
        super().__init__(timeout=None)
        self.panel_id = panel_id
        self.buttons_cfg = buttons
        for kind, cfg in buttons.items():
            btn = discord.ui.Button(label=cfg["label"], emoji=cfg["emoji"], style=discord.ButtonStyle(STYLE_MAP.get(cfg["style"], 2)), custom_id=f"simple_{panel_id}_{kind}")
            async def _cb(interaction: discord.Interaction, kind=kind, cfg=cfg, panel_id=panel_id):
                await self._open_ticket(interaction, kind, cfg, panel_id)
            btn.callback = _cb
            self.add_item(btn)
    async def _open_ticket(self, interaction, kind, cfg, panel_id):
        if interaction.user.id in TICKET_OPEN:
            ch = interaction.guild.get_channel(TICKET_OPEN[interaction.user.id])
            if ch:
                await interaction.response.send_message(embed=emb(f"3ndek ticket ma7loul deja: {ch.mention}"), ephemeral=True)
                return
        await interaction.response.defer(ephemeral=True)
        overwrites = {
            interaction.guild.default_role: discord.PermissionOverwrite(view_channel=False),
            interaction.user: discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True),
            interaction.guild.me: discord.PermissionOverwrite(view_channel=True, send_messages=True, manage_channels=True),
        }
        staff_role = discord.utils.get(interaction.guild.roles, name="Staff")
        if staff_role:
            overwrites[staff_role] = discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True)
        # Category = panel's category, or channel's category
        panel = PANELS.get(panel_id, {})
        cat_id = panel.get("category_id")
        category = interaction.guild.get_channel(cat_id) if cat_id else interaction.channel.category
        try:
            ch = await interaction.guild.create_text_channel(name=f"ticket-{kind}-{interaction.user.name}".lower()[:90], overwrites=overwrites, category=category, topic=f"Ticket {kind} | {interaction.user.id}")
        except Exception as ex:
            await interaction.followup.send(embed=emb(f"Ma 9dertch n7el ticket: {ex}"), ephemeral=True)
            return
        TICKET_OPEN[interaction.user.id] = ch.id
        await ch.send(embed=emb(f"Marhba {interaction.user.mention} (@{interaction.user.display_name})!\n\n**No3:** {cfg['emoji']} {cfg['label']}\n\n3awd lina chno bghiti hna, Staff ghadi yjawbek.", title=f"🎫 Ticket - {cfg['label']}"), view=TicketCloseView())
        await interaction.followup.send(embed=emb(f"Ticket dyalek t7el: {ch.mention} ✅"), ephemeral=True)

@bot.tree.command(name="make_panel", description="SIMPLE: Sift panel jdid - khtar emojis + mention everyone")
@discord.app_commands.describe(channel="Fin ghadi tsift l panel?", title="3onwan l panel", description="Klam l panel", image="Link tswira", color="Loun - mital e66cb6", buttons="Smyat l azrar - far9 b , - mital: شراء, مساعدة", emojis="Emojis dyal l azrar - far9 b , - mital: 🛒, 🔧", mention="Wach bghiti tmentionni kOLCHI? everyone / here / walou", category="Category fin ghadi ymchiw tickets")
async def make_panel(interaction: discord.Interaction, channel: discord.TextChannel, title: str, description: str, buttons: str, emojis: str = None, mention: str = None, image: str = None, color: str = None, category: discord.CategoryChannel = None):
    if not is_allowed(interaction.user.id):
        await interaction.response.send_message(embed=emb("Ghir EMRANE w admins."), ephemeral=True)
        return
    # Parse buttons: "شراء, مساعدة, ريبورت" -> 3 buttons
    names = [b.strip() for b in buttons.split(",") if b.strip()][:5]  # max 5
    if not names:
        await interaction.response.send_message(embed=emb("Kteb smyat l azrar. Mital: شراء, مساعدة"), ephemeral=True)
        return
    # MANUAL EMOJIS: User chooses emoji next to each word - e.g. emojis: "🛒, 🔧"
    auto_styles = ["primary", "danger", "success", "secondary", "primary"]
    if emojis:
        user_emojis = [e.strip() for e in emojis.split(",")]
    else:
        user_emojis = ["🎫", "🔧", "📢", "🤝", "✨"]
    btns = {}
    for i, name in enumerate(names):
        kind = f"b{i}_{name.replace(' ', '_')[:20]}"
        chosen_emoji = user_emojis[i] if i < len(user_emojis) else "🎫"
        btns[kind] = {"label": name, "emoji": chosen_emoji, "style": auto_styles[i % len(auto_styles)]}
    panel_id = f"{interaction.guild_id}_{len(PANELS)+1}_{int(__import__('time').time())}"
    PANELS[panel_id] = {"buttons": btns, "category_id": category.id if category else (channel.category.id if channel.category else None), "title": title}
    e = discord.Embed(title=title, description=description, color=parse_color(color) if color else MANUAL["color"])
    if image:
        e.set_image(url=image)
    elif MANUAL["image"]:
        e.set_image(url=MANUAL["image"])
    e.set_footer(text=MANUAL["footer"])
    # MENTION: ||@everyone|| - ping everyone but hidden in spoiler, click to reveal
    content = None
    if mention:
        m = mention.lower().strip()
        if m in ("everyone", "@everyone", "all", "kolchi"):
            content = "||@everyone||"
        elif m in ("here", "@here"):
            content = "||@here||"
    msg = await channel.send(content=content, embed=e, view=SimpleTicketView(panel_id, btns), allowed_mentions=discord.AllowedMentions(everyone=True))
    # Save message id for persistence
    PANELS[panel_id]["message_id"] = msg.id
    await interaction.response.send_message(embed=emb(f"Panel tsift l {channel.mention} ✅\n**Title:** {title}\n**Azrar:** {', '.join(names)} ({len(names)} khanat)\n**Tickets ghadi ymchiw l:** {category.name if category else (channel.category.name if channel.category else 'Bla category')}\n\nHad l panel **bo7do** - ma ghadi ytbdelch ila bedelti panel akhor."), ephemeral=True)

@bot.tree.command(name="panel_reset", description="Mse7 kOLCHI dyal panels l9dam - bach tbedda n9i")
async def panel_reset(interaction: discord.Interaction):
    if interaction.user.id != OWNER_ID:
        await interaction.response.send_message(embed=emb("Ghir EMRANE."), ephemeral=True)
        return
    PANELS.clear()
    TICKET_PANEL["buttons"] = {"support": {"label": "Mosa3ada / Support", "emoji": "🔧", "style": "primary"}}
    TICKET_PANEL["categories"] = {"support": None}
    await interaction.response.send_message(embed=emb("Mse7na kOLCHI ✅\nDaba bda n9i b `/make_panel` - panel wa7ed f kol room."), ephemeral=True)

# ================= END SIMPLE PANEL =================

TOKEN = os.getenv("TOKEN")
if not TOKEN:
    print("TOKEN makaynch f Railway Variables!")
else:
    try:
        bot.run(TOKEN)
    except discord.LoginFailure:
        print("Token ghalet")
