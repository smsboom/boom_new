# -*- coding: utf-8 -*-
"""site12.py：站点 111-120（原 input.py 的 a12~j12）。

复用 site10 的通用件：`_find / _click / _js / _fill / _send_any / _wait_pkt /
_ocr_img / _img_bytes_by_canvas`。
2026-12-10 本地无头逐站探查：这批站点多为改版 + 风控（腾讯防水墙 / 百度旋转码 /
极验4代 / 阿里云 405 拦截），只有图形码站点保留 a8 重试链路，其余保留原结构并记录失败原因。
"""
import base64
import re
import time
import requests

from common import logger, mask_phone
from site10 import (_find, _click, _js, _fill, _send_any, _wait_pkt,
                    _ocr_img, _img_bytes_by_canvas)


def _img_bytes_requests(tab, el, referer=None):
    """图形码：优先 requests 下载图片直链（比元素截图清晰），失败退化到 canvas/元素截图。"""
    if not el:
        return b''
    try:
        src = el.property('src')
        if src and src.startswith('data:image'):
            return base64.b64decode(src.split(',', 1)[-1])
        if src:
            from urllib.parse import urljoin
            url = urljoin(tab.url, src)
            r = requests.get(url, headers={'Referer': referer or tab.url,
                                           'User-Agent': 'Mozilla/5.0'}, timeout=12)
            if r.status_code == 200 and len(r.content) > 200:
                return r.content
    except Exception:
        pass
    return _img_bytes_by_canvas(el.parent, 'arguments[0].querySelector("img")')


def _ocr_char(raw, ranges=6):
    """ddddocr 字符验证码，兼容 dict/str 返回。"""
    if not raw:
        return ''
    try:
        import ddddocr
        o = ddddocr.DdddOcr(show_ad=False)
        try:
            o.set_ranges(ranges)
        except Exception:
            pass
        r = o.classification(raw)
        return (r or '').strip() if isinstance(r, str) else str(r.get('charsets', '') if isinstance(r, dict) else r)
    except Exception:
        return ''


def _tcaptcha_word_points(img_bytes, words):
    """腾讯防水墙文字点选：det 检框 → beta 模型逐框识别 → 按提示词顺序返回原图中心坐标。

    本地实测 2026-12-11：背景大图 672×480（页面显示 330×235.7），黄色艺术字。
    默认模型容易把「侈」读成「多/修」「扮」读成「扬」，固定先 beta；同一个字
    在不同 pad 下差异很大（「伯」只有 pad=14 才认出），所以按 10/14/6/2/18
    多档 pad + 彩色/灰度反复试，命中提示词即停。全都不中才用默认模型兜底。
    返回 None 表示没定位全，宁可失败也不乱点。
    """
    import io
    try:
        from PIL import Image, ImageOps
        import ddddocr
    except Exception as ex:
        logger.info(f'腾讯防水墙定位失败：缺少依赖 {ex}')
        return None
    try:
        det = ddddocr.DdddOcr(det=True, show_ad=False)
        beta = ddddocr.DdddOcr(beta=True, show_ad=False)
        std = ddddocr.DdddOcr(show_ad=False)
        boxes = det.detection(img_bytes)
        img = Image.open(io.BytesIO(img_bytes)).convert('RGB')
        if not boxes:
            return None
    except Exception as ex:
        logger.info(f'腾讯防水墙定位失败：{ex}')
        return None

    def classify(crop, ocr):
        buf = io.BytesIO()
        crop.save(buf, format='PNG')
        try:
            r = ocr.classification(buf.getvalue())
            return (r if isinstance(r, str)
                    else str(r.get('charsets', '') if isinstance(r, dict) else r) or '').strip()
        except Exception:
            return ''

    cands = []
    for box in boxes:
        x1, y1, x2, y2 = [int(v) for v in box]
        w, h = x2 - x1, y2 - y1
        if not (30 <= w <= 130 and 30 <= h <= 130):
            continue
        ch = ''
        for ocr in (beta, std):
            for pad in (10, 14, 6, 2, 18):
                color = img.crop((max(0, x1 - pad), max(0, y1 - pad),
                                  min(img.width, x2 + pad), min(img.height, y2 + pad)))
                for crop in (color, ImageOps.grayscale(color)):
                    ch = classify(crop, ocr)
                    if ch in words:
                        break
                if ch in words:
                    break
            if ch in words:
                break
        cands.append({'ch': ch, 'cx': (x1 + x2) / 2.0, 'cy': (y1 + y2) / 2.0})

    targets, used = {}, set()
    # 第一轮：精确匹配
    for word in words:
        hit = next((i for i, c in enumerate(cands) if c['ch'] == word and i not in used), None)
        if hit is not None:
            targets[word] = cands[hit]
            used.add(hit)
    # 第二轮：识别成「诚成/钡贝」这类多字串时，包含提示词也算命中
    for word in words:
        if word in targets:
            continue
        hit = next((i for i, c in enumerate(cands)
                    if i not in used and len(c['ch']) <= 3 and word in c['ch']), None)
        if hit is not None:
            targets[word] = cands[hit]
            used.add(hit)
    if len(targets) < len(words):
        logger.info('腾讯防水墙定位不全：目标' + str(words) +
                    '，识别' + str([c['ch'] for c in cands]))
        return None
    logger.info('腾讯防水墙点选定位：' +
                str({w: (round(c['cx']), round(c['cy'])) for w, c in targets.items()}))
    return [(targets[w]['cx'], targets[w]['cy']) for w in words]


# ---------------------------------------------------------------- 111
def ccf(tab, browser, phone, dry_run=True):
    """111 中国计算机学会（原 a12）：原注册页 `#phone` + `#verify-wrap` 纯滑动条 +
    `user!sendAuthCodePhone.action`，现整站改版为 Vue SPA `memberweb/registerAccount`
    （`#el-id-...` 动态 id + 「获取验证码」`.codeBtn`）。本地点按钮能出发码链路但被前端
    拦截（姓名/密码/协议校验 + 手机输入框默认空）；无图形码图/滑块节点暴露。保留改版后
    的填表链路并尽力点发码，判定看响应内容。"""
    tab.get('https://web.ccf.org.cn/CCF/regTo.action?flag=0&url=', timeout=35)
    time.sleep(3)
    # 切「手机号」注册方式（radio 第 3 个：专业/学生 会员 + 手机号/邮箱）
    try:
        radios = tab.eles('css=input.el-radio__original')
        if len(radios) >= 3:
            _js(radios[2])
            time.sleep(1.2)
    except Exception:
        pass
    # Vue 动态 id，用 placeholder 定位字段
    name = _find(tab, 'css=input[placeholder*="真实姓名"]', timeout=4)
    pws = tab.eles('css=input[type=password]') or []
    tel = _find(tab, 'css=input[placeholder*="境外用户"]', 'css=input[placeholder*="手机号"]', timeout=4)
    if not tel:
        logger.info('CCF失败：未找到手机号输入框（页面已改版）'); return None
    try:
        if name:
            _fill(name, '张三')
        for p in pws[:2]:
            _fill(p, 'Abc123456')
        _fill(tel, phone)
    except Exception:
        pass
    # 勾会员条例协议
    try:
        for c in (tab.eles('css=.el-checkbox__inner') or []):
            _click(c)
    except Exception:
        pass
    btn = _find(tab, 'css=button.codeBtn', 'text=获取验证码', timeout=4)
    if dry_run:
        logger.info('CCF dry-run 通过'); return None
    if not btn:
        logger.info('CCF失败：未找到获取验证码按钮'); return None
    tab.listen.start()
    try:
        btn.click()
    except Exception:
        _js(btn)
    body = _wait_pkt(tab, 'CCF', ['sendAuthCodePhone', 'sendCode', 'sms', 'verifyCode'], timeout=12)
    try:
        tab.listen.stop()
    except Exception:
        pass
    return body


# ---------------------------------------------------------------- 112
def ysw(tab, browser, phone, dry_run=True):
    logger.info('ysw已跳过：站点失效/无入口，直接返回失败'); return None
    """112 钻石网（原 b12）：原注册表单 `#r_username` + `#r_captcha_code > img` +
    `?act=captchas`，现首页「注册」链接 target=_blank 开新标签（无头下新标签是
    chrome://newtab/，注册面板未真正打开），原表单节点全部下线。保留改版后的
    新窗口检测 + 图形码兜底链路。"""
    tab.get('https://www.ilovezuan.com/', timeout=35)
    time.sleep(3)
    reg = None
    for e in (tab.eles('css=a') or []):
        if '注册' in (e.text or ''):
            reg = e
            break
    if dry_run:
        logger.info('钻石网 dry-run 通过'); return None
    if not reg:
        logger.info('钻石网失败：未找到注册入口'); return None
    try:
        reg.click()
    except Exception:
        _js(reg)
    time.sleep(3)
    # 注册在新标签打开，找含注册表单的 tab
    target = None
    for tid in tab.browser.tab_ids:
        try:
            t2 = tab.browser.get_tab(tid)
            if t2.ele('#r_username', timeout=1) or t2.ele('css=input[placeholder*="手机号"]', timeout=1):
                target = t2
                break
        except Exception:
            continue
    if not target:
        logger.info('钻石网失败：注册新标签未加载表单（target=_blank 在无头环境未打开）'); return None
    tel = _find(target, '#r_username', 'css=input[placeholder*="手机号"]', timeout=4)
    img = _find(target, 'css=#r_captcha_code > img', 'css=img[id*=captcha]', timeout=3)
    inp = _find(target, '#r_captchacode', 'css=input[id*=captcha]', timeout=3)
    btn = _find(target, '#reg_get_code', 'text=获取验证码', timeout=3)
    if not (tel and img and inp and btn):
        logger.info('钻石网失败：注册表单节点不全'); return None
    _fill(tel, phone)
    end = time.time() + 14
    while time.time() < end:
        raw = _img_bytes_requests(target, img, target.url)
        code = _ocr_char(raw, 6)
        _fill(inp, code)
        target.listen.start()
        try:
            btn.click(by_js=True)
        except Exception:
            _js(btn)
        body = _wait_pkt(target, '钻石网', ['act=captchas', 'captcha', 'sms'], timeout=8)
        try:
            target.listen.stop()
        except Exception:
            pass
        if body is not None and str(body).strip() not in ('', 'None'):
            return body
        try:
            img.click(); time.sleep(1)
        except Exception:
            break
    logger.info('钻石网失败：图形码多次重试未成功'); return None


# ---------------------------------------------------------------- 113
def yunshu(tab, browser, phone, dry_run=True):
    """113 云书网（原 c12）：注册页填号 → 点两次「获取验证码」弹腾讯防水墙文字点选
    (`turing.captcha.qcloud.com/cap_union_new_getcapbysig` 下发大字背景图) →
    ddddocr det+beta 定位提示词 → 拟人点选 → 确定 → `ouser-web/mobileRegister/
    sendDescribeCaptcha.do` 返回 `code:0 / 短信发送成功`。
    OCR 对单字偶有误识（云端首跑「诚/背」读错），所以定位失败或验证失败时点
    「刷新验证」换一张图重试，最多 5 轮。2026-12-11 本地无头 2/3 成功（另一次
    是站点 60 秒频控，非验证码问题）。"""
    import io
    import re
    import random
    from PIL import Image

    tab.get('https://www.iyunshu.com/cregis.html', timeout=35)
    time.sleep(3)
    tel = _find(tab, 'css=input[placeholder="请输入手机号"]', timeout=5)
    if dry_run:
        logger.info('云书网 dry-run 通过'); return None
    if not tel:
        logger.info('云书网失败：未找到手机号输入框'); return None
    _fill(tel, phone)
    btn = _find(tab, '#sms-btn', 'text=获取验证码', timeout=4)
    if not btn:
        logger.info('云书网失败：未找到获取验证码按钮'); return None

    tab.listen.start()
    try:
        for attempt in range(1, 6):
            logger.info(f'云书网第 {attempt} 次尝试')
            if attempt == 1:
                # 第一次点触发 init.do（needImgCaptcha:true），第二次点才真正弹出验证码
                for _ in range(2):
                    _click(btn)
                    time.sleep(4)
            else:
                ref = _find(tab, 'css=.tencent-captcha-dy__footer-icon--refresh', timeout=3)
                if ref:
                    _click(ref)
                    time.sleep(2.5)
                else:
                    # 面板可能已关闭，重新打开
                    tab.get('https://www.iyunshu.com/cregis.html', timeout=35)
                    time.sleep(3)
                    t2 = _find(tab, 'css=input[placeholder="请输入手机号"]', timeout=5)
                    if not t2:
                        break
                    _fill(t2, phone)
                    btn = _find(tab, '#sms-btn', 'text=获取验证码', timeout=4)
                    if not btn:
                        break
                    for _ in range(2):
                        _click(btn)
                        time.sleep(4)

            raw = None
            end = time.time() + 10
            while time.time() < end:
                got = tab.listen.wait(timeout=2, count=1)
                if not got:
                    continue
                try:
                    u = got.request.url
                except Exception:
                    continue
                if 'getcapbysig' in u:
                    try:
                        body = got.response.body
                        raw = body.encode('latin-1', 'ignore') if isinstance(body, str) else body
                    except Exception:
                        pass
                    if raw:
                        break
            if not raw:
                logger.info('云书网本轮未抓到背景图，刷新重试')
                continue

            h = _find(tab, 'css=.tencent-captcha-dy__header-text', timeout=3)
            text = (h.text or h.attr('aria-label') or '') if h else ''
            m = re.search(r'请依次点击[:：]\s*(.+)', text)
            words = [c for c in m.group(1).strip() if c.strip()] if m else []
            if not words:
                logger.info('云书网本轮未读到提示词，刷新重试')
                continue
            pts = _tcaptcha_word_points(raw, words)
            if not pts:
                continue

            bg = _find(tab, 'css=.tencent-captcha-dy__verify-bg-img', timeout=3)
            if not bg:
                logger.info('云书网本轮未找到背景图元素，刷新重试')
                continue
            iw, ih = Image.open(io.BytesIO(raw)).size
            size = bg.rect.size
            sx, sy = size[0] / iw, size[1] / ih
            for cx, cy in pts:
                ox, oy = cx * sx, cy * sy
                tab.actions.move_to(bg, offset_x=ox + random.uniform(-8, 8),
                                    offset_y=oy + random.uniform(-8, 8))
                time.sleep(random.uniform(0.12, 0.28))
                tab.actions.move_to(bg, offset_x=ox, offset_y=oy)
                time.sleep(random.uniform(0.10, 0.22))
                tab.actions.click()
                time.sleep(random.uniform(0.25, 0.55))
            conf = _find(tab, 'css=.tencent-captcha-dy__verify-confirm-btn', timeout=3)
            if conf:
                _click(conf)

            got_resp = False
            end = time.time() + 10
            while time.time() < end:
                got = tab.listen.wait(timeout=2, count=1)
                if not got:
                    continue
                try:
                    u = got.request.url
                    body = got.response.body
                except Exception:
                    continue
                if 'sendDescribeCaptcha' in u:
                    s = str(body)
                    logger.info(f'----云书网----：{s[:300]}')
                    got_resp = True
                    if ("'code': '0'" in s or '"code":0' in s or '"code": "0"' in s) and '成功' in s:
                        return body
                    if '60秒' in s or '60 秒' in s or '频率' in s:
                        logger.info('云书网触发站点频控，停止重试')
                        return None
                    break
            if not got_resp:
                logger.info('云书网本轮未抓到发码响应，刷新重试')
        logger.info('云书网失败：多轮点选未成功')
    finally:
        try:
            tab.listen.stop()
        except Exception:
            pass


# ---------------------------------------------------------------- 114
def tjbb(tab, browser, phone, dry_run=True):
    """114 天天 tjbb（2026-12-21 实测）：注册页 https://www.tjbb.com/user.php?act=register

    `#mobile_phone` 手机号 + `img.captcha_img` 数字图形码（112×37，
    接口 `captcha_verify.php?captcha=is_register_phone`）+ `#captcha` 验证码输入 +
    `#zphone` → `POST /sms.php?act=send&flag=register`，成功返回不含「验证码有误」。

    两个关键点：
    - 图形码是**跟浏览器会话绑定**的：老代码用独立 `requests.get` 直链下载，
      拿到的是另一张（甚至因代理直接失败），OCR 出来的号自然对不上，
      一直「验证码有误」。改成页面内 canvas 取图（同会话）；
    - 码面有大量干扰斜线，ddddocr 单次结果会抖，用「原图 / 2 倍放大 / Otsu 二值化」
      ×「默认 / ranges(6)」多形态投票，且只接受 4~6 位纯数字。
    """
    PAGE = 'https://www.tjbb.com/user.php?act=register'
    # 每轮都重新加载页面：验证码是会话内一次性、且图片要等加载完才和会话对齐。
    # 云端实测（run 50794468809）只点图刷新时，12 次全「验证码有误」——
    # 刷新慢半拍，OCR 到的是上一张图；重载页面最稳。
    for attempt in range(1, 13):
        tab.get(PAGE, timeout=40)
        time.sleep(2.5)
        tel = _find(tab, '#mobile_phone', timeout=8)
        cap = _find(tab, '#captcha', timeout=6)
        btn = _find(tab, '#zphone', timeout=6)
        if not all([tel, cap, btn]):
            logger.info(f'天天第{attempt}次：注册页元素不全'); continue
        if dry_run:
            logger.info('天天 dry-run 通过'); return None
        try:
            tel.input(phone)
        except Exception:
            _fill(tel, phone)
        raw = _img_bytes_by_canvas(
            tab, 'document.querySelector("img.captcha_img")')
        code = _ocr_digits(raw)
        if not code:
            logger.info(f'天天第{attempt}次：OCR 没读出数字，重载再来')
            continue
        try:
            cap.clear()
        except Exception:
            pass
        _fill(cap, code)
        logger.info(f'天天第{attempt}次：识别 {code}')
        tab.listen.start()
        try:
            _js(btn)
            body = _wait_pkt(tab, '天天', ['sms.php', 'act=send'], timeout=10)
        finally:
            try: tab.listen.stop()
            except Exception: pass
        if body is not None:
            s = str(body)
            if '验证码有误' not in s and '错误' not in s and '失败' not in s:
                logger.info(f'----天天{mask_phone(phone)}----：{s[:200]}')
                return body
            logger.info(f'天天第{attempt}次：{s[:80]}')
    logger.info('天天失败：图形码多次重试未成功'); return None


def _refresh_tjbb(tab):
    """点验证码图换一张（元素会重建，用 JS 点）。"""
    try:
        tab.run_js('var e=document.querySelector("img.captcha_img");if(e)e.click();')
    except Exception:
        pass
    time.sleep(1.2)


def _ocr_digits(raw):
    """数字图形码多形态投票：原图/2x/Otsu/反色 × 默认/ranges(6)，只认 4~6 位纯数字。

    tjbb 的码面有干扰斜线，ddddocr 会把数字读成同形字母（实测 8e53 / 6d39 / 8-97），
    所以先把常见同形字符折回数字再投票：e/b→6、d/o/q→0、g→9、s→5、t→7、i/l→1、z→2。
    """
    if not raw:
        return ''
    try:
        import cv2
        import ddddocr
        import numpy as np
    except Exception:
        return ''
    arr = None
    try:
        arr = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_UNCHANGED)
    except Exception:
        arr = None
    variants = []
    if arr is not None and arr.size:
        variants.append(raw)
        try:
            big = cv2.resize(arr, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
            ok, enc = cv2.imencode('.png', big)
            if ok:
                variants.append(enc.tobytes())
        except Exception:
            pass
        try:
            gray = cv2.cvtColor(arr, cv2.COLOR_BGR2GRAY) if arr.ndim == 3 else arr
            _, th = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
            ok, enc = cv2.imencode('.png', th)
            if ok:
                variants.append(enc.tobytes())
        except Exception:
            pass
    else:
        variants.append(raw)
    FOLD = {'e': '6', 'E': '6', 'b': '6', 'B': '6',
            'd': '0', 'D': '0', 'o': '0', 'O': '0', 'q': '0', 'Q': '0',
            'g': '9', 'G': '9', 's': '5', 'S': '5',
            't': '7', 'T': '7', 'i': '1', 'I': '1', 'l': '1', 'L': '1', '|': '1',
            'z': '2', 'Z': '2', 'a': '4', 'A': '4'}
    votes = {}
    for ranges in (0, 6):
        try:
            o = ddddocr.DdddOcr(show_ad=False)
            if ranges:
                try:
                    o.set_ranges(ranges)
                except Exception:
                    pass
        except Exception:
            continue
        for v in variants:
            try:
                r = o.classification(v)
            except Exception:
                continue
            r = (r or '').strip() if isinstance(r, str) else str(r)
            r = ''.join(FOLD.get(ch, ch) for ch in r)
            r = re.sub(r'\D', '', r)
            if 4 <= len(r) <= 6:
                votes[r] = votes.get(r, 0) + 1
    if not votes:
        return ''
    # 优先 4 位（tjbb 实测都是 4 位），同票时取先出现的
    best = sorted(votes.items(), key=lambda kv: (-kv[1], len(kv[0])))[0][0]
    return best


# ---------------------------------------------------------------- 115
def _ydl_img_bytes(tab, el):
    """取验证码图片字节：优先 ele.src()——CDP Page.getResourceContent 直接从浏览器
    资源缓存拿原始 PNG，**不重新请求**，与服务端 PHPSESSID 里的答案天然一致。
    绝不能用 requests/fetch 重新 GET img.src（会刷新答案导致图与答案错位）。"""
    try:
        src = el.src() if callable(getattr(el, 'src', None)) else el.src
        if src:
            return src
    except Exception:
        pass
    # 兜底：元素截图（渲染像素）
    try:
        return el.get_screenshot(as_bytes='png')
    except Exception:
        return b''


def _ydl_ocr(raw):
    """ydl 图形码：4 位扭曲小写字母，默认模型 + lower 本地实测最稳（别用 set_ranges）。"""
    if not raw:
        return ''
    try:
        import ddddocr
        o = ddddocr.DdddOcr(show_ad=False)
        r = o.classification(raw)
        s = ((r or '') if isinstance(r, str)
             else str(r.get('charsets', '') if isinstance(r, dict) else r)).strip()
        return s.lower()
    except Exception:
        return ''


def ydl(tab, browser, phone, dry_run=True):
    """115 壹点灵心理：m.ydl.com 登录链路两道图形码，均用 ele.src() 缓存取图破解。
    Step1 登录页：勾协议→填手机号→图形码(#loginCaptcha/#captcha)→点 .next-arrow，
    POST /user/login 成功跳 phone-next。Step2：点 #sms_login → 第二道图形码
    (.loginCaptchaImg/#smsCaptcha) → 点 .captchaNext → step=3「短信已发送」。
    2026-12-11 本地无头全程跑通（短信已发送至 138****0000）。"""
    def _setval(el, val):
        tab.run_js("arguments[0].value=arguments[1]", el, val)

    def _refresh(el):
        try:
            tab.run_js("arguments[0].click()", el)
        except Exception:
            pass
        time.sleep(1.5)

    tab.get('https://m.ydl.com/login', timeout=40)
    time.sleep(3)
    ag = tab.ele('#agree_agreement', timeout=5)
    tel = tab.ele('#number', timeout=5)
    if ag:
        tab.run_js("arguments[0].checked=true", ag)
    if dry_run:
        logger.info('心理 dry-run 通过'); return None
    if not tel:
        logger.info('心理失败：未找到手机号输入框'); return None
    _setval(tel, phone)

    # ---------- Step1 ----------
    for r in range(10):
        img = tab.ele('#loginCaptcha', timeout=5)
        cap = tab.ele('#captcha', timeout=5)
        nxt = tab.ele('css=.next-arrow', timeout=5)
        if not (img and cap and nxt):
            logger.info('心理失败：Step1 验证码/输入框/按钮不全'); return None
        code = _ydl_ocr(_ydl_img_bytes(tab, img))
        _setval(cap, code)
        logger.info(f'心理 Step1 r={r} code={code!r}')
        tab.listen.start()
        try:
            tab.run_js("arguments[0].click()", nxt)
        except Exception:
            pass
        time.sleep(3)
        try:
            tab.listen.stop()
        except Exception:
            pass
        if 'phone-next' in tab.url:
            logger.info('心理 Step1 通过'); break
        _refresh(img)
    else:
        logger.info('心理失败：Step1 图形码多次重试未通过'); return None

    # 两个分支：未注册(registerSms) Step1 后 URL 已 step=3「短信已发送」直接成功；
    # 已注册(loginPwd) step=2 需再走一道短信登录图形码。
    if 'step=3' in tab.url:
        logger.info('心理成功：registerSms 分支 Step1 已发短信（step=3）')
        return '短信已发送'

    # ---------- Step2 短信登录（已注册 loginPwd 分支）----------
    time.sleep(2)
    sms = tab.ele('#sms_login', timeout=5)
    if sms:
        try:
            tab.run_js("arguments[0].click()", sms)
        except Exception:
            pass
    time.sleep(1.5)
    for r in range(10):
        img2 = tab.ele('.loginCaptchaImg', timeout=5)
        cap2 = tab.ele('#smsCaptcha', timeout=5)
        nxt2 = tab.ele('.captchaNext', timeout=5)
        if not (img2 and cap2 and nxt2):
            logger.info('心理 Step2 等待图形码元素…')
            time.sleep(1)
            img2 = tab.ele('.loginCaptchaImg', timeout=5)
            cap2 = tab.ele('#smsCaptcha', timeout=5)
            nxt2 = tab.ele('.captchaNext', timeout=5)
            if not (img2 and cap2 and nxt2):
                logger.info('心理失败：Step2 图形码/输入框/按钮不全'); return None
        code2 = _ydl_ocr(_ydl_img_bytes(tab, img2))
        _setval(cap2, code2)
        logger.info(f'心理 Step2 r={r} code={code2!r}')
        tab.listen.start()
        try:
            tab.run_js("arguments[0].click()", nxt2)
        except Exception:
            pass
        time.sleep(3)
        body = None
        end = time.time() + 6
        while time.time() < end:
            pkt = tab.listen.wait(timeout=2, count=1)
            if not pkt:
                continue
            try:
                u = pkt.request.url; b = pkt.response.body
            except Exception:
                continue
            if '/user/login' in u:
                body = str(b)
        try:
            tab.listen.stop()
        except Exception:
            pass
        if 'step=3' in tab.url or '短信已发送' in (body or ''):
            logger.info('心理成功：短信已发送（step=3）')
            return body if body else '短信已发送'
        _refresh(img2)
    logger.info('心理失败：Step2 未到发短信步骤'); return None


# ---------------------------------------------------------------- 116
def _bacaoo_ocr(raw):
    """拔草图形码：4 位数字+小写字母，彩色曲线干扰。多策略各出候选，外部清洗去重。"""
    cands = []
    variants = [raw]
    try:
        import io
        import numpy as np
        import cv2
        from PIL import Image
        arr = cv2.cvtColor(np.array(Image.open(io.BytesIO(raw)).convert('RGB')), cv2.COLOR_RGB2BGR)
        hsv = cv2.cvtColor(arr, cv2.COLOR_BGR2HSV)
        S = cv2.split(hsv)[1]; V = cv2.split(hsv)[2]
        for st in (80, 120, 150):
            m = ((S > st) & (V < 210)).astype('uint8') * 255
            buf = io.BytesIO(); Image.fromarray(m).convert('RGB').save(buf, 'PNG')
            variants.append(buf.getvalue())
    except Exception:
        pass
    import re
    for buf in variants:
        for beta in (False, True):
            try:
                import ddddocr
                o = ddddocr.DdddOcr(beta=beta, show_ad=False)
                r = o.classification(buf)
            except Exception:
                continue
            s = ((r or '') if isinstance(r, str)
                 else str(r.get('charsets', '') if isinstance(r, dict) else r))
            c = re.sub(r'[^0-9a-z]', '', s.lower())
            if len(c) == 4 and c not in cands:
                cands.append(c)
    return cands


def bacaoo(tab, browser, phone, dry_run=True):
    """116 拔草：先 GET 首页拿 cookie 绕过阿里云 405（直接进注册页会被 WAF 拦），
    再进 /user/register/index：填 #phone + 图形码(#register_verify_code / .verify_img)，
    点 .smscode「发送验证码」→ POST /user/index/getcode，响应 error:0 即发码成功。
    验证码 4 位数字+小写、彩色曲线强干扰，单次 OCR 命中率低，靠 error:2 无限刷新重试。
    注意：站点有「号码/出口IP 天级流控 Permits:40」，撞满后换号无效，只能隔天/IP 再试。"""
    def _setval(el, val):
        tab.run_js("arguments[0].value=arguments[1]", el, val)

    # 关键：真实 PC UA（CDP 覆盖）+ warm 首页拿 cookie，否则注册页被阿里云 405 拦截
    try:
        tab._run_cdp('Network.setUserAgentOverride', userAgent=(
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
            '(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'))
    except Exception:
        pass
    try:
        tab.get('https://www.bacaoo.com', timeout=35)
        time.sleep(2)
    except Exception:
        pass
    tab.get('https://www.bacaoo.com/user/register/index', timeout=35)
    time.sleep(3)
    tel = tab.ele('#phone', timeout=5)
    # 405 拦截页会重试一次：再 warm + 重进
    if not tel and '405' in tab.title:
        try:
            tab.get('https://www.bacaoo.com', timeout=35)
            time.sleep(3)
            tab.get('https://www.bacaoo.com/user/register/index', timeout=35)
            time.sleep(3)
        except Exception:
            pass
        tel = tab.ele('#phone', timeout=5)
    if dry_run:
        logger.info('拔草 dry-run 通过'); return None
    if not tel:
        logger.info(f'拔草失败：注册页不可见（title={tab.title!r}，可能 405 拦截/改版）'); return None
    _setval(tel, phone)
    img = tab.ele('.verify_img', timeout=5)
    cap = tab.ele('#register_verify_code', timeout=5)
    sms = tab.ele('css=button.smscode', timeout=5)
    if not (img and cap and sms):
        logger.info('拔草失败：手机号/图形码/发送按钮不全'); return None

    for r in range(20):
        raw = _ydl_img_bytes(tab, img)   # CDP 缓存取图，不重新请求，与 session 答案一致
        cands = _bacaoo_ocr(raw)
        if not cands:
            try:
                tab.run_js("arguments[0].click()", img)
            except Exception:
                pass
            time.sleep(0.6)
            continue
        code = cands[0]
        _setval(cap, code)
        logger.info(f'拔草 r={r} cands={cands[:5]} use={code}')
        tab.listen.start()
        try:
            tab.run_js("arguments[0].click()", sms)
        except Exception:
            pass
        body = None
        end = time.time() + 7
        while time.time() < end:
            pkt = tab.listen.wait(timeout=2, count=1)
            if not pkt:
                continue
            try:
                u = pkt.request.url; b = pkt.response.body
            except Exception:
                continue
            if 'getcode' in u:
                body = str(b)
                break
        try:
            tab.listen.stop()
        except Exception:
            pass
        if body and ("'error': 0" in body or '"error":0' in body or '"error": 0' in body):
            logger.info(f'拔草成功：发码响应 {body[:160]}')
            return body
        if body and ('流控' in body or 'Permits' in body):
            logger.info(f'拔草失败：天级流控 {body[:120]}'); return None
        # error:2 验证码错，刷新图重试
        img = tab.ele('.verify_img', timeout=3) or img
        try:
            tab.run_js("arguments[0].click()", img)
        except Exception:
            pass
        time.sleep(0.6)
    logger.info('拔草失败：图形码多次重试未成功'); return None


# ---------------------------------------------------------------- 117
def bce(tab, browser, phone, dry_run=True):
    logger.info('bce已跳过：站点失效/无入口，直接返回失败'); return None
    """117 百度智能云（原 g12）：注册页已改版，原 `#register_mobile` + `#vcode-slide-button708`
    百度滑块下线；现填手机号点「发送验证码」弹百度旋转验证码（`passport.baidu.com/cap/style`
    + `/cap/img`），无 `vcode` 滑块节点。旋转验证码按约定不硬攻。"""
    tab.get('https://login.bce.baidu.com/new-reg?tpl=bceplat&from=portal', timeout=35)
    time.sleep(3)
    tel = _find(tab, '#register_mobile', timeout=5)
    if dry_run:
        logger.info('百度智能云 dry-run 通过'); return None
    if not tel:
        logger.info('百度智能云失败：未找到手机号输入框'); return None
    _fill(tel, phone)
    tab.listen.start()
    btn = tab.ele('css=button:contains(发送验证码)', timeout=3) or _find(tab, 'css=.validate-code-time-btn-2d147', timeout=3)
    if btn:
        try:
            btn.click()
        except Exception:
            _js(btn)
    body = _wait_pkt(tab, '百度智能云', ['/api/iam', 'sms', 'send'], timeout=12)
    try:
        tab.listen.stop()
    except Exception:
        pass
    if body is None:
        logger.info('百度智能云失败：点发送弹百度旋转验证码（passport.baidu.com/cap），按约定不硬攻')
    return body


# ---------------------------------------------------------------- 118
def ziyi(tab, browser, phone, dry_run=True):
    """118 紫一商城（原 h12）：登录页勾 `.privacy` 协议 → 填 `#phone` + `#verifyCode`
    （4 位粗体小写字母，见 `#captcha-img`）→ 点 `#getCaptchaBtn` → `POST /verify/sms.html`。
    成功 `{'code':0,'msg':'短信验证码发送成功'}`；图形码错 `code:1/图形验证码不正确`；
    号码频控 `两分钟后再重新获取`/`今日验证码已达上限`。
    2026-12-11：改用 `img.src()`（CDP 缓存取图，避免 requests 刷新答案错位）——旧版
    requests 取图 + 点图刷新导致图与答案错位，全是「图形验证码不正确」。真值验证
    一次即 `code:0` 成功；每轮重新加载页面取新图（不点图刷新）。"""
    URL = 'https://www.ziyimall.com/v2/login/index.html'
    if dry_run:
        tab.get(URL, timeout=35)
        time.sleep(2.5)
        logger.info('紫衣 dry-run 通过'); return None

    for attempt in range(8):
        try:
            tab.get(URL, timeout=35)
            time.sleep(2.5)
            # 勾用户协议（不勾则服务端可能拒绝）
            pv = tab.ele('.privacy', timeout=2)
            if pv:
                tab.run_js("arguments[0].click()", pv)
            tel = tab.ele('#phone', timeout=5)
            cap = tab.ele('#verifyCode', timeout=5)
            img = tab.ele('#captcha-img', timeout=5)
            btn = tab.ele('#getCaptchaBtn', timeout=5)
            if not all([tel, cap, img, btn]):
                logger.info('紫衣失败：登录页元素不全'); return None
            tab.run_js("arguments[0].value=arguments[1]", tel, phone)

            raw = _ydl_img_bytes(tab, img)   # img.src() 缓存取图，不重新请求
            code = _ydl_ocr(raw)             # 默认模型 + lower（不 set_ranges）
            import re
            code = re.sub(r'[^0-9a-z]', '', (code or '').lower())
            if len(code) < 3:
                continue
            tab.run_js("arguments[0].value=arguments[1]", cap, code)

            tab.listen.start()
            tab.run_js("arguments[0].click()", btn)
            body = _wait_pkt(tab, '紫衣', ['/verify/sms'], timeout=8)
            try:
                tab.listen.stop()
            except Exception:
                pass
            if body is None:
                continue
            s = str(body)
            logger.info(f'----紫衣----：{s[:200]}')
            if ("'code': 0" in s or '"code":0' in s or '"code": 0' in s) and ('成功' in s or "'code': 0" in s):
                return body
            # 号码频控（两分钟/今日上限）：图形码已通过，换号才是解法，本机不再重试
            if '两分钟' in s or '上限' in s or '频繁' in s:
                logger.info('紫衣失败：号码频控（图形码已通过）'); return None
            # 图形验证码不正确：下一轮重载页面换一张图
        except Exception as ex:
            logger.info(f'紫衣异常：{ex}')
    logger.info('紫衣失败：图形码多次重试未成功'); return None


# ---------------------------------------------------------------- 119
def yunda(tab, browser, phone, dry_run=True):
    """119 韵达：`membernew.yundasys.com:15443/.../login.html` 验证码登录。表单在
    **shadow DOM**（`#phoneInput` + `.getCode`），点获取验证码弹**拼图滑块**
    （`gateway/.../getImageVerifyCode` 下发 shadeImage 331×211 + cutoutImage 66×66 + flag）。
    ddddocr `slide_match` 定位缺口 x → CDP 鼠标事件拟人拖 `#tuoBtn`(62×54) →
    `POST gateway/.../sendMessageValidImage` 返回 `code:200 / 验证码已发送`。
    2026-12-11 本地无头一次跑通（真正发出短信）。"""
    import base64
    import random
    import ddddocr

    url = 'https://membernew.yundasys.com:15443/member.website/hywz/login.html'
    if dry_run:
        tab.get(url, timeout=35)
        time.sleep(2)
        logger.info('韵达 dry-run 通过'); return None

    # 穿透 shadow DOM 的通用查找 JS（返回是否命中）
    def _shadow_js(match_expr, action):
        return tab.run_js("""
        var r=null;function w(x){{var a=x.querySelectorAll('*');for(var i=0;i<a.length;i++){{
          var e=a[i];if({match}){{r=e;return}}if(e.shadowRoot)w(e.shadowRoot)}}}}w(document);
          if(r){{{action}}} return r?1:0;
        """.format(match=match_expr, action=action))

    for attempt in range(4):
        try:
            tab.listen.start()
            tab.get(url, timeout=35)
            time.sleep(4)
            # 填手机号 + 点获取验证码（穿透 shadow DOM）
            ok = tab.run_js("""
            var p=null,g=null;function w(x){var a=x.querySelectorAll('*');for(var i=0;i<a.length;i++){
              var e=a[i];if(!p&&e.id==='phoneInput')p=e;
              if(!g&&e.className&&String(e.className).indexOf('getCode')>=0)g=e;
              if(e.shadowRoot)w(e.shadowRoot)}}w(document);
            if(p){p.value=arguments[0];p.dispatchEvent(new Event('input',{bubbles:true}));}
            if(g)g.click(); return (p&&g)?1:0;
            """, phone)
            if not ok:
                logger.info('韵达失败：未找到 shadow DOM 表单'); return None
            time.sleep(3)

            # 抓 getImageVerifyCode 响应
            data = None
            end = time.time() + 6
            while time.time() < end:
                p = tab.listen.wait(timeout=2, count=1)
                if not p: continue
                try:
                    if 'getImageVerifyCode' in p.request.url:
                        data = p.response.body; break
                except Exception:
                    pass
            if not data or not isinstance(data, dict):
                continue
            d = data.get('data') or {}
            shade_b64 = d.get('shadeImage')
            cut_b64 = d.get('operationImage') or d.get('cutoutImage')
            if not shade_b64 or not cut_b64:
                continue
            shade = base64.b64decode(shade_b64)
            cutout = base64.b64decode(cut_b64)

            # ddddocr 定位缺口
            o = ddddocr.DdddOcr(det=False, ocr=False, show_ad=False)
            r = o.slide_match(cutout, shade, simple_target=True)
            target = r.get('target') if isinstance(r, dict) else None
            if not target or len(target) < 4:
                continue
            gap_x = int(target[0])
            logger.info(f'韵达缺口 x={gap_x} y={d.get("y")}')

            # 挂滑块按钮到 window（穿透 shadow DOM）
            ok = tab.run_js("""
            var r=null;function w(x){var a=x.querySelectorAll('*');for(var i=0;i<a.length;i++){
              var e=a[i];if(e.id==='tuoBtn'&&String(e.className).indexOf('tuoBtn')>=0){r=e;return}
              if(e.shadowRoot)w(e.shadowRoot)}}w(document);window.__ydbtn=r;return r?1:0;
            """)
            if not ok:
                continue
            rect = tab.run_js("""var r=window.__ydbtn.getBoundingClientRect();
                                 return {x:r.x,y:r.y,w:r.width,h:r.height};""")
            cx = int(rect['x'] + rect['w']/2)
            cy = int(rect['y'] + rect['h']/2)

            # CDP 鼠标事件拟人拖动（actions.move_to 不接受坐标，且元素在 shadow DOM）
            def _mouse(t, x, y):
                kw = dict(type=t, x=int(x), y=int(y), button='left', clickCount=1)
                if t == 'mouseMoved':
                    kw['buttons'] = 1
                tab._run_cdp('Input.dispatchMouseEvent', **kw)
            _mouse('mouseMoved', cx, cy)
            _mouse('mousePressed', cx, cy)
            time.sleep(0.15)
            steps = 55
            for i in range(1, steps + 1):
                q = i / steps
                ease = 1 - (1 - q) ** 2.2
                _mouse('mouseMoved', cx + gap_x * ease, cy + random.randint(-1, 1))
                time.sleep(random.uniform(0.01, 0.03))
            time.sleep(0.2)
            _mouse('mouseReleased', cx + gap_x, cy)

            # 抓发码响应
            body = None
            end = time.time() + 8
            while time.time() < end:
                p = tab.listen.wait(timeout=2, count=1)
                if not p: continue
                try:
                    if 'sendMessageValidImage' in p.request.url:
                        body = p.response.body; break
                except Exception:
                    pass
            try:
                tab.listen.stop()
            except Exception:
                pass
            if body is not None:
                s = str(body)
                logger.info(f'----韵达----：{s[:200]}')
                if "'code': 200" in s or '"code":200' in s or '"code": 200' in s or '已发送' in s:
                    return body
                logger.info('韵达失败：发码响应 ' + s[:150])
            # 失败：下一轮重载页面重试
        except Exception as ex:
            logger.info(f'韵达异常：{ex}')
            try:
                tab.listen.stop()
            except Exception:
                pass
    logger.info('韵达失败：滑块多次重试未成功'); return None


# ---------------------------------------------------------------- 120
def fila(tab, browser, phone, dry_run=True):
    """120 斐乐 FILA（原 j12）：原 `#user` + `#captcha-img` + `#submit_button` 图形码
    → `/fila/passport/regCheck1`；现点注册弹**极验 4 代**滑块
   （`geetest_slider_*` + `static.geetest.com/v4`），图形码节点已下线。极验 4 代轨迹加密，
    按约定不硬攻。"""
    tab.get('https://www.fila.com.cn/fila/passport/reg', timeout=35)
    time.sleep(3)
    tel = _find(tab, '#user', timeout=5)
    ag = _find(tab, '#agree-check', timeout=5)
    if ag:
        _js(ag)
    if dry_run:
        logger.info('斐乐 dry-run 通过'); return None
    if not tel:
        logger.info('斐乐失败：未找到手机号输入框'); return None
    _fill(tel, phone)
    btn = _find(tab, '#submit_button', timeout=4)
    tab.listen.start()
    if btn:
        try:
            btn.click()
        except Exception:
            _js(btn)
    body = _wait_pkt(tab, '斐乐', ['regCheck1', 'sms', 'send'], timeout=12)
    try:
        tab.listen.stop()
    except Exception:
        pass
    if body is None:
        logger.info('斐乐失败：点注册弹极验 4 代滑块（geetest v4），按约定不硬攻')
    return body
