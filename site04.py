import time
import requests
from common import logger, mask_phone
from captcha import decode_img, HAS_CV2
try:
    import cv2, numpy as np
except ImportError:
    cv2 = np = None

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
    """AI好记：右上角注册/登录 -> 验证码登录 -> 阿里云滑块 -> 获取验证码。
    滑块用带 mask 的模板匹配定位缺口(对纹理背景稳), 拟人轨迹拖动, 最多3次。"""
    if not HAS_CV2 or cv2 is None:
        logger.info('AI好记失败：缺少 cv2/numpy 依赖')
        return None
    tab.get('https://aihaoji.com/?utm_source=pidoutv&utm_medium=referral')
    time.sleep(4)

    sms = None
    for _ in range(4):
        tab.run_js("""const es=Array.from(document.querySelectorAll('button[data-home-login-button]'));const e=es.find(x=>{const r=x.getBoundingClientRect();return r.width>0&&r.x>300})||es.find(x=>x.getBoundingClientRect().width>0)||es[0];if(e){e.click();return true}return false""")
        for _ in range(18):
            sms = tab.ele('text=验证码登录', timeout=1)
            if sms:
                break
            time.sleep(0.6)
        if sms:
            break
    if not sms:
        logger.info('AI好记失败：未找到验证码登录'); return None
    try:
        sms.click(by_js=True)
    except Exception:
        sms.click()
    time.sleep(2)
    if not tab.ele('css=input[name="mobile"]', timeout=5):
        logger.info('AI好记失败：未找到手机号输入框'); return None
    tab.run_js(f"""const e=document.querySelector('input[name="mobile"]');const st=Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set;st.call(e,'{phone}');e.dispatchEvent(new Event('input',{{bubbles:true}}));e.dispatchEvent(new Event('change',{{bubbles:true}}))""")
    time.sleep(1.5)
    if dry_run:
        logger.info('AI好记 dry-run 通过'); return None

    def slide_ready():
        info = tab.run_js("""const e=document.querySelector('#aliyunCaptcha-img');if(!e)return null;const r=e.getBoundingClientRect();return {src:e.src||'',nw:e.naturalWidth||0,complete:!!e.complete,w:Math.round(r.width)}""")
        pt = tab.run_js("""const e=document.querySelector('#aliyunCaptcha-sliding-slider');if(!e||!e.getBoundingClientRect().width)return null;const r=e.getBoundingClientRect();return [Math.round(r.x+r.width/2),Math.round(r.y+r.height/2)]""")
        if info and info['complete'] and info['nw'] > 0 and str(info['src']).startswith('data:image') and pt:
            return info, pt
        return None, None

    def drag(pt, distance):
        ac = tab.actions
        ac.move_to((pt[0], pt[1])); time.sleep(0.3)
        ac.hold()
        # 拟人轨迹: 缓入 + 每步>=0.06s 连续插值(避免瞬移被判机器)
        n = 40
        moved = 0
        for i in range(1, n + 1):
            target = round(distance * (1 - pow(2, -10 * i / n)))
            step = target - moved
            if step:
                ac.move(step, 0, duration=0.06)
                moved = target
        ac.move(distance - moved, 0, duration=0.1)
        ac.release()

    tab.listen.start(targets='send_sms')
    try:
        info, pt = None, None
        for _ in range(6):
            btn = tab.ele('text=获取验证码', timeout=4)
            if not btn:
                logger.info('AI好记失败：未找到获取验证码按钮'); return None
            btn.click()
            for _ in range(16):
                info, pt = slide_ready()
                if pt:
                    break
                time.sleep(0.5)
            if pt:
                break
        if not pt:
            logger.info('AI好记失败：滑块未加载'); return None

        for attempt in range(3):
            info, pt = slide_ready()
            if not pt:
                break
            bg = decode_img(info['src'])
            # 拼图块(长条 sprite): 取最大不透明轮廓的包围盒
            piece = None
            for im in tab.eles('tag:img'):
                ss = im.attr('src') or ''
                if not (ss.startswith('data:') or ss.startswith('http')):
                    continue
                try:
                    cand = decode_img(ss)
                except Exception:
                    continue
                if cand is None or cand.ndim < 3 or cand.shape[2] != 4:
                    continue
                h, w = cand.shape[:2]
                if 30 <= w <= 80 and h > 80 and float(np.mean(cand[:, :, 3] < 10)) > 0.4:
                    piece = cand
                    break
            if bg is None or piece is None:
                logger.info('AI好记失败：验证码图片识别失败'); return None
            alpha = piece[:, :, 3]
            solid = (alpha > 128).astype(np.uint8)
            cnts = cv2.findContours(solid, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]
            px0 = 0
            if cnts:
                bc = max(cnts, key=cv2.contourArea)
                if cv2.contourArea(bc) > 100:
                    px0 = cv2.boundingRect(bc)[0]
            bgr = cv2.cvtColor(bg, cv2.COLOR_BGRA2BGR)
            tpl = cv2.cvtColor(piece[:, px0:px0+50], cv2.COLOR_BGRA2BGR)
            mask = (piece[:, px0:px0+50, 3] > 128).astype(np.uint8) * 255
            res = cv2.matchTemplate(bgr, tpl, cv2.TM_CCORR_NORMED, mask=mask)
            _, mx, _, ml = cv2.minMaxLoc(res)
            gap = ml[0]
            distance = (gap - px0) * info['w'] / bg.shape[1]
            old_src = info['src'][:80]
            drag(pt, distance)
            time.sleep(2)
            body = ''
            for pk in tab.listen.steps(timeout=5, gap=1):
                if 'send_sms' in str(getattr(pk, 'url', '')):
                    try:
                        body = str(pk.response.body)
                    except Exception:
                        body = ''
                    logger.info(f'----AI好记{mask_phone(phone)}----：{body[:200]}')
            if '发送成功' in body or "'code': 0" in body:
                return body
            # 换图重试
            tab.run_js("""const e=document.querySelector('#aliyunCaptcha-btn-refresh');if(e)e.click()""")
            for _ in range(20):
                info2 = tab.run_js("""const e=document.querySelector('#aliyunCaptcha-img');return e&&e.src?e.src:'' """)
                if info2 and info2[:80] != old_src:
                    break
                time.sleep(0.5)
        logger.info('AI好记失败：滑块验证未通过')
    except Exception as e:
        logger.info(f'AI好记失败：{type(e).__name__}: {e}')
    finally:
        tab.listen.stop()
    return None

def wanxing(tab, browser, phone, dry_run=True):
    """万兴喵影：账号中心登录页 -> 验证码登录 -> 勾协议 -> 发送验证码。
    登录页 accounts.wondershare.cn/web/login_cn 默认就是「验证码登录」。
    发码前会过腾讯防水墙（appid 194252129），正常环境是无感验证自动通过；
    云端出口 IP 若被判风险则会弹拼图，届时拿不到 mobile/captcha 响应。"""
    tab.get('https://accounts.wondershare.cn/web/login_cn')
    time.sleep(4)

    tel = tab.ele('css=input[name="mobile"]', timeout=10)
    if not tel:
        tab.get('https://accounts.wondershare.cn/')
        time.sleep(4)
        tel = tab.ele('css=input[name="mobile"]', timeout=8)
    if not tel:
        logger.info('万兴失败：未找到手机号输入框'); return None
    tel.click()
    time.sleep(0.3)
    tel.input(phone)
    time.sleep(0.6)

    # 勾选「我已阅读并同意…」：图标容器是 .checkou-box-container（站点自身拼写）
    box = tab.ele('css=.el-form-item.policy-select .checkou-box-container .icon-width', timeout=4)
    if not box:
        box = tab.ele('css=.el-form-item.policy-select .checkou-box-container', timeout=2)
    if box:
        try:
            box.click()
        except Exception:
            box.click(by_js=True)
        time.sleep(0.8)
    if not tab.run_js("return !!document.querySelector('.icon-svg_checkout-on')"):
        logger.info('万兴失败：用户协议未勾选'); return None

    if dry_run:
        logger.info('万兴 dry-run 通过'); return None

    tab.listen.start(targets='api/v3/mobile/captcha')
    try:
        btn = tab.ele('xpath=//span[normalize-space(text())="发送验证码"]', timeout=5)
        if not btn:
            logger.info('万兴失败：未找到发送验证码按钮'); return None
        btn.click()
        pkt = tab.listen.wait(timeout=18)
    except Exception as e:
        logger.info(f'万兴失败：{type(e).__name__}: {e}')
        pkt = None
    finally:
        tab.listen.stop()
    return _read_body(pkt, '万兴', phone)

def jiuyou(tab, browser, phone, dry_run=True):
    """九游：登录页短信登录 -> 获取验证码 -> 弹协议点「同意」才真正发码。
    成功判据看 sendsmscode 接口返回的 SUCCESS，不再靠倒计时文案（会误判）。"""
    tab.get('https://member.9game.cn/pages/login/pc?bizId=jiuyou&appCode=JIUYOU_PC')
    time.sleep(3)

    tel = tab.ele('css=input[placeholder="请输入手机号"]', timeout=8)
    if not tel:
        logger.info('九游失败：未找到手机号输入框'); return None
    tel.click()
    time.sleep(0.3)
    tel.input(phone)
    time.sleep(0.5)
    if dry_run:
        logger.info('九游 dry-run 通过'); return None

    tab.listen.start(targets='sendsmscode')
    try:
        btn = tab.ele('xpath=//div[normalize-space(text())="获取验证码"]', timeout=6)
        if not btn:
            logger.info('九游失败：未找到获取验证码按钮'); return None
        btn.click()
        time.sleep(1)

        # 第一次点会弹「服务协议及隐私保护」，必须点「同意」才发短信
        agree = tab.ele('xpath=//div[normalize-space(text())="同意"]', timeout=4)
        if agree:
            try:
                agree.click()
            except Exception:
                tab.run_js("""
                const e=Array.from(document.querySelectorAll('div')).find(x=>(x.innerText||'').trim()==='同意');
                if(e)e.click();
                """)
        else:
            # 已经同意过则不会再弹窗，补点一次获取验证码
            btn2 = tab.ele('xpath=//div[normalize-space(text())="获取验证码"]', timeout=3)
            if btn2:
                btn2.click()

        pkt = tab.listen.wait(timeout=18)
    except Exception as e:
        logger.info(f'九游失败：{type(e).__name__}: {e}')
        pkt = None
    finally:
        tab.listen.stop()

    body = _read_body(pkt, '九游', phone)
    if not body:
        return None
    # 注意 ret 里的 'SUCCESS::调用成功' 只表示 API 通了，真正结果在 data.code；
    # 频控时 data.code 会是 SEND_SMS_CODE_EXCEED_INTERVAL，不能算成功。
    code = body.get('data', {}).get('code') if isinstance(body, dict) else None
    if code != 'SUCCESS':
        logger.info(f'九游失败：发码接口返回 {code}')
        return None
    return body


def youtang(tab, browser, phone, dry_run=True):
    """右糖：首页登录 -> 关停告知弹窗/ Cookie -> 「使用其他方式登录」-> 手机号 -> 获取验证码。
    新版默认弹窗只有微信扫码，必须先点「使用其他方式登录」才出现手机号表单。"""
    tab.get('https://lightmv.cn/')
    time.sleep(4)

    # 首页有「服务关停告知」弹窗和 Cookie 提示，不关掉会挡住登录按钮
    tab.run_js("""
    (() => {
      const close = document.querySelector('.lightmv-shutdown-notice-dialog [class*=close]');
      if (close) close.click();
      const accept = Array.from(document.querySelectorAll('button')).find(x => {
        const t = (x.innerText || '').trim();
        const r = x.getBoundingClientRect();
        return r.width > 0 && (t === '全部接受' || t === '同意');
      });
      if (accept) accept.click();
    })()
    """)
    time.sleep(1)

    entry = tab.ele('css=button.login-btn', timeout=8)
    if not entry:
        logger.info('右糖失败：未找到登录按钮'); return None
    entry.click()
    time.sleep(2)

    # 微信扫码弹窗 -> 切到手机号/验证码
    sw = tab.ele('css=.lightmv-account__login-switch', timeout=5)
    if sw:
        sw.click()
        time.sleep(2)

    tel = tab.ele('css=input[placeholder="手机号/邮箱"]', timeout=6)
    if not tel:
        logger.info('右糖失败：未找到手机号输入框'); return None
    tel.click()
    time.sleep(0.3)
    tel.input(phone)
    time.sleep(0.5)
    if dry_run:
        logger.info('右糖 dry-run 通过'); return None

    tab.listen.start(targets='aw.aoscdn.com')
    try:
        btn = tab.ele('css=button.send-btn', timeout=5)
        if not btn:
            logger.info('右糖失败：未找到获取验证码按钮'); return None
        btn.click()
        pkt = tab.listen.wait(timeout=18)
    except Exception as e:
        logger.info(f'右糖失败：{type(e).__name__}: {e}')
        pkt = None
    finally:
        tab.listen.stop()

    body = _read_body(pkt, '右糖', phone)
    if not body:
        return None
    if isinstance(body, dict):
        if body.get('status') != 200 and 'success' not in str(body.get('message', '')).lower():
            logger.info('右糖失败：发码接口未返回成功')
            return None
    return body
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

