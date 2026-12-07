import time
import os
import requests
from common import logger, mask_phone
from captcha import solve_slider, HAS_CV2, decode_img, detect_gap, _find_piece, gen_trajectory

# ===== 临时诊断：云端验证通过后删除 =====
SITE04_DEBUG = True
SITE04_DEBUG_DIR = 'site04_debug'


def _diag(msg):
    logger.info('[DIAG][aihaoji] ' + str(msg))


def _dump(tab, tag):
    if not SITE04_DEBUG:
        return
    try:
        _diag(f'{tag} url={tab.url} title={tab.title}')
        _diag(f'{tag} TEXT=' + str(tab.run_js("return document.body.innerText.replace(/\\n+/g,' | ').slice(0,1600)")))
        _diag(f'{tag} INPUTS=' + str(tab.run_js("""return Array.from(document.querySelectorAll('input')).map(e=>({id:e.id,name:e.name,ph:e.placeholder,type:e.type,val:e.value,vis:e.getBoundingClientRect().width>0}))""")))
        _diag(f'{tag} CLICKABLE=' + str(tab.run_js("""return Array.from(document.querySelectorAll('a,button,span,div')).filter(e=>{const r=e.getBoundingClientRect();return r.width>0&&e.children.length===0&&(e.textContent||'').trim()}).slice(0,70).map(e=>({tag:e.tagName,txt:(e.textContent||'').trim().slice(0,24),id:e.id,cls:String(e.className||'').slice(0,40),x:Math.round(e.getBoundingClientRect().x),y:Math.round(e.getBoundingClientRect().y)}))""")))
    except Exception as e:
        _diag(f'dump {tag} failed: {type(e).__name__}: {e}')


def _snap(tab, tag):
    if not SITE04_DEBUG:
        return
    try:
        os.makedirs(SITE04_DEBUG_DIR, exist_ok=True)
        tab.get_screenshot(path=SITE04_DEBUG_DIR, name=f'{tag}.png', full_page=False)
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
    """AI PPT：首页右上角「免费注册」->「切换短信验证码登录」-> 获取验证码。"""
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

    sms_tab = None
    for txt in ('切换短信验证码登录', '短信验证码登录', '验证码登录', '手机号注册'):
        e = tab.ele('text=' + txt, timeout=3)
        if e:
            sms_tab = e
            break
    if not sms_tab:
        logger.info('AI PPT失败：未找到短信验证码登录入口'); return None
    try:
        sms_tab.click()
    except Exception:
        sms_tab.click(by_js=True)
    time.sleep(1.5)

    tel = None
    for sel in ('css=input[placeholder*="手机"]', 'css=input[type=tel]', 'css=#custom-validation_account'):
        e = tab.ele(sel, timeout=3)
        if e:
            tel = e
            break
    if not tel:
        logger.info('AI PPT失败：未找到手机号输入框'); return None
    tel.input(phone)
    if dry_run:
        logger.info('AI PPT dry-run 通过'); return None

    btn = None
    for txt in ('获取验证码', '发送验证码'):
        e = tab.ele('text=' + txt, timeout=4)
        if e:
            btn = e
            break
    if not btn:
        logger.info('AI PPT失败：未找到获取验证码按钮'); return None

    tab.listen.start(targets='users/sms/send')
    try:
        btn.click()
        pkt = tab.listen.wait(timeout=12)
    except Exception as e:
        logger.info(f'AI PPT失败：{type(e).__name__}: {e}')
        pkt = None
    finally:
        tab.listen.stop()
    if not pkt:
        logger.info('AI PPT失败：未拿到响应'); return None
    try:
        body = pkt.response.body
    except Exception as e:
        logger.info(f'AI PPT失败：响应体读取失败 {e}'); return None
    if isinstance(body, bytes):
        body = body.decode('utf-8', 'replace')
    body = str(body)
    logger.info(f'----AI PPT{mask_phone(phone)}----：{body[:200]}')
    if '发送成功' not in body and "'code': 0" not in body and '"code":0' not in body:
        logger.info('AI PPT失败：站点返回失败')
        return None
    return body

def aihaoji(tab, browser, phone, dry_run=True):
    """AI好记：右上角注册/登录 -> 验证码登录 -> 阿里云滑块 -> 获取验证码。"""
    tab.get('https://aihaoji.com/?utm_source=pidoutv&utm_medium=referral')
    time.sleep(4)

    sms = None
    for attempt in range(1, 4):
        tab.run_js("""const es=Array.from(document.querySelectorAll('button[data-home-login-button]'));const e=es.find(x=>{const r=x.getBoundingClientRect();return r.width>0&&r.x>300})||es.find(x=>x.getBoundingClientRect().width>0)||es[0];if(e){e.click();return true}return false""")
        for _ in range(16):
            sms = tab.ele('text=验证码登录', timeout=1)
            if sms:
                break
            time.sleep(0.6)
        _diag(f'open attempt {attempt} sms={bool(sms)}')
        if sms:
            break
    if not sms:
        logger.info('AI好记失败：未找到验证码登录'); return None
    try:
        sms.click(by_js=True)
    except Exception:
        sms.click()
    time.sleep(2)
    tel = tab.ele('css=input[name="mobile"]', timeout=5)
    if not tel:
        logger.info('AI好记失败：未找到手机号输入框'); return None
    tel.input(phone)
    if dry_run:
        logger.info('AI好记 dry-run 通过'); return None

    def img_info():
        return tab.run_js("""const e=document.querySelector('#aliyunCaptcha-img');if(!e)return null;const r=e.getBoundingClientRect();return {src:e.src||'',nw:e.naturalWidth||0,complete:!!e.complete,vis:r.width>0}""")

    def handle_pt():
        return tab.run_js("""const e=document.querySelector('#aliyunCaptcha-sliding-slider');if(!e)return null;const r=e.getBoundingClientRect();if(r.width<=0)return null;return [Math.round(r.x+r.width/2),Math.round(r.y+r.height/2)]""")

    def ready():
        info = img_info()
        pt = handle_pt()
        if info and info['complete'] and info['nw'] > 0 and str(info['src']).startswith('data:image') and pt:
            return info, pt
        return None, None

    def drag(pt, distance):
        ac = tab.actions
        ac.move_to((pt[0], pt[1]))
        time.sleep(0.3)
        ac.hold()
        for dx, dy, dur in gen_trajectory(distance):
            ac.move(dx, dy, duration=dur)
        time.sleep(0.2)
        ac.release()

    tab.listen.start()
    try:
        info, pt = None, None
        for attempt in range(1, 7):
            btn = tab.ele('text=获取验证码', timeout=4)
            if not btn:
                logger.info('AI好记失败：未找到获取验证码按钮'); return None
            try:
                btn.click()
            except Exception:
                btn.click(by_js=True)
            for _ in range(14):
                info, pt = ready()
                if pt:
                    break
                time.sleep(0.5)
            _diag(f'click attempt {attempt} ready={bool(pt)}')
            if pt:
                break
        _snap(tab, 'ahj_r12_captcha')
        if not pt:
            logger.info('AI好记失败：滑块或图片未加载'); return None

        biases = [-10, -14, -6, -18, -2, -22]
        for attempt, bias in enumerate(biases, 1):
            info, pt = ready()
            if not pt:
                _diag(f'attempt {attempt} not ready'); break
            bg = decode_img(info['src'])
            piece = _find_piece(tab)
            if bg is None or piece is None:
                _diag(f'attempt {attempt} decode/piece failed'); break
            gap_left, pmin = detect_gap(bg, piece)
            distance = (gap_left - pmin) * 300 / bg.shape[1] + bias
            _diag(f'attempt {attempt} bias={bias} gap={gap_left} pmin={pmin} nw={bg.shape[1]} distance={distance:.1f} pt={pt}')
            old_src = info['src'][:80]
            drag(pt, distance)
            time.sleep(2)
            _snap(tab, f'ahj_r12_after{attempt}')
            body = ''
            for p in tab.listen.steps(timeout=5, gap=1):
                url = str(getattr(p, 'url', ''))
                if 'send_sms' in url:
                    try:
                        body = str(p.response.body)
                    except Exception as ex:
                        body = f'(no body: {ex})'
                    _diag(f'PKT {url[:160]} | {body[:400]}')
            if '发送成功' in body or "'code': 0" in body:
                return body
            # 等验证码自动刷新出新图（src 变化）
            new_src = None
            for _ in range(20):
                info2 = img_info()
                if info2 and info2['src'] and info2['src'][:80] != old_src and info2['complete'] and info2['nw'] > 0:
                    new_src = info2['src']
                    break
                time.sleep(0.5)
            _diag(f'attempt {attempt} new_src={bool(new_src)}')
            if not new_src:
                # 手动点刷新
                tab.run_js("""const e=document.querySelector('#aliyunCaptcha-btn-refresh');if(e)e.click()""")
                time.sleep(2)
    except Exception as e:
        logger.info(f'AI好记失败：{type(e).__name__}: {e}')
    finally:
        tab.listen.stop()
    return None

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

