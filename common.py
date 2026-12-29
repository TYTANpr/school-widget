import os
import re
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import requests
from bs4 import BeautifulSoup

URL = "https://419.spb.ru/novosti/news_post/izmeneniya-raspisaniya"
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}

DAYS_RU = ["ПН", "ВТ", "СР", "ЧТ", "ПТ", "СБ", "ВС"]
MONTHS_RU = [
    "", "января", "февраля", "марта", "апреля", "мая", "июня",
    "июля", "августа", "сентября", "октября", "ноября", "декабря",
]

LESSON_END_TIMES_WEEKDAY = {
    1: "09:45", 2: "10:40", 3: "11:45", 4: "12:50",
    5: "13:45", 6: "14:40", 7: "15:45", 8: "16:40", 9: "17:35",
}
LESSON_END_TIMES_SATURDAY = {
    1: "09:40", 2: "10:30", 3: "11:30", 4: "12:30",
    5: "13:20", 6: "14:10", 7: "15:10", 8: "16:00", 9: "16:50",
}

SHORT_NAMES = {
    "обществознание": "Общ-ние", "общ.": "Общ-ние", "общ-ие": "Общ-ние",
    "английский язык": "Ин. яз", "англ. язык": "Ин. яз", "англ.яз": "Ин. яз",
    "анг. яз": "Ин. яз", "анг.яз": "Ин. яз",
    "ин. яз": "Ин. яз", "ин.яз": "Ин. яз", "анг/анг": "Ин. яз", "английский": "Ин. яз",
    "раз-ры о важном": "Разг. о важном", "разговоры о важном": "Разг. о важном",
    "вероятность и статистика": "Вер. и стат.", "вер. и статистика": "Вер. и стат.",
    "информатика": "Информ.", "инф/инф": "Информ.", "информ.": "Информ.",
    "физкультура": "Физ-ра", "ф.культура": "Физ-ра", "ф.к/ф.к": "Физ-ра", "физ-ра": "Физ-ра",
    "литература": "Лит-ра", "лит-ра": "Лит-ра",
    "русский язык": "Рус. яз", "рус. яз": "Рус. яз", "рус.яз": "Рус. яз",
    "обзр": "ОБЗР", "обж": "ОБЗР",
}

try:
    _MSK_TZ = ZoneInfo("Europe/Moscow")
except ZoneInfoNotFoundError:
    _MSK_TZ = timezone(timedelta(hours=3))

# Предкомпилированные регулярные выражения
_WHITESPACE_RE = re.compile(r"\s+")
_HEADER_TAG_NAMES = frozenset(
    ("h1", "h2", "h3", "h4", "h5", "h6", "p", "div", "span", "b", "strong", "em", "font", "caption")
)
_DAY_PATTERNS = (
    (re.compile(r"\bпонедельник\w*"), 0),
    (re.compile(r"\bвторник\w*"), 1),
    (re.compile(r"\bсред[ауеы]\b"), 2),
    (re.compile(r"\bчетверг\w*"), 3),
    (re.compile(r"\bпятниц[ауеы]\b"), 4),
    (re.compile(r"\bсуббот[ауеы]\b"), 5),
    (re.compile(r"\bпн\b"), 0),
    (re.compile(r"\bвт\b"), 1),
    (re.compile(r"\bср\b"), 2),
    (re.compile(r"\bчт\b"), 3),
    (re.compile(r"\bпт\b"), 4),
    (re.compile(r"\bсб\b"), 5),
)
_DATE_MONTH_RE = re.compile(
    r"\b(\d{1,2})\s+(?:янв|фев|мар|апр|ма[йя]|июн|июл|авг|сен|окт|ноя|дек)"
)
_DATE_DOT_RE = re.compile(r"\b(\d{1,2})\.\d{2}")
_FOR_DAY_RE = re.compile(
    r"\bза\s+(?:пн|вт|ср|чт|пт|сб|понедельник|вторник|среду|четверг|пятницу|субботу)"
)
_LESSON_RANGE_RE = re.compile(r"^(\d{1,2})\s*[-–—]\s*(\d{1,2})(?:\s*ур\.?)?$", re.IGNORECASE)
_LESSON_LIST_RE = re.compile(r"^[\d\s,;ур\.]+$", re.IGNORECASE)
_LESSON_WORD_RE = re.compile(
    r"(\d{1,2}(?:\s*(?:[-–—]|,|;|и)\s*\d{1,2})*)\s*(?:ур\.?|урок\w*)",
    re.IGNORECASE,
)
_LESSON_RANGE_PART_RE = re.compile(r"(\d{1,2})\s*[-–—]\s*(\d{1,2})")
_DIGITS_RE = re.compile(r"\d+")
_FULL_DATE_RE = re.compile(r"\b\d{1,2}\.\d{1,2}(?:\.\d{2,4})?\b")
_TEACHER_NAME_RE = re.compile(r"[А-ЯЁ][а-яё]+\s+[А-ЯЁ]\.")
_CANCEL_WORD_RE = re.compile(
    r"(?<![А-ЯЁA-Z])(?:НЕТ|СНЯТ[А-ЯЁ]*|ОТМЕН[А-ЯЁ]*)(?![А-ЯЁA-Z])",
    re.IGNORECASE,
)
_SKIP_HEADER_KEYWORDS = ("ОЛИМПИАД", "РЕГИСТРАЦ", "ИНСТРУКТАЖ", "ФЕДЕРАЛЬН")
_STUDENT_KEYWORDS = ("ОБУЧАЮЩ", "УЧАЩ", "УЧЕНИК")

_MANUAL_HEADER_RE = re.compile(r"^\[(.*?)\]")
_MANUAL_DATE_RE = re.compile(r"(\d{1,2})\.(\d{1,2})")
_MANUAL_ENTRY_RE = re.compile(r"^(\d+)\s*[:\-]\s*(.*)$")
_MANUAL_ROOM_RE = re.compile(r"\((?:каб\.?\s*)?([^)]+)\)")
_MANUAL_ROOM_STRIP_RE = re.compile(r"\(.*?\)")
_MANUAL_CAB_ONLY_RE = re.compile(r"^(?:каб\.?|кабинет)\s*(.+)$", re.IGNORECASE)

# Строгие шаблоны классов: не ловят букву "б" внутри слов вроде "кабинет"
CLASS_PATTERNS = {
    "10a": {
        "starts": re.compile(r"^10\s*[-–—/]?\s*[аa](?![а-яёa-z])", re.IGNORECASE),
        "contains": re.compile(r"(?<![\dа-яёa-z])10\s*[-–—/]?\s*[аa](?![а-яёa-z])", re.IGNORECASE),
    },
    "7b": {
        "starts": re.compile(
            r"^7\s*[-–—/]?\s*(?:[авгдежзи]\s*[,/\s-]*)*[бb](?![а-яёa-z])",
            re.IGNORECASE,
        ),
        "contains": re.compile(
            r"(?<![\dа-яёa-z])7\s*[-–—/]?\s*(?:[авгдежзи]\s*[,/\s-]*)*[бb](?![а-яёa-z])",
            re.IGNORECASE,
        ),
    },
}


# Периоды каникул: ((start_month, start_day), (end_month, end_day), название)
# Поддерживает переход через Новый год (например, с 31.12 по 09.01 включительно).
HOLIDAY_PERIODS = (
    ((12, 30), (1, 9), "Новогодние каникулы"),
)


def get_now_msk():
    """Возвращает текущее время по Москве (naive datetime для совместимости)."""
    return datetime.now(_MSK_TZ).replace(tzinfo=None)


def get_holiday_info(dt):
    """Если дата входит в период каникул, возвращает (name, start_dt, end_dt), иначе None."""
    md = (dt.month, dt.day)
    for start_md, end_md, name in HOLIDAY_PERIODS:
        if start_md <= end_md:
            if start_md <= md <= end_md:
                start_dt = datetime(dt.year, start_md[0], start_md[1])
                end_dt = datetime(dt.year, end_md[0], end_md[1])
                return name, start_dt, end_dt
        else:
            # Переход через Новый год (например, 31.12 .. 09.01)
            if md >= start_md:
                start_dt = datetime(dt.year, start_md[0], start_md[1])
                end_dt = datetime(dt.year + 1, end_md[0], end_md[1])
                return name, start_dt, end_dt
            if md <= end_md:
                start_dt = datetime(dt.year - 1, start_md[0], start_md[1])
                end_dt = datetime(dt.year, end_md[0], end_md[1])
                return name, start_dt, end_dt
    return None


def get_next_school_dt(now_msk):
    """Следующий учебный день (СБ -> ПН, остальные -> +1 день)."""
    delta = 2 if now_msk.weekday() == 5 else 1
    return now_msk + timedelta(days=delta)


def format_day_title(dt):
    return f"{DAYS_RU[dt.weekday()]} ({dt.day} {MONTHS_RU[dt.month]})"


def clean_subj(name):
    if not name:
        return ""
    stripped = name.strip()
    low = stripped.lower()
    for k, v in SHORT_NAMES.items():
        if k in low:
            return v
    return stripped


def is_cancelled_text(text):
    return bool(text and _CANCEL_WORD_RE.search(text))


def parse_header_date(txt):
    t = txt.lower()
    w_day = None
    for pattern, idx in _DAY_PATTERNS:
        if pattern.search(t):
            w_day = idx
            break

    day_num = None
    m = _DATE_MONTH_RE.search(t)
    if m:
        day_num = int(m.group(1))
    else:
        m2 = _DATE_DOT_RE.search(t)
        if m2:
            day_num = int(m2.group(1))
    return w_day, day_num


def extract_lesson_nums(cell_text):
    t = cell_text.strip()
    m_range = _LESSON_RANGE_RE.match(t)
    if m_range:
        start, end = int(m_range.group(1)), int(m_range.group(2))
        if 0 <= start <= end <= 12:
            return list(range(start, end + 1))
    if _LESSON_LIST_RE.match(t):
        return [int(x) for x in _DIGITS_RE.findall(t) if 0 <= int(x) <= 12]
    return []


def extract_cancel_lesson_nums(cells, class_cell):
    """Безопасно извлекает номера отменённых уроков, игнорируя ячейку класса и даты."""
    non_class_text = " ".join(c for c in cells if c != class_cell)
    cleaned = _FULL_DATE_RE.sub(" ", non_class_text)

    # Приоритет: явное указание «6 ур.», «6-7 урок», «3 и 4 урока»
    found = []
    for m in _LESSON_WORD_RE.finditer(cleaned):
        expr = m.group(1)
        for rm in _LESSON_RANGE_PART_RE.finditer(expr):
            start, end = int(rm.group(1)), int(rm.group(2))
            if 1 <= start <= end <= 12:
                found.extend(range(start, end + 1))
        rest = _LESSON_RANGE_PART_RE.sub(" ", expr)
        for token in _DIGITS_RE.findall(rest):
            val = int(token)
            if 1 <= val <= 12:
                found.append(val)
    if found:
        return sorted(set(found))

    # Запасной вариант: отдельные числа 1..12 в ячейках без класса и дат
    nums = []
    for cell in cells:
        if cell == class_cell:
            continue
        c_clean = _FULL_DATE_RE.sub(" ", cell)
        for token in _DIGITS_RE.findall(c_clean):
            val = int(token)
            if 1 <= val <= 12:
                nums.append(val)
    return sorted(set(nums))


def resolve_manual_year(day_num, month_num, now_msk):
    year = now_msk.year
    if now_msk.month >= 11 and month_num <= 2:
        year += 1
    elif now_msk.month <= 2 and month_num >= 11:
        year -= 1
    return (year, month_num, day_num)


def load_manual_changes_all(now_msk=None, path="manual_changes.txt"):
    """Читает и один раз очищает manual_changes.txt, возвращая индекс по дате и дню недели."""
    by_date = {}
    by_wday = {}
    if not os.path.exists(path):
        return by_date, by_wday

    if now_msk is None:
        now_msk = get_now_msk()

    today_tuple = (now_msk.year, now_msk.month, now_msk.day)
    current_date_key = None
    current_wday_key = None
    cleaned_lines = []
    current_block_expired = False
    file_was_changed = False

    try:
        with open(path, "r", encoding="utf-8") as f:
            lines = f.readlines()

        for line in lines:
            stripped = line.strip()
            header_m = _MANUAL_HEADER_RE.match(stripped)
            if header_m:
                h_txt = header_m.group(1).strip().lower()
                current_date_key = None
                current_wday_key = None
                current_block_expired = False

                date_m = _MANUAL_DATE_RE.search(h_txt)
                if date_m:
                    d_num = int(date_m.group(1))
                    m_num = int(date_m.group(2))
                    entry_tuple = resolve_manual_year(d_num, m_num, now_msk)
                    if entry_tuple < today_tuple:
                        current_block_expired = True
                        file_was_changed = True
                        continue
                    current_date_key = entry_tuple
                else:
                    w, _ = parse_header_date(h_txt)
                    if w is not None:
                        current_wday_key = w

                cleaned_lines.append(line)
                continue

            if current_block_expired:
                continue
            cleaned_lines.append(line)

            if not stripped or stripped.startswith("#"):
                continue
            if current_date_key is None and current_wday_key is None:
                continue

            m = _MANUAL_ENTRY_RE.match(stripped)
            if not m:
                continue

            num = int(m.group(1))
            val = m.group(2).strip()
            is_canc = is_cancelled_text(val)
            room = ""
            room_m = _MANUAL_ROOM_RE.search(val)
            if room_m:
                room = room_m.group(1).strip()
                sub = _MANUAL_ROOM_STRIP_RE.sub("", val).strip()
            else:
                cab_only_m = _MANUAL_CAB_ONLY_RE.match(val)
                if cab_only_m and not is_canc:
                    room = cab_only_m.group(1).strip()
                    sub = ""
                else:
                    sub = val

            sub_clean = "УРОК СНЯТ" if is_canc else clean_subj(sub)
            entry = (sub_clean, room, is_canc)
            if current_date_key is not None:
                by_date.setdefault(current_date_key, {})[num] = entry
            else:
                by_wday.setdefault(current_wday_key, {})[num] = entry

        if file_was_changed:
            with open(path, "w", encoding="utf-8") as f:
                f.writelines(cleaned_lines)
    except Exception as e:
        print(f"Ошибка чтения {path}: {e}")

    return by_date, by_wday


def get_manual_for_day(manual_store, target_dt):
    by_date, by_wday = manual_store
    result = {}
    w_entries = by_wday.get(target_dt.weekday())
    if w_entries:
        result.update(w_entries)
    d_entries = by_date.get((target_dt.year, target_dt.month, target_dt.day))
    if d_entries:
        result.update(d_entries)
    return result


def _iter_dom(node, in_table=False):
    """Линейный обход DOM с отслеживанием контекста таблицы без find_parent()."""
    for child in node.children:
        tag = getattr(child, "name", None)
        if not tag:
            continue
        if tag == "table":
            yield from _iter_dom(child, in_table=True)
        elif tag == "tr":
            if child.find("table") is not None:
                yield from _iter_dom(child, in_table=True)
            else:
                yield child, True
        elif tag == "caption":
            yield child, in_table
        elif tag in _HEADER_TAG_NAMES:
            if child.find("table") is None:
                yield child, in_table
            if not in_table:
                yield from _iter_dom(child, in_table=False)
        else:
            yield from _iter_dom(child, in_table=in_table)


def _update_section_state(txt, txt_upper, is_inside_table, is_students, current_key, changes_by_class):
    if len(txt) < 100 and any(kw in txt_upper for kw in _STUDENT_KEYWORDS):
        is_students = True
    elif txt_upper.strip(" :") == "ПЕДАГОГИ":
        return False, current_key, True

    if not is_inside_table or "ИЗМЕНЕНИЯ РАСПИСАНИЯ" in txt_upper:
        if len(txt) < 250 and not _FOR_DAY_RE.search(txt.lower()):
            w, d = parse_header_date(txt)
            if w is not None and not any(kw in txt_upper for kw in _SKIP_HEADER_KEYWORDS):
                current_key = (w, d)
                for class_changes in changes_by_class.values():
                    class_changes.setdefault(current_key, {})

    return is_students, current_key, False


def _extract_row_change(cells, class_cell, row_full):
    is_canc = is_cancelled_text(row_full)

    lesson_nums = []
    num_cell_idx = -1
    for idx, c in enumerate(cells):
        if c != class_cell:
            extracted = extract_lesson_nums(c)
            if extracted:
                lesson_nums = extracted
                num_cell_idx = idx
                break

    if lesson_nums:
        sub_idx = num_cell_idx + 1 if num_cell_idx + 1 < len(cells) else 1
        sub = "УРОК СНЯТ" if is_canc else cells[sub_idx]
        room = cells[sub_idx + 1] if (not is_canc and sub_idx + 1 < len(cells)) else ""
        comment = cells[5].strip() if (not is_canc and len(cells) > 5 and sub_idx + 1 < 5) else ""
        room_info = f"{room}, {comment}" if (room and comment) else (room or comment)
        return lesson_nums, (sub, room_info, is_canc)

    if is_canc:
        canc_nums = extract_cancel_lesson_nums(cells, class_cell)
        if canc_nums:
            return canc_nums, ("УРОК СНЯТ", "", True)

    return [], None


def parse_schedule_html(html, target_classes=("10a", "7b")):
    """Парсит HTML страницы изменений за один проход сразу для всех указанных классов."""
    changes_by_class = {cls: {} for cls in target_classes}
    soup = BeautifulSoup(html, "html.parser")
    root = soup.body or soup

    current_key = (None, None)
    is_students = False

    for el, is_inside_table in _iter_dom(root):
        txt = el.get_text(" ", strip=True)
        if not txt:
            continue
        txt_upper = txt.upper()

        is_students, current_key, skip_row = _update_section_state(
            txt, txt_upper, is_inside_table, is_students, current_key, changes_by_class
        )
        if skip_row or el.name != "tr":
            continue

        cells = [_WHITESPACE_RE.sub(" ", td.get_text(strip=True)) for td in el.find_all(["td", "th"])]
        if len(cells) < 2:
            continue

        if _TEACHER_NAME_RE.search(cells[0]):
            continue

        first_cell = cells[0].strip()
        row_full = None

        for cls in target_classes:
            pats = CLASS_PATTERNS[cls]
            starts_with_cls = bool(pats["starts"].match(first_cell))
            if not is_students and not starts_with_cls:
                continue

            class_cell = None
            for c in cells[:2]:
                if pats["contains"].search(c):
                    class_cell = c
                    break
            if class_cell is None:
                continue

            if row_full is None:
                row_full = " ".join(cells)

            lesson_nums, entry = _extract_row_change(cells, class_cell, row_full)
            if lesson_nums and entry is not None:
                day_map = changes_by_class[cls].setdefault(current_key, {})
                for l_num in lesson_nums:
                    day_map[l_num] = entry

    return changes_by_class


def fetch_all_changes(target_classes=("10a", "7b"), timeout=15):
    """Скачивает страницу изменений один раз и возвращает (changes_by_class, site_error)."""
    empty = {cls: {} for cls in target_classes}
    try:
        res = requests.get(URL, headers=HEADERS, timeout=timeout)
        res.raise_for_status()
        res.encoding = "utf-8"
        text_upper = res.text.upper()
        if "ОБУЧАЮЩ" not in text_upper and "РАСПИСАНИ" not in text_upper:
            print("⚠️ Страница сайта не содержит ожидаемого блока расписания.")
            return empty, True
        return parse_schedule_html(res.text, target_classes=target_classes), False
    except Exception as e:
        print(f"⚠️ Ошибка сети при скачивании сайта: {e}")
        return empty, True


def resolve_day_data(target_dt, changes_by_day, base_schedule, manual_for_day=None):
    """Собирает итоговые изменения, базовое расписание, список уроков и время конца дня."""
    target_wday = target_dt.weekday()
    target_num = target_dt.day

    day_changes = {}
    for (w, d), ch in changes_by_day.items():
        date_match = d is not None and d == target_num and (w is None or w == target_wday)
        wday_match = d is None and w is not None and w == target_wday
        if date_match or wday_match:
            day_changes.update(ch)

    if manual_for_day:
        day_changes.update(manual_for_day)

    base = base_schedule.get(target_wday, {}).copy()

    # Если указан только кабинет (пустой предмет / прочерк), берём предмет из базы
    for num, (sub, room, cancelled) in list(day_changes.items()):
        if not cancelled and sub.strip() in ("", "-", "—", "---", "–") and num in base:
            sub = base[num][0]
        day_changes[num] = (sub, room, cancelled)

    all_nums = sorted(set(base) | set(day_changes))
    active_end_times = LESSON_END_TIMES_SATURDAY if target_wday == 5 else LESSON_END_TIMES_WEEKDAY
    all_active_nums = [num for num in all_nums if not (num in day_changes and day_changes[num][2])]
    real_last_lesson = max(all_active_nums) if all_active_nums else 0
    end_time_str = active_end_times.get(real_last_lesson, "")

    return day_changes, base, all_nums, real_last_lesson, end_time_str


def format_widget_lines(class_label, target_title, base, day_changes, all_nums):
    lines = [f"{class_label} • {target_title}"]
    for num in all_nums:
        if num in day_changes:
            sub, room, cancelled = day_changes[num]
            sub = clean_subj(sub)
            r_disp = room if room else "---"
            if cancelled:
                lines.append(f"{num} | --- | ❌ {sub}")
            else:
                lines.append(f"{num} | {r_disp} | ⚡ {sub} [ИЗМ]")
        elif num in base:
            sub, room = base[num]
            sub = clean_subj(sub)
            r_disp = room if room else "---"
            lines.append(f"{num} | {r_disp} | {sub}")
    return lines


def format_holiday_widget_lines(class_label, holiday_info):
    name, start_dt, end_dt = holiday_info
    period = f"{start_dt.strftime('%d.%m')} – {end_dt.strftime('%d.%m')}"
    return [
        f"{class_label} • Каникулы",
        f"🎄 {name}",
        f"{period} • отдыхаем!",
    ]
