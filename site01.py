import time
import json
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

def baidu(tab, browser, phone, dry_run=True):
    tab.get('https://www.baidu.com/')
    tab.ele('css=#s-top-loginbtn').click(by_js=True)
    tab.ele('css=#TANGRAM__PSP_11__changeSmsCodeItem').click(by_js=True)
    tab.ele('css=#TANGRAM__PSP_11__smsPhone').input(phone)
    if dry_run:
        logger.info('百度 dry-run 通过'); return None
    tab.listen.start(targets='api/senddpass')
    tab.ele('css=#TANGRAM__PSP_11__smsTimer').click(by_js=True)
    pkt = tab.listen.wait(timeout=15)
    if not pkt:
        logger.info('百度失败：未拿到发送接口响应（可能风控或接口超时）')
        return None
    res = pkt.response.body
    logger.info(f'----百度----：{res}'); return res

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

def ltyp(tab, browser, phone, dry_run=True):
    tab.get('https://pan.wo.cn/login')
    tab.ele('css=#pane-2 > form > div:nth-child(1) > div > div > input').input(phone)
    if dry_run:
        logger.info('联通云盘 dry-run 通过'); return None
    tab.listen.start(targets='sendMessageCodeBase')
    tab.ele('css=#pane-2 > form > div:nth-child(2) > div > div > div > span > span > div > div:nth-child(1)').click()
    res = tab.listen.wait(timeout=10).response.body
    logger.info(f'----联通云盘----：{res}'); return res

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

def xhs(tab, browser, phone, dry_run=True):
    res = "错误"
    logger.info(f'----小红书----：{res}'); return res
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
    # 真正的登录页；首页那个表单是「筹款登记」，不是登录入口
    tab.get('https://www.shuidichou.com/login')
    time.sleep(3)

    inp = tab.ele('css=input.field-input[placeholder="请输入手机号"]', timeout=3)
    if not inp:
        logger.info('水滴筹失败：手机号输入框未找到'); return None
    inp.clear()
    inp.input(phone)
    time.sleep(0.5)

    # 协议必须勾选，否则点「点击获取」不发出任何请求。
    # wrapper 的 class 恒定不变，状态只能靠图片 src 判断
    agree = tab.ele('css=img.chooseImgs', timeout=3)
    if not agree:
        logger.info('水滴筹失败：协议勾选框未找到'); return None
    if 'no-choose' in (agree.attr('src') or ''):
        agree.click()          # 点圆圈图片本身，点文字会打开协议页
        time.sleep(1)
    if 'no-choose' in (agree.attr('src') or ''):
        logger.info('水滴筹失败：协议勾选未生效'); return None

    if dry_run:
        logger.info('水滴筹 dry-run 通过'); return None

    # targets 是 URL 子串匹配：/api/account/v3/verify-code-send
    tab.listen.start('verify-code-send')
    btn = tab.ele('css=div.get-code', timeout=3)     # 文字「点击获取」，不是 <button>
    if not btn:
        logger.info('水滴筹失败：获取验证码按钮未找到'); return None
    btn.click()                                     # 真实点击，不用 by_js
    pkt = tab.listen.wait(timeout=15)
    tab.listen.stop()

    if not pkt:
        gc = tab.ele('css=div.get-code', timeout=2)
        if gc and '重试' in (gc.text or ''):
            why = f'接口已调用过，按钮冷却中（{gc.text}）'
        elif tab.ele('css=[class*="geetest"]', timeout=1):
            why = '触发极验滑块'
        elif tab.ele('css=[class*="captcha"]', timeout=1):
            why = '触发图形验证码'
        else:
            why = '协议未勾选或接口路径变更'
        logger.info(f'水滴筹失败：未抓到发送接口（{why}）'); return None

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


