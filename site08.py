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
    renrendoc 用：ddddocr 默认 ranges 能读出 '+'/'-'，set_ranges(6) 反而读成 x/t。"""
    if not raw or not ddddocr:
        return ''
    try:
        o = ddddocr.DdddOcr(show_ad=False)
        expr = o.classification(raw)
        expr = str(expr).replace('x', '+').replace('X', '+').replace('t', '+').replace('T', '+').replace('×', '+').replace('－', '-')
        expr = re.sub(r'[^0-9+\-*/]', '', expr)
        if expr and re.match(r'^\d', expr) and re.search(r'\d$', expr):
            return str(int(eval(expr)))
    except Exception:
        pass
    return ''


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
        try:
            path = img.get_screenshot(name='_cap.png')
            raw = open(path, 'rb').read() if isinstance(path, str) else open('_cap.png', 'rb').read()
        except Exception:
            raw = _img_bytes(tab, img)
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
    """73 返利网：注册页 #J_reg_tel_number -> 图形验证码 -> #J_reg_img_code
    -> #J_reg_get_ver 获取校验码，JSONP `({...})` 里 status:1 成功。"""
    tab.get('https://passport.fanli.com/reg?action=yes&go_url=https%3A%2F%2Fwww.fanli.com', timeout=25)
    time.sleep(2)
    tel = _find(tab, '#J_reg_tel_number', timeout=5)
    if not tel:
        logger.info('返利网失败：未找到手机号输入框'); return None
    tel.input(phone)
    img = _find(tab, 'css=#J_reg_img_box img', timeout=4)
    cap = _find(tab, '#J_reg_img_code', timeout=4)
    btn = _find(tab, '#J_reg_get_ver', timeout=4)
    if not (img and cap and btn):
        logger.info('返利网失败：未找到验证码/发送按钮'); return None
    if dry_run:
        logger.info('返利网 dry-run 通过'); return None
    # 严格判定：JSONP 里 status:1 才是发码成功，status:20006 是验证码错误（不能算成功）
    return _solve_char(tab, img, cap, btn, '返利网', phone, 'passport.fanli.com',
                       ranges=6, timeout=20, attempts=5,
                       ok=lambda b: '"status":1' in str(b).replace(' ', '') or '"info":"succes' in str(b))


def lifevc(tab, browser, phone, dry_run=True):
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


def qyer(tab, browser, phone, dry_run=True):
    """75 穷游网：新版注册页 input.input-phone -> 点 button.btn-valid 发送验证码。
    站点挂网易易盾滑块（c.dun.163.com/necaptcha），按钮变倒计时不代表真发码。"""
    tab.get('https://passport.qyer.com/register/mobile?ref=https%3A%2F%2Fwww.qyer.com%2F', timeout=25)
    time.sleep(2)
    tel = _find(tab, 'css=input.input-phone', timeout=5)
    btn = _find(tab, 'css=button.btn-valid', timeout=5)
    if not (tel and btn):
        logger.info('穷游网失败：未找到手机号/发送按钮'); return None
    tel.input(phone)
    if dry_run:
        logger.info('穷游网 dry-run 通过'); return None
    # 监听真实发码接口（checkmobile 只是校验手机号，不算发码）
    return _send(tab, '穷游网', phone, ['sendsms', 'sendcode', 'sms/send', 'verifycode'],
                 lambda: _click(btn), timeout=16)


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
    """77 百卓 ERP：注册页 #mobilePhone -> 点 #sendMobileCode -> 百度滑块 fcaptcha
    -> 接口 sendMobileCodeV2。滑块风控，云端基本无法过。"""
    tab.get('https://erp.abiz.com/register?source=&mobile=', timeout=25)
    time.sleep(2)
    tel = _find(tab, '#mobilePhone', timeout=5)
    if not tel:
        logger.info('百卓失败：未找到手机号输入框'); return None
    tel.input(phone)
    btn = _find(tab, '#sendMobileCode', timeout=4)
    if dry_run:
        logger.info('百卓 dry-run 通过'); return None
    if not btn:
        logger.info('百卓失败：未找到发送按钮'); return None
    tab.listen.start(targets='sendMobileCodeV2')
    pkt = None
    try:
        _click(btn)
        time.sleep(2)
        # 百度拼图滑块：背景 fcaptcha-backImg + 竖条拼图 fcaptcha-bock-backImg + 滑块 fcaptcha-verify-move-block
        if tab.ele('css=.fcaptcha-verify-move-block', timeout=3):
            if not (solve_slider and HAS_CV2):
                logger.info('百卓失败：滑块缺 cv2 依赖'); return None
            ok = solve_slider(tab, bg_sel='img.fcaptcha-backImg',
                              handle_sel='.fcaptcha-verify-move-block',
                              captcha_sel='#fcaptchaDiv', display_w=298,
                              attempts=3, success_text=('验证成功', '成功'),
                              btn_text='获取验证码')
            if not ok:
                logger.info('百卓失败：百度滑块未通过')
        pkt = tab.listen.wait(timeout=12)
    except Exception as ex:
        logger.info(f'百卓失败：{type(ex).__name__}: {ex}')
    finally:
        try: tab.listen.stop()
        except Exception: pass
    if not pkt:
        logger.info('百卓失败：未抓到响应'); return None
    try:
        body = pkt.response.body
    except Exception:
        return None
    logger.info(f'----百卓{mask_phone(phone)}----：{body}')
    return body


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
    """78 股海网：注册页 #mobile -> 勾协议 -> 点 #smsCodeBtn 弹极验滑块
    -> /slice/ 切片图 + canvas 背景 + ddddocr.slide_match 过滑块
    -> 接口 sendsmscodepc。"""
    # [DIAG] 云端页面加载诊断（验证完删除）
    t0 = time.time()
    try:
        _t = time.time()
        _r = requests.get('https://www.guhai.com.cn/register.html', timeout=15,
                          headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/120'})
        logger.info(f'[DIAG] requests {_r.status_code} len={len(_r.text)} 用时{time.time()-_t:.1f}s')
    except Exception as ex:
        logger.info(f'[DIAG] requests 失败 {type(ex).__name__}: {ex} 用时{time.time()-_t:.1f}s')
    try:
        tab.set.load_mode.none()
    except Exception:
        pass
    try:
        tab.get('https://www.guhai.com.cn/register.html', timeout=40)
    except Exception as ex:
        logger.info(f'[DIAG] get 异常 {type(ex).__name__}: {ex}')
    logger.info(f'[DIAG] get 返回 {time.time()-t0:.1f}s url={tab.url}')
    tel = None
    for i in range(12):
        tel = _find(tab, '#mobile', timeout=4)
        if tel:
            break
        time.sleep(3)
    try:
        txt = tab.run_js("return (document.body&&document.body.innerText||'').slice(0,200)")
    except Exception as ex:
        txt = f'<读取失败 {type(ex).__name__}>'
    logger.info(f'[DIAG] 轮询 {(i+1)*3}s 找到={bool(tel)} title={tab.title!r} 文本={txt!r}')
    time.sleep(2)
    tel = _find(tab, '#mobile', timeout=5)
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
    # 先过极验（点「点击按钮进行验证」触发 /slice/），通过后再点发送按钮
    _geetest_slide(tab, '股海')
    time.sleep(1)
    return _send(tab, '股海', phone, 'sendsmscodepc', lambda: _click(btn), timeout=14)


def todesk(tab, browser, phone, dry_run=True):
    """79 ToDesk：console 登录页，手机号 -> 点获取验证码 -> vue-slider 滑块
    -> 接口 getphonecode。站点需忽略证书错误，滑块风控。"""
    try:
        tab.set.user_agent('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36')
    except Exception:
        pass
    tab.get('https://daas.todesk.com/console/#/login?redirect=%2FdesktopControl&registryChannel=web', timeout=25)
    time.sleep(3)
    tel = _find(tab, '#phone', 'css=input[placeholder*=手机]', timeout=6)
    if not tel:
        logger.info('ToDesk失败：未找到手机号输入框（站点可能不可达）'); return None
    tel.input(phone)
    btn = _find(tab, 'text=获取验证码', 'text=发送验证码', timeout=5)
    if dry_run:
        logger.info('ToDesk dry-run 通过'); return None
    if not btn:
        logger.info('ToDesk失败：未找到发送按钮'); return None
    return _send(tab, 'ToDesk', phone, 'getphonecode', lambda: _click(btn), timeout=14)


def zol(tab, browser, phone, dry_run=True):
    """80 中关村在线：登录页点「手机注册」-> #J_LoginPhone -> 图形验证码
    -> #get-anicode 获取动态密码，接口 quickSendCodeV2。"""
    tab.get('https://service.zol.com.cn/user/login.php', timeout=25)
    time.sleep(2)
    try:
        tab.run_js(r"""const es=[...document.querySelectorAll('*')].filter(e=>(e.textContent||'').trim()==='手机注册');for(const e of es){try{e.click()}catch(err){}}""")
    except Exception:
        pass
    time.sleep(1)
    tel = _find(tab, '#J_LoginPhone', timeout=5)
    if not tel:
        logger.info('中关村失败：未找到手机号输入框'); return None
    tel.input(phone)
    cap = _find(tab, '#J_verifyCode', '#phoneloginpicverifycode', timeout=4)
    img = _find(tab, '#verifyCodeImg_reg', '#quickimgverifycode', timeout=4)
    btn = _find(tab, '#get-anicode', timeout=4)
    if dry_run:
        logger.info('中关村 dry-run 通过'); return None
    if not btn:
        logger.info('中关村失败：未找到发送按钮'); return None
    # 验证码图是隐藏元素：点图刷新用 JS，取图走页面内 fetch src 转 base64（元素截图会 NoRectError）
    def zol_img_bytes():
        src = img.attr('src') if img else ''
        if not src:
            return None
        js = r"""const s=arguments[0];return new Promise(res=>{const i=new Image();i.onload=()=>{try{const c=document.createElement('canvas');c.width=i.width;c.height=i.height;c.getContext('2d').drawImage(i,0,0);res(c.toDataURL('image/png').split(',')[1])}catch(e){res('')}};i.onerror=()=>res('');i.src=s;});"""
        try:
            import base64
            b64 = tab.run_js(js, src)
            return base64.b64decode(b64) if b64 else None
        except Exception:
            return None
    return _solve_char(tab, img, cap, btn, '中关村', phone, 'quickSendCodeV2',
                       ranges=6, timeout=10, attempts=5, img_bytes=zol_img_bytes, btn_js=True,
                       ok=lambda b: '"info":"ok"' in str(b).replace(' ', '') or '成功' in str(b))
