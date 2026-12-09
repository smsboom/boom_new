# -*- coding: utf-8 -*-
"""site08.py：站点 71-80（原 input.py 的 a8~j8）。
2026-12-09 本地无头浏览器逐站探查后重写：能定位真实接口的按真实链路发码，
验证码/滑块风控站点保留结构并做容错，日志说明原因。"""
import time
import requests
from common import logger, mask_phone
try:
    import ddddocr
except Exception:
    ddddocr = None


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


def renrendoc(tab, browser, phone, dry_run=True):
    """71 人人文库：注册页 #Content_txtMobile -> 图形验证码 #captcha/#Content_PicCode
    -> 点 #spansend，接口 sendCode.html 返回 code:200 成功。图形验证码命中率低。"""
    tab.get('https://www.renrendoc.com/renrendoc_v1/User/reg.html', timeout=25)
    time.sleep(2)
    tel = _find(tab, '#Content_txtMobile', timeout=5)
    if not tel:
        logger.info('人人文库失败：未找到手机号输入框'); return None
    tel.input(phone)
    img = _find(tab, '#captcha', timeout=4)
    cap = _find(tab, '#Content_PicCode', timeout=4)
    btn = _find(tab, '#spansend', timeout=4)
    if not (img and cap and btn):
        logger.info('人人文库失败：未找到验证码/发送按钮'); return None
    if dry_run:
        logger.info('人人文库 dry-run 通过'); return None
    # 图形验证码命中率低，图文独立 URL 直取 + 最多 4 次重试
    for attempt in range(4):
        raw = _img_bytes(tab, img)
        code = _ocr(raw, 6) if raw else ''
        if not code:
            logger.info(f'人人文库第{attempt+1}次验证码识别为空'); continue
        cap.input(code)
        body = _send(tab, '人人文库', phone, 'sendCode.html', lambda: _click(btn), timeout=10)
        if body and ('code' in str(body).lower() or '成功' in str(body)):
            try:
                import json
                d = json.loads(str(body).replace("'", '"')) if str(body).strip().startswith(('{', '[')) else {}
                if d.get('code') == 200 or '成功' in str(body):
                    return body
            except Exception:
                if '成功' in str(body):
                    return body
        # 刷新验证码图（点图片换一张）
        try:
            _click(img)
            time.sleep(1)
        except Exception:
            pass
    return None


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
    code = _ocr(img, 6)
    if not code:
        logger.info('返利网失败：验证码识别为空'); return None
    cap.input(code)
    return _send(tab, '返利网', phone, 'passport.fanli.com', lambda: _click(btn), timeout=20)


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
    code = _ocr(img, 6)
    if not code:
        logger.info('丽芙家居失败：验证码识别为空'); return None
    cap.input(code)
    return _send(tab, '丽芙家居', phone, 'SendRegisterSmsVerifyCode', lambda: _click(btn), timeout=12)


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
    if cap:
        try:
            import base64
            img = _find(tab, 'css=#code img', timeout=3)
            src = img.attr('src') if img else ''
            raw = base64.b64decode(src.split(',', 1)[1]) if src.startswith('data:image') else (img.get_screenshot() if img else b'')
            if isinstance(raw, str):
                raw = open(raw, 'rb').read()
            code = _ocr(raw, 3)
            if code:
                cap.input(code)
        except Exception as ex:
            logger.info(f'海尔验证码跳过：{type(ex).__name__}: {ex}')
    return _send(tab, '海尔', phone, 'sendVerifyCode', lambda: _click(btn), timeout=12)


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
    return _send(tab, '百卓', phone, 'sendMobileCodeV2', lambda: _click(btn), timeout=12)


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
    # 验证码图是隐藏元素，用页面内 fetch 直取 + 多次重试
    for attempt in range(4):
        if cap and img:
            raw = _img_bytes(tab, img)
            code = _ocr(raw, 6) if raw else ''
            if code:
                cap.input(code)
        body = _send(tab, '中关村', phone, 'quickSendCodeV2', lambda: _click(btn), timeout=10)
        if body and ('"info":"ok"' in str(body).replace(' ', '') or '成功' in str(body)):
            return body
        try:
            if img:
                _click(img); time.sleep(1)
        except Exception:
            pass
    return None
