# -*- coding: utf-8 -*-
"""站点函数 131-140（老脚本迁移：ai问客/KIMI/ppword/xmind/云机帮/婚车网/桃心云/猪八戒/百川/蜻蜓）。

统一约定：
- 签名 func(tab, browser, phone, dry_run=True)，浏览器生命周期由 common.safe_execute 管理，函数内不 quit
- dry_run=True 只检查关键元素是否存在，不点发送
- 真实运行时 tab.listen 抓发码接口响应，响应体字符串交给 common.judge_success 判定
"""
import time

from common import logger, mask_phone


def _find(tab, *selectors, timeout=5):
    for sel in selectors:
        try:
            e = tab.ele(sel, timeout=timeout)
            if e:
                return e
        except Exception:
            continue
    return None


def _click(tab, ele):
    try:
        ele.click()
    except Exception:
        ele.click(by_js=True)


def _capture(tab, target, click_fn, name, phone, timeout=10):
    """点发送 -> 抓 target 响应 -> 返回响应体字符串（抓不到返回 None）。"""
    tab.listen.start(targets=target)
    try:
        click_fn()
        pkt = tab.listen.wait(timeout=timeout)
    except Exception as e:
        logger.info(f'{name}失败：点击/监听异常 {e}')
        return None
    finally:
        tab.listen.stop()
    if not pkt:
        logger.info(f'{name}失败：未抓到 {target} 响应')
        return None
    try:
        body = pkt.response.body
    except Exception as e:
        logger.info(f'{name}失败：响应体读取失败 {e}')
        return None
    logger.info(f'----{name}{mask_phone(phone)}----：{body}')
    return body


def aiwengke(tab, browser, phone, dry_run=True):
    """131 ai问客：注册页填手机号 -> 点发送 -> /add。"""
    url = 'https://ai.myprad.com/pages/login/reg'
    tab.get(url, timeout=30)
    time.sleep(2)
    tel = _find(tab, 'css=body > uni-app > uni-page > uni-page-wrapper > uni-page-body '
                    '> uni-view > uni-view > uni-view.cp-flex-col.section.space-y-56.pos_2 '
                    '> uni-view > uni-view.cp-flex-col.space-y-27 > uni-view.cp-flex-row.cp-items-center'
                    '.section_2.space-x-19 > uni-input > div > input')
    btn = _find(tab, 'css=body > uni-app > uni-page > uni-page-wrapper > uni-page-body '
                    '> uni-view > uni-view > uni-view.cp-flex-col.section.space-y-56.pos_2 '
                    '> uni-view > uni-view.cp-flex-col.space-y-27 > uni-view:nth-child(2) '
                    '> uni-view:nth-child(2)')
    if not (tel and btn):
        logger.info('ai问客失败：未找到手机号输入框/发送按钮'); return None
    tel.input(phone)
    if dry_run:
        logger.info('ai问客 dry-run 通过'); return None
    return _capture(tab, '/add', lambda: _click(tab, btn), 'ai问客', phone)


def kimi(tab, browser, phone, dry_run=True):
    """132 KIMI：点侧栏用户区弹登录框 -> 填手机号 -> /sms/verify-code。"""
    url = 'https://kimi.moonshot.cn/'
    tab.get(url, timeout=30)
    time.sleep(3)
    entry = _find(tab, 'css=#app > div > div > div.sidebar-placeholder.open > aside '
                      '> div.sidebar-user-info > div > div > span')
    if entry:
        _click(tab, entry)
        time.sleep(1)
    tel = _find(tab, 'css=body > div.login-modal-mask > div > div > div > div.phone-login '
                    '> div.phone-login-mobile > input')
    btn = _find(tab, 'css=body > div.login-modal-mask > div > div > div > div.phone-login '
                   '> div.phone-login-verify-code > button')
    if not (tel and btn):
        logger.info('KIMI失败：未找到手机号输入框/发送按钮'); return None
    tel.input(phone)
    if dry_run:
        logger.info('KIMI dry-run 通过'); return None
    time.sleep(1)
    return _capture(tab, '/sms/verify-code', lambda: _click(tab, btn), 'KIMI', phone)


def ppword(tab, browser, phone, dry_run=True):
    """133 ppword：切注册 tab -> 手机号 -> /sendSms。"""
    url = 'https://www.ppword.cn/loginCenter.html'
    tab.get(url, timeout=30)
    time.sleep(2)
    tab_ = _find(tab, 'css=body > div.login-panel:nth-child(1) > div.login-content:nth-child(2) '
                     '> div.login-sw.flex-between:nth-child(1) '
                     '> p.login-sw-item.login-sw-normal:nth-child(2) '
                     '> span.login-sw-normal-title:nth-child(1)')
    if tab_:
        _click(tab, tab_)
        time.sleep(1)
    reg_btn = _find(tab, 'css=body > div > div.login-content > div.login-normal '
                        '> div:nth-child(10) > a.nav.reg-btn')
    if reg_btn:
        _click(tab, reg_btn)
        time.sleep(1)
    tel = _find(tab, 'css=body > div.login-panel > div.login-content > div.login-normal '
                    '> input.login-input.login-input-username')
    btn = _find(tab, 'css=body > div.login-panel > div.login-content > div.login-normal '
                   '> div.sms-panel.flex-between.margin_top_24 > a')
    if not (tel and btn):
        logger.info('ppword失败：未找到手机号输入框/发送按钮'); return None
    tel.input(phone)
    if dry_run:
        logger.info('ppword dry-run 通过'); return None
    return _capture(tab, '/sendSms', lambda: _click(tab, btn), 'ppword', phone)


def xmind(tab, browser, phone, dry_run=True):
    """134 xmind：注册页手机号 -> 点验证码框触发发送 -> phone=。"""
    url = 'https://xmind.cn/signup/?next=https://xmind.cn/account/#phone'
    tab.get(url, timeout=30)
    time.sleep(3)
    tel = _find(tab, 'css=#ssf > div > div > div > div > div > div > div > div.signup-core '
                    '> div.signin-layout__tab-content > div > form '
                    '> div.signin-layout__form-inputs > div > div > div '
                    '> div.xm-uikit-input.form-input.was-validated > div > input')
    btn = _find(tab, 'css=#ssf > div > div > div > div > div > div > div > div.signup-core '
                   '> div.signin-layout__tab-content > div > form '
                   '> div.signin-layout__form-inputs > div > div > div '
                   '> div.xm-uikit-input.verify-code-input.was-validated > div > div > div')
    if not (tel and btn):
        logger.info('xmind失败：未找到手机号输入框/验证码发送区'); return None
    tel.input(phone)
    if dry_run:
        logger.info('xmind dry-run 通过'); return None
    return _capture(tab, 'phone=', lambda: _click(tab, btn), 'xmind', phone)


def yunjibang(tab, browser, phone, dry_run=True):
    """135 云机帮：勾协议 -> 手机号 -> /send-sms-code。"""
    url = 'https://file.yunjibang.cn/h5/login/c21k8vtxb04h8vr89an461b0azxkkhy9'
    tab.get(url, timeout=30)
    time.sleep(2)
    agree = _find(tab, 'css=#app > div > main > div.login-wrapper > div:nth-child(1) '
                      '> div > form > div.van-cell-group.van-cell-group--inset.smscode-item '
                      '> div > div > div > i')
    if agree:
        _click(tab, agree)
        time.sleep(0.5)
    tel = _find(tab, 'css=#van-field-1-input')
    btn = _find(tab, 'css=#app > div > main > div.login-wrapper > div:nth-child(1) '
                   '> div > form > div.van-cell-group.van-cell-group--inset.smscode-item '
                   '> div > div > div > div > span')
    if not (tel and btn):
        logger.info('云机帮失败：未找到手机号输入框/发送按钮'); return None
    tel.input(phone)
    if dry_run:
        logger.info('云机帮 dry-run 通过'); return None
    return _capture(tab, '/send-sms-code', lambda: _click(tab, btn), '云机帮', phone)


def jieqinwang(tab, browser, phone, dry_run=True):
    """136 婚车网：勾协议 -> 手机号 -> /Common/code。"""
    url = 'https://www.jieqinwang.com/register/user'
    tab.get(url, timeout=30)
    time.sleep(2)
    agree = _find(tab, 'css=#login_xieyi')
    if agree:
        _click(tab, agree)
        time.sleep(0.5)
    tel = _find(tab, 'css=#phonenumber')
    btn = _find(tab, 'css=#sends')
    if not (tel and btn):
        logger.info('婚车网失败：未找到手机号输入框/发送按钮'); return None
    tel.input(phone)
    if dry_run:
        logger.info('婚车网 dry-run 通过'); return None
    return _capture(tab, 'https://www.jieqinwang.com/Common/code',
                    lambda: _click(tab, btn), '婚车网', phone)


def taoxinyun(tab, browser, phone, dry_run=True):
    """137 桃心云：手机号 -> /GetCode。"""
    url = 'https://h5.txyunos.com/#/login/index?redirect=/index'
    tab.get(url, timeout=30)
    time.sleep(3)
    tel = _find(tab, 'css=#app > div > div > form > ul > li:nth-child(1) > div > input[type=text]')
    btn = _find(tab, 'css=#app > div > div > form > ul > li:nth-child(3) > div > span')
    if not (tel and btn):
        logger.info('桃心云失败：未找到手机号输入框/发送按钮'); return None
    tel.input(phone)
    if dry_run:
        logger.info('桃心云 dry-run 通过'); return None
    return _capture(tab, '/GetCode', lambda: _click(tab, btn), '桃心云', phone)


def zhubajie(tab, browser, phone, dry_run=True):
    """138 猪八戒：勾协议 -> 手机号 -> /sendregistercode（按钮需点两次）。"""
    url = 'https://account.zbj.com/register?fromurl=https%3A%2F%2Fwww.zbj.com%2Fdp%2F23188604%2F'
    tab.get(url, timeout=30)
    time.sleep(2)
    agree = _find(tab, 'css=#protocal')
    if agree:
        _click(tab, agree)
        time.sleep(0.5)
    tel = _find(tab, 'css=#phoneNumber')
    btn = _find(tab, 'css=#mobilecode-btn')
    if not (tel and btn):
        logger.info('猪八戒失败：未找到手机号输入框/发送按钮'); return None
    tel.input(phone)
    if dry_run:
        logger.info('猪八戒 dry-run 通过'); return None

    def click_twice():
        _click(tab, btn)
        time.sleep(1)
        _click(tab, btn)
    return _capture(tab, '/sendregistercode', click_twice, '猪八戒', phone)


def baichuan(tab, browser, phone, dry_run=True):
    """139 百川：点登录弹框 -> 手机号 -> /send。"""
    url = 'https://www.baichuan-ai.com/home'
    tab.get(url, timeout=30)
    time.sleep(3)
    entry = _find(tab, 'text=登录')
    if entry:
        _click(tab, entry)
        time.sleep(1)
    tel = _find(tab, 'css=#headlessui-dialog-panel-\\:r2\\: > div.login-ctx.modal '
                    '> div > div.login-body-innerblock > div.phone-box > input')
    btn = _find(tab, 'css=#headlessui-dialog-panel-\\:r2\\: > div.login-ctx.modal '
                   '> div > div.login-body-innerblock > div.captcha-box > button')
    if not (tel and btn):
        logger.info('百川失败：未找到手机号输入框/发送按钮'); return None
    tel.input(phone)
    if dry_run:
        logger.info('百川 dry-run 通过'); return None
    return _capture(tab, '/send', lambda: _click(tab, btn), '百川', phone)


def qingting(tab, browser, phone, dry_run=True):
    """140 蜻蜓：登录 -> 注册 tab -> 手机号 -> send。"""
    url = 'https://www.qtfm.cn/podcasters/59c810eaedd81f8f73b45936bc533376/'
    tab.get(url, timeout=30)
    time.sleep(3)
    entry = _find(tab, 'text=登录')
    if entry:
        _click(tab, entry)
        time.sleep(1)
    reg = _find(tab, 'text=注册')
    if reg:
        _click(tab, reg)
        time.sleep(1)
    tel = _find(tab, 'css=#register-phone')
    btn = _find(tab, 'css=#app > div > div.navigator > div > div.overlay.prompt '
                   '> div.account-root > div.body > div.auth_field > div.auth_btn')
    if not (tel and btn):
        logger.info('蜻蜓失败：未找到手机号输入框/发送按钮'); return None
    tel.input(phone)
    if dry_run:
        logger.info('蜻蜓 dry-run 通过'); return None
    return _capture(tab, 'send', lambda: _click(tab, btn), '蜻蜓', phone)
