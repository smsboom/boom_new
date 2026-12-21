# -*- coding: utf-8 -*-
"""site05.py：站点 41-50（原 input.py 的 a5~j5）。
2026-12-08 本地无头浏览器逐站探查，按改版后的真实链路重写。
不可达/风控站点保留结构并提前 return，日志说明原因。"""
import time
import json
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


def latexlive(tab, browser, phone, dry_run=True):
    """42 LaTeX Live（原 iMathTool 替换）：注册链路 ->
    https://www.latexlive.com/login 点「还没有账号？注册」-> 填用户名 aaaaa3423445、
    密码 abcd456753（及确认密码）-> 手机号框填 phone -> 点「发送验证码」 ->
    弹出阿里云滑动条（captcha-open.aliyuncs.com，拖到最右）-> 抓验证接口响应。
    手机号或邮箱框既可填手机号也可填邮箱，这里用传入的 phone。
    """
    import random
    tab.get('https://www.latexlive.com/login', timeout=25)
    time.sleep(3)
    reg = _find(tab, 'text=还没有账号？注册', 'text=注册', timeout=5)
    if not reg:
        logger.info('LaTeX Live失败：未找到注册入口'); return None
    _click(reg); time.sleep(1.5)
    user = _find(tab, '#login-register-username', timeout=4)
    pwd = _find(tab, '#login-register-password', timeout=4)
    if not (user and pwd):
        logger.info('LaTeX Live失败：未找到注册表单'); return None
    user.input('aaaaa3423445')
    pwd.input('abcd456753')
    pwd2 = _find(tab, '#login-register-password-again', timeout=2)
    if pwd2:
        pwd2.input('abcd456753')
    contact = _find(tab, '#login-register-contact', timeout=4)
    if contact:
        contact.input(phone)
    if dry_run:
        logger.info('LaTeX Live dry-run 通过'); return None
    # 点发送验证码：先触发 GetRemainTime，然后弹出阿里云滑动条
    try:
        send = _find(tab, 'text=发送验证码', timeout=4)
        if not send:
            logger.info('LaTeX Live失败：未找到发送验证码按钮'); return None
        tab.listen.start(targets='captcha-open.aliyuncs.com')
        _click(send)
        time.sleep(3)
        # 等滑动条出现
        handle = _find(tab, '#aliyunCaptcha-sliding-slider', timeout=4)
        body_el = _find(tab, '#aliyunCaptcha-sliding-body', timeout=2)
        if not (handle and body_el):
            logger.info('LaTeX Live失败：未弹出滑块'); tab.listen.stop(); return None
        bw = tab.run_js("const e=document.querySelector('#aliyunCaptcha-sliding-body');return e?e.getBoundingClientRect().width:0") or 360
        # 拟人轨迹：拖到最后
        dist = bw - 40
        tab.actions.move_to(handle)
        tab.actions.hold()
        cur = 0.0
        for i in range(1, 41):
            t = i / 40
            dx = (dist * t - cur) + random.uniform(-0.5, 0.5)
            tab.actions.move(dx, random.uniform(-0.4, 0.4), duration=0.04)
            cur += dx
            time.sleep(0.02)
        time.sleep(0.4)
        tab.actions.release()
        time.sleep(3)
        pkt = tab.listen.wait(timeout=8)
    except Exception as ex:
        logger.info(f'LaTeX Live失败：{type(ex).__name__}: {ex}'); pkt = None
    finally:
        try: tab.listen.stop()
        except Exception: pass
    if not pkt:
        logger.info('LaTeX Live失败：未抓到滑块验证响应'); return None
    try:
        body = pkt.response.body
    except Exception:
        logger.info('LaTeX Live失败：响应体读取失败'); return None
    logger.info(f'----LaTeX Live{mask_phone(phone)}----：{body}')
    # 陷阱：响应里的 Success:true 只表示阿里云 API 调用通了，
    # 真正验证结果在 Result.VerifyResult，必须为 True 才算滑块通过。
    try:
        b = body if isinstance(body, dict) else json.loads(body)
        if b.get('Result', {}).get('VerifyResult') is False:
            logger.info('LaTeX Live失败：滑块验证未通过(VerifyResult:False)')
            return None
    except Exception:
        pass
    return body


def baoyueai(tab, browser, phone, dry_run=True):
    logger.info('baoyueai已跳过：站点失效/无入口，直接返回失败'); return None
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
    """46 FlowUs息流：
    https://flowus.cn/product -> 右上角「登录/注册」->「使用验证码登录」->
    填手机号 -> 点主按钮（实测「继续」，新版可能显示「注册」）->
    POST /api/phones/{phone}/captchas -> {'code':200,'data':True}，
    页面提示「验证码已发送」并开始 59s 倒计时。

    2026-12-20 实测：默认 800 宽是移动端布局，右上角桌面入口 display:none；
    必须先设置 >=1024 的桌面视口。弹窗里同时存在密码/验证码两套表单和多个
    同名按钮，必须按可见元素点击主按钮 button.t-btn-login。
    """
    try:
        tab.run_cdp('Emulation.setDeviceMetricsOverride', width=1440, height=1000,
                    deviceScaleFactor=1, mobile=False)
    except Exception:
        pass
    tab.get('https://flowus.cn/product', timeout=40)
    time.sleep(6)

    clicked = False
    try:
        clicked = bool(tab.run_js(
            "var es=[...document.querySelectorAll('*')].filter(e=>{"
            "var r=e.getBoundingClientRect();"
            "return r.width>0&&r.height>0&&(e.innerText||'').trim()==='登录/注册';});"
            "if(es.length){var x=es.find(e=>e.children.length===0)||es[0];"
            "x.click();return true}return false;"))
    except Exception:
        clicked = False
    if not clicked:
        entry = _find(tab, 'text=免费使用', 'text=登录', timeout=5)
        if not entry:
            logger.info('FlowUs失败：未找到登录入口'); return None
        _click(entry)
    time.sleep(3)

    sms = _find(tab, 'text=使用验证码登录', timeout=6)
    if not sms:
        logger.info('FlowUs失败：未找到使用验证码登录'); return None
    _click(sms)
    time.sleep(1.5)

    tel = _find(tab, 'css=input[placeholder*="手机号"]', timeout=6)
    if not tel:
        logger.info('FlowUs失败：未找到手机号输入框'); return None
    tel.input(phone); time.sleep(0.4)
    if dry_run:
        logger.info('FlowUs dry-run 通过'); return None

    btn = None
    for e in tab.eles('css=button.t-btn-login'):
        try:
            if e.states.is_displayed:
                btn = e; break
        except Exception:
            pass
    if not btn:
        for e in tab.eles('text=继续') + tab.eles('text=注册'):
            try:
                if e.states.is_displayed:
                    btn = e; break
            except Exception:
                pass
    if not btn:
        logger.info('FlowUs失败：未找到继续/注册按钮'); return None

    tab.listen.start(targets='/captchas')
    try:
        _click(btn)
        pkt = tab.listen.wait(timeout=15)
    except Exception as e:
        logger.info(f'FlowUs失败：{type(e).__name__}: {e}'); pkt = None
    finally:
        try: tab.listen.stop()
        except Exception: pass
    if not pkt:
        logger.info('FlowUs失败：未抓到 /captchas 响应'); return None
    try:
        body = pkt.response.body
    except Exception:
        body = None
    logger.info(f'----FlowUs{mask_phone(phone)}----：{body}')
    if isinstance(body, dict) and body.get('code') == 200 and body.get('data') is True:
        return body
    logger.info('FlowUs失败：接口未返回发送成功')
    return None


def pic49(tab, browser, phone, dry_run=True):
    logger.info('pic49已跳过：站点失效/无入口，直接返回失败'); return None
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
    logger.info('doudou已跳过：站点失效/无入口，直接返回失败'); return None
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
