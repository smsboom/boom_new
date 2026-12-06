import time, re
from common import logger, slidecapture, mask_phone
from slidecaptcha import solve_slider, HAS_CV2

def doubao(tab, browser, phone, dry_run=True):
    res = "错误"
    logger.info(f'----豆包----：{res}'); return res
    # phone = str(phone)
    # tab.get('https://www.doubao.com/chat/')
    # time.sleep(2)
    # btn = tab.ele('css:button[data-testid="to_login_button"]', timeout=10)
    # if not btn:
    #     # 找不到登录按钮：多半是该浏览器已登录，或被风控拦截。截图留证
    #     logger.info(f'豆包失败：未找到登录按钮 url={tab.url} title={tab.title}，截图 doubao_debug.png')
    #     tab.get_screenshot(path='doubao_debug.png')
    #     return None
    # btn.click(by_js=True)
    # time.sleep(1.5)
    # if dry_run:
    #     logger.info('豆包 dry-run 通过'); return None
    # pkt = None
    # try:
    #     tab.listen.start(targets='send_code')
    #     tab.ele('css:button[data-testid="login_phone_verify_button"]', timeout=8).click(by_js=True)
    #     time.sleep(1)
    #     # 关闭可能弹出的“下载电脑版”广告弹窗
    #     promo = tab.ele('xpath://button[.//text()[contains(., "立即下载")]]', timeout=0.5)
    #     if promo:
    #         for b in promo.ele('xpath:ancestor::*[@data-slot="dialog"][1]', timeout=1).eles('xpath:.//button'):
    #             if '立即下载' not in (b.text or ''):
    #                 b.click(by_js=True); time.sleep(0.5); break
    #     inp = tab.ele('css:input[data-testid="login_phone_number_input"]', timeout=8)
    #     inp.click(by_js=True)
    #     inp.input(phone)
    #     chk = tab.ele('css:button[data-testid="login_agreement_check"]', timeout=5)
    #     if chk.attr('aria-checked') != 'true':
    #         chk.click(by_js=True)
    #     tab.ele('css:button[data-testid="login_next_button"]', timeout=5).click(by_js=True)
    #     pkt = tab.listen.wait(timeout=12)
    # except Exception as e:
    #     logger.info(f'豆包失败：{type(e).__name__}: {e}'); return None
    # finally:
    #     tab.listen.stop()
    # if not pkt:
    #     logger.info('豆包失败：未拿到响应'); return None
    # res = pkt.response.body
    # logger.info(f'----豆包----：{安全限制}'); return res




def kye(tab, browser, phone, dry_run=True):
    tab.get('https://uc.ky-express.com/#/login/password?sourceFrom=website')
    time.sleep(2)
    tab.ele('text=短信登录').click()
    time.sleep(1)
    inp = tab.ele('css=input[type=tel]')
    inp.input(phone)
    if dry_run:
        logger.info('跨越速运 dry-run 通过'); return None
    logger.info('跨越速运失败：强制滑块验证，无法通过'); return None


def webcsdn(tab, browser, phone, dry_run=True):
    tab.get('https://webapp.csdn.net/')
    time.sleep(1)
    tab.ele('css=.newLogin-mobile_phoneNum').input(phone)
    if dry_run:
        logger.info('CSDN学院 dry-run 通过'); return None
    tab.listen.start(targets='sendAppVerifyCode')
    tab.ele('css=.newLogin-mobile_send').click()
    time.sleep(1)
    pkt = tab.listen.wait(timeout=12)
    if not pkt:
        logger.info('CSDN学院失败：未拿到响应'); return None
    res = pkt.response.body
    logger.info(f'----CSDN学院----：{res}'); return res


def _snap(tab, tag):
    """失败时保存截图和页面源码, 返回截图路径"""
    try:
        os.makedirs(DEBUG_DIR, exist_ok=True)
        ts = time.strftime('%H%M%S')
        img = os.path.join(DEBUG_DIR, f'{ts}_{tag}.png')
        tab.get_screenshot(path=DEBUG_DIR, name=f'{ts}_{tag}.png', full_page=True)
        html = os.path.join(DEBUG_DIR, f'{ts}_{tag}.html')
        with open(html, 'w', encoding='utf-8') as f:
            f.write(tab.html)
        logger.info(f'已保存调试快照: {img}')
        return img
    except Exception as e:
        logger.info(f'快照保存失败: {e}')
        return None


def _btn_text(tab):
    """获取验证码按钮当前文本 (倒计时时形如 '获取验证码(47s)')"""
    try:
        e = tab.ele('text=获取验证码', timeout=3)
        return e.text if e else None
    except Exception:
        return None


def huoshanyq(tab, browser, phone, dry_run=True):
    tab.get('https://console.volcengine.com/auth/signup')
    logger.info(f'页面打开: {tab.url} | {tab.title}')

    # 1. 填手机号
    tel = tab.ele('css=#Tel_input', timeout=10)
    if not tel:
        logger.info('火山引擎失败：未找到手机号输入框'); _snap(tab, 'no_tel_input'); return None
    tel.input(phone)
    time.sleep(0.5)
    actual = tel.attr('value')
    logger.info(f'手机号已输入: {actual}')
    if actual != phone:
        logger.info(f'火山引擎失败：输入未生效 (期望 {phone})'); _snap(tab, 'input_fail'); return None

    if dry_run:
        logger.info('火山引擎 dry-run 通过'); return None

    # 2. 勾选协议
    try:
        cb = tab.ele('css=.arco-checkbox', timeout=5)
        if not cb:
            logger.info('火山引擎失败：未找到协议复选框'); _snap(tab, 'no_checkbox'); return None
        if 'arco-checkbox-checked' not in (cb.attr('class') or ''):
            cb.click()
            time.sleep(0.6)
        cls = tab.ele('css=.arco-checkbox').attr('class') or ''
        if 'arco-checkbox-checked' not in cls:
            logger.info(f'火山引擎失败：复选框勾选未生效 (class={cls})')
            _snap(tab, 'checkbox_fail'); return None
        logger.info('协议复选框已勾选')

        # 3. 检查按钮可用态
        btn = tab.ele('text=获取验证码', timeout=5)
        if not btn or not btn.states.is_enabled:
            logger.info('火山引擎失败：获取验证码按钮不可用')
            _snap(tab, 'btn_disabled'); return None

        # 4. 启动监听并点击
        tab.listen.start(targets='login/mixtureLogin')
        btn.click()
        logger.info('已点击 获取验证码')
    except Exception as e:
        logger.info(f'火山引擎失败：{type(e).__name__}: {e}')
        _snap(tab, 'click_exception')
        try: tab.listen.stop()
        except Exception: pass
        return None

    # 5. 等待响应
    pkt = tab.listen.wait(timeout=12)
    tab.listen.stop()

    if not pkt:
        # 关键诊断: 按钮进入倒计时 = 短信其实发出去了, 只是没抓到包
        txt = _btn_text(tab)
        logger.info(f'未抓到响应包, 当前按钮文本: {txt}')
        if txt and re.search(r'\d+\s*s', txt):
            logger.info('火山引擎：短信已发送(按钮倒计时中), 但响应包未捕获, 视为成功')
            return {'EventName': 'SendTelCode', '_note': 'countdown_detected'}
        logger.info('火山引擎失败：疑似触发人机验证或点击未生效')
        _snap(tab, 'no_packet')
        return None

    # 6. 解析响应
    logger.info(f'抓到响应: {pkt.response.status} {pkt.url[:100]}')
    try:
        res = pkt.response.body
    except Exception as e:
        logger.info(f'火山引擎失败：响应体读取失败 {e}'); return None
    logger.info(f'----火山引擎----：{res}')

    if isinstance(res, dict) and res.get('EventName') == 'SendTelCode':
        # res['Result']['LoginCredentialId'] 后续提交验证码时会用到
        return res

    # 接口有响应但事件不对 (如手机号已注册/触发风控, 错误信息通常在响应体里)
    logger.info('火山引擎失败：响应异常, 未确认短信下发')
    _snap(tab, 'bad_response')
    return None


def juren(tab, browser, phone, dry_run=True):
    tab.get('https://reg.ztgame.com/')
    time.sleep(1.5)
    tab.ele('text=+86').next().input(phone)
    if dry_run:
        logger.info('巨人网络 dry-run 通过'); return None
    tab.listen.start(targets='/query?account=')
    tab.ele('css=input.get-mpcode').click()
    pkt = tab.listen.wait(timeout=12)
    if not pkt:
        logger.info('巨人网络失败：未拿到响应'); return None
    res = pkt.response.body
    logger.info(f'----巨人网络----：{res}'); return res


def kzxy(tab, browser, phone, dry_run=True):
    tab.get('https://ci.cn/grzx#/mobile')
    time.sleep(1.5)
    sr = tab.ele('css=ci-m-2').shadow_root
    sr.ele('css=#phone').input(phone)
    if dry_run:
        logger.info('孔子学院 dry-run 通过'); return None
    tab.listen.start(targets='/phoneCode')
    try:
        sr.ele('css=button').click()
    except Exception as e:
        logger.info(f'孔子学院失败：{type(e).__name__}: {e}'); return None
    pkt = tab.listen.wait(timeout=12)
    if not pkt:
        logger.info('孔子学院失败：未拿到响应'); return None
    res = pkt.response.body
    logger.info(f'----孔子学院----：{res}'); return res


def _open_login_dialog(tab):
    """点击右上角头像图标打开/激活登录弹窗.
    头像 img 的 src 含 user.png (如 .../xiezuocat/user.png), 任意窗口尺寸都稳定,
    不依赖像素坐标 (服务器默认 800x600 下头像在 x≈697, 用坐标会找不到)."""
    for sel in ('css=img[src*="user.png"]', 'css=img[src*="xiezuocat/user"]'):
        e = tab.ele(sel, timeout=3)
        if e:
            try:
                e.click()
            except Exception:
                e.click(by_js=True)
            time.sleep(1.5)
            return True
    return False


def mita(tab, browser, phone, dry_run=True):
    tab.get('https://www.xiezuocat.com/')
    time.sleep(3)

    # 1. 打开登录弹窗
    if not _open_login_dialog(tab):
        logger.info('秘塔失败：未找到登录入口'); return None

    # 2. 切到"手机验证"tab (by_js 规避 NoRect)
    try:
        tab.ele('text=手机验证', timeout=5).click(by_js=True)
    except Exception as e:
        logger.info(f'秘塔失败：未找到手机验证tab {e}'); return None
    time.sleep(1)

    # 3. 填手机号 (校验是否真的填进去, 必要时重试)
    tel = tab.ele('css=.login-container input[placeholder=手机号]', timeout=5)
    if not tel:
        logger.info('秘塔失败：未找到手机号输入框'); return None
    for _ in range(3):
        tel.input(phone, clear=True)
        time.sleep(0.4)
        if tel.value == phone:
            break
    logger.info(f'手机号已输入: {tel.value}')
    if tel.value != phone:
        logger.info('秘塔失败：手机号输入未生效'); return None

    if dry_run:
        logger.info('秘塔 dry-run 通过'); return None

    # 4. 勾选"我已阅读并同意"协议 (默认未勾)
    try:
        for cb in tab.eles('css=.login-container .el-checkbox'):
            label = cb.text or ''
            if ('用户协议' in label or '隐私' in label) and 'is-checked' not in (cb.attr('class') or ''):
                cb.click(by_js=True)
                time.sleep(0.5)
                break
    except Exception as e:
        logger.info(f'秘塔警告：协议勾选异常 {e}')

    # 5. 监听 verify 接口并点击获取验证码
    #    站点会连发两个请求: 先 login_sms(老号成功/新号失败), 再 signup(新号成功)
    #    所以要收集所有包, 找 code==0 的那个
    btn = tab.ele('css=.login-container .phonecode-btn', timeout=3)
    if not btn:
        logger.info('秘塔失败：未找到获取验证码按钮'); return None

    tab.listen.start(targets='verify?type=')
    btn.click(by_js=True)
    logger.info('已点击 获取短信验证码')

    pkts = tab.listen.wait(count=5, timeout=12, fit_count=False)
    tab.listen.stop()
    if not pkts:
        logger.info('秘塔失败：未拿到响应'); return None

    pkts = pkts if isinstance(pkts, (list, tuple)) else [pkts]
    success = None
    for p in pkts:
        # 只认短信相关请求, 排除 invite_code 等其它 verify 校验
        if 'type=login_sms' not in p.url and 'type=signup' not in p.url:
            continue
        try:
            body = p.response.body
            logger.info(f'----秘塔----：{p.url} | {body}')
            if isinstance(body, dict) and body.get('code') == 0:
                success = body
        except Exception as e:
            logger.info(f'响应体读取失败: {e}')

    if success:
        return success
    logger.info('秘塔失败：短信接口(login_sms/signup)未返回 code==0, 可能是发送频率过快或风控')
    return None



def _click_register_panel(tab):
    """点击'注册'按钮切换到注册面板"""
    for b in tab.eles('css=button.btn'):
        if (b.text or '').strip() == '注册':
            b.click()
            return True
    return False


def nfby(tab, browser, phone, dry_run=True):
    tab.get('https://www.cnppump.ltd/#/CN/login/tel')
    time.sleep(3)

    # 1. 切换到注册面板
    if not _click_register_panel(tab):
        logger.info('南方泵业失败：未找到注册按钮'); return None
    time.sleep(2)

    # 2. 填手机号, 失焦触发 GetAuth (拿图形码答案)
    tel = tab.ele('css=input[placeholder=请输入手机号]', timeout=8)
    if not tel:
        logger.info('南方泵业失败：未找到手机号输入框'); return None
    tab.listen.start(targets='SmsAuth/GetAuth')
    tel.input(phone)
    tab.run_js('document.activeElement && document.activeElement.blur()')
    pkt = tab.listen.wait(timeout=8)
    tab.listen.stop()
    if not pkt:
        logger.info('南方泵业失败：未拿到图形码(GetAuth无响应)'); return None
    try:
        auth_body = pkt.response.body
        auth_code = auth_body['Data']
        if auth_body.get('Code') != 0 or not auth_code:
            raise ValueError(str(auth_body))
    except Exception as e:
        logger.info(f'南方泵业失败：图形码获取异常 {e}'); return None
    logger.info(f'图形码答案: {auth_code}')

    if dry_run:
        logger.info('南方泵业 dry-run 通过'); return None

    # 3. 填图形码 (验证码按钮随后出现)
    time.sleep(1)
    img_inp = tab.ele('css=input[placeholder=请输入图文验证码]', timeout=5)
    if not img_inp:
        logger.info('南方泵业失败：未找到图形码输入框'); return None
    img_inp.input(auth_code)
    tab.run_js('document.activeElement && document.activeElement.blur()')
    time.sleep(1.5)

    # 4. 找"验证码"按钮并点击
    code_btn = None
    for b in tab.eles('tag:button'):
        try:
            if b.states.is_displayed and b.rect.size[0] > 0 and (
                    '获取' in (b.text or '') or (b.text or '').strip() == '验证码'):
                code_btn = b
                break
        except Exception:
            continue
    if not code_btn:
        logger.info('南方泵业失败：验证码按钮未出现(图形码可能未通过校验)'); return None

    tab.listen.start(targets='GetTelVerifyCode')
    code_btn.click()
    pkt = tab.listen.wait(timeout=10)
    tab.listen.stop()
    if not pkt:
        logger.info('南方泵业失败：未拿到响应'); return None

    res = pkt.response.body
    logger.info(f'----南方泵业----：{res}')

    if isinstance(res, dict) and res.get('Code') == 0:
        return res   # 短信已发送
    logger.info('南方泵业失败：接口返回异常')
    return None


def ydyp(tab, browser, phone, dry_run=True):
    """移动云盘: 填手机号 -> 触发滑块 -> 求解 -> 发短信.
    阿里云滑块通过通用 captcha.solve_slider 求解.
    缺 cv2/numpy 时不影响其他站点, 仅 ydyp 报错."""
    if not HAS_CV2:
        logger.info('移动云盘失败：缺少 cv2/numpy 依赖, 请 pip install opencv-python numpy')
        return None
    tab.get('https://yun.139.com/w/#/')
    time.sleep(5)
    tel = tab.ele('css=input.code-phone-input', timeout=8)
    if not tel:
        logger.info('移动云盘失败：未找到手机号输入框'); return None
    tel.input(phone, clear=True); time.sleep(0.5)
    if tel.value != phone:
        tel.input(phone, clear=True); time.sleep(0.4)
    if tel.value != phone:
        logger.info('移动云盘失败：手机号输入未生效'); return None
    if dry_run:
        logger.info('移动云盘 dry-run 通过'); return None
    # 触发: 获取验证码 -> 勾选并获取验证码 (弹出阿里云滑块)
    tab.ele('text=获取验证码', timeout=5).click(); time.sleep(1)
    confirm = tab.ele('text=勾选并获取验证码', timeout=5)
    if confirm:
        confirm.click(); time.sleep(2)
    # 通用滑块求解 (阿里云 DOM: 背景图 #aliyunCaptcha-img, 滑块 .slider-move, 容器 .aliyun-captcha)
    ok = solve_slider(tab,
                      bg_sel='#aliyunCaptcha-img',
                      handle_sel='.slider-move',
                      captcha_sel='.aliyun-captcha')
    return {'solved': True} if ok else None


def yiche(tab, browser, phone, dry_run=True):
    tab.get('https://i.yiche.com/authenservice/login.html')
    time.sleep(1.5)
    tab.ele('css=#mobile').input(phone)
    tab.ele('css=#checkbox').click()
    if dry_run:
        logger.info('易车 dry-run 通过'); return None
    tab.listen.start(targets='login/send_login_sms')
    tab.ele('css=#send-code-button').click()
    time.sleep(2)
    pkt = tab.listen.wait(timeout=12)
    if not pkt:
        logger.info('易车失败：未拿到响应'); return None
    res = pkt.response.body
    logger.info(f'----易车----：{res}'); return res
