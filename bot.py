import os, sqlite3, asyncio, logging
from datetime import datetime, date, timedelta
from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message, CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup

TOKEN=os.getenv("BOT_TOKEN","")
ADMIN_IDS={int(x) for x in os.getenv("ADMIN_IDS","8420732280,8875720446").split(",") if x.strip()}
DB=os.getenv("DB_PATH","far_from_matrix.db")
if not TOKEN: raise RuntimeError("BOT_TOKEN missing")

bot=Bot(TOKEN); dp=Dispatcher(); router=Router(); dp.include_router(router)
db=sqlite3.connect(DB,check_same_thread=False); db.row_factory=sqlite3.Row
db.execute("PRAGMA journal_mode=WAL")

def q(sql,args=(),fetch=False,one=False):
    c=db.execute(sql,args); db.commit()
    if fetch:
        r=c.fetchall()
        return (r[0] if r else None) if one else r
def init():
    db.executescript("""
    CREATE TABLE IF NOT EXISTS members(user_id INTEGER PRIMARY KEY,name TEXT,work TEXT,role TEXT DEFAULT 'New Member',join_date TEXT,status TEXT DEFAULT 'Active',notes TEXT,last_seen TEXT);
    CREATE TABLE IF NOT EXISTS attendance(user_id INTEGER,day TEXT,UNIQUE(user_id,day));
    CREATE TABLE IF NOT EXISTS missions(id INTEGER PRIMARY KEY AUTOINCREMENT,title TEXT,description TEXT,deadline TEXT,priority TEXT,reward INTEGER DEFAULT 0,status TEXT DEFAULT 'Pending',created_at TEXT);
    CREATE TABLE IF NOT EXISTS mission_members(mission_id INTEGER,user_id INTEGER,progress INTEGER DEFAULT 0,status TEXT DEFAULT 'Assigned',PRIMARY KEY(mission_id,user_id));
    CREATE TABLE IF NOT EXISTS tasks(id INTEGER PRIMARY KEY AUTOINCREMENT,title TEXT,description TEXT,assigned_to INTEGER,deadline TEXT,status TEXT DEFAULT 'Pending');
    CREATE TABLE IF NOT EXISTS businesses(id INTEGER PRIMARY KEY AUTOINCREMENT,name TEXT,description TEXT,manager_id INTEGER,status TEXT DEFAULT 'Active');
    CREATE TABLE IF NOT EXISTS services(id INTEGER PRIMARY KEY AUTOINCREMENT,name TEXT,description TEXT,active INTEGER DEFAULT 1);
    CREATE TABLE IF NOT EXISTS work_requests(id INTEGER PRIMARY KEY AUTOINCREMENT,user_id INTEGER,name TEXT,service TEXT,details TEXT,budget TEXT,status TEXT DEFAULT 'Pending',assigned_admin INTEGER,created_at TEXT);
    CREATE TABLE IF NOT EXISTS contacts(id INTEGER PRIMARY KEY AUTOINCREMENT,label TEXT,name TEXT,username TEXT,description TEXT);
    CREATE TABLE IF NOT EXISTS announcements(id INTEGER PRIMARY KEY AUTOINCREMENT,text TEXT,created_at TEXT);
    CREATE TABLE IF NOT EXISTS resources(id INTEGER PRIMARY KEY AUTOINCREMENT,title TEXT,url TEXT,description TEXT);
    CREATE TABLE IF NOT EXISTS votes(id INTEGER PRIMARY KEY AUTOINCREMENT,question TEXT,options TEXT,status TEXT DEFAULT 'Open');
    CREATE TABLE IF NOT EXISTS votes_cast(vote_id INTEGER,user_id INTEGER,option TEXT,PRIMARY KEY(vote_id,user_id));
    CREATE TABLE IF NOT EXISTS logs(id INTEGER PRIMARY KEY AUTOINCREMENT,actor INTEGER,action TEXT,target INTEGER,created_at TEXT);
    """); db.commit()
def admin(u): return u in ADMIN_IDS
def mem(u): return q("SELECT * FROM members WHERE user_id=?",(u,),True,True)
def K(rows): return InlineKeyboardMarkup(inline_keyboard=rows)

def user_menu():
    return K([[InlineKeyboardButton(text="📊 Dashboard",callback_data="dash"),InlineKeyboardButton(text="👤 Profile",callback_data="profile")],
    [InlineKeyboardButton(text="📅 Attendance",callback_data="attendance"),InlineKeyboardButton(text="🎯 Missions",callback_data="missions")],
    [InlineKeyboardButton(text="📋 Tasks",callback_data="tasks"),InlineKeyboardButton(text="📢 Announcements",callback_data="ann")],
    [InlineKeyboardButton(text="🗳️ Voting",callback_data="votes"),InlineKeyboardButton(text="📚 Resources",callback_data="resources")],
    [InlineKeyboardButton(text="📞 Contact Admin",callback_data="contacts")]])

def admin_menu():
    return K([[InlineKeyboardButton(text="📊 Dashboard",callback_data="adash")],
    [InlineKeyboardButton(text="👥 Members",callback_data="members"),InlineKeyboardButton(text="🎯 Missions",callback_data="amissions")],
    [InlineKeyboardButton(text="📋 Tasks",callback_data="atasks"),InlineKeyboardButton(text="🏢 Businesses",callback_data="businesses")],
    [InlineKeyboardButton(text="💼 Work Requests",callback_data="requests"),InlineKeyboardButton(text="🛠 Services",callback_data="services")],
    [InlineKeyboardButton(text="📢 Broadcast",callback_data="broadcast"),InlineKeyboardButton(text="🗳️ Votes",callback_data="avotes")],
    [InlineKeyboardButton(text="📞 Contacts",callback_data="acontacts"),InlineKeyboardButton(text="📚 Resources",callback_data="aresources")],
    [InlineKeyboardButton(text="📜 Logs",callback_data="logs")]])

class S(StatesGroup):
    uid=State(); name=State(); work=State(); notes=State()
    mt=State(); md=State(); deadline=State(); priority=State(); reward=State()
    tt=State(); td=State(); tu=State(); tdeadline=State()
    bn=State(); bd=State(); bm=State()
    sn=State(); sd=State()
    rn=State(); rs=State(); rd=State(); rb=State()
    reply=State(); broadcast=State()
    cl=State(); cn=State(); cu=State(); cd=State()
    rt=State(); ru=State(); rdesc=State()
    vq=State(); vo=State()

@router.message(Command("start"))
async def start(m:Message):
    u=m.from_user.id
    if admin(u): return await m.answer("👑 FAR FROM MATRIX — Admin Panel",reply_markup=admin_menu())
    x=mem(u)
    if x:
        q("UPDATE members SET last_seen=? WHERE user_id=?",(datetime.utcnow().isoformat(),u))
        return await m.answer(f"⚡ Welcome, {x['name']}\n👑 {x['role']}",reply_markup=user_menu())
    await m.answer("⚡ FAR FROM MATRIX\n\nYou are not a registered member.",reply_markup=K([[InlineKeyboardButton(text="💼 Request Work",callback_data="request")],[InlineKeyboardButton(text="🛠 Available Services",callback_data="services_public")],[InlineKeyboardButton(text="📞 Contact Admin",callback_data="contacts")]]))

@router.message(Command("dash"))
async def dash(m:Message):
    if admin(m.from_user.id): return await adash(m)
    x=mem(m.from_user.id)
    if not x: return await start(m)
    a=q("SELECT COUNT(*) c FROM attendance WHERE user_id=?",(m.from_user.id,),True,True)["c"]
    ms=q("SELECT COUNT(*) c FROM mission_members WHERE user_id=?",(m.from_user.id,),True,True)["c"]
    await m.answer(f"📊 DASHBOARD\n\n👤 {x['name']}\n🆔 {x['user_id']}\n💼 {x['work'] or '-'}\n👑 {x['role']}\n📅 Joined: {x['join_date']}\n🟢 {x['status']}\n\n📅 Attendance: {a}\n🎯 Missions: {ms}",reply_markup=user_menu())

@router.message(Command("admin"))
async def adm(m:Message):
    if admin(m.from_user.id): await m.answer("👑 Admin Panel",reply_markup=admin_menu())

async def mark(m):
    if not mem(m.from_user.id): return
    try: q("INSERT INTO attendance VALUES(?,?)",(m.from_user.id,date.today().isoformat())); await m.answer("✅ Attendance marked.")
    except sqlite3.IntegrityError: await m.answer("ℹ️ Already marked today.")
    await m.answer("Menu",reply_markup=user_menu())

@router.message(Command("attendance"))
async def attendance(m): await mark(m)

@router.callback_query(F.data=="attendance")
async def att(c): await mark(c.message); await c.answer()

@router.callback_query(F.data=="dash")
async def cb_dash(c): await dash(c.message); await c.answer()

@router.callback_query(F.data=="profile")
async def profile(c):
    x=mem(c.from_user.id)
    if x: await c.message.answer(f"👤 {x['name']}\n🆔 <code>{x['user_id']}</code>\n💼 {x['work'] or '-'}\n👑 {x['role']}\n📅 {x['join_date']}\n🟢 {x['status']}",parse_mode="HTML")
    await c.answer()

@router.callback_query(F.data=="members")
async def members(c):
    if not admin(c.from_user.id): return
    rows=q("SELECT * FROM members ORDER BY join_date DESC",fetch=True)
    text="👥 MEMBERS\n\n"+("\n".join(f"{r['name']} | {r['role']} | {r['user_id']}" for r in rows) or "None")
    await c.message.answer(text,reply_markup=K([[InlineKeyboardButton(text="➕ Add",callback_data="addm")],[InlineKeyboardButton(text="✏️ Edit",callback_data="editm")],[InlineKeyboardButton(text="🗑 Delete",callback_data="delm")]])); await c.answer()

@router.callback_query(F.data=="addm")
async def addm(c,state):
    await c.message.answer("Telegram User ID:"); await state.set_state(S.uid); await c.answer()
@router.message(S.uid)
async def uid(m,state):
    try: u=int(m.text)
    except: return await m.answer("Numeric ID required.")
    await state.update_data(uid=u); await m.answer("Name:"); await state.set_state(S.name)
@router.message(S.name)
async def nm(m,state): await state.update_data(name=m.text); await m.answer("Work:"); await state.set_state(S.work)
@router.message(S.work)
async def wk(m,state): await state.update_data(work=m.text); await m.answer("Notes (or -):"); await state.set_state(S.notes)
@router.message(S.notes)
async def ns(m,state):
    d=await state.get_data(); uid=d["uid"]; old=mem(uid); jd=old["join_date"] if old else date.today().isoformat()
    q("INSERT OR REPLACE INTO members(user_id,name,work,role,join_date,status,notes,last_seen) VALUES(?,?,?,COALESCE((SELECT role FROM members WHERE user_id=?),'New Member'),?,'Active',?,?)",(uid,d["name"],d["work"],uid,jd,"" if m.text=="-" else m.text,datetime.utcnow().isoformat()))
    await state.clear(); await m.answer("✅ Member saved.",reply_markup=admin_menu())

@router.callback_query(F.data=="editm")
async def editm(c,state): await c.message.answer("User ID to edit:"); await state.set_state(S.uid); await state.update_data(edit=True); await c.answer()
@router.callback_query(F.data=="delm")
async def delm(c):
    rows=q("SELECT user_id,name FROM members",fetch=True)
    await c.message.answer("Select:",reply_markup=K([[InlineKeyboardButton(text=f"🗑 {r['name']}",callback_data=f"delete:{r['user_id']}")] for r in rows])); await c.answer()
@router.callback_query(F.data.startswith("delete:"))
async def delete(c):
    if admin(c.from_user.id):
        u=int(c.data.split(":")[1]); q("DELETE FROM members WHERE user_id=?",(u,)); await c.message.answer("🗑 Member deleted. Access revoked.")
    await c.answer()

@router.callback_query(F.data=="missions")
async def missions(c):
    rows=q("SELECT m.* FROM missions m JOIN mission_members mm ON m.id=mm.mission_id WHERE mm.user_id=?",(c.from_user.id,),True)
    await c.message.answer("🎯 MY MISSIONS\n\n"+("\n".join(f"#{r['id']} {r['title']} — {r['status']}" for r in rows) or "None")); await c.answer()
@router.callback_query(F.data=="amissions")
async def amissions(c):
    if not admin(c.from_user.id): return
    rows=q("SELECT * FROM missions ORDER BY id DESC",fetch=True)
    await c.message.answer("🎯 MISSIONS\n\n"+("\n".join(f"#{r['id']} {r['title']} — {r['status']}" for r in rows) or "None"),reply_markup=K([[InlineKeyboardButton(text="➕ Create Mission",callback_data="cm")]])); await c.answer()
@router.callback_query(F.data=="cm")
async def cm(c,state): await c.message.answer("Mission title:"); await state.set_state(S.mt); await c.answer()
@router.message(S.mt)
async def mt(m,state): await state.update_data(t=m.text); await m.answer("Description:"); await state.set_state(S.md)
@router.message(S.md)
async def md(m,state): await state.update_data(d=m.text); await m.answer("Deadline YYYY-MM-DD or -:"); await state.set_state(S.deadline)
@router.message(S.deadline)
async def dl(m,state): await state.update_data(dl="" if m.text=="-" else m.text); await m.answer("Priority:"); await state.set_state(S.priority)
@router.message(S.priority)
async def pr(m,state): await state.update_data(p=m.text); await m.answer("Reward points:"); await state.set_state(S.reward)
@router.message(S.reward)
async def rw(m,state):
    d=await state.get_data()
    try: r=int(m.text)
    except: r=0
    mid=q("INSERT INTO missions(title,description,deadline,priority,reward,created_at) VALUES(?,?,?,?,?,?)",(d["t"],d["d"],d["dl"],d["p"],r,datetime.utcnow().isoformat()))
    await state.clear(); await m.answer(f"🎯 Mission #{mid} created. Assign it to members from your admin workflow.")

@router.callback_query(F.data=="tasks")
async def tasks(c):
    rows=q("SELECT * FROM tasks WHERE assigned_to=?",(c.from_user.id,),True)
    await c.message.answer("📋 TASKS\n\n"+("\n".join(f"#{r['id']} {r['title']} — {r['status']}" for r in rows) or "None")); await c.answer()
@router.callback_query(F.data=="atasks")
async def atasks(c):
    if admin(c.from_user.id):
        rows=q("SELECT * FROM tasks ORDER BY id DESC",fetch=True)
        await c.message.answer("📋 TASKS\n\n"+("\n".join(f"#{r['id']} {r['title']} → {r['assigned_to']}" for r in rows) or "None"),reply_markup=K([[InlineKeyboardButton(text="➕ Create Task",callback_data="ct")]]))
    await c.answer()
@router.callback_query(F.data=="ct")
async def ct(c,state): await c.message.answer("Task title:"); await state.set_state(S.tt); await c.answer()
@router.message(S.tt)
async def t1(m,state): await state.update_data(t=m.text); await m.answer("Description:"); await state.set_state(S.td)
@router.message(S.td)
async def t2(m,state): await state.update_data(d=m.text); await m.answer("Assign User ID:"); await state.set_state(S.tu)
@router.message(S.tu)
async def t3(m,state): 
    try: u=int(m.text)
    except: return await m.answer("Numeric ID.")
    await state.update_data(u=u); await m.answer("Deadline or -:"); await state.set_state(S.tdeadline)
@router.message(S.tdeadline)
async def t4(m,state):
    d=await state.get_data(); tid=q("INSERT INTO tasks(title,description,assigned_to,deadline) VALUES(?,?,?,?)",(d["t"],d["d"],d["u"],"" if m.text=="-" else m.text)); await state.clear(); await m.answer(f"✅ Task #{tid} created.")
    try: await bot.send_message(d["u"],f"🎯 New task: {d['t']}")
    except: pass

@router.callback_query(F.data.in_({"services","services_public"}))
async def services(c):
    rows=q("SELECT * FROM services WHERE active=1 ORDER BY id",fetch=True)

    if rows:
        body="\n\n".join(
            f"• <b>{r['name']}</b>\n{r['description'] or '-'}"
            for r in rows
        )
    else:
        body="No services are currently available."

    kb = K([
        [InlineKeyboardButton(text="💼 Request Work",callback_data="request")]
    ])

    if admin(c.from_user.id):
        kb = K([
            [InlineKeyboardButton(text="➕ Add Service",callback_data="addservice")],
            [InlineKeyboardButton(text="✏️ Edit Service",callback_data="editservices")],
            [InlineKeyboardButton(text="🗑 Delete Service",callback_data="delservices")],
            [InlineKeyboardButton(text="🔄 Enable/Disable",callback_data="toggleservices")],
            [InlineKeyboardButton(text="⬅️ Admin Panel",callback_data="adash")]
        ])

    await c.message.answer(
        f"🛠 <b>WHAT WE CAN DO</b>\n\n{body}",
        parse_mode="HTML",
        reply_markup=kb
    )
    await c.answer()

@router.callback_query(F.data=="addservice")
async def addservice(c,state):
    if not admin(c.from_user.id):
        await c.answer("⛔ Admin only.",show_alert=True)
        return
    await c.message.answer("Service name:")
    await state.set_state(S.sn)
    await c.answer()

@router.message(S.sn)
async def sn_edit_or_add(m,state):
    if not admin(m.from_user.id):
        await state.clear()
        return

    d=await state.get_data()

    if "service_id" in d:
        await state.update_data(name=m.text)
        await m.answer("Send the new service description:")
        await state.set_state(S.sd)
    else:
        await state.update_data(name=m.text)
        await m.answer("Service description:")
        await state.set_state(S.sd)

@router.message(S.sd)
async def sd_edit_or_add(m,state):
    if not admin(m.from_user.id):
        await state.clear()
        return

    d=await state.get_data()

    if "service_id" in d:
        q(
            "UPDATE services SET name=?,description=? WHERE id=?",
            (d["name"],m.text,d["service_id"])
        )
        await state.clear()
        await m.answer("✅ Service updated.",reply_markup=admin_menu())
    else:
        q(
            "INSERT INTO services(name,description,active) VALUES(?,?,1)",
            (d["name"],m.text)
        )
        await state.clear()
        await m.answer("✅ Service added successfully.",reply_markup=admin_menu())

@router.callback_query(F.data=="delservices")
async def delservices(c):
    if not admin(c.from_user.id):
        await c.answer("⛔ Admin only.",show_alert=True)
        return

    rows=q("SELECT * FROM services ORDER BY id",fetch=True)
    if not rows:
        await c.message.answer("ℹ️ No services to delete.")
        await c.answer()
        return

    buttons=[
        [InlineKeyboardButton(
            text=f"🗑 #{r['id']} {r['name']}",
            callback_data=f"deleteservice:{r['id']}"
        )]
        for r in rows
    ]
    buttons.append([InlineKeyboardButton(text="⬅️ Back",callback_data="services")])
    await c.message.answer("Select a service to delete:",reply_markup=K(buttons))
    await c.answer()

@router.callback_query(F.data.startswith("deleteservice:"))
async def deleteservice(c):
    if not admin(c.from_user.id):
        await c.answer("⛔ Admin only.",show_alert=True)
        return

    try:
        sid=int(c.data.split(":")[1])
    except (ValueError,IndexError):
        await c.answer("Invalid service.",show_alert=True)
        return

    r=q("SELECT name FROM services WHERE id=?",(sid,),True,True)
    if not r:
        await c.answer("❌ Service not found.",show_alert=True)
        return

    q("DELETE FROM services WHERE id=?",(sid,))
    await c.message.answer(f"🗑 Service deleted: {r['name']}")
    await c.answer("Deleted")

@router.callback_query(F.data=="toggleservices")
async def toggleservices(c):
    if not admin(c.from_user.id):
        await c.answer("⛔ Admin only.",show_alert=True)
        return

    rows=q("SELECT * FROM services ORDER BY id",fetch=True)
    if not rows:
        await c.message.answer("ℹ️ No services available.")
        await c.answer()
        return

    buttons=[
        [InlineKeyboardButton(
            text=f"{'🟢' if r['active'] else '🔴'} #{r['id']} {r['name']}",
            callback_data=f"toggleservice:{r['id']}"
        )]
        for r in rows
    ]
    buttons.append([InlineKeyboardButton(text="⬅️ Back",callback_data="services")])
    await c.message.answer(
        "🟢 = Active / 🔴 = Disabled\n\nSelect a service:",
        reply_markup=K(buttons)
    )
    await c.answer()

@router.callback_query(F.data.startswith("toggleservice:"))
async def toggleservice(c):
    if not admin(c.from_user.id):
        await c.answer("⛔ Admin only.",show_alert=True)
        return

    try:
        sid=int(c.data.split(":")[1])
    except (ValueError,IndexError):
        await c.answer("Invalid service.",show_alert=True)
        return

    r=q("SELECT * FROM services WHERE id=?",(sid,),True,True)
    if not r:
        await c.answer("❌ Service not found.",show_alert=True)
        return

    new_status=0 if r["active"] else 1
    q("UPDATE services SET active=? WHERE id=?",(new_status,sid))
    await c.answer("🟢 Enabled" if new_status else "🔴 Disabled",show_alert=True)

@router.callback_query(F.data=="request")
async def request(c,state):
    await c.message.answer("Your name:")
    await state.set_state(S.rn)
    await c.answer()

@router.message(S.rn)
async def rn(m,state):
    await state.update_data(n=m.text)
    await m.answer("Work/service needed:")
    await state.set_state(S.rs)

@router.message(S.rs)
async def rs(m,state):
    await state.update_data(s=m.text)
    await m.answer("Describe everything:")
    await state.set_state(S.rd)

@router.message(S.rd)
async def rd(m,state):
    await state.update_data(d=m.text)
    await m.answer("Budget or -:")
    await state.set_state(S.rb)

@router.message(S.rb)
async def rb(m,state):
    d=await state.get_data()
    budget="" if m.text=="-" else m.text

    cur=db.execute(
        "INSERT INTO work_requests(user_id,name,service,details,budget,created_at) VALUES(?,?,?,?,?,?)",
        (m.from_user.id,d["n"],d["s"],d["d"],budget,datetime.utcnow().isoformat())
    )
    rid=cur.lastrowid
    db.commit()
    await state.clear()

    await m.answer(
        f"✅ Request #{rid} submitted.\n\n"
        "Admin will contact you through the bot."
    )

    kb=K([
        [InlineKeyboardButton(text="💬 Reply",callback_data=f"reply:{rid}")],
        [
            InlineKeyboardButton(text="✅ Accept",callback_data=f"accept:{rid}"),
            InlineKeyboardButton(text="❌ Decline",callback_data=f"decline:{rid}")
        ]
    ])

    admin_text=(
        f"📩 <b>NEW WORK REQUEST #{rid}</b>\n\n"
        f"👤 {d['n']}\n"
        f"🆔 <code>{m.from_user.id}</code>\n"
        f"💼 {d['s']}\n"
        f"📝 {d['d']}\n"
        f"💰 {budget or '-'}"
    )

    for a in ADMIN_IDS:
        try:
            await bot.send_message(a,admin_text,parse_mode="HTML",reply_markup=kb)
        except Exception:
            logging.exception("Could not send work request to admin %s",a)

@router.callback_query(F.data.startswith("reply:"))
async def rep(c,state):
    if not admin(c.from_user.id):
        await c.answer("⛔ Admin only.",show_alert=True)
        return

    try:
        rid=int(c.data.split(":")[1])
    except (ValueError,IndexError):
        await c.answer("Invalid request.",show_alert=True)
        return

    r=q("SELECT * FROM work_requests WHERE id=?",(rid,),True,True)
    if not r:
        await c.answer("❌ Request not found.",show_alert=True)
        return

    await state.update_data(reply_request_id=rid,to=r["user_id"])
    await c.message.answer(
        f"💬 Reply to request #{rid}\n\n"
        "Type the message you want to send to the requester:"
    )
    await state.set_state(S.reply)
    await c.answer()

@router.message(S.reply)
async def reply(m,state):
    if not admin(m.from_user.id):
        await state.clear()
        return

    d=await state.get_data()
    rid=d.get("reply_request_id")
    to=d.get("to")
    await state.clear()

    if not rid or not to:
        await m.answer("❌ Reply session expired. Press Reply again.")
        return

    try:
        await bot.send_message(
            to,
            f"💬 <b>Admin reply — Request #{rid}</b>\n\n{m.text}",
            parse_mode="HTML"
        )
        await m.answer("✅ Reply sent to the requester.")
    except Exception:
        logging.exception("Failed to send reply to user %s",to)
        await m.answer(
            "❌ Could not message this user.\n\n"
            "Make sure the user has opened/started the bot."
        )

@router.callback_query(F.data.startswith("accept:"))
async def accept(c):
    if not admin(c.from_user.id):
        await c.answer("⛔ Admin only.",show_alert=True)
        return

    try:
        rid=int(c.data.split(":")[1])
    except (ValueError,IndexError):
        await c.answer("Invalid request.",show_alert=True)
        return

    r=q("SELECT * FROM work_requests WHERE id=?",(rid,),True,True)
    if not r:
        await c.answer("❌ Request not found.",show_alert=True)
        return

    q(
        "UPDATE work_requests SET status='Accepted',assigned_admin=? WHERE id=?",
        (c.from_user.id,rid)
    )

    try:
        await bot.send_message(
            r["user_id"],
            f"✅ <b>Work Request #{rid} Accepted</b>\n\n"
            "Your request has been accepted. Admin will contact you soon.",
            parse_mode="HTML"
        )
        notify="Requester notified."
    except Exception:
        logging.exception("Failed to notify accepted requester %s",r["user_id"])
        notify="Requester could not be notified; they must start the bot."

    try:
        await c.message.edit_reply_markup(reply_markup=None)
    except Exception:
        pass

    await c.message.answer(f"✅ Request #{rid} accepted.\n{notify}")
    await c.answer("Accepted")

@router.callback_query(F.data.startswith("decline:"))
async def decline(c):
    if not admin(c.from_user.id):
        await c.answer("⛔ Admin only.",show_alert=True)
        return

    try:
        rid=int(c.data.split(":")[1])
    except (ValueError,IndexError):
        await c.answer("Invalid request.",show_alert=True)
        return

    r=q("SELECT * FROM work_requests WHERE id=?",(rid,),True,True)
    if not r:
        await c.answer("❌ Request not found.",show_alert=True)
        return

    q(
        "UPDATE work_requests SET status='Declined',assigned_admin=? WHERE id=?",
        (c.from_user.id,rid)
    )

    try:
        await bot.send_message(
            r["user_id"],
            f"❌ <b>Work Request #{rid} Declined</b>\n\n"
            "Your request has been declined.",
            parse_mode="HTML"
        )
        notify="Requester notified."
    except Exception:
        logging.exception("Failed to notify declined requester %s",r["user_id"])
        notify="Requester could not be notified; they must start the bot."

    try:
        await c.message.edit_reply_markup(reply_markup=None)
    except Exception:
        pass

    await c.message.answer(f"❌ Request #{rid} declined.\n{notify}")
    await c.answer("Declined")

@router.callback_query(F.data=="requests")
async def requests(c):
    if not admin(c.from_user.id):
        await c.answer("⛔ Admin only.",show_alert=True)
        return

    rows=q("SELECT * FROM work_requests ORDER BY id DESC",fetch=True)

    if not rows:
        text="💼 <b>WORK REQUESTS</b>\n\nNo requests."
    else:
        text="💼 <b>WORK REQUESTS</b>\n\n"+(
            "\n\n".join(
                f"#{r['id']} — {r['name']}\n"
                f"💼 {r['service']}\n"
                f"📌 {r['status']}\n"
                f"🆔 {r['user_id']}"
                for r in rows
            )
        )

    await c.message.answer(text,parse_mode="HTML")
    await c.answer()

@router.callback_query(F.data=="contacts")
async def contacts(c):
    rows=q("SELECT * FROM contacts",fetch=True)
    await c.message.answer("📞 CONTACTS\n\n"+("\n".join(f"{r['label']}: {r['name']} {r['username']}" for r in rows) or "No contacts."))
    await c.answer()
@router.callback_query(F.data=="acontacts")
async def acontacts(c):
    if admin(c.from_user.id): await c.message.answer("📞 CONTACTS",reply_markup=K([[InlineKeyboardButton(text="➕ Add Contact",callback_data="addcontact")]]))
    await c.answer()
@router.callback_query(F.data=="addcontact")
async def addcontact(c,state): await c.message.answer("Label:"); await state.set_state(S.cl); await c.answer()
@router.message(S.cl)
async def cl(m,state): await state.update_data(l=m.text); await m.answer("Name:"); await state.set_state(S.cn)
@router.message(S.cn)
async def cn(m,state): await state.update_data(n=m.text); await m.answer("Username or -:"); await state.set_state(S.cu)
@router.message(S.cu)
async def cu(m,state): await state.update_data(u="" if m.text=="-" else m.text); await m.answer("Description:"); await state.set_state(S.cd)
@router.message(S.cd)
async def cd(m,state):
    d=await state.get_data(); q("INSERT INTO contacts(label,name,username,description) VALUES(?,?,?,?)",(d["l"],d["n"],d["u"],m.text)); await state.clear(); await m.answer("✅ Contact saved.")

@router.callback_query(F.data=="ann")
async def ann(c):
    rows=q("SELECT * FROM announcements ORDER BY id DESC LIMIT 20",fetch=True); await c.message.answer("📢 ANNOUNCEMENTS\n\n"+("\n\n".join(r["text"] for r in rows) or "None")); await c.answer()
@router.callback_query(F.data=="broadcast")
async def bc(c,state):
    if admin(c.from_user.id): await c.message.answer("Type broadcast:"); await state.set_state(S.broadcast)
    await c.answer()
@router.message(S.broadcast)
async def bcs(m,state):
    await state.clear(); rows=q("SELECT user_id FROM members",fetch=True); ok=bad=0
    for r in rows:
        try: await bot.send_message(r["user_id"],m.text); ok+=1
        except: bad+=1
        await asyncio.sleep(.05)
    await m.answer(f"📢 Broadcast done\n✅ {ok}\n❌ {bad}")

@router.callback_query(F.data=="resources")
async def resources(c):
    rows=q("SELECT * FROM resources",fetch=True); await c.message.answer("📚 RESOURCES\n\n"+("\n\n".join(f"{r['title']}\n{r['url']}\n{r['description']}" for r in rows) or "None")); await c.answer()
@router.callback_query(F.data=="aresources")
async def aresources(c,state):
    if admin(c.from_user.id): await c.message.answer("Title:"); await state.set_state(S.rt)
    await c.answer()
@router.message(S.rt)
async def rt(m,state): await state.update_data(t=m.text); await m.answer("URL:"); await state.set_state(S.ru)
@router.message(S.ru)
async def ru(m,state): await state.update_data(u=m.text); await m.answer("Description:"); await state.set_state(S.rdesc)
@router.message(S.rdesc)
async def rdesc(m,state):
    d=await state.get_data(); q("INSERT INTO resources(title,url,description) VALUES(?,?,?)",(d["t"],d["u"],m.text)); await state.clear(); await m.answer("✅ Resource saved.")

@router.callback_query(F.data=="votes")
async def votes(c):
    rows=q("SELECT * FROM votes WHERE status='Open'",fetch=True)
    for r in rows:
        await c.message.answer(f"🗳️ {r['question']}",reply_markup=K([[InlineKeyboardButton(text=o,callback_data=f"v:{r['id']}:{i}")] for i,o in enumerate(r["options"].split("|"))]))
    if not rows: await c.message.answer("No active votes.")
    await c.answer()
@router.callback_query(F.data=="avotes")
async def avotes(c,state):
    if admin(c.from_user.id): await c.message.answer("Question:"); await state.set_state(S.vq)
    await c.answer()
@router.message(S.vq)
async def vq(m,state): await state.update_data(q=m.text); await m.answer("Options separated by |:"); await state.set_state(S.vo)
@router.message(S.vo)
async def vo(m,state):
    d=await state.get_data(); q("INSERT INTO votes(question,options) VALUES(?,?)",(d["q"],m.text)); await state.clear(); await m.answer("🗳️ Vote created.")
@router.callback_query(F.data.startswith("v:"))
async def vote(c):
    _,vid,i=c.data.split(":"); r=q("SELECT * FROM votes WHERE id=?",(int(vid),),True,True); opt=r["options"].split("|")[int(i)]
    try: q("INSERT INTO votes_cast VALUES(?,?,?)",(int(vid),c.from_user.id,opt)); await c.answer("Vote recorded.",show_alert=True)
    except sqlite3.IntegrityError: await c.answer("Already voted.",show_alert=True)

@router.callback_query(F.data=="adash")
async def adash_cb(c): await adash(c.message); await c.answer()
async def adash(m):
    def count(t): return q(f"SELECT COUNT(*) c FROM {t}",fetch=True,one=True)["c"]
    att=q("SELECT COUNT(*) c FROM attendance WHERE day=?",(date.today().isoformat(),),True,True)["c"]
    await m.answer(f"📊 ADMIN DASHBOARD\n\n👥 Members: {count('members')}\n📅 Today attendance: {att}\n🎯 Missions: {count('missions')}\n📋 Tasks: {count('tasks')}\n🏢 Businesses: {count('businesses')}\n💼 Work requests: {count('work_requests')}",reply_markup=admin_menu())

@router.callback_query(F.data=="businesses")
async def businesses(c):
    if admin(c.from_user.id):
        rows=q("SELECT * FROM businesses",fetch=True); await c.message.answer("🏢 BUSINESSES\n\n"+("\n".join(f"#{r['id']} {r['name']} — {r['status']}" for r in rows) or "None"))
    await c.answer()

@router.callback_query(F.data=="logs")
async def logs(c):
    if admin(c.from_user.id):
        rows=q("SELECT * FROM logs ORDER BY id DESC LIMIT 50",fetch=True); await c.message.answer("📜 LOGS\n\n"+("\n".join(f"{r['created_at']} | {r['actor']} | {r['action']} | {r['target']}" for r in rows) or "None"))
    await c.answer()

async def monitor():
    while True:
        try:
            cut=date.today()-timedelta(days=3)
            for x in q("SELECT * FROM members WHERE status='Active'",fetch=True):
                last=q("SELECT MAX(day) d FROM attendance WHERE user_id=?",(x["user_id"],),True,True)["d"]
                if not last or date.fromisoformat(last)<=cut:
                    for a in ADMIN_IDS:
                        try: await bot.send_message(a,f"⚠️ MEMBER INACTIVITY\n{x['name']} ({x['user_id']})\nLast attendance: {last or 'Never'}")
                        except: pass
        except Exception: logging.exception("monitor")
        await asyncio.sleep(86400)

async def main():
    init(); await bot.delete_webhook(drop_pending_updates=True); asyncio.create_task(monitor()); await dp.start_polling(bot)

if __name__=="__main__":
    logging.basicConfig(level=logging.INFO); asyncio.run(main())
