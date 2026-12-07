import os
import time
from common import logger, capture, mask_phone

# lmt/znz 同站点：缓存最近一次成功结果，供紧随其后的 znz 复用（避免 IP 频控）
_LMT_LAST_RESULT = None

# [DIAG] wyyyx 诊断截图目录，云端跑通后会移除
DEBUG_DIR = 'site03_debug'


def _diag_snap(tab, tag):
    """[DIAG] 保存截图 + HTML，便于排查；不影响主流程"""
    try:
        os.makedirs(DEBUG_DIR, exist_ok=True)
        tab.get_screenshot(path=DEBUG_DIR, name=f'{tag}.png', full_page=True)
        with open(os.path.join(DEBUG_DIR, f'{tag}.html'), 'w', encoding='utf-8') as f:
            f.write(tab.html)
        logger.info(f'[DIAG] {tag} 快照已保存: {DEBUG_DIR}/{tag}.png')
    except Exception as e:
        logger.info(f'[DIAG] {tag} 快照保存失败: {type(e).__name__}: {e}')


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
    """网易云游戏：登录弹窗填手机号 -> /phone-captchas（诊断版）。
    排查重点：弹窗是否打开、是否有二次确认、实际发出哪些请求。"""
    url = 'https://cg.163.com/#/mobile'
    logger.info('[DIAG] 网易云游戏：打开 %s', url)
    tab.get(url)
    time.sleep(4)
    try:
        logger.info('[DIAG] 网易云游戏：title=%r url=%r', tab.title, tab.url)
    except Exception as e:
        logger.info('[DIAG] 网易云游戏：读取标题失败 %s', e)
    _diag_snap(tab, 'wyyyx_01_initial')

    # 1) 引导/横屏遮罩
    try:
        shades = tab.eles('css=.confirm-shade')
        logger.info('[DIAG] 网易云游戏：初始 confirm-shade 数量=%d', len(shades))
        for i, s in enumerate(shades[:8]):
            try:
                logger.info('[DIAG] shade[%d] class=%r text=%r', i, s.attr('class'), (s.text or '')[:120])
            except Exception as e:
                logger.info('[DIAG] shade[%d] 读取失败 %s', i, e)
    except Exception as e:
        logger.info('[DIAG] 网易云游戏：枚举遮罩失败 %s', e)
    closed = False
    for sel in ('css=#app > div.slide.confirm-shade.popup.landscape > div > button',
                'css=.confirm-shade button'):
        e = tab.ele(sel, timeout=3)
        if e:
            logger.info('[DIAG] 关闭遮罩 selector=%s text=%r', sel, (e.text or '')[:60])
            try:
                e.click()
            except Exception:
                try:
                    e.click(by_js=True)
                except Exception as ee:
                    logger.info('[DIAG] 遮罩点击失败 %s', ee)
            closed = True
            time.sleep(1)
            break
    if not closed:
        logger.info('[DIAG] 未找到遮罩关闭按钮（可能没有遮罩）')

    # 2) 登录入口
    entry_sel = 'css=#app > header > div > div > div.nav-con > div.nav-userinfo > div.login-btn > div'
    entry = tab.ele(entry_sel, timeout=8)
    logger.info('[DIAG] 登录入口 found=%s', bool(entry))
    if not entry:
        logger.info('网易云游戏失败：未找到登录入口')
        _diag_snap(tab, 'wyyyx_02_no_entry')
        return None
    try:
        entry.click()
    except Exception:
        try:
            entry.click(by_js=True)
        except Exception as e:
            logger.info('[DIAG] 登录入口点击失败 %s', e)
    time.sleep(2)
    _diag_snap(tab, 'wyyyx_03_after_login_click')

    # 3) 手机号输入框
    try:
        inputs = tab.eles('css=#app input')
        logger.info('[DIAG] 弹窗后 #app input 数量=%d', len(inputs))
        for i, inp in enumerate(inputs[:10]):
            try:
                logger.info('[DIAG] input[%d] type=%r placeholder=%r cls=%r',
                            i, inp.attr('type'), inp.attr('placeholder'), inp.attr('class'))
            except Exception:
                pass
    except Exception as e:
        logger.info('[DIAG] 枚举 input 失败 %s', e)
    tel = None
    for sel in ('css=#app input[type=tel]', 'css=.login-phone input[type=tel]',
                'css=input[placeholder*="手机"]'):
        tel = tab.ele(sel, timeout=3)
        if tel:
            logger.info('[DIAG] 手机号输入框 selector=%s', sel)
            break
    if not tel:
        logger.info('网易云游戏失败：未找到手机号输入框')
        _diag_snap(tab, 'wyyyx_04_no_tel')
        return None
    tel.input(phone)
    time.sleep(0.3)
    try:
        logger.info('[DIAG] 手机号已填 len=%d tail=%s', len(str(tel.value)), mask_phone(str(tel.value))[-4:])
    except Exception:
        pass
    if dry_run:
        logger.info('网易云游戏 dry-run 通过'); return None
    _diag_snap(tab, 'wyyyx_05_filled')

    # 4) 发送按钮
    try:
        btns = tab.eles('css=#app .g-Btn-green2')
        logger.info('[DIAG] #app .g-Btn-green2 数量=%d', len(btns))
        for i, b in enumerate(btns[:10]):
            try:
                logger.info('[DIAG] btn[%d] text=%r cls=%r', i, (b.text or '')[:60], b.attr('class'))
            except Exception:
                pass
    except Exception as e:
        logger.info('[DIAG] 枚举按钮失败 %s', e)
    btn = None
    for b in tab.eles('css=#app .g-Btn-green2'):
        if '验证码' in (b.text or '') or '获取' in (b.text or ''):
            btn = b
            logger.info('[DIAG] 命中发送按钮 text=%r', (b.text or '')[:60])
            break
    if not btn:
        btn = tab.ele('css=#app > div.login-confirm.confirm-shade.fadein > div > div.cofirm-cont > div > div > div.login-box.login-phone > div.g-Btn.g-Btn-green2', timeout=4)
        if btn:
            logger.info('[DIAG] 用原选择器命中发送按钮')
    if not btn:
        logger.info('网易云游戏失败：未找到验证码按钮')
        _diag_snap(tab, 'wyyyx_06_no_btn')
        return None

    # 5) 全量抓包 + 二次确认
    tab.listen.start()
    try:
        try:
            btn.click()
        except Exception:
            btn.click(by_js=True)
    except Exception as e:
        logger.info('网易云游戏失败：点击异常 %s: %s', type(e).__name__, e)
        try:
            tab.listen.stop()
        except Exception:
            pass
        return None
    time.sleep(1.5)
    _diag_snap(tab, 'wyyyx_07_after_send_click')

    try:
        shades2 = tab.eles('css=.confirm-shade')
        logger.info('[DIAG] 点击后 confirm-shade 数量=%d', len(shades2))
        for i, s in enumerate(shades2[:8]):
            try:
                logger.info('[DIAG] after shade[%d] class=%r text=%r', i, s.attr('class'), (s.text or '')[:160])
            except Exception:
                pass
    except Exception as e:
        logger.info('[DIAG] 点击后枚举遮罩失败 %s', e)

    confirm = tab.ele('css=body > div.confirm-shade.fadein > div > div > div.cofirm-btns.double > a.g-Btn.g-Btn-green2', timeout=4)
    if not confirm:
        for txt in ('同意', '确认', '确定'):
            confirm = tab.ele(f'text={txt}', timeout=2)
            if confirm:
                logger.info('[DIAG] 备用确认文案=%s', txt)
                break
    if confirm:
        logger.info('[DIAG] 点击二次确认 text=%r', (confirm.text or '')[:80])
        try:
            confirm.click()
        except Exception:
            try:
                confirm.click(by_js=True)
            except Exception as e:
                logger.info('[DIAG] 二次确认点击失败 %s', e)
        time.sleep(1.5)
        _diag_snap(tab, 'wyyyx_08_after_confirm')
    else:
        logger.info('[DIAG] 未找到二次确认框')

    packets = []
    for _ in range(20):
        try:
            pkt = tab.listen.wait(timeout=1)
        except Exception as e:
            logger.info('[DIAG] listen.wait 异常 %s', e)
            break
        if not pkt:
            break
        packets.append(pkt)
    try:
        tab.listen.stop()
    except Exception:
        pass
    logger.info('[DIAG] 共抓到 %d 个包', len(packets))
    res = None
    for i, p in enumerate(packets[:20]):
        try:
            purl = p.request.url
        except Exception:
            purl = '?'
        try:
            body = str(p.response.body)[:400]
        except Exception as e:
            body = f'<no body: {e}>'
        logger.info('[DIAG] pkt[%d] %s -> %s', i, purl, body)
        if res is None and ('phone-captchas' in purl or 'captcha' in purl.lower()):
            try:
                res = p.response.body
            except Exception:
                pass

    if res is None:
        logger.info('网易云游戏失败：未拿到 /phone-captchas 响应（抓包见上）')
        _diag_snap(tab, 'wyyyx_09_no_response')
        return None
    logger.info(f'----网易云游戏{mask_phone(phone)}----：{res}')
    return res


def wjs(tab, browser, phone, dry_run=True):
    """网经社：注册页填手机号 -> 页面文案判断"""
    tab.get('https://www.100ec.cn/Index/dsb-reg.html')
    time.sleep(2)
    tel = tab.ele('css=#phone', timeout=8)
    if not tel:
        logger.info('网经社失败：未找到手机号输入框'); return None
    tel.input(phone)
    email = tab.ele('css=#email', timeout=5)
    if email:
        email.input('sasafda22@qq.com')
    if dry_run:
        logger.info('网经社 dry-run 通过'); return None
    agree = tab.ele('css=#dsbReg > div:nth-child(7) > p > label > span', timeout=5)
    if not agree:
        logger.info('网经社失败：未找到协议勾选'); return None
    agree.click()
    reg = tab.ele('css=#register', timeout=5)
    if not reg:
        logger.info('网经社失败：未找到注册按钮'); return None
    reg.click()
    time.sleep(1)
    chk = tab.ele('css=#checkInfo', timeout=5)
    if not chk:
        logger.info('网经社失败：未找到确认按钮'); return None
    chk.click()
    time.sleep(3)
    txt = ''
    e = tab.ele('css=#dsbLogin1 > div:nth-child(4) > div', timeout=3)
    if e:
        txt = e.text or ''
    res = {'site': '网经社', 'text': txt}
    logger.info(f'----网经社{mask_phone(phone)}----：{txt or "未找到状态文案"}')
    return res if '登录' in txt else None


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
    """云88：试用申请页填手机号 -> /sendCodeForApplyJoin。
    实测短信接口未捕获、按钮易失效，已放弃；下方原逻辑保留备用。"""
    logger.info('云88失败：短信接口未捕获且按钮易失效，已放弃'); return None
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
    """指南者(znz)：与 lmt 完全同一页面/接口。
    站点对同 IP+手机号强频控，连续两次发送第二次必被拒。
    若 lmt 刚成功过（同一次运行、同号码），直接复用其结果，避免重复请求。"""
    if _LMT_LAST_RESULT and time.time() - _LMT_LAST_RESULT[0] < 600 and _LMT_LAST_RESULT[1] == phone:
        res = _LMT_LAST_RESULT[2]
        logger.info(f'----指南者{mask_phone(phone)}----：{res}（复用 lmt 结果，同站点不重复发送）')
        return res
    return lmt(tab, browser, phone, dry_run)
