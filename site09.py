# -*- coding: utf-8 -*-
"""site09.py：站点 81-90（原 input.py 的 a9~j9）。
2026-12-10 本地无头浏览器逐站探查后重写：能定位真实接口的按真实链路发码，
验证码站点用 a8 框架（点图刷新->OCR->by_js 发送），滑块/不可达站点保留结构并日志说明原因。"""
import time
import base64
import random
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
            _click(click_fn)
        pkt = tab.listen.wait(timeout=timeout)
    except Exception as ex:
        logger.info(f'{site}监听异常：{type(ex).__name__}: {ex}')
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
        logger.info(f'{site}失败：响应体为空')
        return None
    logger.info(f'----{site}{mask_phone(phone)}----：{str(body)[:300]}')
    return body


def _img_bytes(tab, img):
    """隐藏验证码图取图：页面内 fetch src 转 base64（同源带 cookie），失败再试元素截图。"""
    if not img:
        return None
    src = img.attr('src') or ''
    if src.startswith('data:image'):
        try:
            return base64.b64decode(src.split(',', 1)[1])
        except Exception:
            pass
    if src:
        js = r"""const s=arguments[0];return new Promise(res=>{const i=new Image();i.onload=()=>{try{const c=document.createElement('canvas');c.width=i.width;c.height=i.height;c.getContext('2d').drawImage(i,0,0);res(c.toDataURL('image/png').split(',')[1]);}catch(e){res('')}};i.onerror=()=>res('');i.src=s;});"""
        try:
            b64 = tab.run_js(js, src)
            if b64:
                return base64.b64decode(b64)
        except Exception:
            pass
    try:
        raw = img.get_screenshot()
        return open(raw, 'rb').read() if isinstance(raw, str) else raw
    except Exception:
        return None


def _ocr(raw, ranges=6):
    if not ddddocr or not raw:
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


def _refresh_cap(img):
    if not img:
        return
    try:
        img.click()
    except Exception:
        try:
            img.click(by_js=True)
        except Exception:
            pass
    time.sleep(1)


def _solve_char(tab, img, cap, btn, site, phone, target, *, ranges=6,
                timeout=12, attempts=5, ok=None, btn_js=True, img_sel=None):
    """a8 通用字符验证码框架：点图刷新 -> 取图 -> OCR -> 填入 -> by_js 点发送 -> 监听。"""
    for _ in range(attempts):
        _refresh_cap(img)
        if img_sel:
            img = _find(tab, img_sel, timeout=3) or img
        raw = _img_bytes(tab, img)
        code = _ocr(raw, ranges)
        if not code:
            continue
        try:
            cap.clear()
        except Exception:
            pass
        cap.input(code)
        clicker = (lambda: btn.click(by_js=True)) if btn_js else (lambda: _click(btn))
        body = _send(tab, site, phone, target, clicker, timeout=timeout)
        if body:
            if ok is None:
                return body
            try:
                if ok(body):
                    return body
            except Exception:
                pass
        time.sleep(2)
    return None


# ---------- 81-90 ----------

def onezh(tab, browser, phone, dry_run=True):
    """81 第一展会网：注册页填登录名/密码/手机号 -> 图片验证码 #verifyCode
    -> #btn 获取验证码，接口 POST reg/registerCode.asp 返回 states:ok 成功。"""
    tab.get('https://www.onezh.com/reg/reg.asp', timeout=25)
    time.sleep(2)
    if not _find(tab, '#mobile', timeout=5):
        logger.info('第一展会失败：未找到注册表单（页面改版）'); return None
    _find(tab, '#loginname').input('testuser8823')
    _find(tab, '#password1').input('abc123456')
    _find(tab, '#password2').input('abc123456')
    _find(tab, '#mobile').input(phone)
    img = _find(tab, 'css=img[src*=ValidateCode]', timeout=4)
    cap = _find(tab, '#verifyCode', timeout=4)
    btn = _find(tab, '#btn', timeout=4)
    if not (img and cap and btn):
        logger.info('第一展会失败：未找到验证码/发送按钮'); return None
    if dry_run:
        logger.info('第一展会 dry-run 通过'); return None
    return _solve_char(tab, img, cap, btn, '第一展会', phone, 'registerCode.asp',
                       ranges=0, timeout=12, attempts=5,
                       # 响应是 Python dict 单引号格式 {'states': 'ok', 'message': '发送成功!'}，
                       # 不能只匹配 JSON 双引号；用 states:ok 或「发送成功」判定，且排除 err
                       ok=lambda b: ('发送成功' in str(b) or "'states': 'ok'" in str(b) or '"states":"ok"' in str(b).replace(' ', ''))
                                    and 'err' not in str(b).lower())


def sony(tab, browser, phone, dry_run=True):
    """82 索尼中国：club 页注册入口 -> 手机号 + 滑块(nc_) -> sendOTP.do。
    本地/云端访问返回 403 Forbidden，站点拒绝自动化，保留结构记失败原因。"""
    tab.get('https://www.sonystyle.com.cn/content/sonyclub/index.html', timeout=25)
    time.sleep(2)
    if '403' in (tab.title or '') or not _find(tab, '#loginCode', timeout=4):
        logger.info('索尼中国失败：站点 403 Forbidden / 未找到注册表单'); return None
    _find(tab, '#loginCode').input(phone)
    btn = _find(tab, 'text=获取验证码', 'css=.reg_huoquclub1 a', timeout=4)
    if dry_run:
        logger.info('索尼中国 dry-run 通过'); return None
    if not btn:
        logger.info('索尼中国失败：未找到发送按钮'); return None
    return _send(tab, '索尼中国', phone, 'sendOTP.do', lambda: _click(btn), timeout=12)


def alo7(tab, browser, phone, dry_run=True):
    """83 爱乐奇：登录页点「立即注册」-> 手机号 + 图形验证码 -> /sms_verify_code。
    注册面板为 SPA 动态切换，选择器随版本变化，按容错尝试。"""
    tab.get('https://login.alo7.com/#/teacher', timeout=25)
    time.sleep(3)
    try:
        tab.run_js(r"""const e=document.querySelector('.signup');if(e)e.click();""")
    except Exception:
        pass
    time.sleep(2)
    tel = _find(tab, 'css=input.tel-num', 'css=input[name=telnum]', timeout=5)
    if not tel:
        logger.info('爱乐奇失败：未找到注册表单'); return None
    tel.input(phone)
    img = _find(tab, 'css=img[src*=sms]', 'css=.input-group img', timeout=4)
    cap = _find(tab, 'css=input:not([type=password]):not([type=checkbox])', timeout=4)
    btn = _find(tab, 'text=获取验证码', 'text=发送验证码', timeout=4)
    if dry_run:
        logger.info('爱乐奇 dry-run 通过'); return None
    if not (img and cap and btn):
        logger.info('爱乐奇失败：未找到验证码/发送按钮（注册面板未展开）'); return None
    return _solve_char(tab, img, cap, btn, '爱乐奇', phone, 'sms_verify_code',
                       ranges=6, timeout=12, attempts=4)


def hstong(tab, browser, phone, dry_run=True):
    """84 华盛通：登录页勾协议 -> 手机号 + 字符验证码 -> POST /passport/rest/login/sms/code
    返回 success:True 成功（本地实测通过）。"""
    tab.get('https://www.hstong.com/passport/login', timeout=25)
    time.sleep(3)
    tel = _find(tab, 'css=input[type=tel]', timeout=5)
    if not tel:
        logger.info('华盛通失败：未找到手机号输入框'); return None
    tab.run_js("const e=document.querySelector('#js-login-sms-agreements');if(e&&!e.checked)e.click();")
    tel.input(phone)
    img = _find(tab, 'css=img[src*=captcha]', timeout=4)
    cap = _find(tab, 'css=input[placeholder*=字符]', timeout=4)
    btn = _find(tab, 'text=获取短信验证码', 'text=获取验证码', 'css=a.get-code', timeout=4)
    if not (img and cap and btn):
        logger.info('华盛通失败：未找到验证码/发送按钮'); return None
    if dry_run:
        logger.info('华盛通 dry-run 通过'); return None
    return _solve_char(tab, img, cap, btn, '华盛通', phone, 'rest/login/sms/code',
                       ranges=6, timeout=12, attempts=5,
                       ok=lambda b: 'success' in str(b).lower() and ('true' in str(b).lower() or "'00000'" in str(b)))


def ibaotu(tab, browser, phone, dry_run=True):
    """85 包图网：登录弹窗切手机登录 -> #refactor-phone-input -> 点 #refactor-code-click
    弹出**阿里云纯滑动条** #aliyunCaptcha-sliding-slider（不是网易易盾），拖到最右
    出现「验证通过!」后再点发送 -> sendOutCodeNew 返回 {'status': 1}。"""
    tab.get('https://ibaotu.com/sy/?spm=xmpdh&ref=pidoutv.com', timeout=25)
    time.sleep(3)
    entry = _find(tab, 'text=登录', 'css=.login-type-icon', timeout=5)
    if entry:
        try:
            entry.click()
        except Exception:
            entry.click(by_js=True)
        time.sleep(1)
    phone_tab = _find(tab, 'css=.phone-login-sub', 'text=手机登录', timeout=4)
    if phone_tab:
        _click(phone_tab)
        time.sleep(1)
    tel = _find(tab, '#refactor-phone-input', timeout=5)
    if not tel:
        logger.info('包图失败：未找到手机号输入框'); return None
    tel.input(phone)
    btn = _find(tab, '#refactor-code-click', timeout=4)
    if dry_run:
        logger.info('包图 dry-run 通过'); return None
    if not btn:
        logger.info('包图失败：未找到发送按钮'); return None
    # 第一次点发送 -> 弹阿里云滑动条（无感/拼图都不做，纯 412px 滑动条拖到底）
    _click(btn)
    time.sleep(3)
    slider = _find(tab, '#aliyunCaptcha-sliding-slider', timeout=5)
    if slider:
        try:
            bw = tab.run_js(
                "const e=document.querySelector('#aliyunCaptcha-sliding-body');"
                "return e?e.getBoundingClientRect().width:0") or 412
            dist = float(bw) - 40
            tab.actions.move_to(slider)
            tab.actions.hold()
            cur = 0.0
            for i in range(1, 41):
                t = i / 40.0
                dx = (dist * t - cur) + random.uniform(-0.5, 0.5)
                tab.actions.move(dx, random.uniform(-0.4, 0.4), duration=0.04)
                cur += dx
                time.sleep(0.02)
            time.sleep(0.4)
            tab.actions.release()
            time.sleep(2.5)
            txt = tab.run_js(
                "const e=document.querySelector('#aliyunCaptcha-sliding-wrapper');"
                "return e?e.innerText:''") or ''
            logger.info(f'包图滑动条：{txt.strip()!r}')
        except Exception as ex:
            logger.info(f'包图滑块异常：{type(ex).__name__}: {ex}')
    else:
        logger.info('包图未弹出滑动条，直接尝试发送')
    time.sleep(0.5)
    return _send(tab, '包图', phone, 'sendOutCodeNew', lambda: _click(btn), timeout=14)


def moyan(tab, browser, phone, dry_run=True):
    """86 莫言AI（lunwen.168096.com）：站点当前返回错误页（reload-button/details-button），
    页面不可达，保留结构记失败原因。"""
    tab.get('https://lunwen.168096.com/pc/?user_sn=97271970&ref=pidoutv.com', timeout=25)
    time.sleep(2)
    if not _find(tab, 'css=input[type=tel]', 'css=input[placeholder*=手机]', timeout=4):
        logger.info('莫言AI失败：站点不可达/错误页'); return None
    tel = _find(tab, 'css=input[type=tel]', 'css=input[placeholder*=手机]')
    tel.input(phone)
    btn = _find(tab, 'text=获取验证码', 'text=发送验证码', timeout=4)
    if dry_run:
        logger.info('莫言AI dry-run 通过'); return None
    if not btn:
        logger.info('莫言AI失败：未找到发送按钮'); return None
    return _send(tab, '莫言AI', phone, 'sendSms', lambda: _click(btn), timeout=12)


def mockplus(tab, browser, phone, dry_run=True):
    """87 慕客 mockplus：注册页 #captcha-phone -> #phone-register-first-button
    -> 阿里云纯滑动条（#aliyunCaptcha-sliding-body 宽 360，滑块 40，需拖 320）
    -> alismsVerify 返回 payload.captchaVerifyResult=True。
    坑：拖距必须用 body 宽度减滑块宽，不能用滑块自身 rect.size[0]；单段瞬移会被判机器。"""
    tab.get('https://user.mockplus.cn/signup', timeout=25)
    time.sleep(3)
    tel = _find(tab, '#captcha-phone', timeout=5)
    if not tel:
        logger.info('慕客失败：未找到手机号输入框'); return None
    tel.input(phone)
    btn = _find(tab, '#phone-register-first-button', timeout=4)
    if dry_run:
        logger.info('慕客 dry-run 通过'); return None
    if not btn:
        logger.info('慕客失败：未找到下一步按钮'); return None
    tab.listen.start(targets='alismsVerify')
    _click(btn)
    time.sleep(3)
    slider = _find(tab, '#aliyunCaptcha-sliding-slider', timeout=5)
    body_el = _find(tab, '#aliyunCaptcha-sliding-body', timeout=2)
    if slider and body_el:
        try:
            dist = float(body_el.rect.size[0]) - 40.0
            tab.actions.move_to(slider)
            tab.actions.hold()
            cur = 0.0
            n = 55
            for i in range(1, n + 1):
                p = i / float(n)
                target = dist * (1 - (1 - p) ** 2)     # ease_out_quad，前快后慢
                dx = target - cur + random.uniform(-0.8, 0.8)
                tab.actions.move(dx, random.uniform(-0.5, 0.5), duration=random.uniform(0.03, 0.07))
                cur += dx
                if i in (18, 34):
                    time.sleep(random.uniform(0.12, 0.25))   # 中段停顿
            tab.actions.move(-4, 0, duration=0.12)           # 到位小幅回退
            time.sleep(0.15)
            tab.actions.move(4, 0, duration=0.12)
            time.sleep(0.3)
            tab.actions.release()
            time.sleep(3)
        except Exception as ex:
            logger.info(f'慕客滑块异常：{type(ex).__name__}: {ex}')
    else:
        logger.info('慕客未弹出滑动条')
    pkt = None
    try:
        pkt = tab.listen.wait(timeout=12)
    except Exception as ex:
        logger.info(f'慕客失败：{type(ex).__name__}: {ex}')
    finally:
        try:
            tab.listen.stop()
        except Exception:
            pass
    if not pkt:
        logger.info('慕客失败：未抓到响应'); return None
    try:
        body = pkt.response.body
    except Exception:
        return None
    logger.info(f'----慕客{mask_phone(phone)}----：{str(body)[:300]}')
    return body


def madmen(tab, browser, phone, dry_run=True):
    """88 广告狂人 mad-men.com：站点当前返回错误页，页面不可达，保留结构记失败原因。"""
    tab.get('https://www.mad-men.com/', timeout=25)
    time.sleep(3)
    entry = _find(tab, 'text=登录', 'text=注册', timeout=5)
    if not entry:
        logger.info('广告狂人失败：站点不可达/错误页'); return None
    try:
        entry.click()
    except Exception:
        entry.click(by_js=True)
    time.sleep(2)
    tel = _find(tab, 'css=input[type=text]', 'css=input[placeholder*=手机]', timeout=5)
    if not tel:
        logger.info('广告狂人失败：未找到手机号输入框'); return None
    tel.input(phone)
    img = _find(tab, 'css=form img', timeout=4)
    cap = _find(tab, 'css=form input[type=text]', timeout=4)
    btn = _find(tab, 'text=获取验证码', 'text=发送验证码', timeout=4)
    if dry_run:
        logger.info('广告狂人 dry-run 通过'); return None
    if not (img and cap and btn):
        logger.info('广告狂人失败：未找到验证码/发送按钮'); return None
    return _solve_char(tab, img, cap, btn, '广告狂人', phone, 'sendRegisterCode',
                       ranges=6, timeout=12, attempts=4,
                       ok=lambda b: '10000' in str(b))


def feemoo(tab, browser, phone, dry_run=True):
    """89 feemoo：登录页当前为扫码/账号密码（rtItem 切「注册」或短信登录入口），
    原手机号+阿里云滑块链路需先切到短信登录；按容错尝试。"""
    tab.get('https://www.feemoo.com/login', timeout=25)
    time.sleep(3)
    # 尝试切注册/短信登录 tab
    for sel in ('css=.rtItem:contains(注册)', 'text=短信登录', 'text=手机登录', 'text=验证码登录'):
        e = _find(tab, sel, timeout=2)
        if e:
            _click(e)
            time.sleep(1)
            break
    tel = _find(tab, 'css=input[placeholder*=手机]', 'css=input[type=tel]', timeout=5)
    if not tel:
        logger.info('feemoo失败：未找到手机号输入框（当前仅扫码/账号登录）'); return None
    tel.input(phone)
    btn = _find(tab, 'text=获取验证码', 'text=发送验证码', timeout=4)
    if dry_run:
        logger.info('feemoo dry-run 通过'); return None
    if not btn:
        logger.info('feemoo失败：未找到发送按钮'); return None
    return _send(tab, 'feemoo', phone, 'phoneLoginCode', lambda: _click(btn), timeout=12)


def sspai(tab, browser, phone, dry_run=True):
    """90 少数派 sspai：登录页 input.phone__input 填号 -> 点「登录 / 注册」
    -> 弹阿里云验证码 2.0 的「点击验证」复选框（#aliyunCaptcha-checkbox-icon，
    不是滑块，也不是滑动条）-> 点一下即「验证通过」并自动发
    /api/v1/user/phone/verify/code/login/verify/code/send -> {'error': 0}。"""
    tab.get('https://sspai.com/login', timeout=25)
    time.sleep(3)
    tel = _find(tab, 'css=input.phone__input', 'css=input[name=username]',
                'css=.comp__PhoneInput input', timeout=6)
    if not tel:
        logger.info('少数派失败：未找到手机号输入框'); return None
    try:
        tel.click()
        time.sleep(0.3)
    except Exception:
        pass
    tel.input(phone)
    time.sleep(0.5)
    btn = _find(tab, 'text=登录 / 注册', timeout=5)
    if dry_run:
        logger.info('少数派 dry-run 通过'); return None
    if not btn:
        logger.info('少数派失败：未找到登录按钮'); return None
    # 点登录 -> 弹阿里云「点击验证」面板
    _click(btn)
    time.sleep(2.5)
    box = _find(tab, '#aliyunCaptcha-checkbox-icon', '#aliyunCaptcha-checkbox-wrapper',
                '#aliyunCaptcha-checkbox-body', timeout=8)
    if not box:
        logger.info('少数派失败：未出现阿里云点击验证框'); return None

    def _verify():
        try:
            tab.actions.move_to(box)
            time.sleep(0.2)
        except Exception:
            pass
        _click(box)

    return _send(tab, '少数派', phone, 'code/send', _verify, timeout=14)
