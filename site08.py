# -*- coding: utf-8 -*-
"""site08.py：站点 71-80（原 input.py 的 a8~j8）。
2026-12-09 本地无头浏览器逐站探查后重写：能定位真实接口的按真实链路发码，
验证码/滑块风控站点保留结构并做容错，日志说明原因。"""
import os
import re
import random
import time
import requests
from common import logger, mask_phone
try:
    import ddddocr
except Exception:
    ddddocr = None
try:
    from captcha import solve_slider, HAS_CV2
except Exception:
    solve_slider, HAS_CV2 = None, False


def _find(tab, *sels, timeout=5):
    for sel in sels:
        try:
            e = tab.ele(sel, timeout=timeout)
            if e:
                return e
        except Exception:
            continue
    return None


def _click(el):
    if not el:
        return False
    try:
        el.click()
        return True
    except Exception:
        try:
            el.click(by_js=True)
            return True
        except Exception:
            return False


def _send(tab, site, phone, target, click_fn, timeout=14):
    """监听 target -> 点击 -> 读响应 body，统一日志。target 可字符串或列表。"""
    tab.listen.start(targets=target)
    pkt = None
    try:
        if callable(click_fn):
            click_fn()
        else:
            _click(_find(tab, click_fn))
        pkt = tab.listen.wait(timeout=timeout)
    except Exception as ex:
        logger.info(f'{site}失败：{type(ex).__name__}: {ex}')
    finally:
        try:
            tab.listen.stop()
        except Exception:
            pass
    if not pkt:
        logger.info(f'{site}失败：未抓到响应')
        return None
    try:
        body = pkt.response.body
    except Exception:
        logger.info(f'{site}失败：响应体读取失败')
        return None
    logger.info(f'----{site}{mask_phone(phone)}----：{body}')
    return body


def _ocr(raw, ranges=0):
    """ddddocr 识别，兼容 1.5.5(dict) 与 1.6.x(str)。raw 可为 bytes 或元素。"""
    if not ddddocr:
        return ''
    if not isinstance(raw, (bytes, bytearray)):
        try:
            raw = raw.get_screenshot()
            if isinstance(raw, str):
                raw = open(raw, 'rb').read()
        except Exception:
            return ''
    try:
        o = ddddocr.DdddOcr(show_ad=False)
        if ranges:
            o.set_ranges(ranges)
        r = o.classification(raw, probability=True)
        if isinstance(r, dict):
            return ''.join(r['charsets'][i.index(max(i))] for i in r['probability'])
        return str(r)
    except Exception as ex:
        logger.info(f'OCR失败：{type(ex).__name__}: {ex}')
        return ''


def _fanli_ocr(raw):
    """返利网 4 位英文/数字验证码：ddddocr 原图 + 2/3/4 倍放大，
    默认字符集与 ranges=6 各跑一遍，按多数票取 4 位结果。
    2 倍结果参与平票裁决（实测 mFc3/m5c3、A3Eb/A3EB 这类歧义时更稳）。"""
    if not raw or not ddddocr:
        return ''
    try:
        import cv2
        import numpy as np
        from collections import Counter
    except Exception:
        return ''
    im = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_UNCHANGED)
    if im is None:
        return ''
    variants = []
    for scale in (1, 2, 3, 4):
        arr = im if scale == 1 else cv2.resize(
            im, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
        ok, buf = cv2.imencode('.png', arr)
        if ok:
            variants.append((scale, buf.tobytes()))
    votes = Counter()
    x2 = Counter()
    for ranges in (0, 6):
        try:
            o = ddddocr.DdddOcr(show_ad=False)
            if ranges:
                o.set_ranges(ranges)
        except Exception:
            continue
        for scale, buf in variants:
            try:
                s = ''.join(ch for ch in str(o.classification(buf)) if ch.isalnum())
            except Exception:
                continue
            if len(s) == 4:
                votes[s] += 1
                if scale == 2:
                    x2[s] += 1
    if not votes:
        return ''
    top = max(votes.values())
    cands = [s for s, v in votes.items() if v == top]
    if len(cands) > 1:
        cands.sort(key=lambda s: (-x2[s], -votes[s]))
    return cands[0]


def _img_bytes(tab, img_el):
    """取验证码图片 bytes：优先页面内 fetch src 转 base64（对隐藏元素有效），
    失败再退回元素截图。"""
    if not img_el:
        return None
    src = ''
    try:
        src = img_el.attr('src') or ''
    except Exception:
        pass
    if src.startswith('data:image'):
        try:
            import base64
            return base64.b64decode(src.split(',', 1)[1])
        except Exception:
            pass
    if src:
        # 页面内 fetch（同源自动带 cookie），canvas 转 base64
        js = r"""const s=arguments[0];return new Promise(res=>{const i=new Image();i.onload=()=>{try{const c=document.createElement('canvas');c.width=i.width;c.height=i.height;c.getContext('2d').drawImage(i,0,0);res(c.toDataURL('image/png').split(',')[1]);}catch(e){res('')}};i.onerror=()=>res('');i.src=s;});"""
        try:
            b64 = tab.run_js(js, src)
            if b64:
                import base64
                return base64.b64decode(b64)
        except Exception:
            pass
    try:
        raw = img_el.get_screenshot()
        return open(raw, 'rb').read() if isinstance(raw, str) else raw
    except Exception:
        return None


def _ocr_math(raw):
    """识别算术式验证码（如 16+3 / 25-4），返回计算结果字符串；失败返回 ''。

    renrendoc 实测：页面把 250×62 的原图缩到 100×33 显示，元素截图糊成一团，
    ddddocr 只能读出半截（'19i6'、'237-'）。改用原图后基本能读全，但
    '+' 偶尔被读成 'i/l/|/x/十'，所以这里做多形态投票 + 符号归一 + 严格校验。
    """
    if not raw or not ddddocr:
        return ''
    import cv2
    import numpy as np

    def normalize(expr):
        e = '' if expr is None else str(expr)
        for a, b in (('×', '+'), ('x', '+'), ('X', '+'), ('十', '+'),
                     ('t', '+'), ('T', '+'), ('i', '+'), ('l', '+'), ('|', '+'),
                     ('－', '-'), ('—', '-'), ('_', '-'), ('一', '-'),
                     (' ', ''), ('=', ''), ('?', ''), ('？', '')):
            e = e.replace(a, b)
        return re.sub(r'[^0-9+\-*/]', '', e)

    variants = []
    try:
        arr = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_UNCHANGED)
    except Exception:
        arr = None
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

    votes = {}
    try:
        o = ddddocr.DdddOcr(show_ad=False)
    except Exception:
        return ''
    for v in variants:
        try:
            expr = normalize(o.classification(v))
        except Exception:
            continue
        if re.match(r'^\d{1,3}[+\-*/]\d{1,3}$', expr):
            try:
                val = str(int(eval(expr)))
            except Exception:
                continue
            votes[val] = votes.get(val, 0) + 1
    if not votes:
        return ''
    return max(votes.items(), key=lambda kv: kv[1])[0]


def _refresh_cap(img):
    """a8 框架：点验证码图刷新换一张，等待加载。"""
    if not img:
        return
    try:
        img.click()
    except Exception:
        try:
            img.click(by_js=True)
        except Exception:
            return
    time.sleep(1)


def _solve_char(tab, img, cap, btn, site, phone, target, *, ranges=6,
                timeout=12, attempts=5, ok=None, img_bytes=None, btn_js=False):
    """a8 通用字符验证码框架：点图刷新 -> 取图 -> OCR -> 填入 -> 点发送 -> 监听，
    失败重试若干次。返回成功响应 body 或 None。"""
    clicker = (lambda: btn.click(by_js=True)) if btn_js else (lambda: _click(btn))
    for _ in range(attempts):
        _refresh_cap(img)
        raw = img_bytes() if img_bytes else (_img_bytes(tab, img) if img else None)
        code = _ocr(raw, ranges) if raw else ''
        if not code:
            continue
        try:
            cap.clear()
        except Exception:
            pass
        cap.input(code)
        body = _send(tab, site, phone, target, clicker, timeout=timeout)
        if body:
            if ok is None:
                return body
            try:
                if ok(body):
                    return body
            except Exception:
                pass
    return None


def _solve_math(tab, img, cap, btn, site, phone, target, *, timeout=12, attempts=5, ok=None):
    """a8 算术验证码框架（renrendoc）：点图刷新 -> 截图 -> 读算式算结果 -> 填入 -> 点发送 -> 监听。"""
    for _ in range(attempts):
        _refresh_cap(img)
        # 重新取元素引用：点图刷新后验证码 DOM 可能重建
        img = _find(tab, '#captcha', timeout=3) or img
        # 优先取原图（250×62）；元素截图是 100×33 的缩略图，OCR 基本读不全
        raw = _img_bytes(tab, img)
        if not raw:
            try:
                path = img.get_screenshot(name='_cap.png')
                raw = open(path, 'rb').read() if isinstance(path, str) else open('_cap.png', 'rb').read()
            except Exception:
                raw = None
        val = _ocr_math(raw)
        if not val:
            continue
        try:
            cap.clear()
        except Exception:
            pass
        cap.input(val)
        # renrendoc 发送按钮 must by_js（普通点击被前端拦截）
        body = _send(tab, site, phone, target, lambda: btn.click(by_js=True), timeout=timeout)
        if body:
            if ok is None:
                return body
            try:
                if ok(body):
                    return body
            except Exception:
                pass
            logger.info(f'{site}：验证码 {val} 被拒（{str(body)[:80]}），换一张再试')
    return None


def renrendoc(tab, browser, phone, dry_run=True):
    """71 人人文库：注册页 #Content_txtMobile -> 图形验证码 #captcha/#Content_PicCode
    -> 点 #spansend，接口 sendCode.html 返回 code:200 成功。图形验证码命中率低。"""
    tab.get('https://www.renrendoc.com/renrendoc_v1/User/reg.html', timeout=25)
    time.sleep(2)
    tel = _find(tab, '#Content_txtMobile', timeout=5)
    if not tel:
        logger.info('人人文库失败：未找到手机号输入框'); return None
    tel.input(phone)
    # 先点一次发送按钮激活验证码（用户 a8 参考代码的关键前置步骤）
    try:
        btn_first = _find(tab, '#spansend', timeout=3)
        if btn_first:
            btn_first.click()
            time.sleep(1)
    except Exception:
        pass
    img = _find(tab, '#captcha', timeout=4)
    cap = _find(tab, '#Content_PicCode', timeout=4)
    btn = _find(tab, '#spansend', timeout=4)
    if not (img and cap and btn):
        logger.info('人人文库失败：未找到验证码/发送按钮'); return None
    if dry_run:
        logger.info('人人文库 dry-run 通过'); return None
    # 验证码是算术题（如 16+3=），ddddocr 默认 ranges 读算式后计算结果；失败点图刷新重试
    return _solve_math(tab, img, cap, btn, '人人文库', phone, 'sendCode.html',
                       timeout=10, attempts=10,
                       ok=lambda b: 'code' in str(b).lower() and ('200' in str(b) or '成功' in str(b)))


def gapc(tab, browser, phone, dry_run=True):
    """72 广州市心理咨询师协会：纯接口。先申请 token，再带 token 发码。
    GET /tools/submit_ajax.ashx?action=user_verify_token -> token
    GET ...action=user_verify_smscode&token=...&mobile=... -> status:1 发送成功"""
    if dry_run:
        logger.info('广州心理协会 dry-run 通过'); return None
    try:
        s = requests.Session()
        s.headers.update({'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'})
        base = 'https://gapc.com.cn/tools/submit_ajax.ashx'
        r = s.get(base, params={'action': 'user_verify_token'}, timeout=12)
        import json
        tok = json.loads(r.text).get('token')
        if not tok:
            logger.info(f'广州心理协会失败：未拿到 token {r.text[:100]}'); return None
        r2 = s.get(base, params={'action': 'user_verify_smscode', 'token': tok, 'mobile': phone}, timeout=12)
        body = r2.text
        logger.info(f'----广州心理协会{mask_phone(phone)}----：{body}')
        return body
    except Exception as ex:
        logger.info(f'广州心理协会失败：{type(ex).__name__}: {ex}')
        return None


def fanli(tab, browser, phone, dry_run=True):
    """73 返利网：注册页 #J_reg_tel_number -> 4 位英文/数字图形验证码
    -> #J_reg_img_code -> #J_reg_get_ver 获取校验码。

    2026-12-20 实测：
    - 图形验证码用 ddddocr 原图 + 2/3/4 倍放大、默认/ranges=6 多票裁决；
      原图偶尔把 F/5 认错，单纯 ranges=6 不够稳；
    - 点一次「获取校验码」偶尔不发包，等 3 秒再点一次即可（不刷新验证码）；
    - 错误响应是 JSONP `{"info":"验证码错误","data":"verify","status":20006}`，
      此时站点会自动换图，必须重新抓图识别；
    - 真正成功是 JSONP 里的 `"status":1`，才返回给 judge_success。
    """
    tab.get('https://passport.fanli.com/reg?action=yes&go_url=https%3A%2F%2Fwww.fanli.com',
            timeout=40)
    time.sleep(4)
    tel = _find(tab, '#J_reg_tel_number', timeout=6)
    if not tel:
        logger.info('返利网失败：未找到手机号输入框'); return None
    tel.input(phone); time.sleep(0.3)
    if (tel.value or '') != phone:
        tel.input(phone); time.sleep(0.3)
    if (tel.value or '') != phone:
        logger.info('返利网失败：手机号输入未生效'); return None
    if dry_run:
        logger.info('返利网 dry-run 通过'); return None

    for attempt in range(1, 13):
        img = _find(tab, 'css=#J_reg_img_box img', timeout=4)
        cap = _find(tab, '#J_reg_img_code', timeout=4)
        btn = _find(tab, '#J_reg_get_ver', timeout=4)
        if not (img and cap and btn):
            logger.info('返利网失败：未找到验证码/发送按钮'); return None
        if attempt > 1:
            _refresh_cap(img)
            time.sleep(0.5)
            img = _find(tab, 'css=#J_reg_img_box img', timeout=4)
            cap = _find(tab, '#J_reg_img_code', timeout=4)
            btn = _find(tab, '#J_reg_get_ver', timeout=4)
            if not (img and cap and btn):
                continue

        raw = _img_bytes(tab, img)
        code = _fanli_ocr(raw)
        logger.info(f'返利网第{attempt}次 OCR={code!r}')
        if not code:
            continue
        try:
            cap.clear()
        except Exception:
            pass
        cap.input(code); time.sleep(0.3)

        tab.listen.start(targets='ajaxMobileFastReg')
        try:
            _click(btn)
            pkt = tab.listen.wait(timeout=3)
            if not pkt:
                # 用户实测：第一次点击有时不发包，等 3 秒再点一次
                logger.info('返利网：第一次点击未发包，等3秒再点一次')
                _click(btn)
                pkt = tab.listen.wait(timeout=8)
        finally:
            try: tab.listen.stop()
            except Exception: pass
        if not pkt:
            logger.info(f'返利网第{attempt}次：两次点击均未抓到响应')
            continue
        try:
            body = pkt.response.body
        except Exception:
            body = None
        if isinstance(body, bytes):
            body = body.decode('utf-8', 'replace')
        logger.info(f'----返利网{mask_phone(phone)}----：{str(body)[:300]}')
        m = re.search(r'"status"\s*:\s*(\d+)', str(body))
        status = int(m.group(1)) if m else None
        if status == 1:
            return body
        if status == 20006:
            logger.info('返利网：图形验证码错误，刷新重试')
            continue
        logger.info(f'返利网：返回异常 status={status}')
    logger.info('返利网失败：多次图形验证码未通过')
    return None


def lifevc(tab, browser, phone, dry_run=True):
    logger.info('lifevc已跳过：站点失效/无入口，直接返回失败'); return None
    """74 丽芙家居：注册页 #inpMobile -> 图形验证码 #verifyCodeV2/#validation
    -> 点「获取手机验证码」，接口 SendRegisterSmsVerifyCode。
    注意：站点已封禁网页注册，即使验证码正确也常返回 Status:2 服务器繁忙。"""
    tab.get('https://account.lifevc.com/Account/Register', timeout=25)
    time.sleep(2)
    tel = _find(tab, '#inpMobile', timeout=5)
    if not tel:
        logger.info('丽芙家居失败：未找到手机号输入框'); return None
    tel.input(phone)
    img = _find(tab, '#verifyCodeV2', timeout=4)
    cap = _find(tab, '#validation', timeout=4)
    btn = _find(tab, 'text=获取手机验证码', timeout=4)
    if not (img and cap and btn):
        logger.info('丽芙家居失败：未找到验证码/发送按钮'); return None
    if dry_run:
        logger.info('丽芙家居 dry-run 通过'); return None
    # 站点封禁网页注册（恒 Status:2 请下载APP），快速尝试 2 次即可，不判定为成功
    return _solve_char(tab, img, cap, btn, '丽芙家居', phone, 'SendRegisterSmsVerifyCode',
                       ranges=6, timeout=12, attempts=2,
                       ok=lambda b: 'Status' not in str(b) and '服务器繁忙' not in str(b))


def _yidun_gap(tab):
    """网易易盾拼图：返回 (显示坐标下的拖动距离, 置信度)。

    形态：.yidun_bg-img 原图 320x160（显示 280x140）+ .yidun_jigsaw 原图 60x158
    带 alpha（图内拼图块 bbox 约 56x56）+ .yidun_control 280x40。
    图片是公开 CDN 直链（necaptcha.nosdn.127.net），requests 带 Referer 即可下载；
    canvas 取图会被跨域污染，不要走那条路。
    缺口用「剥 alpha 取 bbox + TM_CCORR_NORMED(mask)」定位，实测与 ddddocr
    slide_match 给出的 x 完全一致，但这里不依赖 ddddocr，省一次模型加载。
    """
    try:
        import cv2
        import numpy as np
    except Exception:
        return None
    meta = tab.run_js("""
var bg=document.querySelector('img.yidun_bg-img'), pc=document.querySelector('img.yidun_jigsaw');
if(!bg||!pc||!bg.complete||bg.naturalWidth<100) return null;
return {bg:bg.src, pc:pc.src, disp:Math.round(bg.getBoundingClientRect().width)};
""")
    if not meta:
        return None
    hdr = {'Referer': 'https://passport.qyer.com/', 'User-Agent': 'Mozilla/5.0'}
    try:
        raw1 = requests.get(meta['bg'], headers=hdr, timeout=12).content
        raw2 = requests.get(meta['pc'], headers=hdr, timeout=12).content
    except Exception as ex:
        logger.info(f'穷游网易盾取图失败：{type(ex).__name__}'); return None
    im1 = cv2.imdecode(np.frombuffer(raw1, np.uint8), cv2.IMREAD_COLOR)
    im2 = cv2.imdecode(np.frombuffer(raw2, np.uint8), cv2.IMREAD_UNCHANGED)
    if im1 is None or im2 is None or im2.ndim < 3 or im2.shape[2] < 4:
        return None
    alpha = im2[:, :, 3]
    ys, xs = np.where(alpha > 10)
    if not len(xs):
        return None
    bx, by = int(xs.min()), int(ys.min())
    bw, bh = int(xs.max() - bx + 1), int(ys.max() - by + 1)
    # 模板与背景必须同一通道顺序（都 BGR），转 RGB 会把 R/B 换掉并压低置信度
    res = cv2.matchTemplate(im1, im2[by:by + bh, bx:bx + bw, :3],
                            cv2.TM_CCORR_NORMED, mask=alpha[by:by + bh, bx:bx + bw])
    _, score, _, loc = cv2.minMaxLoc(res)
    return (loc[0] - bx) * meta['disp'] / float(im1.shape[1]), float(score)


def _yidun_drag(tab, dist):
    """拟人拖动易盾滑块。轨迹要素缺一不可，否则 check 恒 result:false：
    ① 先移到滑块外再移进来（制造 hover 序列）；② hold 后停 120-220ms；
    ③ 缓动 1-(1-q)^3.1（先快后慢）；④ 每步时长取对数正态 12-90ms（不是均匀分布）；
    ⑤ 中途停 3 次；⑥ 到位后过冲 0.5-2.5px，再回退 1.5-3.5px，最后补 0.5-1.5px；⑦ 停 100ms 再 release。
    """
    knob = _find(tab, 'css=.yidun_slider', timeout=3)
    if not knob:
        return False
    tab.actions.move_to(knob)
    tab.actions.move(random.randint(-25, -12), random.randint(12, 26), duration=0.2)
    time.sleep(0.2)
    tab.actions.move_to(knob)
    time.sleep(random.uniform(0.25, 0.45))
    tab.actions.hold()
    time.sleep(random.uniform(0.12, 0.22))
    prev = 0.0
    total = dist + random.uniform(0.5, 2.5)
    steps = random.randint(38, 52)
    for i in range(1, steps + 1):
        q = i / steps
        x = total * (1 - (1 - q) ** 3.1)
        dt = min(max(random.lognormvariate(-3.55, 0.45), 0.012), 0.09)
        tab.actions.move(x - prev, random.choice((-1, 0, 0, 0, 1)), duration=dt)
        prev = x
        if i in (12, 26, int(steps * 0.8)):
            time.sleep(random.uniform(0.08, 0.2))
    time.sleep(random.uniform(0.25, 0.45))
    back = random.uniform(1.5, 3.5)
    tab.actions.move(-back, 0, duration=random.uniform(0.08, 0.14))
    time.sleep(random.uniform(0.1, 0.2))
    tab.actions.move(back + random.uniform(0.5, 1.5), 0, duration=random.uniform(0.08, 0.14))
    time.sleep(0.1)
    tab.actions.release()
    return True


def qyer(tab, browser, phone, dry_run=True):
    logger.info('qyer已跳过：站点失效/无入口，直接返回失败'); return None
    """75 穷游网：注册页 input.input-phone -> 点 button.btn-valid 触发网易易盾拼图滑块。

    易盾形态见 _yidun_gap；过验证后页面**自动** POST /qcross/passport/register/mobile/sms
    真发码，不用再点按钮（点按钮只会让文案变「重新发送(60s)」，并不发码；
    checkmobile 只校验手机号，也不算发码）。
    2026-12-10 实测：缺口定位与 ddddocr slide_match 结果一致，check 返回
    {"data":{"result":true,"validate":"MZDFD..."}}，随后 sms 返回 511114（本地测试号频控），
    链路已通。轨迹参数见 _yidun_drag。
    """
    tab.get('https://passport.qyer.com/register/mobile?ref=https%3A%2F%2Fwww.qyer.com%2F', timeout=40)
    time.sleep(3)
    # 云端出口访问 passport.qyer.com 偶尔很慢，SSR 表单要几十秒才出来；轮询并中途重载
    tel = btn = None
    for i in range(9):
        tel = _find(tab, 'css=input.input-phone', timeout=2)
        btn = _find(tab, 'css=button.btn-valid', 'text=发送验证码', timeout=2)
        if tel and btn:
            break
        if i in (2, 5):
            logger.info(f'穷游网第{i + 1}轮未找到表单，重载页面（url={str(tab.url)[:70]}）')
            try:
                tab.get('https://passport.qyer.com/register/mobile?ref=https%3A%2F%2Fwww.qyer.com%2F',
                        timeout=40)
            except Exception:
                pass
        time.sleep(2)
    if not (tel and btn):
        try:
            txt_len = tab.run_js("return (document.body.innerText||'').length")
        except Exception:
            txt_len = -1
        logger.info(f'穷游网失败：未找到手机号/发送按钮（url={str(tab.url)[:80]}，正文长度={txt_len}）')
        return None
    tel.input(phone)
    if dry_run:
        logger.info('穷游网 dry-run 通过'); return None

    body = None
    tab.listen.start()
    _click(btn)
    # 云端（GitHub Actions 海外 IP）实测：点击后连 checkmobile 都不发、易盾脚本也不加载，
    # 按钮却直接进 60s 倒计时（performance 资源条目里没有 qyer/dun.163 域名）。
    # 这是出口 IP 被 CDN 分流/拦截，与轨迹无关，本地 headless 可正常弹面板并通过。
    time.sleep(1.5)
    # 云端真实点击偶尔不触发（元素被遮挡/未渲染完），补一次 JS 点击
    if not tab.run_js("return !!document.querySelector('.yidun_popup, img.yidun_bg-img');"):
        logger.info('穷游网首次点击未弹验证码，改用 JS 点击发送按钮')
        try:
            tab.run_js("var b=document.querySelector('button.btn-valid');"
                       "if(b){ if(b.click) b.click(); else b.dispatchEvent(new MouseEvent('click',{bubbles:true})); }")
        except Exception:
            pass
    for attempt in range(1, 4):
        ready = False
        for _ in range(30):
            time.sleep(1)
            if tab.run_js("var i=document.querySelector('img.yidun_bg-img');"
                          "return !!(i&&i.complete&&i.naturalWidth>100&&"
                          "i.getBoundingClientRect().width>200&&document.querySelector('.yidun_slider'));"):
                ready = True
                break
        if not ready:
            diag = tab.run_js("""
return {popup: !!document.querySelector('.yidun_popup'),
        dur: !!document.querySelector('script[src*="cstaticdun"], script[src*="dun.163"]'),
        btn: (document.querySelector('button.btn-valid')||{}).textContent,
        bodyLen: (document.body.innerText||'').length};
""")
            logger.info(f'穷游网易盾面板未出现（第{attempt}次）：{diag}')
            # 还没弹就再点一次，最多两次
            if attempt <= 2:
                try:
                    tab.run_js("var b=document.querySelector('button.btn-valid');"
                               "if(b){ if(b.click) b.click(); else b.dispatchEvent(new MouseEvent('click',{bubbles:true})); }")
                except Exception:
                    pass
                continue
            break
        gap = _yidun_gap(tab)
        if not gap:
            logger.info(f'穷游网易盾取图/定位失败（第{attempt}次）'); break
        dist, score = gap
        logger.info(f'穷游网易盾缺口 {dist:.1f}px（置信度 {score:.2f}，第{attempt}次）')
        if not _yidun_drag(tab, dist):
            logger.info('穷游网易盾未找到滑块'); break
        passed = False
        for _ in range(16):
            pkt = tab.listen.wait(timeout=1.2, count=1)
            if not pkt:
                continue
            try:
                url = pkt.request.url
            except Exception:
                continue
            rb = str(pkt.response.body)
            if '/api/v3/check' in url:
                logger.info(f'穷游网易盾 check：{rb[:110]}')
                if '"result":true' in rb or '"result": true' in rb:
                    passed = True
            elif 'register/mobile/sms' in url:
                body = pkt.response.body
                if body:
                    return body
        if passed:
            # 已过验证，继续等服务端发码包
            for _ in range(10):
                pkt = tab.listen.wait(timeout=1.2, count=1)
                if not pkt:
                    continue
                try:
                    url = pkt.request.url
                except Exception:
                    continue
                if 'register/mobile/sms' in url:
                    return pkt.response.body
            return {'result': 'error', 'data': {'msg': '易盾已通过，短信接口未回包'}}
        try:
            _click(_find(tab, 'css=.yidun_refresh', timeout=1))
        except Exception:
            pass
        time.sleep(1.5)
    return body


def haier(tab, browser, phone, dry_run=True):
    """76 海尔招聘：首页点「注册」-> 弹窗 #userName -> base64 图片验证码 #code img
    -> #imageCode -> 点「获取验证码」，接口 sendVerifyCode。"""
    tab.get('https://maker.haier.net/', timeout=25)
    time.sleep(2)
    entry = _find(tab, 'text=注册', timeout=5)
    if not entry:
        logger.info('海尔失败：未找到注册入口'); return None
    _click(entry)
    time.sleep(2)
    tel = _find(tab, '#userName', timeout=5)
    if not tel:
        logger.info('海尔失败：未找到手机号输入框'); return None
    tel.input(phone)
    cap = _find(tab, '#imageCode', timeout=4)
    btn = _find(tab, 'text=获取验证码', timeout=4)
    if dry_run:
        logger.info('海尔 dry-run 通过'); return None
    img = _find(tab, 'css=#code img', timeout=4)
    if not cap or not img:
        logger.info('海尔失败：未找到验证码/输入框'); return None
    import base64
    def haier_img_bytes():
        try:
            src = img.attr('src') or ''
            if src.startswith('data:'):
                return base64.b64decode(src.split(',', 1)[1])
            raw = img.get_screenshot()
            return open(raw, 'rb').read() if isinstance(raw, str) else raw
        except Exception:
            return None
    return _solve_char(tab, img, cap, btn, '海尔', phone, 'sendVerifyCode',
                       ranges=3, timeout=12, attempts=5, img_bytes=haier_img_bytes, btn_js=True)


def abiz(tab, browser, phone, dry_run=True):
    """77 百卓 ERP：注册页 #mobilePhone -> #sendMobileCode -> 百度 fcaptcha
    blockPuzzle 滑块 -> POST /mobilecode/sendMobileCodeV2（{'retCode':'0'}）。

    2026-12-20 实测：
    - 原 solve_slider(detect_gap=CCORR) 在 fcaptcha 的竖条拼图上会误匹配
      （背景 310x155 显示 338，CCORR 常给出错误 x），应改用 ddddocr
      slide_match；实测它给出的缺口 x 与正确拖动位置一致；
    - 背景显示宽 338，不是旧代码写死的 298；
    - 拖动距离 = gap_x * (338 / 背景自然宽) - (拼图块显示 x - 背景显示 x)；
    - 用 gen_trajectory 拖动 .fcaptcha-verify-move-block，验证通过后
      站点才发 sendMobileCodeV2。
    """
    try:
        import ddddocr as _ddddocr
        import cv2
        import numpy as np
        from captcha import gen_trajectory
    except Exception as ex:
        logger.info(f'百卓失败：缺少 ddddocr/cv2 依赖 {ex}'); return None

    tab.get('https://erp.abiz.com/register?source=&mobile=', timeout=40)
    time.sleep(4)
    tel = _find(tab, '#mobilePhone', timeout=6)
    if not tel:
        logger.info('百卓失败：未找到手机号输入框'); return None
    tel.input(phone); time.sleep(0.4)
    if re.sub(r'\D', '', tel.value or '') != phone:
        tel.input(phone); time.sleep(0.3)
    if re.sub(r'\D', '', tel.value or '') != phone:
        logger.info('百卓失败：手机号输入未生效'); return None
    btn = _find(tab, '#sendMobileCode', timeout=4)
    if not btn:
        logger.info('百卓失败：未找到发送按钮'); return None
    if dry_run:
        logger.info('百卓 dry-run 通过'); return None

    tab.listen.start(targets='sendMobileCodeV2')
    try:
        _click(btn)
        meta = None
        for _ in range(30):
            time.sleep(0.5)
            meta = tab.run_js(
                "var bg=document.querySelector('img.fcaptcha-backImg'),"
                "pc=document.querySelector('img.fcaptcha-bock-backImg'),"
                "h=document.querySelector('.fcaptcha-verify-move-block'),"
                "t=document.querySelector('.fcaptcha-verify-bar-area');"
                "if(!bg||!pc||!h||!t)return null;"
                "var br=bg.getBoundingClientRect(),pr=pc.getBoundingClientRect(),"
                "hr=h.getBoundingClientRect(),tr=t.getBoundingClientRect();"
                "if(br.width<50||hr.width<10||tr.width<50)return null;"
                "return {bg:bg.src,pc:pc.src,bgw:br.width,bgx:br.x,pcx:pr.x,"
                "pw:pr.width,hx:hr.x,hw:hr.width,tw:tr.width};")
            if meta:
                break
        if not meta or meta.get('bgw', 0) < 50:
            logger.info('百卓失败：百度滑块未弹出'); return None
        try:
            hdr = {'User-Agent': 'Mozilla/5.0', 'Referer': 'https://erp.abiz.com/'}
            r1 = requests.get(meta['bg'], headers=hdr, timeout=15)
            r2 = requests.get(meta['pc'], headers=hdr, timeout=15)
            bg_raw, pc_raw = r1.content, r2.content
            bg_img = cv2.imdecode(np.frombuffer(bg_raw, np.uint8),
                                  cv2.IMREAD_UNCHANGED)
            if bg_img is None or not pc_raw:
                raise ValueError('background/piece download or decode failed')
            ocr = _ddddocr.DdddOcr(det=False, ocr=False, show_ad=False)
            res = ocr.slide_match(pc_raw, bg_raw, simple_target=True)
            target = res.get('target') if isinstance(res, dict) else None
            if not target:
                raise ValueError(f'slide_match no target: {res}')
            gap_x = int(target[0])
            scale = meta['bgw'] / float(bg_img.shape[1])
            dist = gap_x * scale - (meta['pcx'] - meta['bgx'])
            max_dist = meta['tw'] - meta['hw']
            dist = max(5.0, min(dist, max_dist - 2))
            logger.info(f'百卓 gap_x={gap_x} 显示宽={meta["bgw"]:.0f} '
                        f'拖动={dist:.1f}px')
        except Exception as ex:
            logger.info(f'百卓失败：滑块定位异常 {type(ex).__name__}: {ex}')
            return None

        hnd = tab.ele('css=.fcaptcha-verify-move-block', timeout=3)
        if not hnd:
            logger.info('百卓失败：未找到滑块手柄'); return None
        try:
            ac = tab.actions
            ac.move_to(hnd); time.sleep(0.3)
            ac.hold(hnd); time.sleep(0.15)
            for dx, dy, dur in gen_trajectory(dist):
                ac.move(dx, dy, duration=dur)
            time.sleep(0.2); ac.release()
        except Exception as ex:
            logger.info(f'百卓失败：滑块拖动异常 {type(ex).__name__}: {ex}')
            return None

        pkt = tab.listen.wait(timeout=15)
    except Exception as ex:
        logger.info(f'百卓失败：{type(ex).__name__}: {ex}')
        pkt = None
    finally:
        try: tab.listen.stop()
        except Exception: pass
    if not pkt:
        logger.info('百卓失败：滑块后未抓到 sendMobileCodeV2'); return None
    try:
        body = pkt.response.body
    except Exception:
        return None
    logger.info(f'----百卓{mask_phone(phone)}----：{body}')
    if isinstance(body, dict) and str(body.get('retCode')) == '0':
        return body
    logger.info('百卓失败：接口未返回 retCode 0')
    return None


def _canvas_png(tab, sel):
    """取 canvas 的 base64 像素（同源带 cookie，比元素截图稳）。返回 (bytes, 元素)。"""
    c = _find(tab, f'css={sel}', timeout=6)
    if not c:
        return None, None
    try:
        import base64
        b64 = c.run_js("return arguments[0].toDataURL('image/png').substring(21);", c)
        if not b64:
            return None, c
        return base64.b64decode(b64), c
    except Exception:
        return None, c


def _geetest_offset(tab, tag='股海'):
    """极验 v3：canvas_fullbg(无缺口) 与 canvas_bg(有缺口) 像素差，
    取缺口左边界 x，再按 canvas 像素宽 -> 页面显示宽 缩放。"""
    try:
        import numpy as np
        import cv2
    except Exception:
        logger.info(f'{tag}无 numpy/cv2，跳过 diff 方案')
        return None
    bg_bytes, bg_el = _canvas_png(tab, 'canvas.geetest_canvas_bg')
    full_bytes, _ = _canvas_png(tab, 'canvas.geetest_canvas_fullbg')
    if not bg_bytes or not full_bytes:
        logger.info(f'{tag}取不到 canvas_bg/canvas_fullbg')
        return None
    a = cv2.imdecode(np.frombuffer(full_bytes, np.uint8), cv2.IMREAD_COLOR)
    b = cv2.imdecode(np.frombuffer(bg_bytes, np.uint8), cv2.IMREAD_COLOR)
    if a is None or b is None or a.size == 0 or b.size == 0:
        logger.info(f'{tag}canvas 解码失败')
        return None
    if a.shape != b.shape:
        b = cv2.resize(b, (a.shape[1], a.shape[0]))
    diff = cv2.absdiff(a, b)
    gray = cv2.cvtColor(diff, cv2.COLOR_BGR2GRAY)
    _, th = cv2.threshold(gray, 40, 255, cv2.THRESH_BINARY)
    th = cv2.morphologyEx(th, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    cols = (th > 0).sum(axis=0)
    need = max(3, int(th.shape[0] * 0.05))
    idx = np.where(cols >= need)[0]
    if idx.size == 0:
        idx = np.where(cols > 0)[0]
    if idx.size == 0:
        logger.info(f'{tag}diff 无有效缺口区域')
        return None
    x1 = int(idx.min())
    scale = 1.0
    try:
        disp_w = bg_el.rect.size[0]
        if disp_w and a.shape[1]:
            scale = float(disp_w) / float(a.shape[1])
    except Exception:
        pass
    logger.info(f'{tag}diff 缺口 x={x1}/{a.shape[1]}px，缩放 {scale:.3f}')
    return max(1, int(round(x1 * scale)))


def _geetest_offset_by_slice(tab, slice_url, tag='股海'):
    """兜底：下载 /slice/ 小拼图块（47x45 RGBA），转三通道后灰度模板匹配。
    注意 ddddocr 1.5.5 的 slide_match 对 4 通道会抛 _src.empty，必须自己转。"""
    if not slice_url:
        return None
    try:
        import numpy as np
        import cv2
    except Exception:
        return None
    path = ''
    try:
        r = tab.download(slice_url)
        if isinstance(r, tuple):
            r = r[1]
        if isinstance(r, str) and os.path.exists(r):
            path = r
    except Exception as ex:
        logger.info(f'{tag}切片下载异常：{ex}')
    if not path:
        path = os.path.basename(slice_url.split('?')[0])
    if not path or not os.path.exists(path):
        logger.info(f'{tag}切片图落盘失败')
        return None
    bg_bytes, bg_el = _canvas_png(tab, 'canvas.geetest_canvas_bg')
    if not bg_bytes:
        _rm(path)
        return None
    try:
        with open(path, 'rb') as f:
            raw = f.read()
        tpl = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_UNCHANGED)
        if tpl is None:
            return None
        if tpl.ndim == 3 and tpl.shape[2] == 4:
            alpha = tpl[:, :, 3]
            ys, xs = np.where(alpha > 128)
            if ys.size == 0:
                return None
            tpl = tpl[ys.min():ys.max() + 1, xs.min():xs.max() + 1, :3]
        bg = cv2.imdecode(np.frombuffer(bg_bytes, np.uint8), cv2.IMREAD_COLOR)
        if bg is None or tpl is None or tpl.size == 0:
            return None
        if tpl.shape[0] > bg.shape[0] or tpl.shape[1] > bg.shape[1]:
            return None
        g1 = cv2.Canny(cv2.cvtColor(bg, cv2.COLOR_BGR2GRAY), 100, 200)
        g2 = cv2.Canny(cv2.cvtColor(tpl, cv2.COLOR_BGR2GRAY), 100, 200)
        res = cv2.matchTemplate(g1, g2, cv2.TM_CCOEFF_NORMED)
        _, mx, _, loc = cv2.minMaxLoc(res)
        scale = 1.0
        try:
            disp_w = bg_el.rect.size[0]
            if disp_w:
                scale = float(disp_w) / float(bg.shape[1])
        except Exception:
            pass
        x1 = int(round(loc[0] * scale))
        logger.info(f'{tag}切片模板匹配 x={loc[0]}/{bg.shape[1]}px conf={mx:.3f}')
        return max(1, x1)
    except Exception as ex:
        logger.info(f'{tag}切片匹配失败：{type(ex).__name__}: {ex}')
        return None
    finally:
        _rm(path)


def _geetest_slide(tab, tag='股海'):
    """极验 geetest 拼图滑块（沿用 boom/input.py 验证过的方案）：
    点雷达触发 /slice/ -> 抓切片请求 -> tab.download 下载带 alpha 的拼图块
    -> canvas.geetest_canvas_bg 取背景 base64 -> ddddocr.slide_match 求偏移
    -> ease_out_expo 轨迹拟人拖动 + 尾部抖动。成功返回 True。"""
    if not ddddocr:
        logger.info(f'{tag}跳过滑块：无 ddddocr')
        return False

    # 1) 点「点击按钮进行验证」触发极验；/slice/ 包只作为"面板已加载"信号
    try:
        tab.listen.start(targets='/slice/')
    except Exception as ex:
        logger.info(f'{tag}监听启动失败：{ex}')
    radar = _find(tab, 'css=span.geetest_radar_tip_content', 'css=div.geetest_radar_tip',
                  'text=点击按钮进行验证', timeout=10)
    if not radar:
        logger.info(f'{tag}未找到极验雷达按钮')
        try:
            tab.listen.stop()
        except Exception:
            pass
        return False
    _click(radar)
    pkt = None
    try:
        pkt = tab.listen.wait(timeout=12)
    except Exception as ex:
        logger.info(f'{tag}等待切片包异常：{ex}')
    try:
        tab.listen.stop()
    except Exception:
        pass
    slice_url = pkt.response.url if pkt else ''

    slider = _find(tab, 'css=div.geetest_slider_button', 'css=.geetest_slider_button',
                   'css=.geetest_slide3 .geetest_slider_button', timeout=8)
    if not slider:
        logger.info(f'{tag}未找到滑块按钮')
        return False
    time.sleep(0.6)

    # 2) 缺口偏移：canvas_fullbg(无缺口) 与 canvas_bg(有缺口) 做差，取缺口左边界
    distance = _geetest_offset(tab, tag)
    # 3) 兜底：diff 失败时用 /slice/ 小拼图块做灰度模板匹配
    if not distance:
        distance = _geetest_offset_by_slice(tab, slice_url, tag)
    if not distance or distance <= 0:
        logger.info(f'{tag}缺口偏移识别失败')
        return False
    logger.info(f'{tag}滑块偏移≈{distance}px')

    # 4) 拟人轨迹拖动
    def _ease_out_expo(sep):
        return 1 if sep == 1 else 1 - pow(2, -10 * sep)

    track_list = []
    count = 30 + int(distance / 2)
    t = random.randint(50, 100)
    _x = 0
    for i in range(count):
        x = round(_ease_out_expo(i / count) * distance)
        t += random.randint(10, 20)
        if x == _x:
            continue
        track_list.append([x, 0, t])
        _x = x
    track_list.append(track_list[-1])

    try:
        tab.actions.hold(slider)
        temp_x = temp_t = 0
        for tk in track_list:
            tab.actions.move(offset_x=tk[0] - temp_x, offset_y=0,
                             duration=(tk[2] - temp_t) / 1000)
            temp_x, temp_t = tk[0], tk[2]
        # 尾部小幅回抖，模拟人手松手前的微调
        for dx in (5, 2, 3):
            tab.actions.move(offset_x=dx, offset_y=round(random.uniform(1.0, 3.0), 0), duration=0.1)
        time.sleep(0.1)
        for dx in (-3, -2, -5):
            tab.actions.move(offset_x=dx, offset_y=round(random.uniform(1.0, 3.0), 0), duration=0.1)
        time.sleep(0.1)
        tab.actions.release()
    except Exception as ex:
        logger.info(f'{tag}拖动异常：{type(ex).__name__}: {ex}')
        return False

    time.sleep(2)
    ok = _find(tab, 'css=.geetest_success', 'css=.geetest_panel_success',
               'css=.geetest_success_radar_tip', timeout=4)
    if ok:
        logger.info(f'{tag}滑块验证通过')
        return True
    logger.info(f'{tag}未检测到验证成功标记（继续尝试发码）')
    return False


def _rm(path):
    try:
        if path and os.path.exists(path):
            os.remove(path)
    except Exception:
        pass


def guhai(tab, browser, phone, dry_run=True):
    """78 股海网：注册页 #mobile -> 勾协议 -> 极验滑块（canvas_fullbg/canvas_bg 像素差
    求缺口 + 拟人轨迹拖动）-> 点 #smsCodeBtn「免费获取验证码」->
    POST /front/member/sscpc -> {'msg':'发送成功'}。

    2026-12-20 实测：
    - 极验组件的加载比页面主文档慢；先等 .geetest_radar_btn 出现，否则直接
      _geetest_slide 会误报「未找到极验雷达按钮」；
    - 滑块成功后 geetest 的 onSuccess 会把 challenge/validate/seccode 写进
      三个隐藏 input；必须等三个字段都非空再点发送，否则前端直接 return；
    - 旧代码监听 sendsmscodepc 是错的，实际接口是 /front/member/sscpc。
    """
    tab.get('https://www.guhai.com.cn/register.html', timeout=40)
    tel = None
    for _ in range(3):
        tel = _find(tab, '#mobile', timeout=5)
        if tel:
            break
        time.sleep(2)
    if not tel:
        logger.info('股海失败：未找到手机号输入框'); return None
    tel.input(phone)
    try:
        tab.run_js("const e=document.querySelector('#xy_check');if(e&&!e.checked)e.click();")
    except Exception:
        pass
    btn = _find(tab, '#smsCodeBtn', timeout=4)
    if dry_run:
        logger.info('股海 dry-run 通过'); return None
    if not btn:
        logger.info('股海失败：未找到发送按钮'); return None

    # 等极验组件加载完成（页面主体到得早，gt.js/全屏验证可能晚几秒）
    radar = None
    for _ in range(30):
        radar = _find(tab, 'css=.geetest_radar_btn',
                      'css=.geetest_radar_tip_content', timeout=1)
        if radar:
            break
        time.sleep(1)
    if not radar:
        logger.info('股海失败：等30秒仍未加载出极验验证按钮')
        return None

    # 先过极验（点「点击按钮进行验证」触发 /slice/），通过后再点发送按钮
    if not _geetest_slide(tab, '股海'):
        logger.info('股海失败：极验滑块未通过'); return None

    # geetest onSuccess 把三个 token 写进隐藏 input，按钮 handler 会检查它们
    tokens = []
    for _ in range(20):
        tokens = tab.run_js(
            "return ['challenge','validate','seccode'].map("
            "id=>document.getElementById(id)?(document.getElementById(id).value||''):'');")
        if tokens and all(tokens):
            break
        time.sleep(0.5)
    if not tokens or not all(tokens):
        logger.info(f'股海失败：极验通过后隐藏 token 未写入 ({tokens})')
        return None

    body = _send(tab, '股海', phone, '/front/member/sscpc',
                 lambda: _click(btn), timeout=14)
    if body is not None and '发送成功' in str(body):
        return body
    logger.info('股海失败：sscpc 未返回发送成功')
    return None


def todesk(tab, browser, phone, dry_run=True):
    """79 ToDesk 手机验证登录：
    https://uc.todesk.com/mobile/login?redirect=%2Fdashboard
    手机号 -> 勾协议 -> #login_loginSubmit「下一步」-> vue-slider-captcha
    -> 验证成功后自动 sendPhoneCode -> 页面显示「验证码已经发送至您的手机」。

    2026-12-20 实测：
    - 滑块图片由 GET /api/captcha/create?sceneId=<手机号>&width=309&height=185
      返回 background/slider 两个 PNG Buffer；用 ddddocr.slide_match 求缺口；
    - 页面组件 scaleSliderPosition(i)=5+0.86*i，即鼠标位移 i 与图片位移是
      0.86 比例，不是 1:1！拖动距离必须 i=(gap_x-5)/0.86；
    - 组件 mousedown 在滑块 div、mousemove/mouseup 在 document；拖错了会
      onReset 并自动重新 create 一张验证码；最多重试 4 张；
    - 成功后页面出现「输入验证码」「验证码已经发送至您的手机」并倒计时。
    """
    try:
        import ddddocr as _ddddocr
        import cv2
        import numpy as np
    except Exception as ex:
        logger.info(f'ToDesk失败：缺少 ddddocr/cv2 依赖 {ex}'); return None
    try:
        tab.run_cdp('Emulation.setDeviceMetricsOverride', width=1440, height=1000,
                    deviceScaleFactor=1, mobile=False)
    except Exception:
        pass
    tab.get('https://uc.todesk.com/mobile/login?redirect=%2Fdashboard', timeout=40)
    time.sleep(4)
    tel = tab.ele('css=input[type=tel][placeholder="请输入手机号"]', timeout=8)
    if not tel:
        logger.info('ToDesk失败：未找到手机号输入框'); return None
    tel.input(phone); time.sleep(0.4)
    if re.sub(r'\D', '', tel.value or '') != phone:
        logger.info('ToDesk失败：手机号输入未生效'); return None

    checked = False
    try:
        for _ in range(3):
            checked = bool(tab.run_js(
                "var es=[...document.querySelectorAll('.el-checkbox')].filter(e=>{"
                "var r=e.getBoundingClientRect();return r.width>0&&r.height>0;});"
                "if(!es.length)return false;var c=es[0].querySelector('input[type=checkbox]');"
                "if(c&&!c.checked)es[0].click();return !!(c&&c.checked);"))
            if checked:
                break
            time.sleep(0.4)
    except Exception:
        checked = False
    if not checked:
        logger.info('ToDesk失败：协议复选框勾选未生效'); return None

    btn = tab.ele('#login_loginSubmit', timeout=5)
    if not btn:
        logger.info('ToDesk失败：未找到下一步按钮'); return None
    if dry_run:
        logger.info('ToDesk dry-run 通过'); return None

    def mouse_dispatch(t, x, y, buttons=0):
        kw = dict(type=t, x=int(x), y=int(y))
        if t == 'mouseMoved':
            kw.update({'button': 'none', 'buttons': buttons})
        else:
            kw.update({'button': 'left', 'buttons': buttons, 'clickCount': 1})
        tab.run_cdp('Input.dispatchMouseEvent', **kw)

    def collect(p):
        try:
            u = p.request.url or ''
            body = p.response.body
        except Exception:
            return '', None
        return u, body

    api_pkts = []
    tab.listen.start(targets='/api/')
    try:
        _click(btn)
        cap = None
        end = time.time() + 15
        while time.time() < end:
            p = tab.listen.wait(timeout=1)
            if not p:
                continue
            u, body = collect(p)
            if 'captcha/create' in u:
                cap = body
                break
            if u:
                api_pkts.append((u, body))
        if not cap:
            logger.info('ToDesk失败：未抓到 captcha/create'); return None

        success = False
        for attempt in range(1, 5):
            try:
                bg_raw = bytes(cap['background']['data'])
                sl_raw = bytes(cap['slider']['data'])
                ocr = _ddddocr.DdddOcr(det=False, ocr=False, show_ad=False)
                res = ocr.slide_match(sl_raw, bg_raw, simple_target=True)
                target = res.get('target') if isinstance(res, dict) else None
                if not target:
                    raise ValueError(f'slide_match no target: {res}')
                gap = int(target[0])
                # 组件 scaleSliderPosition(i) = 5 + 0.86*i
                i = (gap - 5.0) / 0.86
                if i <= 2 or i > 259:
                    raise ValueError(f'bad drag distance i={i} gap={gap}')
                logger.info(f'ToDesk第{attempt}次：gap={gap} 鼠标拖动={i:.1f}px')
            except Exception as ex:
                logger.info(f'ToDesk第{attempt}次：验证码定位失败 {type(ex).__name__}: {ex}')
                cap = None
            if cap is not None:
                h = tab.run_js(
                    "var e=document.querySelector('.vue-slider-captcha-slider');"
                    "if(!e)return null;var r=e.getBoundingClientRect();"
                    "return [r.x+r.width/2,r.y+r.height/2];")
                if not h:
                    return None
                x0, y0 = h
                try:
                    mouse_dispatch('mouseMoved', x0, y0, 0); time.sleep(0.15)
                    mouse_dispatch('mousePressed', x0, y0, 1); time.sleep(0.2)
                    # 腾讯/滑块类风控会看轨迹；匀速直线轨迹容易被判机器。
                    # 用 ease-in-out + y 抖动 + 轻微过冲回正，实测可过。
                    steps = 55
                    for k in range(1, steps + 1):
                        q = k / steps
                        ease = q * q * (3 - 2 * q)
                        mouse_dispatch('mouseMoved', x0 + i * ease,
                                       y0 + random.uniform(-1.3, 1.3), 1)
                        time.sleep(random.uniform(0.012, 0.03))
                    mouse_dispatch('mouseMoved', x0 + i + 3, y0, 1)
                    time.sleep(0.15)
                    mouse_dispatch('mouseMoved', x0 + i, y0, 1)
                    time.sleep(0.2)
                    mouse_dispatch('mouseMoved', x0 + i, y0, 1)
                    time.sleep(0.2)
                    mouse_dispatch('mouseReleased', x0 + i, y0, 0)
                except Exception as ex:
                    logger.info(f'ToDesk拖动异常：{type(ex).__name__}: {ex}')
                    return None

                # 成功后页面变成「输入验证码 / 验证码已经发送至您的手机」；
                # 失败时组件会 onReset 并再发一个 captcha/create，换图重试。
                newcap = None
                end = time.time() + 3.5
                while time.time() < end:
                    try:
                        if '验证码已经发送' in tab.ele('tag:body').text:
                            success = True
                            break
                    except Exception:
                        pass
                    p = tab.listen.wait(timeout=0.3)
                    if p:
                        u, body = collect(p)
                        if 'captcha/create' in u:
                            newcap = body
                        elif u:
                            api_pkts.append((u, body))
                if success:
                    break
                if newcap is None:
                    end = time.time() + 8
                    while time.time() < end:
                        p = tab.listen.wait(timeout=1)
                        if not p:
                            continue
                        u, body = collect(p)
                        if 'captcha/create' in u:
                            newcap = body
                            break
                        if u:
                            api_pkts.append((u, body))
                cap = newcap
                if cap is None:
                    break
        # 成功后的发码 API 响应可能在队列里；再收一秒
        if success:
            for _ in range(5):
                p = tab.listen.wait(timeout=0.2)
                if p:
                    u, body = collect(p)
                    if u:
                        api_pkts.append((u, body))
    finally:
        try: tab.listen.stop()
        except Exception: pass
    if not success:
        logger.info('ToDesk失败：滑块验证未通过'); return None

    for u, body in reversed(api_pkts):
        if not isinstance(body, (dict, list)):
            continue
        if ("'code': 200'" not in str(body) and '"code": 200' not in str(body)
                and not (isinstance(body, dict) and body.get('code') == 200)):
            continue
        data = body.get('data') if isinstance(body, dict) else None
        if isinstance(data, dict) and any(k in data for k in ('token', 'access_token')):
            logger.info(f'----ToDesk{mask_phone(phone)}----：{str(body)[:400]}')
            return body

    logger.info(f'----ToDesk{mask_phone(phone)}----：验证码已经发送至您的手机')
    return {'msg': '验证码已经发送至您的手机'}


def zol(tab, browser, phone, dry_run=True):
    """80 中关村在线（2026-12 版）：https://service.zol.com.cn/user/login.php

    短信登录面板：#J_LoginPhone 手机号 -> #behaviorVerifyCode3「点击完成验证」
    -> 腾讯防水墙「文字点选」弹层（iframe user/captcha.php?type=2）
    -> #get-anicode「获取动态密码」-> ajax/siteLogin/quickSendCodeV2.php。

    实测要点：
    - 服务端强校验 behavior ticket：空/伪造 ticket 返回「请完成验证」「验证失败」，
      所以图像验证码那条老路（#verifyCodeImg_reg + code）已经发不出短信；
    - 弹层里的 sprite（img_index=0，170x50）就是"请依次点击"的 3 个目标字形，
      背景图（img_index=1，672x480）把它们按 1.3~2.0 倍放大后画在 AI 生成图上；
      背景里的伪文字会骗过 ddddocr 的 det/分类，所以不能用文字识别，
      改成用 sprite 字形做多尺度模板匹配（正/负两种极性）取互不重叠的最优组合；
    - 点选顺序 = sprite 从左到右，点完点「确定」，成功后父页 #behaviorTicket3 有值；
    - 单张图成功率有限，失败会自动换一张，最多 6 张。
    """
    try:
        import numpy as np
        import cv2
    except Exception as ex:
        logger.info(f'中关村失败：缺少 cv2/numpy {ex}'); return None
    try:
        tab.set.user_agent('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                           '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36 Edg/131.0.0.0')
    except Exception:
        pass
    try:
        tab.run_cdp('Emulation.setDeviceMetricsOverride', width=1440, height=1000,
                    deviceScaleFactor=1, mobile=False)
    except Exception:
        pass
    tab.get('https://service.zol.com.cn/user/login.php', timeout=40)
    time.sleep(3.5)
    tel = _find(tab, '#J_LoginPhone', 'css=input[placeholder*="手机"]', timeout=10)
    if not tel:
        logger.info('中关村失败：未找到手机号输入框'); return None
    tel.input(phone); time.sleep(0.4)
    btn = _find(tab, '#get-anicode', timeout=6)
    if not btn:
        logger.info('中关村失败：未找到「获取动态密码」'); return None
    if dry_run:
        logger.info('中关村 dry-run 通过'); return None

    # ---------- 1. 过腾讯防水墙文字点选 ----------
    def sprite_glyphs(raw):
        img = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_GRAYSCALE)
        if img is None:
            return []
        mask = (img < 110).astype(np.uint8)
        cols = mask.sum(axis=0)
        groups, start = [], None
        for i, v in enumerate(cols):
            if v > 0 and start is None:
                start = i
            elif v == 0 and start is not None:
                groups.append([start, i - 1]); start = None
        if start is not None:
            groups.append([start, len(cols) - 1])
        groups = [g for g in groups if g[1] - g[0] >= 8]
        # 相邻字形粘连时按最窄列劈开
        if groups:
            mid = sorted(g[1] - g[0] for g in groups)[len(groups) // 2]
            split = []
            for a, b in groups:
                if b - a > mid * 1.6:
                    seg = cols[a:b + 1]
                    cut = a + int(np.argmin(seg[len(seg) // 3:2 * len(seg) // 3])) + len(seg) // 3
                    split += [[a, cut - 1], [cut + 1, b]]
                else:
                    split.append([a, b])
            groups = [g for g in split if g[1] - g[0] >= 8]
        out = []
        for a, b in groups:
            ys = np.where(mask[:, a:b + 1].sum(axis=1) > 0)[0]
            if not len(ys):
                continue
            out.append(img[int(ys.min()):int(ys.max()) + 1, a:b + 1].astype(np.float32))
        return out

    def _iou(a, b):
        ax1, ay1, ax2, ay2 = a[1], a[2], a[1] + a[3], a[2] + a[4]
        bx1, by1, bx2, by2 = b[1], b[2], b[1] + b[3], b[2] + b[4]
        iw = max(0, min(ax2, bx2) - max(ax1, bx1))
        ih = max(0, min(ay2, by2) - max(ay1, by1))
        inter = iw * ih
        union = a[3] * a[4] + b[3] * b[4] - inter
        return inter / float(union) if union else 0.0

    def locate(glyphs, bg):
        """sprite 字形 -> 背景图上的「多尺度 + 多旋转角 + 正负极性」模板匹配。

        腾讯每个字形都会被单独缩放并随机旋转（实测 1.55 倍、±12°），
        不搜索旋转角会整片匹配不上，这是能不能过的关键。
        """
        blurred = cv2.GaussianBlur(bg, (3, 3), 0)
        scales = (1.35, 1.45, 1.55, 1.65, 1.75, 1.85)
        angles = (-12, -8, -4, 0, 4, 8, 12)
        out = []
        for gl in glyphs:
            cur = []
            for sc in scales:
                h, w = int(gl.shape[0] * sc), int(gl.shape[1] * sc)
                if h >= bg.shape[0] - 2 or w >= bg.shape[1] - 2:
                    continue
                base = cv2.resize(gl, (w, h), interpolation=cv2.INTER_AREA)
                for ang in angles:
                    m = cv2.getRotationMatrix2D((w / 2.0, h / 2.0), ang, 1.0)
                    rot = cv2.warpAffine(base, m, (w, h), flags=cv2.INTER_LINEAR,
                                         borderMode=cv2.BORDER_REPLICATE)
                    tpl = cv2.GaussianBlur(rot, (3, 3), 0)
                    for tp in (tpl, 255 - tpl):
                        try:
                            res = cv2.matchTemplate(blurred, tp, cv2.TM_CCOEFF_NORMED)
                        except Exception:
                            continue
                        _mn, mx, _ml, (px, py) = cv2.minMaxLoc(res)
                        if mx > 0.2:
                            cur.append((float(mx), int(px), int(py), w, h))
            cur.sort(reverse=True)
            kept = []
            for c in cur:
                if all(_iou(c, k) < 0.3 for k in kept):
                    kept.append(c)
                if len(kept) >= 5:
                    break
            out.append(kept)
        return out

    def best_combo(peaks):
        import itertools
        best = None
        for combo in itertools.product(*[p[:4] for p in peaks]):
            ok = True
            for i in range(len(combo)):
                for j in range(i + 1, len(combo)):
                    if _iou(combo[i], combo[j]) > 0.15:
                        ok = False
            if not ok:
                continue
            score = sum(c[0] for c in combo)
            if best is None or score > best[0]:
                best = (score, combo)
        return best

    def mouse(kind, x, y, buttons=0):
        kw = dict(type=kind, x=int(x), y=int(y))
        if kind == 'mouseMoved':
            kw.update({'button': 'none', 'buttons': buttons})
        else:
            kw.update({'button': 'left', 'buttons': buttons, 'clickCount': 1})
        tab.run_cdp('Input.dispatchMouseEvent', **kw)

    ticket = ''
    for attempt in range(1, 9):
        imgs = {}
        try:
            tab.listen.start(targets='getcapbysig')
            tab.run_js("var f=document.getElementById('captcha-iframe');if(f)f.remove();")
            clicked = tab.run_js(
                "var e=document.getElementById('behaviorVerifyCode3');"
                "if(!e){var es=[...document.querySelectorAll('.behavior-captcha')];"
                "e=es.find(x=>x.getBoundingClientRect().width>0);}"
                "if(!e)return false;e.click();return true;")
            if not clicked:
                try: tab.listen.stop()
                except Exception: pass
                logger.info('中关村失败：未找到「点击完成验证」'); return None
        except Exception as ex:
            try: tab.listen.stop()
            except Exception: pass
            logger.info(f'中关村第{attempt}次：点开验证弹层异常 {type(ex).__name__}: {ex}')
            continue
        try:
            # 弹层是懒加载的：先等 img 元素出现，再补抓一次（避免漏包）
            for _ in range(12):
                ready = tab.run_js(
                    "return !!document.querySelector('.tencent-captcha-dy__verify-bg-img')"
                    "|| !document.getElementById('captcha-iframe');")
                if ready:
                    break
                time.sleep(0.4)
            time.sleep(3.0)
            for _ in range(25):
                p = tab.listen.wait(timeout=0.5)
                if not p:
                    continue
                u = p.request.url or ''
                if 'getcapbysig' not in u:
                    continue
                idx = ('0' if 'img_index=0' in u else
                       '1' if 'img_index=1' in u else 'x')
                raw = p.response.body
                if isinstance(raw, str):
                    raw = raw.encode('latin-1', 'ignore')
                if raw:
                    imgs[idx] = raw
        except Exception:
            pass
        finally:
            try: tab.listen.stop()
            except Exception: pass

        if '0' not in imgs or '1' not in imgs:
            # 图没抓到：从 DOM 的 background-image / img.src 上再捞一次
            try:
                srcs = tab.run_js(
                    "var b=document.querySelector('.tencent-captcha-dy__verify-bg-img');"
                    "var a=document.querySelector('.tencent-captcha-dy__header-answer img');"
                    "if(!b)return null;"
                    "return [a?a.src:'',(b.style.backgroundImage||'').replace(/^url\\(\"?|\"?\\)$/g,'')];")
            except Exception:
                srcs = None
            if srcs:
                logger.info(f'中关村第{attempt}次：图未抓到，改用 DOM src')
                for key, url in (('0', srcs[0]), ('1', srcs[1])):
                    if not url or key in imgs:
                        continue
                    try:
                        import base64
                        b64 = tab.run_js(
                            "const s=arguments[0];return new Promise(r=>{fetch(s).then(x=>x.arrayBuffer())"
                            ".then(b=>{let t='';const u=new Uint8Array(b);"
                            "for(let i=0;i<u.length;i++)t+=String.fromCharCode(u[i]);r(btoa(t))})"
                            ".catch(()=>r(''))});", url)
                        if b64:
                            imgs[key] = base64.b64decode(b64)
                    except Exception:
                        pass
        if '0' not in imgs or '1' not in imgs:
            logger.info(f'中关村第{attempt}次：未抓到验证码图片（{sorted(imgs)}）')
            continue

        try:
            glyphs = sprite_glyphs(imgs['0'])
            bg = cv2.imdecode(np.frombuffer(imgs['1'], np.uint8), cv2.IMREAD_GRAYSCALE)
            if not glyphs or bg is None:
                raise ValueError(f'glyphs={len(glyphs)} bg={None if bg is None else bg.shape}')
            peaks = locate(glyphs, bg.astype(np.float32))
            if any(not p for p in peaks):
                raise ValueError('部分字形没匹配到候选点')
            best = best_combo(peaks)
            if not best:
                raise ValueError('没有互不重叠的组合')
            _score, combo = best
            lowest = min(c[0] for c in combo)
            logger.info(f'中关村第{attempt}次：{len(glyphs)} 字，匹配分 '
                        f'{[round(c[0], 2) for c in combo]}')
            if lowest < 0.5:
                raise ValueError(f'匹配分过低 {lowest:.2f}')
        except Exception as ex:
            logger.info(f'中关村第{attempt}次：定位失败 {type(ex).__name__}: {ex}')
            continue

        try:
            fr = tab.get_frame('#captcha-iframe')
            geom = fr.run_js(
                "var b=document.querySelector('.tencent-captcha-dy__verify-bg-img');"
                "if(!b)return null;var r=b.getBoundingClientRect();"
                "return [r.x,r.y,r.width,r.height];")
            conf = fr.run_js(
                "var e=document.querySelector('.tencent-captcha-dy__verify-confirm-btn');"
                "if(!e)return null;var r=e.getBoundingClientRect();"
                "return [r.x+r.width/2,r.y+r.height/2];")
            if not geom or not conf:
                raise ValueError('弹层元素缺失')
            scale = float(geom[2]) / float(bg.shape[1])
            for c in combo:
                x = geom[0] + (c[1] + c[3] / 2.0) * scale
                y = geom[1] + (c[2] + c[4] / 2.0) * scale
                mouse('mouseMoved', x, y, 0); time.sleep(0.09)
                mouse('mousePressed', x, y, 1); time.sleep(0.07)
                mouse('mouseReleased', x, y, 0); time.sleep(0.4)
            mouse('mouseMoved', conf[0], conf[1], 0); time.sleep(0.1)
            mouse('mousePressed', conf[0], conf[1], 1); time.sleep(0.08)
            mouse('mouseReleased', conf[0], conf[1], 0); time.sleep(2.5)
            ticket = tab.run_js(
                "var t=document.getElementById('behaviorTicket3');return t?t.value:'';")
        except Exception as ex:
            logger.info(f'中关村第{attempt}次：点选异常 {type(ex).__name__}: {ex}')
            continue
        if ticket:
            logger.info(f'中关村第{attempt}次：行为验证通过')
            break
        logger.info(f'中关村第{attempt}次：验证未通过，换一张')
    if not ticket:
        logger.info('中关村失败：腾讯防水墙文字点选未通过'); return None

    # ---------- 2. 点「获取动态密码」抓发码接口 ----------
    try:
        tab.listen.start(targets='quickSendCodeV2')
        _click(btn)
        body = None
        end = time.time() + 15
        while time.time() < end:
            p = tab.listen.wait(timeout=1)
            if not p:
                continue
            u = p.request.url or ''
            if 'quickSendCodeV2' in u:
                body = p.response.body
                break
    except Exception as ex:
        logger.info(f'中关村发码异常 {type(ex).__name__}: {ex}')
        body = None
    finally:
        try: tab.listen.stop()
        except Exception: pass
    if body is None:
        logger.info('中关村失败：未抓到 quickSendCodeV2 响应'); return None
    txt = str(body)
    if '"info":"ok"' in txt.replace(' ', '') or "'info': 'ok'" in txt:
        logger.info(f'----中关村{mask_phone(phone)}----：{txt[:300]}')
        return body
    logger.info(f'中关村失败：{txt[:200]}')
    return None
