"""/report — сводка по боту для отчёта (только админ, в личке). Считает прямо из базы, OC не учитываются."""
from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import Message

import db
from roles import IsAdmin, staff_ids

router = Router()


async def _one(conn, sql: str, args=()) -> int:
    cur = await conn.execute(sql, args)
    row = await cur.fetchone()
    return int(row[0] or 0) if row else 0


async def report_text() -> str:
    staff = await staff_ids()
    marks = ",".join("?" * len(staff)) or "NULL"
    ns = f"user_id NOT IN ({marks})"  # без OC
    a = tuple(staff)
    async with db._connect() as c:
        q = lambda sql, extra=(): _one(c, sql, a + tuple(extra))

        users = await q(f"SELECT COUNT(*) FROM users WHERE {ns}")
        # люди, которые писали в чатах (так они могли попасть в базу и без /start в личке)
        chat_active_sql = (f"SELECT user_id FROM exp_messages WHERE {ns} UNION SELECT user_id FROM photo_submissions WHERE {ns} "
                           f"UNION SELECT user_id FROM exp_word_done WHERE {ns}")
        only_dm = await _one(c, f"SELECT COUNT(*) FROM users WHERE {ns} AND user_id NOT IN ({chat_active_sql})", a * 4)
        bingo_people = await q(f"SELECT COUNT(DISTINCT user_id) FROM bingo_items WHERE {ns}")
        dm_known = await _one(
            c, f"SELECT COUNT(*) FROM (SELECT user_id FROM users WHERE {ns} AND user_id NOT IN ({chat_active_sql}) "
               f"UNION SELECT user_id FROM bingo_items WHERE {ns})", a * 5)

        # Экспедиция
        exp_msg_people = await q(f"SELECT COUNT(DISTINCT user_id) FROM exp_messages WHERE {ns}")
        exp_msgs = await q(f"SELECT COALESCE(SUM(messages),0) FROM exp_messages WHERE {ns}")
        exp_voices = await q(f"SELECT COALESCE(SUM(voices),0) FROM exp_messages WHERE {ns}")
        scored = [r for r in await db.all_scores() if r[0] not in staff]
        exp_people = len(scored)
        exp_points = sum(float(r[3]) for r in scored)

        # ФотоХант
        ph_tasks = await _one(c, "SELECT COUNT(*) FROM photo_tasks")
        ph_people = await q(f"SELECT COUNT(DISTINCT user_id) FROM photo_submissions WHERE {ns}")
        ph_subs = await q(f"SELECT COUNT(*) FROM photo_submissions WHERE {ns}")
        ph_ok = await q(f"SELECT COUNT(*) FROM photo_submissions WHERE {ns} AND status='approved'")
        ph_ok_people = await q(f"SELECT COUNT(DISTINCT user_id) FROM photo_submissions WHERE {ns} AND status='approved'")

        # Текстовые задания
        w_tasks = await _one(c, "SELECT COUNT(*) FROM exp_word_tasks")
        w_people = await q(f"SELECT COUNT(DISTINCT user_id) FROM exp_word_done WHERE {ns}")
        w_answers = await q(f"SELECT COUNT(*) FROM exp_word_done WHERE {ns}")

        # Бинго
        bg_subs = await q(f"SELECT COUNT(*) FROM bingo_items WHERE {ns}")
        bg_ok = await q(f"SELECT COUNT(*) FROM bingo_items WHERE {ns} AND status='approved'")
        cur = await c.execute(
            f"SELECT done, COUNT(*) FROM (SELECT user_id, COUNT(DISTINCT cell) AS done FROM bingo_items "
            f"WHERE {ns} AND status='approved' GROUP BY user_id) GROUP BY done ORDER BY done DESC", a)
        dist = await cur.fetchall()
    full = sum(n for d, n in dist if d >= 12)
    dist_line = ", ".join(f"{d}/12 — {n}" for d, n in dist) or "—"
    pts = f"{exp_points:g}".replace(".", ",")

    return (
        "📊 <b>Отчёт по боту</b> <i>(OC не учитываются)</i>\n\n"
        "<b>👥 Бот</b>\n"
        f"Всего людей в базе бота: <b>{users}</b> (нажали /start в личке или писали в отслеживаемых чатах)\n"
        f"Точно запускали бота в личке: <b>не меньше {dm_known}</b>\n"
        f"<i>Бот не отмечал отдельно, кто нажал /start, если человек ещё и писал в чате, — поэтому это нижняя граница: "
        f"те, кто есть в базе, но в чатах не писал ({only_dm}), плюс все, кто сдавал бинго (бинго — только в личке).</i>\n\n"
        "<b>🧭 Экспедиция</b>\n"
        f"Участников с баллами: <b>{exp_people}</b>\n"
        f"Писали во «Флуде»: {exp_msg_people} чел. · сообщений: {exp_msgs} · голосовых/кружков: {exp_voices}\n"
        f"Всего начислено баллов: {pts}\n\n"
        "<b>📸 ФотоХант</b>\n"
        f"Заданий: {ph_tasks}\n"
        f"Прислали фото: <b>{ph_people}</b> чел. · фото: {ph_subs} · принято: {ph_ok} (у {ph_ok_people} чел.)\n\n"
        "<b>✍️ Текстовые задания</b>\n"
        f"Заданий: {w_tasks} · выполнили: <b>{w_people}</b> чел. · ответов: {w_answers}\n\n"
        "<b>🎲 Бинго</b>\n"
        f"Участвовали (сдали хотя бы 1 задание): <b>{bingo_people}</b>\n"
        f"Сдач: {bg_subs} · принято: {bg_ok}\n"
        f"Собрали всё бинго (12/12): <b>{full}</b>\n"
        f"Распределение по принятым заданиям: {dist_line}"
    )


@router.message(Command("report"), F.chat.type == "private", IsAdmin())
async def cmd_report(message: Message) -> None:
    await message.answer(await report_text())
