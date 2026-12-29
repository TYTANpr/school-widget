import os

from common import (
    fetch_all_changes,
    format_day_title,
    format_holiday_widget_lines,
    format_widget_lines,
    get_holiday_info,
    get_next_school_dt,
    get_now_msk,
    resolve_day_data,
)

BASE_SCHEDULE_7B = {
    0: {
        1: ("Разг. о важном", ""), 2: ("Алгебра", "105"), 3: ("Физ-ра", "спортзал"),
        4: ("Лит-ра", "307"), 5: ("Алгебра", "105"), 6: ("Вер. и стат.", "105"), 7: ("ВГо", "316"),
    },
    1: {
        1: ("Рус. яз", "307"), 2: ("Ин. яз", "217/222"), 3: ("Рус. яз", "307"),
        4: ("География", "316"), 5: ("История", "225"), 6: ("Физика", "201"), 7: ("Биология", "321"),
    },
    2: {
        1: ("Алгебра", "323"), 2: ("История", "225"), 3: ("Ин. яз", "217/222"),
        4: ("Информ.", "101/323"), 5: ("Технология", "317"), 6: ("Технология", "317"), 7: ("Физ-ра", "спортзал"),
    },
    3: {
        2: ("Рус. яз", "307"), 3: ("Геометрия", "105"), 4: ("Геометрия", "105"),
        5: ("Алгебра", "105"), 6: ("Ин. яз", "217/222"), 7: ("География", "316"),
    },
    4: {
        2: ("Рус. яз", "307"), 3: ("Физика", "201"), 4: ("История", "225"),
        5: ("Лит-ра", "307"), 6: ("Информ.", "230/227"), 7: ("ИЗО", "101"), 8: ("ВСе", ""),
    },
    5: {
        2: ("ВРЕ", "201"), 3: ("ВЗн", "207"), 4: ("ВЗн", "207"), 5: ("ВСО", "307"),
    },
}


def run_7b(changes_by_day=None, site_error=False, now_msk=None):
    if now_msk is None:
        now_msk = get_now_msk()

    holiday_today = get_holiday_info(now_msk)
    if holiday_today is not None:
        lines = format_holiday_widget_lines("7Б", holiday_today)
        with open("today_7b.txt", "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
        return

    if changes_by_day is None:
        all_changes, site_error = fetch_all_changes(("7b",), timeout=20)
        changes_by_day = all_changes["7b"]

    if site_error and os.path.exists("today_7b.txt"):
        print("⚠️ Сайт недоступен: существующий today_7b.txt сохранён без изменений.")
        return

    if now_msk.hour >= 14 or now_msk.weekday() in (5, 6):
        target_dt = get_next_school_dt(now_msk)
    else:
        target_dt = now_msk

    holiday_target = get_holiday_info(target_dt)
    if holiday_target is not None:
        lines = format_holiday_widget_lines("7Б", holiday_target)
        with open("today_7b.txt", "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
        return

    target_title = format_day_title(target_dt)
    day_changes, base, all_nums, _, _ = resolve_day_data(target_dt, changes_by_day, BASE_SCHEDULE_7B)
    lines = format_widget_lines("7Б", target_title, base, day_changes, all_nums)

    with open("today_7b.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


def main():
    run_7b()


if __name__ == "__main__":
    main()
