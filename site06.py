# -*- coding: utf-8 -*-
"""site06.py：站点 51-60（原 input.py 的 a6~j6）。
2026-12-08 本地无头浏览器逐站探查后重写。已确认接口的按真实链路发码，
不可达/无入口的站点保留结构并提前 return，日志说明原因。"""
import time
import re
import requests
from common import logger, mask_phone
try:
    from captcha import solve_slider, HAS_CV2
except Exception:  # 缺依赖时只影响本站点，不拖垮整个进程
    solve_slider, HAS_CV2 = None, False


def _find(tab, *sels, timeout=5):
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


def _send(tab, site, phone, target, click_fn, timeout=12):
    """监听 target -> 点击 -> 读响应 body，统一日志。"""
    tab.listen.start(targets=target)
    try:
        if callable(click_fn):
            click_fn()
        else:
            e = _find(tab, click_fn, timeout=5)
            if not e:
                logger.info(f'{site}失败：未找到发送按钮'); tab.listen.stop(); return None
            _click(e)
        pkt = tab.listen.wait(timeout=timeout)
    except Exception as ex:
        logger.info(f'{site}失败：{type(ex).__name__}: {ex}'); pkt = None
    finally:
        try: tab.listen.stop()
        except Exception: pass
    if not pkt:
        logger.info(f'{site}失败：未抓到响应'); return None
    try:
        body = pkt.response.body
    except Exception:
        logger.info(f'{site}失败：响应体读取失败'); return None
    logger.info(f'----{site}{mask_phone(phone)}----：{body}')
    return body


def jiuma(tab, browser, phone, dry_run=True):
    """51 九马AI：POST https://api-v2.jiuma.com/front/user/sendLoginSmsCode，
    JSON body {"phone": 手机号} → {'code':200,'message':'发送成功','data':True}。
    浏览器登录弹窗链路已验证可用，但云端跑会挂起（首页加载大量视频资源），
    改为直接调接口更稳；form-data/GET 会被判 429 需要图形验证码，必须用 JSON。"""
    if dry_run:
        logger.info('九马 dry-run 通过'); return None
    try:
        r = requests.post('https://api-v2.jiuma.com/front/user/sendLoginSmsCode',
                          json={'phone': phone}, timeout=15)
        body = r.json()
    except Exception as ex:
        logger.info(f'九马失败：{type(ex).__name__}: {ex}'); return None
    logger.info(f'----九马{mask_phone(phone)}----：{body}')
    return body


def dcbbs(tab, browser, phone, dry_run=True):
    """52 佰策地产文库：注册页 #Content_txtMobile -> #spansend，
    POST /Reg.aspx/GetUserSMSCode（本地测试号被天级流控，云端真实号有机会）。"""
    tab.get('https://www.dcbbs.com/reg.aspx', timeout=25)
    time.sleep(2)
    tel = _find(tab, '#Content_txtMobile', timeout=6)
    if not tel:
        logger.info('佰策失败：未找到手机号输入框'); return None
    tel.input(phone)
    if dry_run:
        logger.info('佰策 dry-run 通过'); return None
    return _send(tab, '佰策', phone, 'GetUserSMSCode', '#spansend', timeout=12)


def talkfun(tab, browser, phone, dry_run=True):
    """53 欢拓云：注册 iframe console2.talk-fun.com/reg?viewEventId=36 默认 display:none，
    必须 JS 强制显示否则 img 截图 NoRectError。填写 #phone，用 ddddocr 识别
    img[src*="/img/captcha/show"] 文字验证码填入 #captcha，点「获取验证码」，
    监听 POST /sms/send/captcha -> {'code':0,'msg':'OK'}。
    参考用户提供的海尔验证码 OCR 代码，失败自动点图片刷新，最多 5 次。"""
    try:
        import ddddocr
    except ImportError:
        logger.info('欢拓云失败：缺少 ddddocr 依赖'); return None
    tab.get('https://www.talk-fun.com/', timeout=25)
    time.sleep(3)
    # iframe 默认 display:none，JS 强制显示并给足尺寸
    try:
        tab.run_js("""const e=document.querySelector('#register')||document.querySelector('iframe[src*="reg?viewEventId"]');
if(e){e.style.display='block';e.style.width='1000px';e.style.height='800px'}""")
    except Exception:
        pass
    time.sleep(1)
    iframe = _find(tab, '#register', 'css=iframe[src*="reg?viewEventId"]', timeout=5)
    if not iframe:
        logger.info('欢拓云失败：未找到注册 iframe'); return None
    try:
        tel = iframe.ele('#phone', timeout=3)
        if not tel:
            logger.info('欢拓云失败：iframe 内未找到手机号框'); return None
        tel.input(phone)
        if dry_run:
            logger.info('欢拓云 dry-run 通过'); return None
        ocr = ddddocr.DdddOcr(show_ad=False)
        ocr.set_ranges(3)
        shot = 'talkfun_cap.png'
        last_body = None
        for attempt in range(5):
            img = iframe.ele('css=img[src*="/img/captcha/show"]', timeout=3)
            if not img:
                logger.info('欢拓云失败：未找到验证码图片'); return None
            try:
                img.get_screenshot(path=shot)
                with open(shot, 'rb') as f:
                    raw = ocr.classification(f.read(), probability=True)
                # 老版本 ddddocr 返回 {'probability':..., 'charsets':...}，
                # 新版本（云端 pip 最新版）直接返回识别字符串，两种都兼容
                if isinstance(raw, dict) and 'probability' in raw:
                    code = ''.join(raw['charsets'][i.index(max(i))] for i in raw['probability'])
                else:
                    code = str(raw).strip()
            except Exception as ex:
                logger.info(f'欢拓云 OCR 失败：{type(ex).__name__}: {ex}'); return None
            finally:
                try:
                    import os
                    if os.path.exists(shot): os.remove(shot)
                except Exception:
                    pass
            cap = iframe.ele('#captcha', timeout=2)
            if not cap:
                logger.info('欢拓云失败：未找到验证码输入框'); return None
            cap.clear(); cap.input(code)
            tab.listen.start(targets='/sms/send')
            try:
                send = iframe.ele('text=获取验证码', timeout=2) or iframe.ele('text=发送验证码', timeout=2)
                if not send:
                    logger.info('欢拓云失败：未找到获取验证码按钮'); return None
                send.click()
                pkt = tab.listen.wait(timeout=10)
            except Exception as ex:
                logger.info(f'欢拓云点击失败：{type(ex).__name__}: {ex}'); pkt = None
            finally:
                try: tab.listen.stop()
                except Exception: pass
            if not pkt:
                logger.info(f'欢拓云第{attempt+1}次未抓到响应'); continue
            try:
                last_body = pkt.response.body
            except Exception:
                continue
            logger.info(f'----欢拓云{mask_phone(phone)}----：{last_body}')
            # 成功标志：code:0/OK 或倒计时已启动
            if isinstance(last_body, dict) and last_body.get('code') == 0:
                return last_body
            body_text = ''
            try: body_text = iframe.ele('tag=body').text
            except Exception: pass
            if '验证码已发送' in body_text or 'S' in body_text and '未收到' in body_text:
                return last_body
            # 失败：点验证码图片刷新，重试
            try:
                img.click(); time.sleep(1)
            except Exception:
                pass
        logger.info('欢拓云失败：5 次验证码均未通过')
        return last_body
    except Exception as ex:
        logger.info(f'欢拓云失败：{type(ex).__name__}: {ex}'); return None


def eventwang(tab, browser, phone, dry_run=True):
    """54 活动汪：首页右上角「登录｜注册有礼」→「手机短信登录」→ 填手机号
    →「获取验证码」→ 阿里云滑块（如弹出）→ POST /User/getRegistMobileVerify。
    页面同时存在密码登录/短信登录/绑定手机号多套同名表单，必须按可见性定位。"""
    tab.get('https://www.eventwang.cn/', timeout=25)
    time.sleep(3)
    login = _find(tab, 'css=.is_login.menu_right_item', timeout=5)
    if not login:
        logger.info('活动汪失败：未找到右上角登录入口'); return None
    _click(login)
    time.sleep(2)
    sms = _find(tab, 'text=手机短信登录', timeout=5)
    if not sms:
        logger.info('活动汪失败：未找到手机短信登录入口'); return None
    _click(sms)
    time.sleep(2)

    # 只填当前可见的手机号输入框（.regist_cont 那组），readonly 需先移除
    fill_js = r"""
    const dlg = document.querySelector('.login_regist_dialog');
    if (!dlg) return false;
    const vis = e => { let q=e; while(q && q!==dlg){ const c=getComputedStyle(q),r=q.getBoundingClientRect(); if(c.display==='none'||c.visibility==='hidden'||r.width===0) return false; q=q.parentElement; } return true; };
    const inp = [...dlg.querySelectorAll('input')].find(e => vis(e) && (e.getAttribute('placeholder')||'').indexOf('手机号')>=0);
    if (!inp) return false;
    inp.removeAttribute('readonly'); inp.focus();
    Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype,'value').set.call(inp, arguments[0]);
    inp.dispatchEvent(new Event('input', {bubbles:true}));
    inp.dispatchEvent(new Event('change', {bubbles:true}));
    inp.blur();
    return inp.value;
    """
    try:
        filled = tab.run_js(fill_js, phone)
    except Exception as ex:
        logger.info(f'活动汪失败：填手机号异常 {type(ex).__name__}: {ex}'); return None
    if not filled:
        logger.info('活动汪失败：未找到可见的手机号输入框'); return None
    if dry_run:
        logger.info('活动汪 dry-run 通过'); return None

    # 可见且已启用的「获取验证码」按钮；填号后按钮才会从 disabled 解锁
    click_js = r"""
    const dlg = document.querySelector('.login_regist_dialog');
    if (!dlg) return false;
    const vis = e => { let q=e; while(q && q!==dlg){ const c=getComputedStyle(q),r=q.getBoundingClientRect(); if(c.display==='none'||c.visibility==='hidden'||r.width===0) return false; q=q.parentElement; } return true; };
    const btn = [...dlg.querySelectorAll('button.code_btns')].find(e => vis(e) && !e.disabled);
    if (!btn) return false;
    btn.click(); return true;
    """
    # 注意：云端 targets='getRegistMobileVerify' 过滤会漏包，改全量监听后按 URL 筛
    tab.listen.start()
    pkt = None
    try:
        if not tab.run_js(click_js):
            logger.info('活动汪失败：未找到可用的获取验证码按钮'); return None
        time.sleep(2)
        # 本地/风控出口 IP 会弹阿里云滑块，云端同样会弹
        if tab.ele('#aliyunCaptcha-img', timeout=2):
            if not (solve_slider and HAS_CV2):
                logger.info('活动汪失败：弹出滑块但缺 cv2/numpy 依赖'); return None
            if not solve_slider(tab, bg_sel='#aliyunCaptcha-img',
                                handle_sel='.slider-move',
                                captcha_sel='.aliyun-captcha',
                                attempts=2):
                logger.info('活动汪失败：阿里云滑块未通过'); return None
        deadline = time.time() + 25
        while time.time() < deadline:
            p = tab.listen.wait(timeout=2)
            if not p:
                continue
            if 'getRegistMobileVerify' in (p.url or ''):
                pkt = p
                break
    except Exception as ex:
        logger.info(f'活动汪失败：{type(ex).__name__}: {ex}')
    finally:
        try: tab.listen.stop()
        except Exception: pass
    if not pkt:
        logger.info('活动汪失败：未抓到发码响应'); return None
    try:
        body = pkt.response.body
    except Exception:
        logger.info('活动汪失败：响应体读取失败'); return None
    logger.info(f'----活动汪{mask_phone(phone)}----：{body}')
    return body


def paikev(tab, browser, phone, dry_run=True):
    logger.info('paikev已跳过：站点失效/无入口，直接返回失败'); return None
    """55 派克配音：站点已无法连接（ERR_CONNECTION_CLOSED）。"""
    logger.info('派克配音失败：站点无法连接(ERR_CONNECTION_CLOSED)，跳过')
    return None


def ppt001(tab, browser, phone, dry_run=True):
    """56 灵感严选：https://www.001ppt.com/
    右上角「快速登录」-> 弹窗右上角小电脑图标（img login-badge-pc.png，
    .login-box-header-icon.absolute）-> 验证码登录表单 -> 手机号 ->
    勾选可见协议 -> 点 .verify-code-btn「获取验证码」。

    2026-12-20 实测：
    - 默认窄视口是移动布局，需用 CDP 设为 1440x1000 才会出现右上角入口；
    - 弹窗里手机号输入框有 3 个重复，必须取 rect 宽度 > 0 的那个；
    - 发码先 GET .../sendValidateCode/nonce，再 GET .../sendValidateCode?
      isRegister=true&mobile=...&nonce=...&signature=...；
      必须等待带 mobile= 的第二个包，nonce 包也是 {'code':1,'msg':'操作成功'}；
    - 页面提示「发送成功」并进入 58s 倒计时。
    """
    try:
        tab.run_cdp('Emulation.setDeviceMetricsOverride', width=1440, height=1000,
                    deviceScaleFactor=1, mobile=False)
    except Exception:
        pass
    tab.get('https://www.001ppt.com/', timeout=40)
    time.sleep(5)

    clicked = False
    try:
        clicked = bool(tab.run_js(
            "var es=[...document.querySelectorAll('*')].filter(e=>{"
            "var r=e.getBoundingClientRect();return r.width>0&&r.height>0"
            "&&(e.innerText||'').trim()==='快速登录';});"
            "if(es.length){es[0].click();return true}return false;"))
    except Exception:
        clicked = False
    if not clicked:
        logger.info('灵感严选失败：未找到快速登录入口'); return None
    time.sleep(2.5)

    try:
        pc_clicked = bool(tab.run_js(
            "var e=document.querySelector('.login-box-header-icon.absolute')"
            "||document.querySelector('.login-box-header-icon');"
            "if(e){e.click();return true}return false;"))
    except Exception:
        pc_clicked = False
    if not pc_clicked:
        logger.info('灵感严选失败：未找到弹窗右上角小电脑切换图标'); return None
    time.sleep(1.5)

    tel = None
    for e in tab.eles('css=input[placeholder="请输入手机号码"]'):
        try:
            if e.rect.size[0] > 0:
                tel = e; break
        except Exception:
            pass
    if not tel:
        logger.info('灵感严选失败：弹窗未找到可见手机号输入框'); return None
    tel.input(phone); time.sleep(0.5)
    if (tel.value or '') != phone:
        logger.info('灵感严选失败：手机号输入未生效'); return None

    checked = False
    try:
        for _ in range(3):
            checked = bool(tab.run_js(
                "var lbs=[...document.querySelectorAll('.el-checkbox')].filter(e=>{"
                "var r=e.getBoundingClientRect();return r.width>0&&r.height>0;});"
                "if(!lbs.length)return false;var c=lbs[0].querySelector('input[type=checkbox]');"
                "if(c&&!c.checked)lbs[0].click();"
                "return !!(c&&c.checked);"))
            if checked:
                break
            time.sleep(0.4)
    except Exception:
        checked = False
    if not checked:
        logger.info('灵感严选失败：可见协议复选框勾选未生效'); return None

    if dry_run:
        logger.info('灵感严选 dry-run 通过'); return None

    btn = None
    for e in tab.eles('css=.verify-code-btn'):
        try:
            if e.rect.size[0] > 0:
                btn = e; break
        except Exception:
            pass
    if not btn:
        logger.info('灵感严选失败：未找到获取验证码按钮'); return None

    tab.listen.start(targets='sendValidateCode')
    try:
        _click(btn)
        pkt = None
        end = time.time() + 15
        while time.time() < end:
            p = tab.listen.wait(timeout=1)
            if not p:
                continue
            try:
                u = p.request.url or ''
            except Exception:
                continue
            # 跳过 /sendValidateCode/nonce，只认真正带 mobile= 的发码请求
            if 'sendValidateCode' in u and 'mobile=' in u and 'nonce' not in u.split('?')[0].split('/')[-1]:
                pkt = p
                break
    except Exception as e:
        logger.info(f'灵感严选失败：{type(e).__name__}: {e}'); pkt = None
    finally:
        try: tab.listen.stop()
        except Exception: pass
    if not pkt:
        logger.info('灵感严选失败：未抓到实际发码请求'); return None
    try:
        body = pkt.response.body
    except Exception:
        logger.info('灵感严选失败：响应体读取失败'); return None
    logger.info(f'----灵感严选{mask_phone(phone)}----：{body}')
    if isinstance(body, dict) and body.get('code') == 1 and body.get('msg') == '操作成功':
        return body
    logger.info('灵感严选失败：接口未返回操作成功')
    return None


def pdfjm(tab, browser, phone, dry_run=True):
    """57 笔熊分享：注册弹窗 -> input[placeholder=输入手机号] -> button.code-btn，
    POST /api/tool/sendCodeOther（本地测试号返回 code:0，云端真实号可试）。"""
    tab.get('https://pdfjm.com/?ref=pidoutv.com#/login/register', timeout=25)
    time.sleep(3)
    reg = _find(tab, 'css=span.my-btn-form', 'text=注册', timeout=4)
    if reg:
        _click(reg); time.sleep(1)
    tel = _find(tab, 'css=input[placeholder="输入手机号"]', timeout=4)
    if not tel:
        logger.info('笔熊失败：未找到手机号输入框'); return None
    tel.input(phone)
    if dry_run:
        logger.info('笔熊 dry-run 通过'); return None
    return _send(tab, '笔熊', phone, 'sendCodeOther', 'css=button.code-btn', timeout=12)


def meike(tab, browser, phone, dry_run=True):
    """58 美刻云直播：
    https://uc.mk.metcom.com.cn/orga-register/meike
    姓名「张三」+ 手机号 -> 勾选协议 -> 点「获取验证码」-> 阿里云
    SLIDING 滑块（不是拼图，按住拖到最右边）-> 验证通过后自动
    GET /api/org/registration/phone-code -> {'code':200,'msg':'发送成功'}。

    2026-12-20 实测：
    - 机构入驻页无需选身份 radio，填姓名/手机号即可触发发码；
    - 阿里云滑块被全屏 mask 盖住，但用 16 段 x 20px 的真实鼠标拖动可过；
      轨迹用 gen_trajectory 的缓动/回拉反而失败，必须是匀速拖到 320px；
    - 发码请求在滑块验证通过后才发出，必须监听并等到 phone-code。
    """
    try:
        tab.run_cdp('Emulation.setDeviceMetricsOverride', width=1440, height=1000,
                    deviceScaleFactor=1, mobile=False)
    except Exception:
        pass
    tab.get('https://uc.mk.metcom.com.cn/orga-register/meike', timeout=40)
    time.sleep(5)
    name = _find(tab, '#register_name', timeout=6)
    tel = _find(tab, '#register_phone', timeout=6)
    if not (name and tel):
        logger.info('美刻云失败：未找到注册表单'); return None
    name.input('张三'); time.sleep(0.2)
    tel.input(phone); time.sleep(0.4)
    if (tel.value or '') != phone:
        tel.input(phone); time.sleep(0.3)
    if (tel.value or '') != phone:
        logger.info('美刻云失败：手机号输入未生效'); return None

    # 页面默认协议未勾选；不勾会影响后续注册
    try:
        tab.run_js(
            "var c=document.querySelector('input.ant-checkbox-input');"
            "if(c&&!c.checked)c.click();")
        time.sleep(0.3)
    except Exception:
        pass

    if dry_run:
        logger.info('美刻云 dry-run 通过'); return None

    btn = _find(tab, 'css=button.getCaptcha', timeout=5)
    if not btn:
        logger.info('美刻云失败：未找到获取验证码按钮'); return None

    tab.listen.start()
    try:
        _click(btn)
        hnd = None
        end = time.time() + 20
        while time.time() < end:
            for e in tab.eles('css=.aliyunCaptcha-sliding-slider'):
                try:
                    if e.rect.size[0] > 0:
                        hnd = e; break
                except Exception:
                    pass
            if hnd:
                break
            time.sleep(0.5)
        if not hnd:
            logger.info('美刻云失败：阿里云滑动验证码未弹出'); return None
        time.sleep(0.5)

        geom = tab.run_js(
            "var s=document.querySelector('.aliyunCaptcha-sliding-slider');"
            "var t=document.querySelector('[class*=sliding-text-box]')"
            "||document.querySelector('.aliyun-captcha');"
            "if(!s||!t)return null;var sr=s.getBoundingClientRect(),"
            "tr=t.getBoundingClientRect();"
            "return {x:sr.x,w:sr.width,right:tr.right};")
        if not geom:
            logger.info('美刻云失败：取滑块/轨道位置失败'); return None
        dist = geom['right'] - (geom['x'] + geom['w'])
        if dist <= 20:
            logger.info(f'美刻云失败：滑块拖动距离异常 {dist:.0f}'); return None

        ac = tab.actions
        ac.move_to(hnd); time.sleep(0.3)
        ac.hold(hnd); time.sleep(0.2)
        steps = 16
        step = dist / steps
        for _ in range(steps):
            ac.move(step, 0, duration=0.05)
        time.sleep(0.2); ac.release()

        pkt = None
        end = time.time() + 15
        while time.time() < end:
            p = tab.listen.wait(timeout=1)
            if not p:
                continue
            try:
                u = p.request.url or ''
            except Exception:
                continue
            if 'phone-code' in u:
                pkt = p; break
    except Exception as e:
        logger.info(f'美刻云失败：{type(e).__name__}: {e}'); pkt = None
    finally:
        try: tab.listen.stop()
        except Exception: pass
    if not pkt:
        logger.info('美刻云失败：滑块后未抓到 phone-code 发码响应'); return None
    try:
        body = pkt.response.body
    except Exception:
        logger.info('美刻云失败：响应体读取失败'); return None
    logger.info(f'----美刻云{mask_phone(phone)}----：{body}')
    if isinstance(body, dict) and body.get('code') == 200 and '发送成功' in str(body.get('msg', '')):
        return body
    logger.info('美刻云失败：phone-code 未返回发送成功')
    return None


def souyun(tab, browser, phone, dry_run=True):
    """59 搜韵：登录页点「手机号登录」-> #phone -> 发送验证码，
    POST infra.sou-yun.cn/api/sms/v2/sendCode 返回 {'status':'ok'}（本地已跑通）。"""
    tab.get('https://sou-yun.cn/login.aspx', timeout=25)
    time.sleep(2)
    mtab = _find(tab, 'text=手机号登录', timeout=3)
    if mtab:
        _click(mtab); time.sleep(1)
    tel = _find(tab, '#phone', timeout=4)
    if not tel:
        logger.info('搜韵失败：未找到手机号输入框'); return None
    tel.input(phone)
    if dry_run:
        logger.info('搜韵 dry-run 通过'); return None
    return _send(tab, '搜韵', phone, 'sendCode', '#sendCode', timeout=12)


def sdoc(tab, browser, phone, dry_run=True):
    """60 超级文档：/sign 注册页 #phone ->「继续」-> 未注册时展开验证码表单
    -> 勾用户协议 ->「发送验证码」。
    站点是 Meteor，发码走 DDP WebSocket，HTTP listen 抓不到；只有服务端确认后
    按钮才会变成「N 秒后可重试」，以此作为发码成功信号（CDP 抓到 DDP result 无 error）。"""
    tab.get('https://sdocapp.com/sign', timeout=25)
    time.sleep(3)
    tel = _find(tab, '#phone', timeout=5)
    if not tel:
        logger.info('超级文档失败：未找到手机号输入框'); return None
    tel.input(phone)
    if dry_run:
        logger.info('超级文档 dry-run 通过'); return None

    # 第一步：点「继续」，未注册号码才会展开验证码表单并显示「发送验证码」
    cont = _find(tab, 'text=继续', timeout=5)
    if not cont:
        logger.info('超级文档失败：未找到继续按钮'); return None
    _click(cont)
    send = None
    for _ in range(8):
        time.sleep(1)
        send = _find(tab, 'text=发送验证码', timeout=1)
        if send:
            break
    if not send:
        logger.info('超级文档失败：点继续后未出现发送验证码按钮（号码可能已注册）'); return None

    # 协议默认未勾选，勾上避免点击被前端拦住
    try:
        for c in tab.eles('css=input[type=checkbox]', timeout=2):
            try:
                if not c.attr('checked'):
                    c.click(by_js=True)
            except Exception:
                pass
    except Exception:
        pass
    time.sleep(0.5)
    _click(send)

    # 第二步：等发送按钮进入倒计时——服务端 DDP 确认发码后才会出现
    body = None
    for _ in range(15):
        time.sleep(1)
        try:
            for b in tab.eles('text:秒后可重试', timeout=0.5):
                m = re.search(r'(\d+)\s*秒后可重试', b.text or '')
                if m:
                    body = {'success': True, 'msg': '验证码发送成功',
                            'retry_after': int(m.group(1))}
                    break
        except Exception:
            pass
        if body:
            break
    if not body:
        logger.info('超级文档失败：点发送验证码后未进入倒计时'); return None
    logger.info(f'----超级文档{mask_phone(phone)}----：{body}')
    return body
