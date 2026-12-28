from common import fetch_all_changes, get_holiday_info, get_now_msk, load_manual_changes_all
from parser import run_10a
from parser_7b import run_7b


def main():
    now_msk = get_now_msk()
    if get_holiday_info(now_msk) is not None:
        changes_by_class = {"10a": {}, "7b": {}}
        site_error = False
        manual_store = ({}, {})
    else:
        changes_by_class, site_error = fetch_all_changes(("10a", "7b"))
        manual_store = load_manual_changes_all(now_msk=now_msk)

    run_10a(
        changes_by_day=changes_by_class["10a"],
        site_error=site_error,
        now_msk=now_msk,
        manual_store=manual_store,
    )
    run_7b(
        changes_by_day=changes_by_class["7b"],
        site_error=site_error,
        now_msk=now_msk,
    )


if __name__ == "__main__":
    main()
