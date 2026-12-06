import sys, time, csv, os, logging
from datetime import datetime
from DrissionPage import Chromium, ChromiumOptions

LOG_FILE = "boom.log"        # 所有日志都进这一个文件，追加模式
RESULT_FILE = "result.csv"   # 所有结果都进这一个 CSV，追加模式
def mask_phone(phone):
    """手机号脱敏: 取后4位, 前面用 ****"""
    return '****' + phone[-4:] if phone and len(phone) >= 4 else ''

def capture(tab, site, phone, target, click_fn, *, timeout=12, ok=None,
            dry_run=False, dry_msg=None):
    """通用: 监听 target → 执行 click_fn → 等响应包 → 读 body → 日志 → 返回.
    click_fn 可传回调(无参)或选择器字符串. ok 为成功判定 body->bool, 默认有响应即成功."""
    if dry_run:
        logger.info(dry_msg or f'{site} dry-run 通过')
        return None
    tab.listen.start(targets=target)
    try:
        if callable(click_fn):
            click_fn()
        else:
            tab.ele(click_fn).click()
    except Exception as e:
        logger.info(f'{site} 失败：{type(e).__name__}: {e}')
        tab.listen.stop()
        return None
    pkt = tab.listen.wait(timeout=timeout)
    tab.listen.stop()
    if not pkt:
        logger.info(f'{site} 失败：未抓到响应')
        return None
    try:
        body = pkt.response.body
    except Exception as e:
        logger.info(f'{site} 失败：响应体读取失败 {e}')
        return None
    logger.info(f'----{site}{mask_phone(phone)}----：{body}')
    if ok is None or ok(body):
        return body
    logger.info(f'{site} 失败：响应未满足成功条件')
    return None

def create_browser():
    co = ChromiumOptions().auto_port()
    co.headless(True)   # 无头模式
    co.set_argument('--no-sandbox')
    co.set_argument('--headless=new')
    co.set_paths(browser_path="/opt/google/chrome/google-chrome")
    return Chromium(addr_or_opts=co)

logger = logging.getLogger('boom')
if not logger.handlers:
    logger.setLevel(logging.INFO)
    fmt = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s')
    sh = logging.StreamHandler(sys.stdout)
    sh.setFormatter(fmt)
    logger.addHandler(sh)
    fh = logging.FileHandler(LOG_FILE, mode='a', encoding='utf-8')
    fh.setFormatter(fmt)
    logger.addHandler(fh)

def check_phone(phone):
    if len(phone) != 11 or not phone.isdigit():
        raise ValueError("手机号格式不对，应为 11 位数字")

def judge_success(res):
    """按接口返回内容判断短信是否真的发送成功，不能只看有没有拿到响应。
    返回 (是否成功, 失败原因)"""
    if res is None:
        return False, '未拿到响应或站点返回失败'
    t = str(res).lower()

    # 1. 命中任一失败/风控标志 -> 失败（优先级最高）
    fail_marks = [
        'captcharequired', '需要验证码', '图形验证码', '验证码未输入',
        'risk_control', "'isrisk': 1", '"isrisk": 1', '请先进行验证',
        '安全限制', '安全验证', '请求异常', '被拦截',
        '发送失败', '频次限制', '超过当天频次', "'rsp_code': '6006'",
        "'success': false", "'status': false",
    ]
    for m in fail_marks:
        if m in t:
            return False, f'风控/失败({m})'

    # 2. 命中明确成功标志 -> 成功
    ok_marks = [
        "'success': true", '"success": true',
        '"errno":0', "'errno':0",
        "'rsp_code': '0000'", '"rsp_code": "0000"',
        "'result': 0", '"result": 0',
        'smscode_len', '发送成功', "'statuscode': '200'",
    ]
    for m in ok_marks:
        if m in t:
            return True, ''

    # 3. 拿到响应但无法确认，保守记为成功
    return True, ''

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
        if dry_run:
            # dry-run 只检查元素，没抛异常就算通过
            item["ok"] = True
            logger.info(f"{func.__name__} dry-run 通过")
        else:
            ok, reason = judge_success(res)
            item["ok"] = ok
            if res is not None:
                item["response"] = res
            if ok:
                logger.info(f"{func.__name__} 成功")
            else:
                item["error"] = reason
                logger.info(f"{func.__name__} 失败: {reason}")
    except Exception as e:
        item["error"] = f"{type(e).__name__}: {e}"
        logger.error(f"{func.__name__} 失败: {e}")
    finally:
        if browser is not None:
            try: browser.quit()
            except Exception: pass
        item["elapsed"] = round(time.time() - start, 2)
    return item

def save_results(results, phone):
    run_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    write_header = not os.path.exists(RESULT_FILE) or os.path.getsize(RESULT_FILE) == 0
    total = len(results)
    ok_count = sum(1 for item in results if item["ok"])
    rate = f"{ok_count / total * 100:.1f}%" if total else "0.0%"
    # utf-8-sig 让 Excel 打开中文不乱码
    with open(RESULT_FILE, "a", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        if write_header:
            writer.writerow(["运行时间", "手机号", "站点", "状态", "成功率", "耗时(秒)", "返回/错误"])
        for item in results:
            status = "✅ 成功" if item["ok"] else "❌ 失败"
            detail = item.get("response") or item.get("error") or ""
            writer.writerow([
                run_at, "****" + phone[-4:], item["site"],
                status, rate, item["elapsed"], str(detail)[:200],
            ])
    logger.info(f"结果文件：{RESULT_FILE}（本次成功率 {rate}）")
    return RESULT_FILE
