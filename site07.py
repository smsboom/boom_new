# -*- coding: utf-8 -*-
"""site07.py：站点 61-70（原 input.py 的 a7~j7）。
2026-12-09 本地无头浏览器逐站探查后重写：能定位真实接口的按真实链路发码，
不可达/反复弹窗的站点保留结构并做容错，日志说明原因。"""
import time
import requests
from common import logger, mask_phone
try:
    from captcha import solve_slider, HAS_CV2
except Exception:
    solve_slider, HAS_CV2 = None, False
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
    """监听 target -> 点击 -> 读响应 body，统一日志。target 可为字符串或 URL 列表。"""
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


def yiihuu(tab, browser, phone, dry_run=True):
    """61 翼狐(翼虎)：登录弹窗在 iframe #J_iframe(passport.yiihuu.com)，
    内填 #J_phone -> 阿里云滑动条(拖到最右) -> 点 span.obtain 获取验证码，
    接口 https://passport.yiihuu.com/js-api.php。"""
    tab.get('https://www.yiihuu.com/', timeout=25)
    time.sleep(2)
    try:
        x = tab.ele('css=#gp-closeBtn', timeout=2)
        if x:
            x.click()
            time.sleep(0.5)
    except Exception:
        pass
    reg = _find(tab, 'css=#home span.register', 'css=span.register', timeout=4)
    if not reg:
        logger.info('翼狐失败：未找到注册入口'); return None
    _click(reg)
    time.sleep(2)
    frame = _find(tab, 'css=#J_iframe', timeout=5)
    if not frame:
        logger.info('翼狐失败：未找到登录 iframe'); return None
    tel = frame.ele('css=#J_phone', timeout=4)
    if not tel:
        logger.info('翼狐失败：未找到手机号输入框'); return None
    tel.input(phone)
    if dry_run:
        logger.info('翼狐 dry-run 通过'); return None
    # 阿里云纯滑动条（无拼图背景）：用 CDP/坐标拖动 #aliyunCaptcha-sliding-slider 到最右
    try:
        slider = frame.ele('css=#aliyunCaptcha-sliding-slider', timeout=2)
        if slider:
            box = frame.ele('css=#aliyunCaptcha-sliding-body', timeout=2)
            width = int(box.rect.size[0]) if box else 260
            tab.actions.move_to(slider)
            tab.actions.hold()
            step = 8
            for i in range(1, step + 1):
                tab.actions.move(int(width * i / step), 0, duration=0.05)
            tab.actions.release()
            time.sleep(2)
    except Exception as ex:
        logger.info(f'翼狐滑块跳过：{type(ex).__name__}: {ex}')
    # 监听在 iframe 内点击，包仍在主 tab.listen
    return _send(tab, '翼狐', phone, 'js-api.php',
                 lambda: _click(_find(frame, 'css=span.obtain', 'text=获取验证码', timeout=4)),
                 timeout=14)


def kaola(tab, browser, phone, dry_run=True):
    logger.info('kaola已跳过：站点失效/无入口，直接返回失败'); return None
    """62 考拉：登录页同意协议 -> 短信登录 tab -> #fm-sms-login-id -> send.do。
    本地出口 DNS 偶发不通，云端出口正常。"""
    tab.get('https://account.kaola.com/login.html', timeout=25)
    time.sleep(2)
    if 'chrome-error' in (tab.url or ''):
        logger.info('考拉失败：站点不可达'); return None
    agree = _find(tab, 'css=button.agree-proto', timeout=4)
    if agree:
        _click(agree); time.sleep(1)
    sms = _find(tab, 'css=#login > div.corner-icon-view.view-type-sms > i', 'css=.view-type-sms', timeout=4)
    if sms:
        _click(sms); time.sleep(1)
    tel = _find(tab, 'css=#fm-sms-login-id', timeout=4)
    if not tel:
        logger.info('考拉失败：未找到手机号输入框'); return None
    tel.input(phone)
    if dry_run:
        logger.info('考拉 dry-run 通过'); return None
    return _send(tab, '考拉', phone, 'send.do',
                 lambda: _click(_find(tab, 'css=#login-form div.send-btn a', 'text=获取验证码', timeout=4)),
                 timeout=14)


def heimaohui(tab, browser, phone, dry_run=True):
    """63 黑猫会：注册页填手机号 -> span.sendClass 发送验证码，
    接口 api.heimaohui.com/api/userv2/sendCaptcha。"""
    tab.get('https://www.heimaohui.com/register', timeout=25)
    time.sleep(2)
    tel = _find(tab, 'css=input[placeholder="请输入手机号"]', timeout=5)
    if not tel:
        logger.info('黑猫会失败：未找到手机号输入框'); return None
    tel.input(phone)
    if dry_run:
        logger.info('黑猫会 dry-run 通过'); return None
    return _send(tab, '黑猫会', phone, 'sendCaptcha',
                 lambda: _click(_find(tab, 'css=span.sendClass', 'text=发送验证码', timeout=4)),
                 timeout=14)


def c3yun(tab, browser, phone, dry_run=True):
    """64 3C云：注册页 #phoneInp -> OCR 图形验证码 #allow_register_phone_captcha
    填入 #captcha_allow_register_phone_captcha -> 勾协议 -> 获取验证码，
    接口 POST /register_phone_send。"""
    tab.get('https://www.3cccy.com/register', timeout=25)
    time.sleep(2)
    tel = _find(tab, 'css=#phoneInp', timeout=5)
    if not tel:
        logger.info('3C云失败：未找到手机号输入框'); return None
    tel.input(phone)
    if dry_run:
        logger.info('3C云 dry-run 通过'); return None
    # 图形验证码 OCR（截图走内存 bytes，不落盘污染仓库）
    if ddddocr:
        try:
            img = tab.ele('css=#allow_register_phone_captcha', timeout=3)
            if img:
                raw = img.get_screenshot()
                if isinstance(raw, str):  # 老版本返回路径
                    raw = open(raw, 'rb').read()
                ocr = ddddocr.DdddOcr(show_ad=False)
                ocr.set_ranges(3)
                code = ocr.classification(raw)
                if isinstance(code, dict):
                    code = ''.join(code['charsets'][i.index(max(i))] for i in code['probability'])
                logger.info(f'3C云 OCR 识别：{code}')
                cap = _find(tab, 'css=#captcha_allow_register_phone_captcha', timeout=3)
                if cap:
                    cap.input(code)
        except Exception as ex:
            logger.info(f'3C云 OCR 跳过：{type(ex).__name__}: {ex}')
    agree = _find(tab, 'css=#agreePrivacy', timeout=2)
    if agree:
        try:
            if not agree.is_checked():
                agree.click(by_js=True)
        except Exception:
            _click(agree)
    return _send(tab, '3C云', phone, 'register_phone_send',
                 lambda: _click(_find(tab, 'text=获取验证码', timeout=4)),
                 timeout=14)


def jcloud(tab, browser, phone, dry_run=True):
    """65 交大云：注册页 #phone -> div.btn.send 发送验证码，
    接口 POST /api/contrib/captcha/ 返回脱敏手机号。"""
    tab.get('https://home.jcloud.sjtu.edu.cn/register/', timeout=25)
    time.sleep(2)
    tel = _find(tab, 'css=#phone', timeout=5)
    if not tel:
        logger.info('交大云失败：未找到手机号输入框'); return None
    tel.input(phone)
    if dry_run:
        logger.info('交大云 dry-run 通过'); return None
    return _send(tab, '交大云', phone, 'captcha',
                 lambda: _click(_find(tab, 'css=div.btn.send', 'text=发送验证码', timeout=4)),
                 timeout=14)


def bemfa(tab, browser, phone, dry_run=True):
    """66 巴法云：点立即注册 -> 手机注册 tab -> #input-21 手机号 + 密码 ->
    点注册按钮，接口 POST go.bemfa.com/v3/regisPhone -> code:0 OK（注册即发码）。"""
    tab.get('https://cloud.bemfa.com/web/user/index/', timeout=25)
    time.sleep(2)
    reg = _find(tab, 'text=立即注册', timeout=5)
    if not reg:
        logger.info('巴法云失败：未找到立即注册入口'); return None
    _click(reg); time.sleep(2)
    tel = _find(tab, 'css=input[type=tel]', 'css=#input-21', timeout=5)
    if not tel:
        logger.info('巴法云失败：未找到手机号输入框'); return None
    tel.input(phone)
    try:
        pwd = tab.ele('css=#input-23', timeout=2)
        if pwd:
            pwd.input('abcd456753')
        pwd2 = tab.ele('css=#input-25', timeout=2)
        if pwd2:
            pwd2.input('abcd456753')
    except Exception:
        pass
    if dry_run:
        logger.info('巴法云 dry-run 通过'); return None
    return _send(tab, '巴法云', phone, 'regisPhone',
                 lambda: _click(_find(tab, 'css=button.bg-blue-darken-3', 'text=注册', timeout=4)),
                 timeout=14)


def youyan3d(tab, browser, phone, dry_run=True):
    """67 有言：登录页点「其他登录方式」-> 验证码登录 ->
    切 tab 后需重新勾协议（Vue 重渲染会重置协议状态）-> 填手机号 ->
    点获取验证码，接口 POST apis.youyan.xyz/user/mobile/send_sms_code/ -> error_code:0。"""
    tab.get('https://www.youyan3d.com/login', timeout=25)
    time.sleep(2)
    sw = _find(tab, 'css=button.login-form__switch-mode', timeout=5)
    if sw:
        _click(sw)  # 先真实点击，失败回退 JS
        time.sleep(2)
    # 切换后若仍无手机号框，用 JS 强点（云端 4.1.1.4 真实点击有时不切换）
    if not _find(tab, 'css=input[placeholder="请输入手机号"]', timeout=2):
        tab.run_js("""const b=document.querySelector('button.login-form__switch-mode');if(b)b.click();""")
        time.sleep(2)
    # 点验证码登录 tab（默认可能停在密码登录）
    tab.run_js("""const e=[...document.querySelectorAll('button')].find(x=>(x.textContent||'').trim()==='验证码登录');if(e)e.click();""")
    time.sleep(1)
    # 切 tab 后重新勾协议（Vue 重渲染会重置）
    try:
        tab.run_js("""const e=document.querySelector('input.x-checkbox__input');if(e&&!e.checked)e.click();""")
    except Exception:
        pass
    tel = _find(tab, 'css=input[placeholder="请输入手机号"]', timeout=6)
    if not tel:
        logger.info('有言失败：未找到手机号输入框'); return None
    tel.input(phone)
    if dry_run:
        logger.info('有言 dry-run 通过'); return None
    return _send(tab, '有言', phone, 'send_sms_code',
                 lambda: tab.run_js("""const b=document.querySelector('button.captcha-input__button');if(b){b.click();return true}return false"""),
                 timeout=14)


def qgyyzs(tab, browser, phone, dry_run=True):
    """68 环球医疗器械：注册页 #Mobile -> #sendbutton（有自定义滑块），
    接口 /SendSmsYzm。"""
    tab.get('https://ylqx.qgyyzs.net/business/registerinfo.asp', timeout=25)
    time.sleep(2)
    tel = _find(tab, 'css=#Mobile', timeout=5)
    if not tel:
        logger.info('环球医疗失败：未找到手机号输入框'); return None
    tel.input(phone)
    if dry_run:
        logger.info('环球医疗 dry-run 通过'); return None
    btn = _find(tab, 'css=#sendbutton', timeout=4)
    return _send(tab, '环球医疗', phone, 'SendSmsYzm',
                 lambda: _click(btn), timeout=14)


def zuiyouliao(tab, browser, phone, dry_run=True):
    """69 最有料：注册页 /main/Reg 填手机号 -> 获取验证码，接口 /sendCode。
    站点本地反复弹 alert，做容错。"""
    tab.get('https://www.zuiyouliao.com/main/Reg', timeout=25)
    time.sleep(2)
    tel = _find(tab, 'css=#Reg input', 'css=input[placeholder*=手机]', timeout=4)
    if not tel:
        logger.info('最有料失败：未找到手机号输入框（页面反复弹窗）'); return None
    tel.input(phone)
    if dry_run:
        logger.info('最有料 dry-run 通过'); return None
    return _send(tab, '最有料', phone, 'sendCode',
                 lambda: _click(_find(tab, 'text=获取验证码', 'text=发送验证码', timeout=4)),
                 timeout=14)


def cttamsc(tab, browser, phone, dry_run=True):
    """70 乒协：注册页 #register_form_telephone -> 勾协议 -> 点 span 获取验证码，
    接口 POST /api/sms/sendMsg -> code:100 成功。"""
    tab.get('https://www.cttamsc.cn/register', timeout=25)
    time.sleep(2)
    tel = _find(tab, 'css=#register_form_telephone', timeout=5)
    if not tel:
        logger.info('乒协失败：未找到手机号输入框'); return None
    tel.input(phone)
    try:
        cb = tab.ele('css=input.ant-checkbox-input', timeout=2)
        if cb:
            cb.click(by_js=True)
    except Exception:
        pass
    if dry_run:
        logger.info('乒协 dry-run 通过'); return None
    return _send(tab, '乒协', phone, 'sendMsg',
                 lambda: tab.run_js("""const e=[...document.querySelectorAll('span')].find(x=>(x.textContent||'').trim()==='获取验证码');if(e){e.click();return true}return false"""),
                 timeout=14)
