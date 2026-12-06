import sys, time, json, logging
from datetime import datetime
from DrissionPage import Chromium, ChromiumOptions

ALLOWED_TAIL = "5544"   # 改成你自己的号码后四位

def create_browser():
    co = ChromiumOptions().auto_port()
    co.incognito()
    co.set_argument('--disable-gpu')
    return Chromium(addr_or_opts=co)

logger = logging.getLogger('boom')
if not logger.handlers:
    logger.setLevel(logging.INFO)
    h = logging.StreamHandler(sys.stdout)
    h.setFormatter(logging.Formatter('%(asctime)s - %(levelname)s - %(message)s'))
    logger.addHandler(h)

def check_phone(phone):
    if len(phone) != 11 or not phone.isdigit():
        raise ValueError("手机号格式不对")
    if phone[-4:] != ALLOWED_TAIL:
        raise ValueError("号码不在白名单")

def safe_execute(func, phone, dry_run=True):
    start = time.time()
    item = {"site": func.__name__, "ok": False}
    browser = None
    try:
        if not dry_run:
            check_phone(phone)
        browser = create_browser()
        tab = browser.latest_tab
        tab.set.window.max()
        tab.set.auto_handle_alert()
        res = func(tab, browser, phone, dry_run)
        item["ok"] = True
        if res is not None:
            item["response"] = res
    except Exception as e:
        item["error"] = f"{type(e).__name__}: {e}"
    finally:
        if browser is not None:
            try: browser.quit()
            except Exception: pass
        item["elapsed"] = round(time.time() - start, 2)
    return item

def save_results(results, phone):
    data = {
        "run_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "phone": "****" + phone[-4:],
        "tasks": results,
        "summary": {
            "total": len(results),
            "success": sum(r["ok"] for r in results),
            "failed": sum(not r["ok"] for r in results),
        },
    }
    path = f"result_{datetime.now():%Y%m%d_%H%M%S}.json"
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    return path
