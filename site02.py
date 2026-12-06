import time
from common import logger


def doubao(tab, browser, phone, dry_run=True):
    tab.get('https://www.doubao.com/chat/')
    time.sleep(2)
    tab.ele('css=button[data-testid=to_login_button]').click(by_js=True)
    time.sleep(1.5)
    if dry_run:
        logger.info('豆包 dry-run 通过'); return None
    tab.listen.start(targets='send_code')
    try:
        tab.ele('text=手机号登录').click()
        time.sleep(1)
        inp = tab.ele('css=input[type=tel], input[placeholder*=手机]')
        inp.input(phone)
        tab.ele('text=获取验证码').click()
    except Exception as e:
        logger.info(f'豆包失败：{type(e).__name__}: {e}'); return None
    pkt = tab.listen.wait(timeout=12)
    if not pkt:
        logger.info('豆包失败：未拿到响应'); return None
    res = pkt.response.body
    logger.info(f'----豆包----：{res}'); return res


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


def mita(tab, browser, phone, dry_run=True):
    tab.get('https://www.xiezuocat.com/')
    time.sleep(1.5)
    if dry_run:
        logger.info('秘塔 dry-run 通过'); return None
    logger.info('秘塔失败：登录入口为动态图标，未找到稳定选择器'); return None


def nfby(tab, browser, phone, dry_run=True):
    # browser 参数保留兼容现有调用；签到流程结束前不要关闭它
    tab.get("https://www.cnppump.ltd/#/CN/login/tel")

    # 切换到原代码指定的手机号入口
    tab.ele(
        "css=#pane-tel > div > button:nth-child(6)",
        timeout=10,
    ).click()

    # 直接定位并填写手机号，避免依赖“手机号”标签的多层相对位置
    phone_input = tab.ele("css:input[type='tel']", timeout=10)
    phone_input.input(str(phonenum), clear=True)

    # 必须在点击发送按钮之前启动监听
    tab.listen.start(targets="GetTelVerifyCode3")

    send_button = tab.ele(
        "css=#app > div > div.forms-container > div > "
        "form.el-form.el-form--default.el-form--label-right.sign-up-form.login_form > "
        "div > div > div:nth-child(3) > div > div:nth-child(2) > button > span",
        timeout=10,
    )
    send_button.click()

    packet = tab.listen.wait(timeout=15)
    if packet is False:
        raise TimeoutError("等待验证码请求超时")

    if packet.response is None:
        raise RuntimeError("验证码请求没有收到响应")

    # 只记录 HTTP 状态，不读取或记录验证码接口的响应内容
    logger.info("验证码请求收到 HTTP 响应：%s", packet.response.status)

    # 验证码由你从手机短信中读取后输入
    return input("请输入短信验证码：").strip()


def ydyp(tab, browser, phone, dry_run=True):
    tab.get('https://yun.139.com/w/#/')
    time.sleep(1.5)
    tab.ele('css=.default_box_phone input').input(phone)
    if dry_run:
        logger.info('移动云盘 dry-run 通过'); return None
    tab.listen.start(targets='/getSmsVerifyCode')
    try:
        tab.ele('css=.default_box_phone > span').click()
    except Exception as e:
        logger.info(f'移动云盘失败：{type(e).__name__}: {e}'); return None
    pkt = tab.listen.wait(timeout=12)
    if not pkt:
        logger.info('移动云盘失败：未拿到响应'); return None
    res = pkt.response.body
    logger.info(f'----移动云盘----：{res}'); return res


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
