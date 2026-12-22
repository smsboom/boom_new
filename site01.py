import os
import time
import json,re
from common import logger

def aliyun(tab, browser, phone, dry_run=True):
    tab.get('https://account.aliyun.com/register/qr_register.htm')
    time.sleep(3)
    frame = tab.get_frame('alibaba-register-box')
    frame.ele('#mobile').input(phone)
    if dry_run:
        logger.info('阿里云 dry-run 通过'); return None
    tab.listen.start(targets='registerLegacy')
    frame.ele('text=获取验证码').click()
    res = tab.listen.wait(timeout=10).response.body
    logger.info(f'----阿里云----：{res}'); return res

def baidu(tab, browser, phone, dry_run=True, timeout=8):
    """打开百度短信登录，点发送验证码并抓响应。失败返回 None。
    dry_run=True 只走前置步骤，不真的发短信。"""
    try:
        log = logger.info          # 复用你项目里的 logger
    except NameError:
        log = lambda msg: print(msg, flush=True)   # CI 里 print 必须 flush，否则日志憋着不输出

    # 接口路径会变，宽抓包后再按 URL 筛
    url_re = re.compile(r'(senddpass|login/sms|sms/send|smscode|sendcode|v2/api\?.*sms)', re.I)

    log('百度：开始')
    tab.get('https://www.baidu.com/', timeout=30)
    time.sleep(3)   # GHA 网络慢，等登录按钮的 JS 事件绑定完，否则 by_js 点击是白点
    log('百度：页面已加载，找登录按钮')

    login = None
    for sel in ('css=#s-top-loginbtn', 'text:登录'):
        try:
            el = tab.ele(sel, timeout=8)
            if el and el.states.is_displayed:
                login = el
                break
        except Exception:
            pass
    if not login:
        snippet = ''
        try:
            snippet = (tab.run_js('return document.body.innerText') or '')[:250].replace('\n', ' ')
        except Exception:
            pass
        log(f'百度失败：没找到登录按钮，标题={tab.title}，正文={snippet}')
        return None
    try:
        login.click()                    # 真实点击优先
    except Exception:
        login.click(by_js=True)
    time.sleep(2)

    # 有的环境登录框会开在新标签页
    try:
        if browser is not None and browser.tabs_count > 1:
            tab = browser.latest_tab
    except Exception:
        pass
    log('百度：已点登录，等短信登录入口')

    sms_tab = None
    for sel in ('css=[id*="changeSmsCodeItem"]',
                'css=#TANGRAM__PSP_11__changeSmsCodeItem',
                'text:短信登录'):
        try:
            el = tab.ele(sel, timeout=6)
            if el:
                sms_tab = el
                break
        except Exception:
            pass
    if not sms_tab:
        snippet = ''
        try:
            snippet = (tab.run_js('return document.body.innerText') or '')[:250].replace('\n', ' ')
        except Exception:
            pass
        log(f'百度失败：登录框/短信入口没出现，标题={tab.title}，正文={snippet}')
        return None
    log('百度：找到短信登录入口')
    sms_tab.click(by_js=True)
    time.sleep(1)

    try:
        phone_el = tab.ele('css=input[id*="__smsPhone"]', timeout=10)
    except Exception:
        phone_el = None
    if not phone_el:
        log('百度失败：短信面板未出现')
        return None
    phone_el.input(str(phone))
    time.sleep(0.3)
    log('百度：手机号已填')

    # 关键：不勾协议，百度会静默丢弃点击，一个请求都不发
    try:
        agree = tab.ele('css=input[id*="__smsIsAgree"]', timeout=5)
    except Exception:
        agree = None
    if agree and not agree.states.is_checked:
        agree.click(by_js=True)
        time.sleep(0.3)
        if not agree.states.is_checked:
            agree.check(by_js=True)
    if agree and not agree.states.is_checked:
        log('百度失败：用户协议勾选不上')
        return None

    try:
        risk = tab.ele('css=.upsms-dialog-wrap', timeout=0.5)
        risk_on = bool(risk and risk.states.is_displayed)
    except Exception:
        risk_on = False
    if risk_on:
        log('百度失败：命中风控弹窗，需短信验证（非接口超时）')
        return None

    if dry_run:
        log('百度 dry-run 通过')
        return None

    try:
        send_btn = tab.ele('css=button[id*="__smsTimer"]', timeout=8)
    except Exception:
        send_btn = None
    if not send_btn:
        log('百度失败：找不到发送验证码按钮')
        return None

    log('百度：点击发送验证码')
    tab.listen.start(targets=True)
    try:
        send_btn.click()           # 真实点击，不用 by_js，避免绕过百度的事件校验
        time.sleep(timeout)
        # steps() 不传 timeout 是无限生成器，会永远卡住；这里必须给 timeout，并过滤结尾哨兵 False
        packets = [p for p in tab.listen.steps(timeout=1) if p]
    finally:
        tab.listen.stop()
    log(f'百度：抓到 {len(packets)} 个包')

    hits = [p for p in packets if url_re.search(p.url or '')]
    if hits:
        try:
            body = hits[-1].response.body if hits[-1].response else None
        except Exception as e:
            log(f'百度失败：响应体读取失败 {e}')
            return None
        log(f'----百度----：{body}')
        return body

    # 没抓到包但按钮进入倒计时，也算发送成功
    try:
        timer = tab.ele('css=button[id*="__smsTimer"]', timeout=1)
        timer_text = timer.text if timer else ''
    except Exception:
        timer_text = ''
    if re.search(r'\d+\s*[sS秒]|重新发送|重新获取', timer_text or ''):
        log('百度：未抓到接口包，但按钮已进入倒计时，按发送成功处理')
        return {'sent': True, 'source': 'countdown'}

    hint = ''
    for sel in ('css=[id*="smsError"]', 'css=[id*="tipToast-body"]'):
        try:
            el = tab.ele(sel, timeout=0.4)
            if el and (el.text or '').strip():
                hint = el.text.strip()[:120]
                break
        except Exception:
            pass
    log(f'百度失败：{hint or "点击后未产生任何请求（接口路径变化或风控）"}')
    return None


def fenghuang(tab, browser, phone, dry_run=True):
    tab.get('https://user.ifeng.com/register/')
    pe = 'css=#root > div > div.index_main_x8Om1.clearfix.w1000 > div.index_formContent_IsGlh > div.index_box_tjcy1 > div.index_formList_miyat > div > div.index_innerWrapper_bc67f > div.index_userName_tlg6E.clearfix > label > div > div > input[type=text]'
    se = 'css=#root > div > div.index_main_x8Om1.clearfix.w1000 > div.index_formContent_IsGlh > div.index_box_tjcy1 > div.index_formList_miyat > div > div.index_innerWrapper_bc67f > div.index_vCode_SojNC.clearfix > div'
    tab.ele(pe).input(phone)
    if dry_run:
        logger.info('凤凰网 dry-run 通过'); return None
    tab.listen.start(targets='sendsms')
    tab.ele(se).click()
    res = tab.listen.wait(timeout=10).response.body
    logger.info(f'----凤凰网----：{res}'); return res

def _ltyp_click_send(tab):
    """点可见的「发送验证码」。页面成功后会显示倒计时，需按文本定位。"""
    try:
        el = tab.ele('xpath://div[contains(@class,"change-code") and '
                     'contains(.,"发送验证码")]', timeout=4)
        if not el:
            return False
        try:
            el.click()
        except Exception:
            el.click(by_js=True)
        return True
    except Exception:
        return False


def _ltyp_ocr(raw):
    """联通云盘图形验证码（60x22 JPEG）识别，兼容 ddddocr 1.5.5。"""
    if not raw:
        return ''
    try:
        import cv2
        import numpy as np
        import ddddocr
    except Exception as ex:
        logger.info(f'联通云盘 OCR 跳过：{type(ex).__name__}: {ex}')
        return ''
    try:
        im = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
        if im is None:
            return ''
        # 原图 60x22 很小，放大 3 倍识别更稳
        im = cv2.resize(im, None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC)
        ok, buf = cv2.imencode('.png', im)
        if not ok:
            return ''
        ocr = ddddocr.DdddOcr(show_ad=False)
        r = ocr.classification(buf.tobytes())
        if isinstance(r, dict):        # 1.5.5 probability=True 的返回
            try:
                r = ''.join(r['charsets'][i.index(max(i))] for i in r['probability'])
            except Exception:
                r = ''
        return ''.join(ch for ch in str(r) if ch.isalnum())
    except Exception as ex:
        logger.info(f'联通云盘 OCR 失败：{type(ex).__name__}: {ex}')
        return ''


def _ltyp_meta_code(body):
    if isinstance(body, dict):
        return str((body.get('meta') or {}).get('code', ''))
    try:
        return str((json.loads(body) or {}).get('meta', {}).get('code', ''))
    except Exception:
        return ''


def _ltyp_cap_img(tab, timeout=8):
    """取当前可见的短信登录图形验证码元素（#pane-2 内，避免拿到隐藏的账号登录图）。"""
    end = time.time() + timeout
    while time.time() < end:
        try:
            el = tab.ele('css=#pane-2 img.code-img', timeout=1)
            if el and el.states.is_displayed:
                return el, el.attr('src') or ''
        except Exception:
            pass
        time.sleep(0.3)
    return None, ''


def _ltyp_cap_bytes(el):
    try:
        return el.get_screenshot(as_bytes=True)
    except Exception:
        pass
    try:
        p = el.get_screenshot()
        if isinstance(p, bytes):
            return p
        if isinstance(p, str) and os.path.exists(p):
            with open(p, 'rb') as f:
                raw = f.read()
            try: os.remove(p)
            except Exception: pass
            return raw
    except Exception:
        pass
    return None


def _ltyp_click_refresh(tab):
    try:
        el = tab.ele('xpath://div[contains(@class,"change-code") and '
                     'contains(.,"换一张")]', timeout=3)
        if el:
            el.click()
            return True
    except Exception:
        pass
    return False


def ltyp(tab, browser, phone, dry_run=True):
    """4 联通云盘：手机号 -> 发送验证码 -> 图形验证码 OCR -> 再发送。

    2026-12-20 实测：
    - 登录页 https://pan.wo.cn/login，手机号 input[placeholder="请输入手机号码"]；
    - 发码接口是 POST /api-user/v2/sms/sendMessageCode（旧代码监听
      sendMessageCodeBase，永远抓不到包，随后 False.response 触发
      'bool' object has no attribute 'response'）；
    - 第一次点击返回 meta.code=6006「图形验证码未输入或缺失参数！」，
      页面出现 input[placeholder="请输入图形验证码"] 和 img.code-img
      （GET /api-user/getverifycode?uuid=...，60x22 JPEG）；
    - ddddocr 识别后填入，再点一次「发送验证码」，返回
      {'meta': {'code': '200', 'message': 'OK'}, 'result': {...}} 即发码成功。
    """
    tab.get('https://pan.wo.cn/login', timeout=40)
    tel = None
    for _ in range(10):
        tel = tab.ele('css=input[placeholder="请输入手机号码"]', timeout=2)
        if tel:
            break
        time.sleep(1)
    if not tel:
        logger.info('联通云盘失败：未找到手机号输入框'); return None
    tel.input(phone)
    if dry_run:
        logger.info('联通云盘 dry-run 通过'); return None

    def wait_send(timeout=15):
        end = time.time() + timeout
        while time.time() < end:
            try:
                pkt = tab.listen.wait(timeout=1)
            except Exception:
                continue
            if not pkt:
                continue
            try:
                if 'sendMessageCode' not in (pkt.request.url or ''):
                    continue
                return pkt.response.body
            except Exception:
                continue
        return None

    tab.listen.start(targets='sendMessageCode')
    try:
        if not _ltyp_click_send(tab):
            logger.info('联通云盘失败：未找到发送验证码按钮'); return None
        body = wait_send()

        if _ltyp_meta_code(body) == '200':
            logger.info(f'----联通云盘****{phone[-4:]}----：{body}')
            return body
        if _ltyp_meta_code(body) == '6008':
            logger.info('联通云盘失败：短信发送过于频繁（6008），本次跳过'); return body

        if not tab.ele('css=input[placeholder="请输入图形验证码"]', timeout=8):
            logger.info('联通云盘失败：图形验证码输入框未出现'); return body

        # 每次错误后页面会自动换一张；最多识别 6 次
        for attempt in range(1, 7):
            el, src = _ltyp_cap_img(tab, timeout=8)
            if not el:
                logger.info('联通云盘失败：未找到图形验证码图片'); return body
            code = _ltyp_ocr(_ltyp_cap_bytes(el))
            logger.info(f'联通云盘图形验证码第{attempt}次 OCR：{code!r}')
            if not code:
                _ltyp_click_refresh(tab)
                time.sleep(1)
                continue

            cap_inp = tab.ele('css=input[placeholder="请输入图形验证码"]', timeout=3)
            if not cap_inp:
                logger.info('联通云盘失败：图形验证码输入框消失'); return body
            cap_inp.input(code)
            time.sleep(0.2)
            tab.listen.clear()
            if not _ltyp_click_send(tab):
                break
            body = wait_send()
            if body is not None:
                logger.info(f'----联通云盘****{phone[-4:]}----：{body}')
                if _ltyp_meta_code(body) == '200':
                    return body
                if _ltyp_meta_code(body) in ('6006', '6007'):
                    # 6007 时页面会自动 getSmsVerifyCode() 换图，等 src 变化
                    for _ in range(24):
                        time.sleep(0.25)
                        el2, src2 = _ltyp_cap_img(tab, timeout=1)
                        if el2 and src2 and src2 != src:
                            break
                    continue
                return body
            logger.info(f'联通云盘第{attempt}次未抓到发码响应')
        return body
    finally:
        try: tab.listen.stop()
        except Exception: pass

def tyyp(tab, browser, phone, dry_run=True):
    tab.get('https://cloud.189.cn/web/login.html')
    time.sleep(1)
    # 无头模式下 #j-jump-sms 位于隐藏的账号登录面板，普通 click 会报
    # "该元素没有位置及大小"，必须用 by_js=True 强制点击
    tab.ele('css=#tab-pw > span').click(by_js=True)
    time.sleep(0.5)
    tab.ele('css=#j-jump-sms').click(by_js=True)
    time.sleep(0.5)
    tab.ele('css=#dynamicUserName').input(phone)
    if dry_run:
        logger.info('天翼云盘 dry-run 通过'); return None
    tab.listen.start(targets='/sendSmsCode.do')
    tab.ele('css=#j-msg-verifyCode').click(by_js=True)
    res = tab.listen.wait(timeout=10).response.body
    logger.info(f'----天翼云盘----：{res}'); return res

    # phone = str(phone)
    # # 无头模式下 UA 带 HeadlessChrome，小红书会判定风险并跳到“安全限制”页，这里改成普通 Chrome
    # ua = tab.run_js('return navigator.userAgent')
    # if 'HeadlessChrome' in ua:
    #     tab.run_cdp('Emulation.setUserAgentOverride', userAgent=ua.replace('HeadlessChrome', 'Chrome'))
    # tab.get('https://www.xiaohongshu.com/explore')
    # time.sleep(6)
    # inp = tab.ele('css:.login-container input[name="xhs-pc-web-phone"]', timeout=3)
    # if not inp:
    #     # 站点可能触发“安全限制”风控
    #     logger.info(f'小红书失败：页面触发安全限制或登录框未找到 url={tab.url[:100]}'); return None
    # inp.input(phone)
    # if dry_run:
    #     logger.info('小红书 dry-run 通过'); return None
    # pkt = None
    # try:
    #     # 协议勾选框默认不勾，不勾点“获取验证码”只会弹“阅读并同意”提示
    #     agree = tab.ele('css:.login-container .agreements .agree-icon', timeout=3)
    #     if 'agreed' not in agree.html:
    #         agree.click(by_js=True)
    #     tab.listen.start(targets='send_code?phone')
    #     tab.ele('css:.login-container label.auth-code .code-button').click(by_js=True)
    #     pkt = tab.listen.wait(timeout=10)
    # except Exception as e:
    #     logger.info(f'小红书失败：{type(e).__name__}: {e}'); return None
    # finally:
    #     tab.listen.stop()
    # if not pkt:
    #     logger.info('小红书失败：未抓到发送接口'); return None
    # res = pkt.response.body
    # logger.info(f'----小红书----：{res}'); return res


def xueqiu(tab, browser, phone, dry_run=True):
    # 默认 HeadlessChrome UA 会被雪球安全策略直接拦截（返回「访问提示」页，
    # 登录框根本不存在），必须先覆盖 UA
    tab.run_cdp('Network.setUserAgentOverride', userAgent=(
        'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
        '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'))
    tab.get('https://xueqiu.com/')
    time.sleep(5)

    if '安全策略拦截' in tab.title:
        logger.info('雪球失败：仍被安全策略拦截（UA 未生效或本机 IP 已受限）'); return None

    inp = tab.ele('css=input[placeholder="请输入手机号"]', timeout=3)
    if not inp:
        logger.info('雪球失败：手机号输入框未找到'); return None
    inp.clear()
    inp.input(phone)
    time.sleep(1)

    # 协议必须勾选，否则点发送验证码不发出任何请求。
    # 未勾选时图标 class 含 nochecked，勾选后该类消失
    agree = tab.ele('css=i[class*="nochecked"]', timeout=3)
    if not agree:
        logger.info('雪球失败：协议勾选框未找到'); return None
    agree.click()
    time.sleep(1)
    if tab.ele('css=i[class*="nochecked"]', timeout=1):
        logger.info('雪球失败：协议勾选未生效'); return None

    if dry_run:
        logger.info('雪球 dry-run 通过'); return None

    # 手机号填入后按钮 class 才追加 newLogin_active_2CK
    btn = tab.ele('css=a[class*="send-code"]', timeout=3)
    if not btn:
        logger.info('雪球失败：发送验证码按钮未找到'); return None
    if 'active' not in (btn.attr('class') or ''):
        logger.info('雪球失败：发送验证码按钮不可用（手机号未生效）'); return None

    # 点击后先 GET /snb/provider/gee_test/get 取极验 token，
    # 再 POST /account/sms/send_verification_code.json
    tab.listen.start('/account/sms/')
    btn.click()
    pkt = tab.listen.wait(timeout=15)
    tab.listen.stop()

    if not pkt:
        if tab.ele('css=[class*="geetest"]', timeout=1):
            why = '触发极验滑块，需人工或打码平台处理'
        else:
            why = '协议未勾选、接口路径变更或处于发送冷却'
        logger.info(f'雪球失败：未抓到发送接口（{why}）'); return None

    res = pkt.response.body
    logger.info(f'----雪球----：{res}')
    return res


def juliang(tab, browser, phone, dry_run=True):
    tab.get('https://business.oceanengine.com/login')
    time.sleep(6)          # 页面要加载 mssdk 风控 SDK，3 秒不够

    # 默认是「邮箱登录」，必须先切到「手机登录」。
    # 用精确 css：text=手机登录 会模糊匹配到外层容器
    sw = tab.ele('css=div.account-center-switch-button.mobile', timeout=5)
    if not sw:
        logger.info('巨量失败：手机登录入口未找到'); return None
    sw.click()
    time.sleep(2)

    inp = tab.ele('css=input[placeholder="请输入手机号码"]', timeout=3)
    if not inp:
        logger.info('巨量失败：手机号输入框未找到'); return None
    inp.clear()
    inp.input(phone)
    time.sleep(1)

    # 协议必须勾选，否则点发送验证码无反应。
    # 勾选状态看 class 是否带 checked，图标本身样式不变
    agree = tab.ele('css=div.account-center-agreement-check', timeout=3)
    if not agree:
        logger.info('巨量失败：协议勾选框未找到'); return None
    if 'checked' not in (agree.attr('class') or ''):
        agree.click()
        time.sleep(1)
    if 'checked' not in (agree.attr('class') or ''):
        logger.info('巨量失败：协议勾选未生效'); return None

    if dry_run:
        logger.info('巨量 dry-run 通过'); return None

    # 手机号填入后按钮才从 disable 变 active
    btn = tab.ele('css=div.account-center-code-captcha', timeout=3)
    if not btn:
        logger.info('巨量失败：发送验证码按钮未找到'); return None
    if 'active' not in (btn.attr('class') or ''):
        logger.info('巨量失败：发送验证码按钮不可用（手机号未生效）'); return None

    # targets 是 URL 子串匹配：
    # POST https://sso.oceanengine.com/passport/sso/send_activation_code/v2/
    tab.listen.start('send_activation_code')
    btn.click()            # 真实点击，不用 by_js
    pkt = tab.listen.wait(timeout=15)
    tab.listen.stop()

    if not pkt:
        btn = tab.ele('css=div.account-center-code-captcha', timeout=2)
        if btn and (btn.text or '').strip().endswith('S'):
            why = f'接口已调用过，按钮倒计时中（{btn.text}）'
        elif tab.ele('css=[class*="captcha"] img', timeout=1):
            why = '触发图形验证码'
        else:
            why = '触发风控或当天频次限制'
        logger.info(f'巨量失败：未抓到发送接口（{why}）'); return None

    res = pkt.response.body
    logger.info(f'----巨量----：{res}')
    return res


def tuxi(tab, browser, phone, dry_run=True):
    tab.get('https://kdcs.tuxi.com/#/login')
    time.sleep(3)
    mode = tab.eles('css=.mode-item')
    if len(mode) >= 2:
        mode[1].click()
    time.sleep(1)
    inp = tab.ele('css=input[placeholder="请输入用户名"]', timeout=3)
    if not inp:
        logger.info('兔喜失败：手机号输入框未找到'); return None
    inp.input(phone)
    if dry_run:
        logger.info('兔喜 dry-run 通过'); return None
    tab.listen.start(targets='gateway.do')
    btn = tab.ele('css=.verify-code-input-btn', timeout=3)
    if not btn:
        logger.info('兔喜失败：获取验证码按钮未找到'); return None
    btn.click()
    pkt = tab.listen.wait(timeout=10)
    if not pkt:
        logger.info('兔喜失败：未抓到发送接口'); return None
    res = pkt.response.body
    # 站点返回 isRisk=1 表示触发风控，视为失败
    if isinstance(res, dict) and (res.get('result', {}).get('isRisk') == 1 or 'risk_control' in str(res.get('statusCode', ''))):
        logger.info(f'兔喜失败：触发风控验证 {res}'); return None
    logger.info(f'----兔喜----：{res}'); return res

def shuidichou(tab, browser, phone, dry_run=True):
    """10 水滴筹：首页 https://www.shuidichou.com/ 的筹款登记弹窗。

    2026-12-20 实测：
    - 腾讯云 WAF 会按 HeadlessChrome UA 直接 403，必须先覆盖成普通 Chrome UA；
    - 页面里有两个「请输入手机号码」：.registration 里的隐藏，
      真正可见的是 .popup-body 里的那个；
    - 协议 .popup-body img.chooseImgs：src 从 no-choose-3.png 变 choose-3.png；
    - 点 .popup-body button.code-btn，接口 POST
      passport.shuidihuzhu.com/api/account/v3/verify-code-send，返回 code:0。
    """
    try:
        tab.run_cdp('Network.setUserAgentOverride', userAgent=(
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
            '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'))
    except Exception:
        pass
    tab.get('https://www.shuidichou.com/', timeout=40)

    tel = btn = None
    for _ in range(12):
        tel = tab.ele('css=.popup-body input[placeholder="请输入手机号码"]', timeout=2)
        btn = tab.ele('css=.popup-body button.code-btn', timeout=2)
        if tel and btn:
            try:
                if tel.states.is_displayed and tel.rect.size[0] > 0:
                    break
            except Exception:
                pass
        time.sleep(1)
    if not (tel and btn):
        logger.info('水滴筹失败：未找到首页弹窗手机号输入框/获取验证码按钮'); return None
    tel.input(phone)
    time.sleep(0.5)
    if (tel.value or '') != phone:
        logger.info('水滴筹失败：手机号输入未生效'); return None

    agree = tab.ele('css=.popup-body img.chooseImgs', timeout=3)
    if not agree:
        logger.info('水滴筹失败：协议勾选框未找到'); return None
    if 'no-choose' in (agree.attr('src') or ''):
        agree.click()
        time.sleep(0.5)
    if 'no-choose' in (agree.attr('src') or ''):
        logger.info('水滴筹失败：协议勾选未生效'); return None

    if dry_run:
        logger.info('水滴筹 dry-run 通过'); return None

    tab.listen.start('verify-code-send')
    try:
        try:
            btn.click()
        except Exception:
            btn.click(by_js=True)
        pkt = tab.listen.wait(timeout=15)
    finally:
        try: tab.listen.stop()
        except Exception: pass
    if not pkt:
        logger.info('水滴筹失败：未抓到 verify-code-send 响应'); return None

    body = pkt.response.body
    if isinstance(body, bytes):
        body = body.decode('utf-8', 'ignore')
    if isinstance(body, str):
        try:
            body = json.loads(body)
        except Exception:
            pass
    logger.info(f'----水滴筹----：{body}')
    return body

# 本文件站点清单：新增站点函数后把名字加进这里，main.py 自动汇总
FUNCTIONS = [aliyun, baidu, fenghuang, ltyp, tyyp, xueqiu, juliang, tuxi, shuidichou]
