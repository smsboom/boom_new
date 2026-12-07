import time
import os
import requests
from common import logger, mask_phone

# ===== 临时诊断：云端验证通过后删除 =====
SITE04_DEBUG = True
SITE04_DEBUG_DIR = 'site04_debug'


def _diag(msg):
    logger.info('[DIAG][site04] ' + str(msg))


def _dump(tab, tag):
    if not SITE04_DEBUG:
        return
    try:
        _diag(f'{tag} url={tab.url} title={tab.title}')
        _diag(f'{tag} TEXT=' + str(tab.run_js("return document.body.innerText.replace(/\\n+/g,' | ').slice(0,1800)")))
        _diag(f'{tag} INPUTS=' + str(tab.run_js("""return Array.from(document.querySelectorAll('input')).map(e=>({id:e.id,name:e.name,ph:e.placeholder,type:e.type,val:e.value,vis:e.getBoundingClientRect().width>0}))""")))
        _diag(f'{tag} CLICKABLE=' + str(tab.run_js("""return Array.from(document.querySelectorAll('a,button,span,div')).filter(e=>{const r=e.getBoundingClientRect();return r.width>0&&e.children.length===0&&(e.textContent||'').trim()}).slice(0,60).map(e=>({tag:e.tagName,txt:(e.textContent||'').trim().slice(0,24),id:e.id,cls:String(e.className||'').slice(0,40)}))""")))
    except Exception as e:
        _diag(f'dump {tag} failed: {type(e).__name__}: {e}')


def _snap(tab, tag):
    if not SITE04_DEBUG:
        return
    try:
        os.makedirs(SITE04_DEBUG_DIR, exist_ok=True)
        tab.get_screenshot(path=SITE04_DEBUG_DIR, name=f'{tag}.png', full_page=True)
        with open(os.path.join(SITE04_DEBUG_DIR, f'{tag}.html'), 'w', encoding='utf-8') as f:
            f.write(tab.html)
        _diag(f'snap {tag} saved')
    except Exception as e:
        _diag(f'snap {tag} failed: {type(e).__name__}: {e}')


def _fail(tab, msg, tag):
    logger.info(msg)
    _dump(tab, tag)
    _snap(tab, tag)
    return None


def _read_body(pkt, site, phone):
    """从监听包里安全读取响应体，并写日志。"""
    if not pkt:
        logger.info(f'{site}失败：未拿到响应')
        return None
    try:
        body = pkt.response.body
    except Exception as e:
        logger.info(f'{site}失败：响应体读取失败 {e}')
        return None
    logger.info(f'----{site}{mask_phone(phone)}----：{body}')
    return body


def aippt(tab, browser, phone, dry_run=True):
    """AI PPT：注册弹窗切短信登录 -> users/sms/send"""
    tab.get('https://www.aippt.cn/?seller=xmp')
    time.sleep(2)
    entry = tab.ele('css=#__nuxt > header > div > div.buttons > button.register-button', timeout=8)
    if not entry:
        _fail(tab, 'AI PPT失败：未找到注册入口', 'f01'); return None
    entry.click()
    switch = tab.ele(
        'css=body > div:nth-child(12) > div > div.ant-modal-wrap.dialog-login-home.ant-modal-centered > div > div.ant-modal-content > div > div > div.dialog-login-content > div.dialog-login-change-group > div:nth-child(1)',
        timeout=6)
    if switch:
        switch.click()
    time.sleep(1)
    tel = tab.ele('css=#custom-validation_account', timeout=8)
    if not tel:
        _fail(tab, 'AI PPT失败：未找到手机号输入框', 'f02'); return None
    tel.input(phone)
    if dry_run:
        logger.info('AI PPT dry-run 通过'); return None

    tab.listen.start(targets='https://www.aippt.cn/users/sms/send')
    try:
        btn = tab.ele(
            'css=body > div:nth-child(12) > div > div.ant-modal-wrap.dialog-login-home.ant-modal-centered > div > div.ant-modal-content > div > div > div.dialog-login-content > div.dialog-login-content-inner > form > div:nth-child(2) > div > div > div > button > span',
            timeout=6)
        if not btn:
            _fail(tab, 'AI PPT失败：未找到获取验证码按钮', 'f03'); return None
        btn.click()
        pkt = tab.listen.wait(timeout=12)
    except Exception as e:
        logger.info(f'AI PPT失败：{type(e).__name__}: {e}')
        pkt = None
    finally:
        tab.listen.stop()
    return _read_body(pkt, 'AI PPT', phone)


def aihaoji(tab, browser, phone, dry_run=True):
    """AI好记：头部登录 -> 验证码登录 -> api/v1/user/mobile/send_sms"""
    tab.get('https://aihaoji.com/zh?utm_source=pidoutv&utm_medium=referral')
    time.sleep(2)
    entry = tab.ele(
        r'css=body > div > div > header.fixed.top-0.z-40.w-full.bg-background > div.flex.h-16.items-center.w-full.px-\[130px\] > div > div > button.Header_buttonStyle__WagzW',
        timeout=8)
    if not entry:
        _fail(tab, 'AI好记失败：未找到登录入口', 'f04'); return None
    entry.click(by_js=True)
    sms_login = tab.ele('text=验证码登录', timeout=6)
    if not sms_login:
        _fail(tab, 'AI好记失败：未找到验证码登录', 'f05'); return None
    sms_login.click()

    send_ele = tab.ele('text=获取验证码', timeout=6)
    if not send_ele:
        _fail(tab, 'AI好记失败：未找到获取验证码按钮', 'f06'); return None
    tel = send_ele.parent().parent().prev().child()
    if not tel:
        _fail(tab, 'AI好记失败：未找到手机号输入框', 'f07'); return None
    tel.input(phone)
    if dry_run:
        logger.info('AI好记 dry-run 通过'); return None

    tab.listen.start(targets='https://aihaoji.com/api/v1/user/mobile/send_sms')
    try:
        send_ele.click()
        pkt = tab.listen.wait(timeout=12)
    except Exception as e:
        logger.info(f'AI好记失败：{type(e).__name__}: {e}')
        pkt = None
    finally:
        tab.listen.stop()
    return _read_body(pkt, 'AI好记', phone)


def wanxing(tab, browser, phone, dry_run=True):
    """万兴(喵影)：注册切验证码登录 -> accounts.wondershare.cn/api/v3/mobile/captcha"""
    tab.get('https://miao.wondershare.cn/?ref=pidoutv.com')
    time.sleep(2)
    entry = tab.ele('css=#getRegisterUrl', timeout=8)
    if not entry:
        _fail(tab, '万兴失败：未找到注册入口', 'f08'); return None
    entry.click(by_js=True)
    time.sleep(1)
    try:
        entry.click(by_js=True)
    except Exception:
        pass
    time.sleep(1)
    tel = tab.ele('css=#pane-verify-code > div > form > div:nth-child(1) > div > div > input', timeout=8)
    if not tel:
        _fail(tab, '万兴失败：未找到手机号输入框', 'f09'); return None
    tel.input(phone)
    slider = tab.ele(
        'css=body > div:nth-child(3) > div.pages > div > div > div.pages_main > div > form > div > div > div > div > div > svg > use',
        timeout=6)
    if slider:
        slider.click()
    if dry_run:
        logger.info('万兴 dry-run 通过'); return None

    tab.listen.start(targets='https://accounts.wondershare.cn/api/v3/mobile/captcha')
    try:
        btn = tab.ele('css=#pane-verify-code > div > form > div:nth-child(2) > div > div > span > span > div > span', timeout=6)
        if not btn:
            _fail(tab, '万兴失败：未找到获取验证码按钮', 'f10'); return None
        btn.click()
        pkt = tab.listen.wait(timeout=12)
    except Exception as e:
        logger.info(f'万兴失败：{type(e).__name__}: {e}')
        pkt = None
    finally:
        tab.listen.stop()
    return _read_body(pkt, '万兴', phone)


def jiuyou(tab, browser, phone, dry_run=True):
    """九游：登录页填手机号 -> 点发送后用倒计时判断"""
    tab.get('https://member.9game.cn/pages/login/pc?bizId=jiuyou&appCode=JIUYOU_PC')
    time.sleep(2)
    tel = tab.ele(
        'css=#root > div > div > div > div.PCLogin--tabContent--OPAtdA0 > div > div.mt-input.mt-input--small.mt-input--normal.components--phoneInput--neZeX9j > div.mt-input-textinput-wrapper > input',
        timeout=8)
    if not tel:
        _fail(tab, '九游失败：未找到手机号输入框', 'f11'); return None
    tel.input(phone)
    if dry_run:
        logger.info('九游 dry-run 通过'); return None

    countdown = tab.ele(
        'css=#root > div > div > div > div.PCLogin--tabContent--OPAtdA0 > div > div.mt-input.mt-input--small.mt-input--normal.components--passwordInput--uDpxs0v > div.mt-input-items.mt-input-items--small > div > div',
        timeout=6)
    if not countdown:
        _fail(tab, '九游失败：未找到倒计时元素', 'f12'); return None
    countdown.click()
    confirm = tab.ele(
        'css=#root > div.rax-view-v2.Dialog--container--B0AyOJy > div.rax-view-v2.Dialog--dialog--Cb2PY8K > div.rax-view-v2.Dialog--dialog-footer--q6z0Z26 > div.rax-view-v2.Dialog--dialog-right-btn--iakKbwy',
        timeout=6)
    if confirm:
        confirm.click()
    time.sleep(3)
    txt = countdown.text or ''
    logger.info(f'----九游{mask_phone(phone)}----：验证码剩余时间{txt}')
    return {'site': '九游', 'countdown': txt} if txt else None


def youtang(tab, browser, phone, dry_run=True):
    """右糖(lightmv)：登录弹窗切短信登录 -> aw.aoscdn.com/.../captcha"""
    tab.get('https://lightmv.cn/')
    time.sleep(2)
    entry = tab.ele('css=body > div.lightmv-layout > header > div > div.lightmv-header__menu > button > span', timeout=8)
    if not entry:
        _fail(tab, '右糖失败：未找到登录入口', 'f13'); return None
    entry.click()
    switch = tab.ele(
        'css=#modals-container > div > div > div.v--modal-box.v--modal > div.lightmv-account > div.lightmv-account__login-switch.is-qrcode-login',
        timeout=6)
    if not switch:
        _fail(tab, '右糖失败：未找到短信登录切换', 'f14'); return None
    switch.click()
    tel = tab.ele(
        'css=#modals-container > div > div > div.v--modal-box.v--modal > div.lightmv-account > div.lightmv-account__password-less-login-form > div.lightmv-password-less-login-form > form > div:nth-child(1) > div > div > input',
        timeout=8)
    if not tel:
        _fail(tab, '右糖失败：未找到手机号输入框', 'f15'); return None
    tel.input(phone)
    if dry_run:
        logger.info('右糖 dry-run 通过'); return None

    tab.listen.start(targets='https://aw.aoscdn.com/base/passport/v1/api/captcha')
    try:
        btn = tab.ele(
            'css=#modals-container > div > div > div.v--modal-box.v--modal > div.lightmv-account > div.lightmv-account__password-less-login-form > div.lightmv-password-less-login-form > form > div.el-form-item.el-form-item--feedback.is-required > div > div > div > button > span > span',
            timeout=6)
        if not btn:
            _fail(tab, '右糖失败：未找到获取验证码按钮', 'f16'); return None
        btn.click()
        pkt = tab.listen.wait(timeout=12)
    except Exception as e:
        logger.info(f'右糖失败：{type(e).__name__}: {e}')
        pkt = None
    finally:
        tab.listen.stop()
    return _read_body(pkt, '右糖', phone)


def dmxm(tab, browser, phone, dry_run=True):
    """大米小米：直接请求 data.mijiaoyu.cn/service/sms/send"""
    if dry_run:
        logger.info('大米小米 dry-run 通过'); return None
    headers = {
        'accept': 'application/json, text/plain, */*',
        'accept-language': 'zh-CN,zh;q=0.9,en;q=0.8',
        'origin': 'https://www.dmhxm.com',
        'referer': 'https://www.dmhxm.com/',
        'sec-fetch-dest': 'empty',
        'sec-fetch-mode': 'cors',
        'sec-fetch-site': 'cross-site',
        'user-agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/133.0.0.0 Safari/537.36',
    }
    try:
        response = requests.get('https://data.mijiaoyu.cn/service/sms/send',
                                params={'mobile': phone, 'type': '2'}, headers=headers, timeout=12)
        res = response.json()
    except Exception as e:
        logger.info(f'大米小米失败：{type(e).__name__}: {e}')
        return None
    logger.info(f'----大米小米{mask_phone(phone)}----：{res}')
    return res


def sina(tab, browser, phone, dry_run=True):
    """手机新浪：注册页填手机号 -> signup/ajspn"""
    tab.get('https://login.sina.com.cn/signup/signup?entry=blog&srcuid=2037345837&src=blogicp')
    time.sleep(2)
    tel = tab.ele('css=#phone-form > div:nth-child(3) > div.ipt > input', timeout=8)
    if not tel:
        _fail(tab, '手机新浪失败：未找到手机号输入框', 'f17'); return None
    tel.input(phone)
    pwd = tab.ele('css=#phone-form > div:nth-child(4) > div.ipt > input', timeout=6)
    if pwd:
        pwd.input('abcd1234!aa')
    agree = tab.ele('css=#phone-form > div.info_list.clearfix.fav_tags > div.ipt.checklst > label:nth-child(5) > input', timeout=6)
    if agree:
        agree.click()
    if dry_run:
        logger.info('手机新浪 dry-run 通过'); return None

    tab.listen.start(targets='https://login.sina.com.cn/signup/ajspn')
    try:
        btn = tab.ele('css=#phone-form > div:nth-child(6) > div.ipt.active > a > span', timeout=6)
        if not btn:
            _fail(tab, '手机新浪失败：未找到注册按钮', 'f18'); return None
        btn.click()
        pkt = tab.listen.wait(timeout=12)
    except Exception as e:
        logger.info(f'手机新浪失败：{type(e).__name__}: {e}')
        pkt = None
    finally:
        tab.listen.stop()
    return _read_body(pkt, '手机新浪', phone)


def hikvision(tab, browser, phone, dry_run=True):
    """海康威视：项目咨询表单填手机号 -> PhoneValidate"""
    tab.get('https://www.hikvision.com/cn/all-forms/Project-consultation/')
    time.sleep(2)
    tel = tab.ele('css=#txtContactPhone', timeout=8)
    if not tel:
        _fail(tab, '海康威视失败：未找到手机号输入框', 'f19'); return None
    tel.input(phone)
    if dry_run:
        logger.info('海康威视 dry-run 通过'); return None

    tab.listen.start(targets='PhoneValidate&phoneNumber')
    try:
        btn = tab.ele('css=#enquiry-form > article > article > div:nth-child(4) > div > a', timeout=6)
        if not btn:
            _fail(tab, '海康威视失败：未找到提交按钮', 'f20'); return None
        btn.click()
        pkt = tab.listen.wait(timeout=12)
    except Exception as e:
        logger.info(f'海康威视失败：{type(e).__name__}: {e}')
        pkt = None
    finally:
        tab.listen.stop()
    return _read_body(pkt, '海康威视', phone)


def wysz(tab, browser, phone, dry_run=True):
    """网易数字：免费试用页填手机号 -> /sendCode"""
    tab.get('https://grow.163.com/free-try?business=%E6%95%B0%E6%99%BA&title=general')
    time.sleep(2)
    tel = tab.ele('css=#phone', timeout=8)
    if not tel:
        _fail(tab, '网易数字失败：未找到手机号输入框', 'f21'); return None
    tel.input(phone)
    if dry_run:
        logger.info('网易数字 dry-run 通过'); return None

    tab.listen.start(targets='/sendCode')
    try:
        btn = tab.ele(
            'css=#app-react-container > div > div > div > div > div.right-content > form > div:nth-child(4) > div > div > span > div > div.fishd-col-8 > button',
            timeout=6)
        if not btn:
            _fail(tab, '网易数字失败：未找到获取验证码按钮', 'f22'); return None
        btn.click()
        pkt = tab.listen.wait(timeout=12)
    except Exception as e:
        logger.info(f'网易数字失败：{type(e).__name__}: {e}')
        pkt = None
    finally:
        tab.listen.stop()
    return _read_body(pkt, '网易数字', phone)


def amishow(tab, browser, phone, dry_run=True):
    """跨境(amishow)：注册页填手机号 -> register_verify"""
    tab.get('https://www.amishow.com/register')
    time.sleep(2)
    tel = tab.ele('css=body > div.content.clearfix > div > div > div > form > div:nth-child(3) > input', timeout=8)
    if not tel:
        _fail(tab, '跨境失败：未找到手机号输入框', 'f23'); return None
    tel.input(phone)
    if dry_run:
        logger.info('跨境 dry-run 通过'); return None

    tab.listen.start(targets='https://www.amishow.com/register_verify')
    try:
        btn = tab.ele('css=body > div.content.clearfix > div > div > div > form > div:nth-child(4) > button:nth-child(3)', timeout=6)
        if not btn:
            _fail(tab, '跨境失败：未找到获取验证码按钮', 'f24'); return None
        btn.click()
        pkt = tab.listen.wait(timeout=12)
    except Exception as e:
        logger.info(f'跨境失败：{type(e).__name__}: {e}')
        pkt = None
    finally:
        tab.listen.stop()
    return _read_body(pkt, '跨境', phone)
