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


def huoshanyq(tab, browser, phone, dry_run=True):
    tab.get('https://console.volcengine.com/auth/signup')

    # 1. 填手机号 (等元素出现, 比固定 sleep 稳)
    tel = tab.ele('css=#Tel_input', timeout=10)
    if not tel:
        logger.info('火山引擎失败：未找到手机号输入框'); return None
    tel.input(phone)

    if dry_run:
        logger.info('火山引擎 dry-run 通过'); return None

    # 2. 勾选协议 (点击整个 label, 并校验结果)
    try:
        cb = tab.ele('css=.arco-checkbox', timeout=5)
        if 'arco-checkbox-checked' not in (cb.attr('class') or ''):
            cb.click()
            time.sleep(0.5)
        if 'arco-checkbox-checked' not in (tab.ele('css=.arco-checkbox').attr('class') or ''):
            logger.info('火山引擎失败：协议复选框勾选未生效'); return None

        btn = tab.ele('text=获取验证码', timeout=5)
        tab.listen.start(targets='login/mixtureLogin')   # 真实接口!
        btn.click()
    except Exception as e:
        logger.info(f'火山引擎失败：{type(e).__name__}: {e}'); return None

    # 3. 等待响应
    pkt = tab.listen.wait(timeout=12)
    tab.listen.stop()
    if not pkt:
        logger.info('火山引擎失败：未拿到响应'); return None

    res = pkt.response.body
    logger.info(f'----火山引擎----：{res}')

    # 4. 校验真的发出去了
    if isinstance(res, dict) and res.get('EventName') == 'SendTelCode':
        # res['Result']['LoginCredentialId'] 后续提交验证码时会用到
        return res
    logger.info('火山引擎失败：响应异常, 未确认短信下发'); return None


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
    tab.get('https://www.cnppump.ltd/#/CN/login/tel')
    time.sleep(1.5)
    if dry_run:
        logger.info('南方泵业 dry-run 通过'); return None
    logger.info('南方泵业失败：页面结构复杂，未找到稳定发送入口'); return None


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
