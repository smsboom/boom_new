# -*- coding: utf-8 -*-
"""site05.py：站点 41-50（原 input.py 的 a5~j5）。
2026-12-08 本地无头浏览器逐站探查，按改版后的真实链路重写。
不可达/风控站点保留结构并提前 return，日志说明原因。"""
import time
from common import logger, mask_phone


def _find(tab, *sels, timeout=5):
    """依次尝试多个选择器，返回第一个可见元素。"""
    for sel in sels:
        try:
            e = tab.ele(sel, timeout=timeout)
            if e:
                return e
        except Exception:
            continue
    return None


def _click(el):
    try:
        el.click()
    except Exception:
        try:
            el.click(by_js=True)
        except Exception:
            pass


def acfun(tab, browser, phone, dry_run=True):
    """41 AcFun：注册页填手机号 -> 勾协议 -> 获取验证码 (id.app.acfun.cn/.../sms/send)。"""
    tab.get('https://www.acfun.cn/reg/', timeout=20)
    time.sleep(3)
    tel = _find(tab, 'css=input[placeholder="请输入手机号"]', timeout=8)
    if not tel:
        logger.info('AcFun失败：未找到手机号输入框'); return None
    tel.input(phone)
    if dry_run:
        logger.info('AcFun dry-run 通过'); return None
    tab.run_js("const e=document.querySelector('#reg-agree-item');if(e&&!e.checked)e.click()")
    time.sleep(0.5)
    tab.listen.start(targets='id.app.acfun.cn/rest/web/login/sms/send')
    try:
        btn = _find(tab, 'text=获取验证码', 'css=.get-text-code', timeout=5)
        if not btn:
            logger.info('AcFun失败：未找到获取验证码按钮'); return None
        _click(btn)
        pkt = tab.listen.wait(timeout=12)
    except Exception as e:
        logger.info(f'AcFun失败：{type(e).__name__}: {e}'); pkt = None
    finally:
        tab.listen.stop()
    if not pkt:
        logger.info('AcFun失败：未抓到响应'); return None
    try:
        body = pkt.response.body
    except Exception:
        logger.info('AcFun失败：响应体读取失败'); return None
    logger.info(f'----AcFun{mask_phone(phone)}----：{body}')
    return body


def imathtool(tab, browser, phone, dry_run=True):
    """42 iMathTool：站点已无法连接（ERR_CONNECTION_CLOSED），保留结构。"""
    logger.info('iMathTool失败：站点无法连接(ERR_CONNECTION_CLOSED)，跳过')
    return None


def baoyueai(tab, browser, phone, dry_run=True):
    """43 包月AI：站点已无法连接（ERR_CONNECTION_CLOSED），保留结构。"""
    logger.info('包月AI失败：站点无法连接(ERR_CONNECTION_CLOSED)，跳过')
    return None


def cotticoffee(tab, browser, phone, dry_run=True):
    """44 库迪咖啡：联营合作页 -> 填手机号 -> 获取；接口要求图形验证码(busCode 10408)。"""
    tab.get('https://www.cotticoffee.com/cooperation/#express', timeout=20)
    time.sleep(3)
    tel = _find(tab, 'css=input[placeholder="请输入手机号"]', timeout=8)
    if not tel:
        logger.info('库迪失败：未找到手机号输入框'); return None
    tel.input(phone)
    if dry_run:
        logger.info('库迪 dry-run 通过'); return None
    tab.listen.start(targets='franchise-api/h5/smsCode')
    try:
        btn = _find(tab, 'css=button.textButton', 'text=获取', timeout=5)
        if not btn:
            logger.info('库迪失败：未找到获取按钮'); return None
        _click(btn)
        pkt = tab.listen.wait(timeout=12)
    except Exception as e:
        logger.info(f'库迪失败：{type(e).__name__}: {e}'); pkt = None
    finally:
        tab.listen.stop()
    if not pkt:
        logger.info('库迪失败：未抓到响应'); return None
    try:
        body = pkt.response.body
    except Exception:
        body = None
    logger.info(f'----库迪{mask_phone(phone)}----：{body}')
    # busCode 10408 = 请输入图形验证码，明确记为失败
    if body and '10408' in str(body):
        logger.info('库迪失败：站点要求图形验证码')
        return None
    return body


def qingtu(tab, browser, phone, dry_run=True):
    """45 氢图：登录页填手机号 -> 下一步 -> 发码 (api/verify-code/reg_code)。"""
    tab.get('https://qingtu.co/login', timeout=20)
    time.sleep(3)
    tel = _find(tab, 'css=input[placeholder*="手机号"]', timeout=8)
    if not tel:
        logger.info('氢图失败：未找到手机号输入框'); return None
    tel.input(phone)
    if dry_run:
        logger.info('氢图 dry-run 通过'); return None
    tab.listen.start(targets='verify-code/reg_code')
    try:
        btn = _find(tab, 'text=下一步', 'css=button.dark', timeout=5)
        if not btn:
            logger.info('氢图失败：未找到下一步按钮'); return None
        _click(btn)
        pkt = tab.listen.wait(timeout=12)
    except Exception as e:
        logger.info(f'氢图失败：{type(e).__name__}: {e}'); pkt = None
    finally:
        tab.listen.stop()
    if not pkt:
        logger.info('氢图失败：未抓到响应'); return None
    try:
        body = pkt.response.body
    except Exception:
        body = None
    logger.info(f'----氢图{mask_phone(phone)}----：{body}')
    return body


def flowus(tab, browser, phone, dry_run=True):
    """46 FlowUs息流：登录弹窗 -> 验证码登录 -> 填手机号 -> 继续 (api/phones/{phone}/captchas)。"""
    tab.get('https://flowus.cn/product', timeout=20)
    time.sleep(3)
    entry = _find(tab, 'text=免费使用', 'text=登录', timeout=6)
    if not entry:
        logger.info('FlowUs失败：未找到登录入口'); return None
    _click(entry)
    time.sleep(3)
    sms = _find(tab, 'text=使用验证码登录', timeout=5)
    if sms:
        _click(sms)
        time.sleep(1.5)
    tel = _find(tab, 'css=input[placeholder*="手机号"]', timeout=6)
    if not tel:
        logger.info('FlowUs失败：未找到手机号输入框'); return None
    tel.input(phone)
    if dry_run:
        logger.info('FlowUs dry-run 通过'); return None
    tab.listen.start(targets='/captchas')
    try:
        btn = _find(tab, 'text=继续', timeout=5)
        if not btn:
            logger.info('FlowUs失败：未找到继续按钮'); return None
        _click(btn)
        pkt = tab.listen.wait(timeout=12)
    except Exception as e:
        logger.info(f'FlowUs失败：{type(e).__name__}: {e}'); pkt = None
    finally:
        tab.listen.stop()
    if not pkt:
        logger.info('FlowUs失败：未抓到响应'); return None
    try:
        body = pkt.response.body
    except Exception:
        body = None
    logger.info(f'----FlowUs{mask_phone(phone)}----：{body}')
    return body


def pic49(tab, browser, phone, dry_run=True):
    """47 演图网：站点改版为七彩学科网，原登录入口(#ieblock/#log-link-window)消失，保留结构。"""
    tab.get('https://49pic.com/?ref=pidoutv.com', timeout=20)
    time.sleep(3)
    if not tab.ele('css=#ieblock', timeout=3):
        logger.info('演图网失败：站点已改版为七彩学科网，登录入口消失，跳过')
        return None
    logger.info('演图网失败：未找到发码入口')
    return None


def ibiling(tab, browser, phone, dry_run=True):
    """48 笔灵AI：登录/注册 -> 手机号登录 -> 获取验证码 (api.ibiling.cn/captcha/send-phone-code)。"""
    tab.get('https://ibiling.cn/template?from=xy01&ref=pidoutv.com', timeout=20)
    time.sleep(3)
    entry = _find(tab, 'text=登录/注册', timeout=6)
    if not entry:
        logger.info('笔灵AI失败：未找到登录入口'); return None
    _click(entry)
    time.sleep(2)
    phone_tab = _find(tab, 'text=手机号登录', timeout=5)
    if not phone_tab:
        logger.info('笔灵AI失败：未找到手机号登录'); return None
    _click(phone_tab)
    time.sleep(2)
    tel = _find(tab, 'css=#normal_login_phone', 'css=input[placeholder="请输入手机号"]', timeout=6)
    if not tel:
        logger.info('笔灵AI失败：未找到手机号输入框'); return None
    tel.input(phone)
    if dry_run:
        logger.info('笔灵AI dry-run 通过'); return None
    tab.listen.start(targets='captcha/send-phone-code')
    try:
        btn = _find(tab, 'text=获取验证码', timeout=5)
        if not btn:
            logger.info('笔灵AI失败：未找到获取验证码按钮'); return None
        _click(btn)
        pkt = tab.listen.wait(timeout=12)
    except Exception as e:
        logger.info(f'笔灵AI失败：{type(e).__name__}: {e}'); pkt = None
    finally:
        tab.listen.stop()
    if not pkt:
        logger.info('笔灵AI失败：未抓到响应'); return None
    try:
        body = pkt.response.body
    except Exception:
        body = None
    logger.info(f'----笔灵AI{mask_phone(phone)}----：{body}')
    return body


def doudou(tab, browser, phone, dry_run=True):
    """49 逗逗游戏：站点已迁移到 hakko.ai 账号体系，登录只支持邮箱验证码 + Google，
    旧的 /send_phone_verification_code 手机号短信接口已下线。
    2026-12-08 本地复测：旧接口返回 412/404；新登录页邮箱框填手机号被前端直接拦截
    ("請輸入有效的電子郵件地址")，不产生任何发码请求。手机号短信链路不存在，
    无法再发码，保留结构并提前 return。"""
    logger.info('逗逗游戏失败：doudou.fun 已迁移到 hakko.ai，登录仅支持邮箱验证码，'
                '手机号短信入口与 /send_phone_verification_code 接口均已下线，跳过')
    return None


def wenxiaobai(tab, browser, phone, dry_run=True):
    """50 问小白：手机号登录面板 -> textarea 填手机号 -> 勾协议 -> 获取验证码
    (api-bj.wenxiaobai.com/api/v1.0/user/codes)，腾讯防水墙无感通过。"""
    tab.get('https://www.wenxiaobai.com/chat/tourist?forceLogin=true&source=pidoutv&ref=pidoutv.com', timeout=20)
    time.sleep(5)
    tel = _find(tab, 'css=textarea[type=tel]', 'css=.PhoneCheck_phone_input textarea', timeout=8)
    if not tel:
        logger.info('问小白失败：未找到手机号输入框'); return None
    tel.input(phone)
    if dry_run:
        logger.info('问小白 dry-run 通过'); return None
    tab.run_js("const es=document.querySelectorAll('input[type=checkbox]');es.forEach(e=>{if(e.getBoundingClientRect().width>0&&!e.checked)e.click()})")
    time.sleep(0.5)
    tab.listen.start(targets='api/v1.0/user/codes')
    try:
        btn = _find(tab, 'text=获取验证码', 'css=.PhoneCheck_code_btn', timeout=5)
        if not btn:
            logger.info('问小白失败：未找到获取验证码按钮'); return None
        _click(btn)
        pkt = tab.listen.wait(timeout=12)
    except Exception as e:
        logger.info(f'问小白失败：{type(e).__name__}: {e}'); pkt = None
    finally:
        tab.listen.stop()
    if not pkt:
        logger.info('问小白失败：未抓到响应'); return None
    try:
        body = pkt.response.body
    except Exception:
        body = None
    logger.info(f'----问小白{mask_phone(phone)}----：{body}')
    return body
