from dataclasses import dataclass
from html import escape
import os

import requests

from common import (
    MONTHS_RU,
    URL,
    clean_subj,
    fetch_all_changes,
    format_day_title,
    format_holiday_widget_lines,
    format_widget_lines,
    get_holiday_info,
    get_manual_for_day,
    get_next_school_dt,
    get_now_msk,
    load_manual_changes_all,
    resolve_day_data,
)

STICKER_ID = "CAACAgIAAyEFAASOixz6AAIm82r8gHSgdnbqu4oIdj9rPvquxr4fAALTqgACsntRSgFMmIStpRd-PQQ"

BASE_SCHEDULE_10A = {
    0: {
        1: ("Разг. о важном", ""), 2: ("Геометрия", "306"), 3: ("Физика", "301"),
        4: ("Физика", "301"), 5: ("Геометрия", "323"), 6: ("Алгебра", "323"),
        7: ("Общ-ние", "319"),
    },
    1: {
        1: ("ВРЕ", "301"), 2: ("Геометрия", "201"), 3: ("ИП", "102"),
        4: ("Лит-ра", "218"), 5: ("Физика", "301"), 6: ("История", "101"),
        7: ("Ин. яз", "206/217"), 8: ("Ин. яз", "206/217"),
    },
    2: {
        1: ("Алгебра", "102"), 2: ("Лит-ра", "301"), 3: ("Биология", "317"),
        4: ("Рус. яз", "307"), 5: ("История", "307"), 6: ("Алгебра", "102"),
        7: ("ВЗн", "102"),
    },
    3: {
        1: ("Физика", "301"), 2: ("Физика", "301"), 3: ("Общ-ние", "301"),
        4: ("Геометрия", "306"), 5: ("Ин. яз", "206/217"), 6: ("Вер. и стат.", "306"),
        7: ("Лит-ра", "303"),
    },
    4: {
        1: ("Информ.", "230/227"), 2: ("Рус. яз", "321"), 3: ("География", "316"),
        4: ("Химия", "323"), 5: ("Информ.", "230/227"), 6: ("Физика", "301"),
    },
    5: {
        1: ("Физ-ра", "зал"), 2: ("Физ-ра", "зал"),
        3: ("Алгебра", "225"), 4: ("Алгебра", "225"),
        5: ("ОБЗР", "102"),
    },
}

WIDGET_FILES_10A = ("today_10a.txt", "kwgt_10a_left.txt", "kwgt_10a_right.txt")


@dataclass(frozen=True)
class TelegramConfig:
    token: str
    chat_id: str
    topic_id: int | None
    debug_mode: bool

    @classmethod
    def from_env(cls):
        token = (os.getenv("BOT_TOKEN") or "").strip()
        debug_mode = os.getenv("DEBUG_MODE") == "true"
        chat_id = (os.getenv("CHAT_ID") or "").strip()
        topic_env = (os.getenv("TOPIC_ID") or "").strip()
        topic_id = int(topic_env) if (topic_env.isdigit() and int(topic_env) > 0) else None
        return cls(token=token, chat_id=chat_id, topic_id=topic_id, debug_mode=debug_mode)

    def can_send(self):
        if not self.token:
            print("❌ BOT_TOKEN не задан.")
            return False
        if not self.chat_id:
            label = "ADMIN_CHAT_ID" if self.debug_mode else "CHAT_ID"
            print(f"❌ {label} не задан — отправка отменена.")
            return False
        return True


def _tg_url(config, method):
    return f"https://api.telegram.org/bot{config.token}/{method}"


def delete_old_telegram_message(session, config, target_date_key, state_path="last_message_id.txt"):
    if not os.path.exists(state_path):
        return
    try:
        with open(state_path, "r", encoding="utf-8") as f:
            content = f.read().strip()
        if not content:
            return
        if ":" in content:
            saved_date, old_ids_str = content.split(":", 1)
        else:
            saved_date, old_ids_str = "", content

        if saved_date == target_date_key:
            url = _tg_url(config, "deleteMessage")
            for old_id in old_ids_str.split(","):
                old_id = old_id.strip()
                if old_id.isdigit():
                    session.post(
                        url,
                        json={"chat_id": config.chat_id, "message_id": int(old_id)},
                        timeout=6,
                    )
    except Exception as e:
        print("Не удалось удалить старое сообщение:", e)


def send_telegram_alert(session, config, message, target_date_key, state_path="last_message_id.txt"):
    if not config.can_send():
        return False

    if not config.debug_mode:
        delete_old_telegram_message(session, config, target_date_key, state_path=state_path)

    try:
        payload = {
            "chat_id": config.chat_id,
            "text": message,
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        }
        if config.topic_id and not config.debug_mode:
            payload["message_thread_id"] = config.topic_id

        res = session.post(_tg_url(config, "sendMessage"), json=payload, timeout=12)
        if res.status_code == 200:
            if not config.debug_mode:
                msg_id = res.json().get("result", {}).get("message_id")
                if msg_id:
                    with open(state_path, "w", encoding="utf-8") as f:
                        f.write(f"{target_date_key}:{msg_id}")
            return True

        print(f"❌ Ошибка Telegram API ({res.status_code}): {res.text}")
        return False
    except Exception as e:
        print("Ошибка отправки в Telegram:", e)
        return False


def send_telegram_sticker(session, config, sticker_id, state_path="last_message_id.txt"):
    if not sticker_id or not config.can_send():
        return
    try:
        payload = {"chat_id": config.chat_id, "sticker": sticker_id}
        if config.topic_id and not config.debug_mode:
            payload["message_thread_id"] = config.topic_id

        res = session.post(_tg_url(config, "sendSticker"), json=payload, timeout=10)
        if res.status_code == 200:
            if not config.debug_mode:
                st_id = res.json().get("result", {}).get("message_id")
                if st_id and os.path.exists(state_path):
                    with open(state_path, "a", encoding="utf-8") as f:
                        f.write(f",{st_id}")
        else:
            print(f"❌ Ошибка отправки стикера ({res.status_code}): {res.text}")
    except Exception as e:
        print("Ошибка отправки стикера:", e)


def choose_target_day(now_msk, changes_by_day, manual_store):
    """Переключаемся на следующий день только после окончания уроков сегодняшнего дня."""
    next_dt = get_next_school_dt(now_msk)
    if now_msk.weekday() == 6:
        data = resolve_day_data(
            next_dt, changes_by_day, BASE_SCHEDULE_10A, get_manual_for_day(manual_store, next_dt)
        )
        return next_dt, data

    today_data = resolve_day_data(
        now_msk, changes_by_day, BASE_SCHEDULE_10A, get_manual_for_day(manual_store, now_msk)
    )
    _, _, _, today_last_lesson, today_end_str = today_data

    if today_last_lesson == 0:
        switch_to_next = True
    elif today_end_str:
        end_h, end_m = map(int, today_end_str.split(":"))
        switch_to_next = (now_msk.hour, now_msk.minute) >= (end_h, end_m)
    else:
        switch_to_next = now_msk.hour >= 18

    if switch_to_next:
        next_data = resolve_day_data(
            next_dt, changes_by_day, BASE_SCHEDULE_10A, get_manual_for_day(manual_store, next_dt)
        )
        return next_dt, next_data
    return now_msk, today_data


def build_kwgt_lines(target_title, base, day_changes, all_nums):
    kwgt_left = [f"[b][c=#FF60CDFF]10А • {target_title}[/c][/b]\n"]
    kwgt_right = ["[b] [/b]\n"]

    for num in all_nums:
        if num in day_changes:
            sub, room, cancelled = day_changes[num]
            sub = clean_subj(sub)
            r_disp = room if room else "---"
            if cancelled:
                kwgt_left.append(f"[b][c=#FFFF7B7B]{num}  ❌ {sub}[/c][/b]")
                kwgt_right.append("[b][c=#FFFF7B7B]---[/c][/b]")
            else:
                kwgt_left.append(f"[b][c=#FFFFD54F]{num}  ⚡ {sub}[/c][/b]")
                kwgt_right.append(f"[b][c=#FFFFD54F]{r_disp}[/c][/b]")
        elif num in base:
            sub, room = base[num]
            sub = clean_subj(sub)
            r_disp = room if room else "---"
            kwgt_left.append(f"[b][c=#FF6CD4FF]{num}[/c][/b]  [c=#FFFFFFFF]{sub}[/c]")
            kwgt_right.append(f"[c=#FFB0B0B0]{r_disp}[/c]")

    return kwgt_left, kwgt_right


def build_telegram_message(target_title, base, day_changes, all_nums, end_time_str, site_error):
    time_info = f"\n⏱ <b>{escape(end_time_str)}</b>" if end_time_str else ""
    safe_title = escape(target_title)

    if day_changes:
        tg_header = f"🔔 <b>ИЗМЕНЕНИЯ (10А)</b>\n📅 <b>{safe_title}</b>{time_info}\n"
    else:
        tg_header = (
            f"🟢 <b>РАСПИСАНИЕ (10А)</b>\n📅 <b>{safe_title}</b>{time_info}\n\n"
            "✅ <i>Изменений нет, уроки по обычному графику:</i>\n"
        )

    tg_lines = [tg_header]

    for num in all_nums:
        if num in day_changes:
            sub, room, cancelled = day_changes[num]
            sub_clean = clean_subj(sub)
            sub_html = escape(sub_clean)
            r_html = escape(room if room else "---")
            old_subj_clean = clean_subj(base.get(num, ("", ""))[0])
            old_html = escape(old_subj_clean)

            if cancelled:
                old_info = f" <s>{old_html}</s>" if old_subj_clean else ""
                tg_lines.append(f"<blockquote>❌ <b>{num} | --- | УРОК СНЯТ</b>{old_info}</blockquote>")
            elif old_subj_clean and sub_clean.lower() == old_subj_clean.lower():
                tg_lines.append(f"<blockquote>🔹 <b>{num} | {r_html} | {sub_html}</b></blockquote>")
            else:
                old_info = f"\n   ↳ <i>Вместо: <s>{old_html}</s></i>" if old_subj_clean else ""
                tg_lines.append(f"<blockquote>⚡ <b>{num} | {r_html} | {sub_html}</b>{old_info}</blockquote>")
        elif num in base:
            sub, room = base[num]
            sub_html = escape(clean_subj(sub))
            r_html = escape(room if room else "---")
            tg_lines.append(f"🔹 {num} | {r_html} | {sub_html}")

    if site_error:
        tg_lines.append("\n⚠️ <i>Сайт лицея временно недоступен</i>")
    tg_lines.append(f'\n🌐 <a href="{URL}">Сайт лицея</a>')

    return "\n".join(tg_lines)


def build_signature(target_title, day_changes):
    """Стабильная подпись на нормализованных данных — не спамит из-за пробелов/регистра."""
    normalized = sorted(
        (num, clean_subj(sub), room.strip(), bool(canc))
        for num, (sub, room, canc) in day_changes.items()
    )
    return f"{target_title}_{normalized}"


def build_holiday_kwgt_lines(holiday_info):
    name, _, end_dt = holiday_info
    kwgt_left = [
        "[b][c=#FF60CDFF]10А • Каникулы[/c][/b]\n",
        f"[b][c=#FF6CD4FF]🎄 {name}[/c][/b]",
        f"[c=#FFFFFFFF]До {end_dt.day} {MONTHS_RU[end_dt.month]} включительно[/c]",
    ]
    kwgt_right = ["[b] [/b]\n", "[c=#FFB0B0B0]---[/c]"]
    return kwgt_left, kwgt_right


def build_holiday_telegram_message(holiday_info):
    name, start_dt, end_dt = holiday_info
    start_str = f"{start_dt.day} {MONTHS_RU[start_dt.month]}"
    end_str = f"{end_dt.day} {MONTHS_RU[end_dt.month]}"
    return (
        f"🎄 <b>{escape(name)} (10А)</b>\n"
        f"📅 С <b>{escape(start_str)}</b> по <b>{escape(end_str)}</b> включительно.\n\n"
        "Отдыхаем от уроков! Уведомления возобновятся перед началом учёбы."
    )


def _handle_holiday_10a(holiday_info, now_msk):
    name, start_dt, end_dt = holiday_info
    widget_lines = format_holiday_widget_lines("10А", holiday_info)
    kwgt_left, kwgt_right = build_holiday_kwgt_lines(holiday_info)
    with open("today_10a.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(widget_lines))
    with open("kwgt_10a_left.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(kwgt_left))
    with open("kwgt_10a_right.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(kwgt_right))

    config = TelegramConfig.from_env()
    current_sig = f"HOLIDAY_{name}_{start_dt.strftime('%Y-%m-%d')}_{end_dt.strftime('%Y-%m-%d')}"
    last_sig = ""
    if os.path.exists("last_changes_10a.txt"):
        with open("last_changes_10a.txt", "r", encoding="utf-8") as f:
            last_sig = f.read().strip()

    if not config.debug_mode and current_sig == last_sig:
        print(f"ℹ️ Режим каникул ({name}) уже активен.")
        return

    message = build_holiday_telegram_message(holiday_info)
    mode_tag = " [DEBUG]" if config.debug_mode else ""
    print(f"🎄 Отправка уведомления о каникулах{mode_tag}: {name}...")
    target_date_key = now_msk.strftime("%Y-%m-%d")
    with requests.Session() as session:
        success = send_telegram_alert(session, config, message, target_date_key)
        if success and not config.debug_mode:
            with open("last_changes_10a.txt", "w", encoding="utf-8") as f:
                f.write(current_sig)


def run_10a(changes_by_day=None, site_error=False, now_msk=None, manual_store=None):
    if now_msk is None:
        now_msk = get_now_msk()

    # Если сегодня уже каникулы — сразу включаем режим каникул, не дёргая сайт
    holiday_today = get_holiday_info(now_msk)
    if holiday_today is not None:
        _handle_holiday_10a(holiday_today, now_msk)
        return

    if changes_by_day is None:
        all_changes, site_error = fetch_all_changes(("10a",))
        changes_by_day = all_changes["10a"]
    if manual_store is None:
        manual_store = load_manual_changes_all(now_msk=now_msk)

    target_dt, (day_changes, base, all_nums, _, end_time_str) = choose_target_day(
        now_msk, changes_by_day, manual_store
    )

    # Если после уроков переключились на первый день каникул (например, 30.12 -> 31.12)
    holiday_target = get_holiday_info(target_dt)
    if holiday_target is not None:
        _handle_holiday_10a(holiday_target, target_dt)
        return

    target_title = format_day_title(target_dt)

    # При временном сбое сайта сохраняем существующие виджет-файлы (чтобы не затереть замены базой)
    all_widgets_exist = all(os.path.exists(p) for p in WIDGET_FILES_10A)
    if not site_error or not all_widgets_exist:
        widget_lines = format_widget_lines("10А", target_title, base, day_changes, all_nums)
        kwgt_left, kwgt_right = build_kwgt_lines(target_title, base, day_changes, all_nums)
        with open("today_10a.txt", "w", encoding="utf-8") as f:
            f.write("\n".join(widget_lines))
        with open("kwgt_10a_left.txt", "w", encoding="utf-8") as f:
            f.write("\n".join(kwgt_left))
        with open("kwgt_10a_right.txt", "w", encoding="utf-8") as f:
            f.write("\n".join(kwgt_right))
    else:
        print("⚠️ Сайт недоступен: существующие файлы виджетов 10А сохранены без изменений.")

    config = TelegramConfig.from_env()
    if site_error and not config.debug_mode:
        print("⚠️ Отправка в Telegram пропущена из-за ошибки сайта.")
        return

    current_sig = build_signature(target_title, day_changes)
    last_sig = ""
    if os.path.exists("last_changes_10a.txt"):
        with open("last_changes_10a.txt", "r", encoding="utf-8") as f:
            last_sig = f.read().strip()

    if not config.debug_mode and current_sig == last_sig:
        print(f"ℹ️ Для {target_title} расписание уже актуально.")
        return

    message = build_telegram_message(target_title, base, day_changes, all_nums, end_time_str, site_error)
    cancelled_count = sum(1 for _, _, canc in day_changes.values() if canc)
    mode_tag = " [DEBUG]" if config.debug_mode else ""
    print(f"📨 Отправка расписания{mode_tag} для {target_title}...")

    target_date_key = target_dt.strftime("%Y-%m-%d")
    with requests.Session() as session:
        success = send_telegram_alert(session, config, message, target_date_key)
        if success:
            if cancelled_count >= 2:
                send_telegram_sticker(session, config, STICKER_ID)
            if not config.debug_mode:
                with open("last_changes_10a.txt", "w", encoding="utf-8") as f:
                    f.write(current_sig)


def main():
    run_10a()


if __name__ == "__main__":
    main()
