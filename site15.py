# -*- coding: utf-8 -*-
"""站点函数 141-150（老脚本迁移：businessai/luca/minimax/ms/冒泡鸭/商量/蜜汁ai/通义星辰/造梦次元/飞书）。

统一约定同 site14：
- 签名 func(tab, browser, phone, dry_run=True)，浏览器生命周期由 common.safe_execute 管理
- dry_run=True 只检查关键元素，不点发送
- 真实运行 tab.listen 抓发码接口响应，交给 common.judge_success 判定
"""
import re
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


def businessai(tab, browser, phone, dry_run=True):
    """141 businessai：手机号 -> /sendPhoneLoginCode。"""
    url = 'https://aichat.kqbusinessai.com/web'
    tab.get(url, timeout=30)
    time.sleep(3)
    tel = _find(tab, 'css=#app > div > div.login-login > div > div.login-tab '
                    '> div.tab-input > form > div.el-form-item.is-required '
                    '> div > div > input')
    btn = _find(tab, 'css=#app > div > div.login-login > div > div.login-tab '
                   '> div.tab-input > form > div.el-form-item.item > div > button > span')
    if not (tel and btn):
        logger.info('businessai失败：未找到手机号输入框/发送按钮'); return None
    tel.input(phone)
    if dry_run:
        logger.info('businessai dry-run 通过'); return None
    return _capture(tab, '/sendPhoneLoginCode', lambda: _click(tab, btn), 'businessai', phone)


def luca(tab, browser, phone, dry_run=True):
    """142 luca：点登录 -> 从「获取验证码」反查手机号输入框 -> /sendSmsCode。"""
    url = 'https://luca.cn/home'
    tab.get(url, timeout=30)
    time.sleep(3)
    entry = _find(tab, 'text=登录')
    if entry:
        _click(tab, entry)
        time.sleep(1)
    send_btn = _find(tab, 'text=获取验证码')
    if not send_btn:
        logger.info('luca失败：未找到「获取验证码」'); return None
    tel = send_btn.parent().prev().child()
    tel.input(phone)
    if dry_run:
        logger.info('luca dry-run 通过'); return None
    return _capture(tab, '/sendSmsCode', lambda: _click(tab, send_btn), 'luca', phone)


def minimax(tab, browser, phone, dry_run=True):
    """143 minimax：点登录 -> 手机号 -> login/sms/send。"""
    url = 'https://chat.minimaxi.com/'
    tab.get(url, timeout=30)
    time.sleep(3)
    entry = _find(tab, 'text=登录')
    if entry:
        _click(tab, entry)
        time.sleep(1)
    tel = _find(tab, 'css=#phone')
    btn = _find(tab, 'css=body > section.fixed.bottom-0.left-0.right-0.top-0.z-\\[1050\\]'
                   '.overflow-auto > div > div > div > div.login-modal-wrapper '
                   '> div.flex.h-full.justify-center > div.w-\\[400px\\].p-8.md\\:px-\\[35px\\]'
                   '.md\\:py-12 > div.w-full > form > div.flex.w-full.items-center '
                   '> div:nth-child(2) > button')
    if not (tel and btn):
        logger.info('minimax失败：未找到手机号输入框/发送按钮'); return None
    tel.input(phone)
    if dry_run:
        logger.info('minimax dry-run 通过'); return None
    return _capture(tab, 'login/sms/send', lambda: _click(tab, btn), 'minimax', phone)


def ms(tab, browser, phone, dry_run=True):
    """144 ms（ModelScope）：登录 -> 短信 tab -> 勾协议 -> /sms/send.do。"""
    url = 'https://www.modelscope.cn/studios/iic/ModelScopeGPT'
    tab.get(url, timeout=30)
    time.sleep(5)
    login_btn = _find(tab, 'css=#root > div > div > div.acss-1ni2mnl > div > div '
                         '> div.acss-7b4lct > div.acss-lneci6 > div > div > div > button > span')
    if login_btn:
        _click(tab, login_btn)
        time.sleep(1)
    sms_tab = _find(tab, 'css=#login-tabs > div:nth-child(2)')
    if sms_tab:
        _click(tab, sms_tab)
        time.sleep(1)
    agree = _find(tab, 'css=#fm-agreement-checkbox')
    if agree:
        _click(tab, agree)
        time.sleep(0.5)
        _click(tab, agree)
    tel = _find(tab, 'css=#fm-sms-login-id')
    btn = _find(tab, 'css=#login-form > div.fm-field.fm-field-sms > div.send-btn > a')
    if not (tel and btn):
        logger.info('ms失败：未找到手机号输入框/发送按钮'); return None
    tel.input(phone)
    if dry_run:
        logger.info('ms dry-run 通过'); return None
    return _capture(tab, '/sms/send.do', lambda: _click(tab, btn), 'ms', phone)


def maopaoya(tab, browser, phone, dry_run=True):
    """145 冒泡鸭：Start Chat -> 手机号 -> Send -> /SendVerifyCode。"""
    url = 'https://maopaoya.com/'
    tab.get(url, timeout=30)
    time.sleep(3)
    entry = _find(tab, 'text=Start Chat')
    if entry:
        _click(tab, entry)
        time.sleep(1)
    tel = _find(tab, 'css=#mobile')
    if not tel:
        logger.info('冒泡鸭失败：未找到手机号输入框'); return None
    tel.input(phone)
    btn = _find(tab, 'text=Send')
    if not btn:
        logger.info('冒泡鸭失败：未找到 Send 按钮'); return None
    if dry_run:
        logger.info('冒泡鸭 dry-run 通过'); return None
    return _capture(tab, '/SendVerifyCode', lambda: _click(tab, btn), '冒泡鸭', phone)


def shangliao(tab, browser, phone, dry_run=True):
    """146 商量（商汤）：登录/注册 -> 手机号 -> /send-sms。"""
    url = 'https://chat.sensetime.com/'
    tab.get(url, timeout=30)
    time.sleep(3)
    entry = _find(tab, 'text=登录/注册')
    if entry:
        _click(tab, entry)
        time.sleep(1)
    tel = _find(tab, 'css=#normal_login_mobile')
    btn = _find(tab, 'css=#normal_login > div:nth-child(2) > div > div > div > div > span '
                   '> span.ant-input-suffix > button > span')
    if not (tel and btn):
        logger.info('商量失败：未找到手机号输入框/发送按钮'); return None
    tel.input(phone)
    if dry_run:
        logger.info('商量 dry-run 通过'); return None
    return _capture(tab, '/send-sms', lambda: _click(tab, btn), '商量', phone)


def mijiazhi(tab, browser, phone, dry_run=True):
    """147 蜜汁ai：手机号 -> 点发送，按钮变倒计时即视为已发（无独立接口）。"""
    url = 'https://ai.jijianzn.com/web/pages/register/mobile'
    tab.get(url, timeout=30)
    time.sleep(3)
    tel = _find(tab, 'css=body > uni-app > uni-page > uni-page-wrapper > uni-page-body '
                    '> uni-view > uni-view > uni-view > uni-view:nth-child(2) '
                    '> uni-view > uni-view > uni-input > div > input')
    btn = _find(tab, 'css=body > uni-app > uni-page > uni-page-wrapper > uni-page-body '
                   '> uni-view > uni-view > uni-view > uni-view:nth-child(3) '
                   '> uni-button > uni-text > span')
    if not (tel and btn):
        logger.info('蜜汁ai失败：未找到手机号输入框/发送按钮'); return None
    tel.input(phone)
    if dry_run:
        logger.info('蜜汁ai dry-run 通过'); return None
    _click(tab, btn)
    time.sleep(2)
    try:
        text = btn.text or ''
    except Exception:
        text = ''
    logger.info(f'----蜜汁ai{mask_phone(phone)}----：{text!r}')
    # 按钮进入倒计时（数字+s）说明短信已发出
    if re.search(r'\d+\s*s', text):
        return text
    logger.info('蜜汁ai失败：发送后按钮未进入倒计时')
    return None


def tongyi(tab, browser, phone, dry_run=True):
    """148 通义星辰：登录/注册 -> 勾协议 -> 手机号 -> /sendSms.do。"""
    url = 'https://tongyi.aliyun.com/xingchen/'
    tab.get(url, timeout=30)
    time.sleep(3)
    entry = _find(tab, 'text=登录/注册')
    if entry:
        _click(tab, entry)
        time.sleep(1)
    agree = _find(tab, 'css=#fm-agreement-checkbox')
    if agree:
        _click(tab, agree)
        time.sleep(0.5)
        _click(tab, agree)
    tel = _find(tab, 'css=#fm-sms-login-id')
    btn = _find(tab, 'css=#login-form > div.fm-field.fm-field-sms > div.send-btn > a')
    if not (tel and btn):
        logger.info('通义星辰失败：未找到手机号输入框/发送按钮'); return None
    tel.input(phone)
    if dry_run:
        logger.info('通义星辰 dry-run 通过'); return None
    return _capture(tab, '/sendSms.do', lambda: _click(tab, btn), '通义星辰', phone)


def zaomeng(tab, browser, phone, dry_run=True):
    """149 造梦次元：登录/注册 -> 手机号登录 tab -> /sms?phone。"""
    url = 'https://ciyuan.ideaflow.pro/'
    tab.get(url, timeout=30)
    time.sleep(3)
    entry = _find(tab, 'text=登录/注册')
    if entry:
        _click(tab, entry)
        time.sleep(1)
    phone_tab = _find(tab, 'text=手机号登录')
    if phone_tab:
        _click(tab, phone_tab)
        time.sleep(1)
    tel = _find(tab, 'css=body > div.login > div > div:nth-child(3) > input')
    btn = _find(tab, 'css=body > div.login > div > div:nth-child(3) > button')
    if not (tel and btn):
        logger.info('造梦次元失败：未找到手机号输入框/发送按钮'); return None
    tel.input(phone)
    if dry_run:
        logger.info('造梦次元 dry-run 通过'); return None
    return _capture(tab, '/sms?phone', lambda: _click(tab, btn), '造梦次元', phone)


def feishu(tab, browser, phone, dry_run=True):
    """150 飞书（ask.feishu.cn/guest）：打开页面等一会登录框自动弹出 ->
    填手机号 -> 勾「我已阅读并同意」-> 点「获取验证码」-> /accounts/auth/code/apply。

    2026-12-19 实测修正：
    - 登录框（.lite-login-dialog）打开页面后自动弹出，不需要点头部按钮
    - 登录表单在 iframe（login.feishu.cn）里：主 frame 的 JS 全部失效，
      必须用坐标级真实操作——tel.click() 聚焦 + Input.insertText 输入 +
      actions.move_to().click() 点击
    - 发送按钮初始 disabled，填号+勾协议后解除；接口 /accounts/auth/code/apply
    """
    url = 'https://ask.feishu.cn/guest'

    def real_click(ele):
        try:
            tab.actions.move_to(ele).click()
            return True
        except Exception:
            try:
                ele.click(by_js=True)
                return True
            except Exception:
                return False

    body = None
    # SPA 状态易丢，整流程最多重来 3 次
    for attempt in range(1, 4):
        tab.get(url, timeout=40)
        for _ in range(10):
            if tab.ele('css=.lite-login-dialog', timeout=2):
                break
            time.sleep(2)
        tel = _find(tab, 'css=input.mobile-input-phone', timeout=8)
        if not tel:
            logger.info(f'飞书第{attempt}次：手机号输入框不可用')
            time.sleep(1.5)
            continue
        # 坐标级真实输入（iframe 内 JS 无效）
        tel.click()
        time.sleep(0.5)
        try:
            tab.run_cdp('Input.insertText', text=phone)
        except Exception:
            tel.input(phone)
        time.sleep(1)
        if dry_run:
            logger.info('飞书 dry-run 通过'); return None
        # 勾协议（坐标级点击）
        cb = _find(tab, 'css=input[type=checkbox]', timeout=4)
        if cb:
            real_click(cb)
            time.sleep(1)
        # 等发送按钮解除 disabled 并坐标级点击
        btn = _find(tab, 'css=div.verify_input__input-right__send', timeout=4)
        if not btn:
            logger.info(f'飞书第{attempt}次：发送按钮不可用')
            time.sleep(1.5)
            continue
        for _ in range(6):
            try:
                if 'disabled' not in (btn.attr('class') or ''):
                    break
            except Exception:
                pass
            time.sleep(1)
        tab.listen.start(targets='/accounts/auth/code/apply')
        try:
            real_click(btn)
            pkt = tab.listen.wait(timeout=15)
        except Exception as e:
            logger.info(f'飞书第{attempt}次：点击/监听异常 {e}')
            pkt = None
        finally:
            tab.listen.stop()
        if pkt:
            try:
                body = pkt.response.body
            except Exception:
                body = None
            if body is not None:
                break
        logger.info(f'飞书第{attempt}次：未抓到发码响应，重来')
        time.sleep(2)

    if body is None:
        logger.info('飞书失败：未拿到发码响应')
        return None
    logger.info(f'飞书响应：{str(body)[:200]}')
    return body
