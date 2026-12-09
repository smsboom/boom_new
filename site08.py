# -*- coding: utf-8 -*-
"""site08.py：站点 71-80（原 input.py 的 a8~j8）。
2026-12-09 本地无头浏览器逐站探查后重写：能定位真实接口的按真实链路发码，
验证码/滑块风控站点保留结构并做容错，日志说明原因。"""
import time
import re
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


def guhai(tab, browser, phone, dry_run=True):
    """78 股海网：注册页 #mobile -> 勾协议 -> 点 #smsCodeBtn -> 极验滑块 geetest
    -> 接口 sendsmscodepc。滑块风控。"""
    tab.get('https://www.guhai.com.cn/register.html', timeout=25)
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
