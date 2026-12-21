import time
import re
from common import logger, capture, mask_phone

# lmt/znz 同站点：缓存最近一次成功结果，供紧随其后的 znz 复用（避免 IP 频控）
_LMT_LAST_RESULT = None

def leyuan233(tab, browser, phone, dry_run=True):
    """233乐园：注册页填手机号 -> 获取验证码，用按钮倒计时判断成功"""
    tab.get('https://dev.233leyuan.com/#/login?type=code')
    time.sleep(3)
    tel = tab.ele('css=input[placeholder="请输入手机号或邮箱"]', timeout=8)
    if not tel:
        logger.info('233乐园失败：未找到手机号输入框'); return None
    tel.input(phone)
    time.sleep(0.3)
    if dry_run:
        logger.info('233乐园 dry-run 通过'); return None
    btn = tab.ele('text=发送验证码', timeout=5)
    if not btn:
        logger.info('233乐园失败：未找到获取验证码按钮'); return None
    tab.listen.start(targets='getVerifyCode')
    try:
        btn.click()
        pkt = tab.listen.wait(timeout=10)
    except Exception as e:
        logger.info(f'233乐园失败：{type(e).__name__}: {e}')
        tab.listen.stop()
        return None
    tab.listen.stop()
    if not pkt:
        logger.info('233乐园失败：未拿到响应'); return None
    try:
        res = pkt.response.body
    except Exception as e:
        logger.info(f'233乐园失败：响应体读取失败 {e}'); return None
    logger.info(f'----233乐园{mask_phone(phone)}----：{res}')
    return res


def qyiliao(tab, browser, phone, dry_run=True):
    """q医疗：短信登录页填手机号 -> /sendMobile"""
    tab.get('https://ucenter.cn-healthcare.com/rlogin/tologin?redirectUrl=https://www.cn-healthcare.com/articlewm/20221130/content-1475807.html')
    time.sleep(2)
    tel = tab.ele('css=#memUserIdSms', timeout=8)
    if not tel:
        logger.info('q医疗失败：未找到手机号输入框'); return None
    tel.input(phone)
    if dry_run:
        logger.info('q医疗 dry-run 通过'); return None
    agree = tab.ele('css=#mvalCode', timeout=3)
    if agree:
        agree.click()
    btn = tab.ele('css=#getvcode', timeout=5)
    if not btn:
        logger.info('q医疗失败：未找到验证码按钮'); return None
    tab.listen.start(targets='/sendMobile')
    try:
        btn.click()
        time.sleep(1)
        pkt = tab.listen.wait(timeout=10)
    except Exception as e:
        logger.info(f'q医疗失败：{type(e).__name__}: {e}')
        tab.listen.stop()
        return None
    tab.listen.stop()
    if not pkt:
        logger.info('q医疗失败：未拿到响应'); return None
    try:
        res = pkt.response.body
    except Exception as e:
        logger.info(f'q医疗失败：响应体读取失败 {e}'); return None
    logger.info(f'----q医疗{mask_phone(phone)}----：{res}')
    return res


def lmt(tab, browser, phone, dry_run=True):
    logger.info('lmt已跳过：站点失效/无入口，直接返回失败'); return None
    """指南者(lmtw)：注册弹窗填手机号 -> /ajaxSend。
    成功只认 code==1；code==0(频控/失败) 等待后重试，重试时刷新页面重新填号。"""
    global _LMT_LAST_RESULT
    url = 'https://lmtw.com/mzw/content/detail/id/175656'
    entry_sel = 'css=body > div.container-fluid > div.container-right > header > div > span > a:nth-child(2)'
    btn_sel = 'css=#mobile-register-form > div:nth-child(2) > span > a'

    def _open_and_fill():
        """打开弹窗并填入手机号，返回是否成功"""
        entry = tab.ele(entry_sel, timeout=8)
        if not entry:
            return False
        try:
            entry.click()
        except Exception:
            entry.click(by_js=True)
        time.sleep(1.5)
        tel = tab.ele('css=#reg_mobile', timeout=8)
        if not tel:
            return False
        tel.input(phone)
        return True

    tab.get(url)
    time.sleep(3)
    if not _open_and_fill():
        logger.info('指南者失败：弹窗/输入框未就绪'); return None
    if dry_run:
        logger.info('指南者 dry-run 通过'); return None

    for attempt in (1, 2, 3):
        btn = tab.ele(btn_sel, timeout=5)
        if not btn:
            # 弹窗可能已关闭/未就绪，重新打开一次再试
            logger.info(f'指南者第{attempt}次未找到发送按钮，重新打开弹窗')
            if not _open_and_fill():
                time.sleep(3)
                if not _open_and_fill():
                    logger.info('指南者失败：弹窗无法重新打开'); return None
            btn = tab.ele(btn_sel, timeout=5)
            if not btn:
                logger.info('指南者失败：重新打开后仍无发送按钮'); return None
        tab.listen.start(targets='/ajaxSend')
        try:
            try:
                btn.click()
            except Exception:
                btn.click(by_js=True)   # 无头模式元素不可见时兜底
            pkt = tab.listen.wait(timeout=10)
        except Exception as e:
            logger.info(f'指南者第{attempt}次异常：{type(e).__name__}: {e}')
            pkt = None
        finally:
            tab.listen.stop()

        body = pkt.response.body if pkt else None
        if isinstance(body, dict) and body.get('code') == 1:
            _LMT_LAST_RESULT = (time.time(), phone, body)
            logger.info(f'----指南者{mask_phone(phone)}----：{body}')
            return body
        if attempt < 3:
            wait = 12 * attempt
            logger.info(f'指南者第{attempt}次未成功，{wait}秒后重试')
            time.sleep(wait)
            tab.get(url)
            time.sleep(4)              # 云端加载慢，给足时间
            if not _open_and_fill():   # 刷新后重新打开并填号
                time.sleep(3)
                _open_and_fill()

    logger.info('指南者失败：三次尝试均未拿到 code==1')
    return None


def sd(tab, browser, phone, dry_run=True):
    """闪德(0101ssd)：注册页填手机号 -> /user/sendmsg"""
    tab.get('https://www.0101ssd.com/')
    time.sleep(2)
    e = tab.ele('css=body > div.headNewH > div.headNewTop > div > div > div.statusStyle > a', timeout=8)
    if not e:
        logger.info('闪德失败：未找到登录入口'); return None
    e.click()
    time.sleep(0.8)
    e = tab.ele('css=body > div.headNewH > div.headNewTop > div > div > div.statusStyle > div > a:nth-child(2)', timeout=5)
    if e:
        e.click()
        time.sleep(0.8)
    tel = tab.ele('css=#mobileRiste', timeout=8)
    if not tel:
        logger.info('闪德失败：未找到手机号输入框'); return None
    tel.input(phone)
    if dry_run:
        logger.info('闪德 dry-run 通过'); return None
    btn = tab.ele('css=#risteSend', timeout=5)
    if not btn:
        logger.info('闪德失败：未找到验证码按钮'); return None
    tab.listen.start(targets='https://www.0101ssd.com/user/sendmsg')
    try:
        btn.click()
        pkt = tab.listen.wait(timeout=10)
    except Exception as ex:
        logger.info(f'闪德失败：{type(ex).__name__}: {ex}')
        tab.listen.stop()
        return None
    tab.listen.stop()
    if not pkt:
        logger.info('闪德失败：未拿到响应'); return None
    try:
        res = pkt.response.body
    except Exception as ex:
        logger.info(f'闪德失败：响应体读取失败 {ex}'); return None
    logger.info(f'----闪德{mask_phone(phone)}----：{res}')
    return res


def sftc(tab, browser, phone, dry_run=True):
    """顺丰同城：登录页切短信登录 -> /api/websms"""
    tab.get('https://passtc.sf-express.com/ucenter/userlogin?platform=crm&redirect_url=https%3A%2F%2Fshopic.sf-express.com%2Fcrm%2Fcommon%2Frender%2Fproduct%2Fcrm%2Fpage%2Findex%3Fplatform%3D3000818&return_url=https%3A%2F%2Fshopic.sf-express.com%2Fcrm%2Fcommon%2Fsetstoken')
    time.sleep(3)
    sw = tab.ele('css=#main > div.login-box > div > div.crm-login-option > div > span', timeout=8)
    if sw:
        sw.click()
        time.sleep(0.8)
    tel = tab.ele('css=#main > div.login-box > div > form > div.login-userphone > div.input-item > input', timeout=8)
    if not tel:
        logger.info('顺丰同城失败：未找到手机号输入框'); return None
    tel.input(phone)
    if dry_run:
        logger.info('顺丰同城 dry-run 通过'); return None
    btn = tab.ele('css=#main > div.login-box > div > form > div.login-num-vcode > div.num-vcode-switch > span', timeout=5)
    if not btn:
        logger.info('顺丰同城失败：未找到验证码按钮'); return None
    tab.listen.start(targets='https://passtc.sf-express.com/api/websms')
    try:
        btn.click()
        pkt = tab.listen.wait(timeout=10)
    except Exception as e:
        logger.info(f'顺丰同城失败：{type(e).__name__}: {e}')
        tab.listen.stop()
        return None
    tab.listen.stop()
    if not pkt:
        logger.info('顺丰同城失败：未拿到响应'); return None
    try:
        res = pkt.response.body
    except Exception as e:
        logger.info(f'顺丰同城失败：响应体读取失败 {e}'); return None
    logger.info(f'----顺丰同城{mask_phone(phone)}----：{res}')
    return res


def wyyyx(tab, browser, phone, dry_run=True):
    """网易云游戏：登录弹窗填手机号 -> 同意协议 -> /phone-captchas"""
    tab.get('https://cg.163.com/#/mobile')
    time.sleep(4)
    # 关闭引导/横屏遮罩
    for sel in ('css=#app > div.slide.confirm-shade.popup.landscape > div > button',
                'css=.confirm-shade button'):
        e = tab.ele(sel, timeout=3)
        if e:
            try:
                e.click()
            except Exception:
                e.click(by_js=True)
            time.sleep(1)
            break
    # 打开登录弹窗
    entry = tab.ele('css=#app > header > div > div > div.nav-con > div.nav-userinfo > div.login-btn > div', timeout=8)
    if not entry:
        logger.info('网易云游戏失败：未找到登录入口'); return None
    try:
        entry.click()
    except Exception:
        entry.click(by_js=True)
    time.sleep(2)
    # 填手机号
    tel = tab.ele('css=#app input[type=tel]', timeout=8)
    if not tel:
        logger.info('网易云游戏失败：未找到手机号输入框'); return None
    tel.input(phone)
    if dry_run:
        logger.info('网易云游戏 dry-run 通过'); return None
    # 发送按钮
    btn = None
    for b in tab.eles('css=#app .g-Btn-green2'):
        if '验证码' in (b.text or '') or '获取' in (b.text or ''):
            btn = b
            break
    if not btn:
        btn = tab.ele('css=#app > div.login-confirm.confirm-shade.fadein > div > div.cofirm-cont > div > div > div.login-box.login-phone > div.g-Btn.g-Btn-green2', timeout=4)
    if not btn:
        logger.info('网易云游戏失败：未找到验证码按钮'); return None

    tab.listen.start(targets='/phone-captchas')
    try:
        try:
            btn.click()
        except Exception:
            btn.click(by_js=True)
        time.sleep(1.5)
        # 关键：协议确认弹窗，必须点“同意”才会真正发起短信请求
        confirm = tab.ele('css=body > div.confirm-shade.fadein > div > div > div.cofirm-btns.double > a.g-Btn.g-Btn-green2', timeout=4)
        if not confirm:
            confirm = tab.ele('text=同意', timeout=2)
        if confirm:
            try:
                confirm.click()
            except Exception:
                confirm.click(by_js=True)
        pkt = tab.listen.wait(timeout=12)
    except Exception as e:
        logger.info(f'网易云游戏失败：{type(e).__name__}: {e}')
        tab.listen.stop()
        return None
    tab.listen.stop()
    if not pkt:
        logger.info('网易云游戏失败：未拿到响应'); return None
    try:
        res = pkt.response.body
    except Exception as e:
        logger.info(f'网易云游戏失败：响应体读取失败 {e}'); return None
    status = getattr(pkt.response, 'status', None)
    logger.info(f'----网易云游戏{mask_phone(phone)}----：HTTP {status} {res}')
    if status and status >= 400:
        return None
    return res if res else {'success': True, 'http': status}


def wjs(tab, browser, phone, dry_run=True):
    logger.info('网经社已跳过：长期超时失败，直接返回失败'); return None
    """27 网经社（电数宝）会员注册：
    https://www.100ec.cn/Index/dsb-reg.html
    手机号 + 邮箱 2323233277@qq.com -> 勾选 #agreeBtn ->
    提交 .dsb-submit-btn -> 弹「请确认提交注册信息」点 #checkInfo ->
    POST /Index/register.html，响应 JS 里写
    msg='注册成功！密码已经发送到您的手机，请注意查收！' 才算成功。
    """
    email = '2323233277@qq.com'
    tab.get('https://www.100ec.cn/Index/dsb-reg.html', timeout=40)
    time.sleep(5)

    tel = tab.ele('css=input[name="register_mobile"]', timeout=10)
    if not tel:
        logger.info('网经社失败：未找到手机号输入框'); return None
    tel.input(phone); time.sleep(0.3)
    if (tel.value or '') != phone:
        tel.input(phone); time.sleep(0.3)
    if (tel.value or '') != phone:
        logger.info('网经社失败：手机号输入未生效'); return None

    em = tab.ele('css=input[name="email"]', timeout=5)
    if not em:
        logger.info('网经社失败：未找到邮箱输入框'); return None
    em.input(email); time.sleep(0.3)
    if (em.value or '') != email:
        em.input(email); time.sleep(0.3)
    if (em.value or '') != email:
        logger.info('网经社失败：邮箱输入未生效'); return None

    checked = False
    for _ in range(3):
        checked = bool(tab.run_js(
            "var c=document.querySelector('#agreeBtn');"
            "if(c&&!c.checked)c.click();"
            "return c?c.checked:false;"))
        if checked:
            break
        time.sleep(0.4)
    if not checked:
        logger.info('网经社失败：协议勾选未生效'); return None

    if dry_run:
        logger.info('网经社 dry-run 通过'); return None

    btn = tab.ele('css=.dsb-submit-btn', timeout=5)
    if not btn:
        logger.info('网经社失败：未找到提交按钮'); return None
    try:
        btn.click()
    except Exception:
        btn.click(by_js=True)

    confirm = None
    for _ in range(20):
        confirm = tab.ele('css=#checkInfo', timeout=1)
        if confirm:
            try:
                if confirm.states.is_displayed:
                    break
            except Exception:
                pass
        time.sleep(0.3)
    if not confirm:
        logger.info('网经社失败：未弹出确认信息'); return None

    tab.listen.start(targets='Index/register.html')
    try:
        try:
            confirm.click()
        except Exception:
            confirm.click(by_js=True)
        pkt = tab.listen.wait(timeout=12)
    finally:
        try: tab.listen.stop()
        except Exception: pass
    if not pkt:
        logger.info('网经社失败：未抓到注册响应'); return None

    try:
        body = pkt.response.body
    except Exception as e:
        logger.info(f'网经社失败：响应体读取失败 {e}'); return None
    if isinstance(body, bytes):
        body = body.decode('utf-8', 'replace')
    body = str(body)
    m = re.search(r"var\s+msg\s*=\s*['\"]([^'\"]+)", body)
    msg = m.group(1) if m else ''
    logger.info(f'----网经社{mask_phone(phone)}----：{msg or body[:200]}')
    if '注册成功' in body and ('密码已经发送' in body or '密码已发送' in body):
        return {'site': '网经社', 'email': email,
                'msg': msg or '注册成功！密码已经发送到您的手机，请注意查收！'}
    logger.info('网经社失败：站点未返回注册成功')
    return None


def ycy(tab, browser, phone, dry_run=True):
    """异次元(网易)：登录页填手机号 -> sms 接口"""
    tab.get('https://wap.avg.163.com/login')
    time.sleep(2)
    tel = tab.ele('css=#avgMobileLoginForm > div.mobile-input.form-input > input', timeout=8)
    if not tel:
        logger.info('异次元失败：未找到手机号输入框'); return None
    tel.input(phone)
    if dry_run:
        logger.info('异次元 dry-run 通过'); return None
    btn = tab.ele('css=#avgMobileLoginForm > div.code-input-line.form-input > button > span', timeout=5)
    if not btn:
        logger.info('异次元失败：未找到验证码按钮'); return None
    tab.listen.start(targets='sms')
    try:
        btn.click()
        pkt = tab.listen.wait(timeout=10)
    except Exception as e:
        logger.info(f'异次元失败：{type(e).__name__}: {e}')
        tab.listen.stop()
        return None
    tab.listen.stop()
    if not pkt:
        logger.info('异次元失败：未拿到响应'); return None
    try:
        res = pkt.response.body
    except Exception as e:
        logger.info(f'异次元失败：响应体读取失败 {e}'); return None
    logger.info(f'----异次元{mask_phone(phone)}----：{res}')
    return res


def yun88(tab, browser, phone, dry_run=True):
    logger.info('yun88已跳过：站点失效/无入口，直接返回失败'); return None
    """云88：试用申请页填手机号 -> /sendCodeForApplyJoin。
    站点用雷池 WAF 拦截云端出口 IP，trial 页无法渲染表单，属站点侧风控，保留原逻辑备用。"""
    logger.info('云88失败：试用页被雷池 WAF 拦截，无法获取表单，已放弃'); return None
    tab.get('https://www.yun88.com/aboutUs/trial')
    time.sleep(3)
    tel = tab.ele('css=#__nuxt input[type=tel]', timeout=8)
    if not tel:
        tel = tab.ele('css=#__nuxt input[placeholder*=手机]', timeout=3)
    if not tel:
        logger.info('云88失败：未找到手机号输入框'); return None
    tel.input(phone)
    if dry_run:
        logger.info('云88 dry-run 通过'); return None
    btn = tab.ele('css=#__nuxt > div.trial-container > div.mx-auto > div > div > div.right-section > form > div.t-form__item.t-form-item__code > div.t-form__controls > div > div > span > button > span', timeout=3)
    if not btn:
        for b in tab.eles('tag:button'):
            if '验证码' in (b.text or ''):
                btn = b
                break
    if not btn:
        logger.info('云88失败：未找到验证码按钮'); return None
    tab.listen.start(targets='/sendCodeForApplyJoin')
    try:
        btn.click()
        pkt = tab.listen.wait(timeout=10)
    except Exception as e:
        logger.info(f'云88失败：{type(e).__name__}: {e}')
        tab.listen.stop()
        return None
    tab.listen.stop()
    if not pkt:
        logger.info('云88失败：未拿到响应'); return None
    try:
        res = pkt.response.body
    except Exception as e:
        logger.info(f'云88失败：响应体读取失败 {e}'); return None
    logger.info(f'----云88{mask_phone(phone)}----：{res}')
    return res


def znz(tab, browser, phone, dry_run=True):
    logger.info('指南者(重复)已跳过：长期超时失败，直接返回失败'); return None
    logger.info('指南者(重复)已跳过：长期超时失败，直接返回失败'); return None
    """指南者(znz)：与 lmt 完全同一页面/接口。
    站点对同 IP+手机号强频控，连续两次发送第二次必被拒。
    若 lmt 刚成功过（同一次运行、同号码），直接复用其结果，避免重复请求。"""
    if _LMT_LAST_RESULT and time.time() - _LMT_LAST_RESULT[0] < 600 and _LMT_LAST_RESULT[1] == phone:
        res = _LMT_LAST_RESULT[2]
        logger.info(f'----指南者{mask_phone(phone)}----：{res}（复用 lmt 结果，同站点不重复发送）')
        return res
    return lmt(tab, browser, phone, dry_run)
