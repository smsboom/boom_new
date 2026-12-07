import time
import os
import requests
from common import logger, mask_phone

# ===== 临时诊断：云端验证通过后删除 =====
SITE04_DEBUG = True
SITE04_DEBUG_DIR = 'site04_debug'


def _diag(msg):
    logger.info('[DIAG][aippt] ' + str(msg))


def _dump(tab, tag):
    if not SITE04_DEBUG:
        return
    try:
        _diag(f'{tag} url={tab.url} title={tab.title}')
        _diag(f'{tag} TEXT=' + str(tab.run_js("return document.body.innerText.replace(/\\n+/g,' | ').slice(0,2000)")))
        _diag(f'{tag} INPUTS=' + str(tab.run_js("""return Array.from(document.querySelectorAll('input')).map(e=>({id:e.id,name:e.name,ph:e.placeholder,type:e.type,val:e.value,vis:e.getBoundingClientRect().width>0}))""")))
        _diag(f'{tag} CLICKABLE=' + str(tab.run_js("""return Array.from(document.querySelectorAll('a,button,span,div')).filter(e=>{const r=e.getBoundingClientRect();return r.width>0&&e.children.length===0&&(e.textContent||'').trim()}).slice(0,80).map(e=>({tag:e.tagName,txt:(e.textContent||'').trim().slice(0,24),id:e.id,cls:String(e.className||'').slice(0,40),x:Math.round(e.getBoundingClientRect().x),y:Math.round(e.getBoundingClientRect().y)}))""")))
    except Exception as e:
        _diag(f'dump {tag} failed: {type(e).__name__}: {e}')


def _snap(tab, tag):
    if not SITE04_DEBUG:
        return
    try:
        os.makedirs(SITE04_DEBUG_DIR, exist_ok=True)
        tab.get_screenshot(path=SITE04_DEBUG_DIR, name=f'{tag}.png', full_page=False)
        with open(os.path.join(SITE04_DEBUG_DIR, f'{tag}.html'), 'w', encoding='utf-8') as f:
            f.write(tab.html)
        _diag(f'snap {tag} saved')
    except Exception as e:
        _diag(f'snap {tag} failed: {type(e).__name__}: {e}')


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
    """AI PPT：首页右上角免费注册 -> 弹窗里切短信验证码登录 -> 获取验证码。"""
    tab.get('https://www.aippt.cn/?seller=xmp')
    time.sleep(3)
    entry = tab.ele('css=button.btn-register', timeout=8)
    if not entry:
        entry = tab.ele('text=免费注册', timeout=5)
    if not entry:
        logger.info('AI PPT失败：未找到免费注册入口'); return None
    try:
        entry.click()
    except Exception:
        entry.click(by_js=True)
    time.sleep(2)
    _snap(tab, 'aippt_r2_modal')

    frames = []
    try:
        frames = tab.get_frames()
    except Exception as e:
        _diag(f'get_frames failed: {e}')
    _diag(f'frames count={len(frames)}')
    for idx, f in enumerate(frames):
        try:
            _diag(f'FRAME {idx} url={f.url} title={f.title} html_len={len(f.html)}')
            txt = f.run_js("return document.body.innerText.replace(/\\n+/g,' | ').slice(0,1200)")
            _diag(f'FRAME {idx} TEXT={txt}')
            _diag(f'FRAME {idx} INPUTS=' + str(f.run_js("""return Array.from(document.querySelectorAll('input')).map(e=>({id:e.id,name:e.name,ph:e.placeholder,type:e.type,vis:e.getBoundingClientRect().width>0}))""")))
        except Exception as e:
            _diag(f'FRAME {idx} dump failed: {type(e).__name__}: {e}')

    target = None
    candidates = ('手机号注册', '切换短信验证码登录', '短信验证码登录', '验证码登录')
    for f in frames:
        for txt in candidates:
            e = f.ele('text=' + txt, timeout=2)
            if e:
                _diag(f'target found in frame: {txt}')
                target = e
                break
        if target:
            break
    if not target:
        for txt in candidates:
            e = tab.ele('text=' + txt, timeout=2)
            if e:
                _diag(f'target found in page: {txt}')
                target = e
                break
    if not target:
        _dump(tab, 'aippt_r2_no_target')
        logger.info('AI PPT失败：未找到短信验证码登录入口'); return None

    tab.listen.start()
    try:
        try:
            target.click()
        except Exception:
            target.click(by_js=True)
        time.sleep(2)
        _snap(tab, 'aippt_r2_after_tab')
        frames2 = tab.get_frames()
        _diag(f'frames2 count={len(frames2)}')
        for idx, f in enumerate(frames2):
            try:
                _diag(f'FRAME2 {idx} TEXT=' + str(f.run_js("return document.body.innerText.replace(/\\n+/g,' | ').slice(0,1200)")))
                _diag(f'FRAME2 {idx} INPUTS=' + str(f.run_js("""return Array.from(document.querySelectorAll('input')).map(e=>({id:e.id,name:e.name,ph:e.placeholder,type:e.type,vis:e.getBoundingClientRect().width>0}))""")))
            except Exception as e:
                _diag(f'FRAME2 {idx} dump failed: {e}')

        tel = None
        for f in frames2:
            for sel in ('css=input[placeholder*="手机"]', 'css=input[type=tel]'):
                e = f.ele(sel, timeout=2)
                if e:
                    tel = e
                    break
            if tel:
                break
        if not tel:
            for sel in ('css=input[placeholder*="手机"]', 'css=input[type=tel]'):
                tel = tab.ele(sel, timeout=2)
                if tel:
                    break
        if not tel:
            logger.info('AI PPT失败：未找到手机号输入框'); return None
        tel.input(phone)
        _snap(tab, 'aippt_r2_filled')

        btn = None
        for f in frames2:
            for txt in ('获取验证码', '发送验证码'):
                e = f.ele('text=' + txt, timeout=2)
                if e:
                    btn = e
                    break
            if btn:
                break
        if not btn:
            for txt in ('获取验证码', '发送验证码'):
                btn = tab.ele('text=' + txt, timeout=2)
                if btn:
                    break
        if not btn:
            logger.info('AI PPT失败：未找到获取验证码按钮'); return None
        btn.click()
        for p in tab.listen.steps(timeout=12, gap=1):
            url = str(getattr(p, 'url', ''))
            if any(x in url.lower() for x in ('.gif','.png','.jpg','.css','.js','.woff','favicon')):
                continue
            try:
                body = str(p.response.body)[:1200]
            except Exception as ex:
                body = f'(no body: {ex})'
            _diag(f'PKT {url[:220]} | {body}')
        _snap(tab, 'aippt_r2_after_send')
    except Exception as e:
        logger.info(f'AI PPT失败：{type(e).__name__}: {e}')
    finally:
        tab.listen.stop()
    return None

def aihaoji(tab, browser, phone, dry_run=True):
    """AI好记：注册/登录 -> 验证码登录 -> api/v1/user/mobile/send_sms"""
    tab.get('https://aihaoji.com/?utm_source=pidoutv&utm_medium=referral')
    time.sleep(3)
    entry = tab.ele('text=注册/登录', timeout=8)
    if not entry:
        logger.info('AI好记失败：未找到注册/登录入口'); return None
    try:
        entry.click()
    except Exception:
        entry.click(by_js=True)
    time.sleep(2)
    sms = tab.ele('text=验证码登录', timeout=4)
    if sms:
        sms.click()
        time.sleep(1)
    tel = None
    for sel in ('css=input[placeholder="手机号"]', 'css=input[placeholder*="手机"]'):
        tel = tab.ele(sel, timeout=4)
        if tel:
            break
    if not tel:
        logger.info('AI好记失败：未找到手机号输入框'); return None
    tel.input(phone)
    if dry_run:
        logger.info('AI好记 dry-run 通过'); return None

    tab.listen.start(targets='https://aihaoji.com/api/v1/user/mobile/send_sms')
    try:
        btn = tab.ele('text=获取验证码', timeout=5)
        if not btn:
            logger.info('AI好记失败：未找到获取验证码按钮'); return None
        btn.click()
        pkt = tab.listen.wait(timeout=12)
    except Exception as e:
        logger.info(f'AI好记失败：{type(e).__name__}: {e}')
        pkt = None
    finally:
        tab.listen.stop()
    return _read_body(pkt, 'AI好记', phone)

def wanxing(tab, browser, phone, dry_run=True):
    """万兴喵影：登录后找验证码入口 -> accounts.wondershare.cn/api/v3/mobile/captcha"""
    tab.get('https://miao.wondershare.cn/?ref=pidoutv.com')
    time.sleep(3)
    entry = tab.ele('text=登录', timeout=8)
    if not entry:
        logger.info('万兴失败：未找到登录入口'); return None
    try:
        entry.click()
    except Exception:
        entry.click(by_js=True)
    time.sleep(2)
    for sel in ('text=注册', 'text=验证码登录', 'text=立即注册'):
        e = tab.ele(sel, timeout=2)
        if e:
            try: e.click()
            except Exception: pass
            time.sleep(1)
            break
    tel = None
    for sel in ('css=input[placeholder*="手机"]', 'css=input[type=tel]'):
        tel = tab.ele(sel, timeout=3)
        if tel:
            break
    if not tel:
        logger.info('万兴失败：未找到手机号输入框'); return None
    tel.input(phone)
    if dry_run:
        logger.info('万兴 dry-run 通过'); return None

    tab.listen.start(targets='https://accounts.wondershare.cn/api/v3/mobile/captcha')
    try:
        btn = tab.ele('text=获取验证码', timeout=4)
        if not btn:
            btn = tab.ele('text=发送验证码', timeout=3)
        if not btn:
            logger.info('万兴失败：未找到获取验证码按钮'); return None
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
        logger.info('九游失败：未找到手机号输入框'); return None
    tel.input(phone)
    if dry_run:
        logger.info('九游 dry-run 通过'); return None

    countdown = tab.ele(
        'css=#root > div > div > div > div.PCLogin--tabContent--OPAtdA0 > div > div.mt-input.mt-input--small.mt-input--normal.components--passwordInput--uDpxs0v > div.mt-input-items.mt-input-items--small > div > div',
        timeout=6)
    if not countdown:
        logger.info('九游失败：未找到倒计时元素'); return None
    countdown.click()
    confirm = tab.ele(
        'css=#root > div.rax-view-v2.Dialog--container--B0AyOJy > div.rax-view-v2.Dialog--dialog--Cb2PY8K > div.rax-view-v2.Dialog--dialog-footer--q6z0Z26 > div.rax-view-v2.Dialog--dialog-right-btn--iakKbwy',
        timeout=6)
    if confirm:
        confirm.click()
    time.sleep(3)
    txt = countdown.text or ''
    logger.info(f'----九游{mask_phone(phone)}----：验证码剩余时间{txt}')
    valid = any(c.isdigit() for c in txt) or '重新发送' in txt or '秒' in txt
    if not valid:
        logger.info('九游失败：倒计时文案不是有效倒计时')
        return None
    return {'site': '九游', 'countdown': txt}


def youtang(tab, browser, phone, dry_run=True):
    """右糖：首页登录 -> 短信登录 -> aw.aoscdn.com/.../captcha"""
    tab.get('https://lightmv.cn/')
    time.sleep(3)
    entry = tab.ele('text=登录', timeout=8)
    if not entry:
        logger.info('右糖失败：未找到登录入口'); return None
    try:
        entry.click()
    except Exception:
        entry.click(by_js=True)
    time.sleep(2)
    sms = tab.ele('text=验证码登录', timeout=4)
    if sms:
        sms.click()
        time.sleep(1)
    tel = None
    for sel in ('css=input[placeholder*="手机"]', 'css=input[type=tel]'):
        tel = tab.ele(sel, timeout=4)
        if tel:
            break
    if not tel:
        logger.info('右糖失败：未找到手机号输入框'); return None
    tel.input(phone)
    if dry_run:
        logger.info('右糖 dry-run 通过'); return None

    tab.listen.start()
    try:
        btn = tab.ele('text=获取验证码', timeout=5)
        if not btn:
            btn = tab.ele('text=发送验证码', timeout=3)
        if not btn:
            logger.info('右糖失败：未找到获取验证码按钮'); return None
        btn.click()
        for p in tab.listen.steps(timeout=8, gap=1):
            url = str(getattr(p, 'url', ''))
            if any(k in url.lower() for k in ('captcha', 'sms', 'code', 'send')):
                try:
                    body = p.response.body
                except Exception:
                    continue
                logger.info(f'----右糖{mask_phone(phone)}----：{body}')
                return body
    except Exception as e:
        logger.info(f'右糖失败：{type(e).__name__}: {e}')
    finally:
        tab.listen.stop()
    logger.info('右糖失败：未拿到短信接口响应')
    return None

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
    """手机新浪：注册页跳转到微博 SSO -> 验证码登录 -> 获取验证码"""
    tab.get('https://login.sina.com.cn/signup/signup?entry=blog&srcuid=2037345837&src=blogicp')
    time.sleep(3)
    sms = tab.ele('text=验证码登录', timeout=5)
    if sms:
        try: sms.click()
        except Exception: pass
        time.sleep(1)
    tel = None
    for sel in ('css=input[placeholder="手机号"]', 'css=input[placeholder*="手机"]'):
        tel = tab.ele(sel, timeout=5)
        if tel:
            break
    if not tel:
        logger.info('手机新浪失败：未找到手机号输入框'); return None
    tel.input(phone)
    if dry_run:
        logger.info('手机新浪 dry-run 通过'); return None

    tab.listen.start()
    try:
        btn = tab.ele('text=获取验证码', timeout=6)
        if not btn:
            logger.info('手机新浪失败：未找到获取验证码按钮'); return None
        btn.click()
        for p in tab.listen.steps(timeout=8, gap=1):
            url = str(getattr(p, 'url', ''))
            if any(k in url.lower() for k in ('sms', 'code', 'mobile', 'send')):
                try:
                    body = p.response.body
                except Exception:
                    continue
                logger.info(f'----手机新浪{mask_phone(phone)}----：{body}')
                if 'need mfa' in str(body).lower() or "'mfa_id'" in str(body):
                    logger.info('手机新浪失败：需要 MFA 验证，未触发短信')
                    return None
                return body
    except Exception as e:
        logger.info(f'手机新浪失败：{type(e).__name__}: {e}')
    finally:
        tab.listen.stop()
    logger.info('手机新浪失败：未拿到短信接口响应')
    return None

def hikvision(tab, browser, phone, dry_run=True):
    """海康威视：项目咨询页在云端为空白页，无法获取表单，保留原逻辑备用。"""
    logger.info('海康威视失败：项目咨询页云端返回空白页，无法获取表单，已放弃'); return None
    tab.get('https://www.hikvision.com/cn/all-forms/Project-consultation/')
    time.sleep(2)
    tel = tab.ele('css=#txtContactPhone', timeout=8)
    if not tel:
        logger.info('海康威视失败：未找到手机号输入框'); return None
    tel.input(phone)
    if dry_run:
        logger.info('海康威视 dry-run 通过'); return None

    tab.listen.start(targets='PhoneValidate&phoneNumber')
    try:
        btn = tab.ele('css=#enquiry-form > article > article > div:nth-child(4) > div > a', timeout=6)
        if not btn:
            logger.info('海康威视失败：未找到提交按钮'); return None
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
        logger.info('网易数字失败：未找到手机号输入框'); return None
    tel.input(phone)
    if dry_run:
        logger.info('网易数字 dry-run 通过'); return None

    tab.listen.start(targets='/sendCode')
    try:
        btn = tab.ele(
            'css=#app-react-container > div > div > div > div > div.right-content > form > div:nth-child(4) > div > div > span > div > div.fishd-col-8 > button',
            timeout=6)
        if not btn:
            logger.info('网易数字失败：未找到获取验证码按钮'); return None
        btn.click()
        pkt = tab.listen.wait(timeout=12)
    except Exception as e:
        logger.info(f'网易数字失败：{type(e).__name__}: {e}')
        pkt = None
    finally:
        tab.listen.stop()
    return _read_body(pkt, '网易数字', phone)


def amishow(tab, browser, phone, dry_run=True):
    """跨境：www.amishow.com 触发 Cloudflare Error 1000（DNS 配置错误），保留原逻辑备用。"""
    logger.info('跨境失败：站点 Cloudflare Error 1000（DNS points to prohibited IP），页面打不开，已放弃'); return None
    tab.get('https://www.amishow.com/register')
    time.sleep(2)
    tel = tab.ele('css=body > div.content.clearfix > div > div > div > form > div:nth-child(3) > input', timeout=8)
    if not tel:
        logger.info('跨境失败：未找到手机号输入框'); return None
    tel.input(phone)
    if dry_run:
        logger.info('跨境 dry-run 通过'); return None

    tab.listen.start(targets='https://www.amishow.com/register_verify')
    try:
        btn = tab.ele('css=body > div.content.clearfix > div > div > div > form > div:nth-child(4) > button:nth-child(3)', timeout=6)
        if not btn:
            logger.info('跨境失败：未找到获取验证码按钮'); return None
        btn.click()
        pkt = tab.listen.wait(timeout=12)
    except Exception as e:
        logger.info(f'跨境失败：{type(e).__name__}: {e}')
        pkt = None
    finally:
        tab.listen.stop()
    return _read_body(pkt, '跨境', phone)

