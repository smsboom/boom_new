# -*- coding: utf-8 -*-
"""站点函数 151（mathtool / 睿知云交互式教学工具）。

流程（2026-12-20 实测）：
  打开 index.do#no-back -> 右上角「登录/注册」span ->
  「其他方式登录」a -> 「如果您没有注册，请点击这里注册」里的「注册」a ->
  填手机号 input#userPn -> 点「发送验证码」button#sendBtn（onclick=sendMessage()）。

统一约定同 site14/15：
- 签名 func(tab, browser, phone, dry_run=True)，浏览器生命周期由 common.safe_execute 管理
- dry_run=True 只检查关键元素，不点发送
- 真实运行 tab.listen 抓发码接口响应，交给 common.judge_success 判定
"""
import json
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


def mathtool(tab, browser, phone, dry_run=True):
    """151 mathtool（睿知云）：右上角「登录/注册」->「其他方式登录」->
    「点击这里注册」-> 填手机号 -> 「发送验证码」。

    2026-12-20 实测：页面是传统 jQuery 弹窗（非 SPA）：
    - 登录入口 text=登录/注册（span）
    - 「其他方式登录」a（切到验证码登录/注册区）
    - 「如果您没有注册，请点击这里注册」里的「注册」a（打开注册表单）
    - 注册表单：手机号 input#userPn（placeholder 手机号，maxlength=11）、
      发送验证码 button#sendBtn（onclick=sendMessage()）
    - 点发送后 60s 倒计时（input#btn 显示「60后秒再次获取」）
    """
    url = 'https://mathtool.ruizhiyun.net/index.do#no-back'
    tab.get(url, timeout=30)
    time.sleep(4)
    entry = _find(tab, 'text=登录/注册', timeout=8)
    if entry:
        _click(tab, entry)
        time.sleep(2)
    other = _find(tab, 'text=其他方式登录', timeout=5)
    if other:
        _click(tab, other)
        time.sleep(1.5)
    reg_link = _find(tab, 'xpath://a[contains(text(),"注册")]', timeout=5)
    if reg_link:
        _click(tab, reg_link)
        time.sleep(1.5)
    tel = _find(tab, 'css=#userPn', timeout=6)
    btn = _find(tab, 'css=#sendBtn', timeout=6)
    if not (tel and btn):
        logger.info('mathtool失败：未找到手机号输入框/发送按钮'); return None
    tel.input(phone)
    if dry_run:
        logger.info('mathtool dry-run 通过'); return None
    return _capture(tab, 'send', lambda: _click(tab, btn), 'mathtool', phone)

def editor135(tab, browser, phone, dry_run=True):
    """152 135编辑器（2026-12-22 实测）：https://www.135editor.com/users/register.html

    链路：注册页 `#register-mobile` 填手机号 -> 勾 `#register-agree`
    -> 点 `#btn-send-msg` -> 弹出 tncode 拖拽拼图
    -> `POST /new/User/getTncode?inajax=1` 返回 `{'code':200,'data':{'x':168,'y':25,...}}`
    -> 拖 `.slider-block` 水平移动 x 像素（滑块轨道 310px，和背景图 310px 同宽，1:1）
    -> `POST /new/User/checkTncode?inajax=1  tncode=168` -> `{'code':200,'info':'验证成功'}`
    -> 自动发码 `POST /users/send_msg/0?inajax=1  mobile=…`
    -> `{'ret': 0, 'msg': '短信已发送，请注意查收'}`。

    这个坑很实在：tncode 把答案 x 直接放在了接口返回里，不用识图，照着拖就过。
    注意滑块答案是 bg 图上的绝对横坐标，不是「相对起点」的增量。
    """
    tab.get('https://www.135editor.com/users/register.html', timeout=40)
    tel = None
    for _ in range(20):
        time.sleep(1)
        tel = _find(tab, 'css=#register-mobile', timeout=2)
        if tel:
            break
    if not tel:
        logger.info('135编辑器失败：未找到手机号输入框')
        return None
    try:
        tel.input(phone)
    except Exception:
        _fill(tel, phone)
    time.sleep(0.4)
    tab.run_js("var e=document.querySelector('#register-agree');"
               "if(e&&!e.checked)e.click();")
    time.sleep(0.4)
    btn = _find(tab, 'css=#btn-send-msg', timeout=6)
    if dry_run:
        logger.info('135编辑器 dry-run 通过')
        return None
    if not btn:
        logger.info('135编辑器失败：未找到发送验证码按钮')
        return None

    tab.listen.start()
    try:
        _click(tab, btn)
    except Exception:
        pass

    # 1) 等 tncode 下发（带答案 x）
    x = None
    end = time.time() + 12
    while time.time() < end:
        try:
            pkt = tab.listen.wait(timeout=0.5)
        except Exception:
            pkt = None
        if not pkt:
            continue
        url = str(getattr(pkt, 'url', '') or '')
        if 'getTncode' not in url:
            continue
        try:
            body = pkt.response.body
        except Exception:
            body = None
        data = None
        if isinstance(body, dict):
            data = body.get('data') or {}
        else:
            try:
                data = json.loads(str(body)).get('data') or {}
            except Exception:
                data = None
        if data and isinstance(data.get('x'), (int, float)):
            x = float(data['x'])
            logger.info(f'135编辑器：拼图答案 x={x}（y={data.get("y")}）')
        break

    # 2) 拖滑块
    if x is not None:
        handle = _find(tab, 'css=.slider-block', timeout=5)
        if handle:
            try:
                tab.actions.move_to(handle)
                tab.actions.hold()
                time.sleep(0.2)
                moved = 0.0
                for i in range(1, 26):
                    tgt = x * i / 25
                    tab.actions.move(tgt - moved, 0, duration=0.03)
                    moved = tgt
                    time.sleep(0.02)
                time.sleep(0.25)
                tab.actions.release()
            except Exception as e:
                logger.info(f'135编辑器：拖动异常 {type(e).__name__}: {e}')
                try:
                    tab.actions.release()
                except Exception:
                    pass
        else:
            logger.info('135编辑器：没找到 .slider-block')

    # 3) 等发码结果
    body = None
    end = time.time() + 15
    while time.time() < end:
        try:
            pkt = tab.listen.wait(timeout=0.5)
        except Exception:
            pkt = None
        if not pkt:
            continue
        url = str(getattr(pkt, 'url', '') or '')
        if 'send_msg' not in url:
            continue
        try:
            body = pkt.response.body
        except Exception:
            body = None
        break
    try:
        tab.listen.stop()
    except Exception:
        pass
    if body is None:
        logger.info('135编辑器失败：没抓到 send_msg 响应')
        return None
    logger.info(f'----135编辑器{mask_phone(phone)}----：{body}')
    return body


def cv52(tab, browser, phone, dry_run=True):
    """155 职徒简历 52cv（2026-12-22 实测）：https://www.52cv.com/register

    链路：注册页 `input[placeholder="请输入手机号码"]` 填号 -> 勾 `.el-checkbox__inner`
    -> 点 `button.msg_btn_user`「获取短信验证码」
    -> `POST /utrainee/user/login/checkIfRegisterByTel` 预检号码（用户不存在）
    -> 弹块状拼图滑块 `.verifybox`（背景 310×155 + 47×155 竖条）
    -> `POST /utrainee/captcha/check` 校验 pointJson
    -> `POST /utrainee/user/login/v4/getRegisterSMSVerificationCode`
       -> `{'code': '1000', 'msg': '请求成功', 'success': True}` 即短信已发。

    两个坑：
    1. 该站对无头 UA 直接 403（nginx/1.4.6），必须先 `Network.setUserAgentOverride`
       成桌面 Chrome 并把 `navigator.webdriver` 抹掉，否则整页打不开；
    2. 滑块是竖向长条拼图，和阿里云同款结构，用「亮度-0.5×饱和度」+「轮廓环梯度」
       两个 z 分数取峰找缺口，再按 显示宽/原图宽 换算拖 `.verify-move-block`。
    """
    import base64

    import cv2
    import numpy as np

    UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
          '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36')
    try:
        # safe_execute 里 window.max() 在无头下只给 774×498 视口，弹层会被挤变形，
        # 固定成正常视口再操作（acfun / 大学生在线 都是这个坑）。
        tab.run_cdp('Emulation.setDeviceMetricsOverride', width=1440, height=1000,
                    deviceScaleFactor=1, mobile=False)
        tab.run_cdp('Page.addScriptToEvaluateOnNewDocument',
                    source="Object.defineProperty(navigator,'webdriver',"
                           "{get:function(){return undefined}});")
        tab.run_cdp('Network.setUserAgentOverride', userAgent=UA,
                    acceptLanguage='zh-CN,zh;q=0.9')
    except Exception:
        pass

    def b64png(s):
        return base64.b64decode(s.split(',', 1)[1] if s.startswith('data:') else s)

    def find_hole(bgimg, pcimg):
        """AJ-Captcha 竖条拼图：把拼图块按 alpha 裁出来，用带掩码的归一化互相关
        在背景上做模板匹配，峰值就是缺口位置。

        实测（2026-12-22）：掩码匹配峰值 0.97、次峰 0.937，区分度很好；
        而「亮度/梯度 z 分数」和「压暗拟合残差」在这套图上都会跳到纹理重的错误位置
        （同一张图分别给出 121 / 32，全错），所以只用模板匹配。
        """
        alpha = pcimg[:, :, 3]
        ys, xs = np.where(alpha > 200)
        if not len(xs):
            return None, None
        y0, y1 = int(ys.min()), int(ys.max())
        x0, x1 = int(xs.min()), int(xs.max())
        piece = pcimg[y0:y1 + 1, x0:x1 + 1, :3].astype(np.uint8)
        mask = ((pcimg[y0:y1 + 1, x0:x1 + 1, 3] > 200).astype(np.uint8)) * 255
        if piece.size == 0 or float(mask.mean()) < 20:
            return None, None
        bgr = bgimg[:, :, :3] if bgimg.ndim == 3 else bgimg
        res = cv2.matchTemplate(bgr, piece, cv2.TM_CCORR_NORMED, mask=mask)
        res = np.nan_to_num(res, nan=-1.0, posinf=-1.0, neginf=-1.0)
        _, best, _, loc = cv2.minMaxLoc(res)
        return int(loc[0]), x0

    tab.get('https://www.52cv.com/register', timeout=40)
    tel = None
    for _ in range(20):
        time.sleep(1)
        tel = _find(tab, 'css=input[placeholder="请输入手机号码"]', timeout=2)
        if tel:
            break
    if not tel:
        logger.info('52cv失败：未找到手机号输入框（可能被 403 拦了）')
        return None
    try:
        tel.input(phone)
    except Exception:
        _fill(tel, phone)
    time.sleep(0.6)
    cb = tab.run_js("var c=document.querySelector('.el-checkbox__inner');"
                    "if(!c)return null;var r=c.getBoundingClientRect();"
                    "return [r.x+r.width/2,r.y+r.height/2];")
    if cb:
        try:
            tab.actions.move_to((int(cb[0]), int(cb[1]))).click()
        except Exception:
            tab.run_js("var c=document.querySelector('.el-checkbox__inner');if(c)c.click();")
    time.sleep(0.5)
    btn = _find(tab, 'css=button.msg_btn_user', timeout=6)
    if dry_run:
        logger.info('52cv dry-run 通过')
        return None
    if not btn:
        logger.info('52cv失败：未找到获取短信验证码按钮')
        return None

    tab.listen.start()
    try:
        _click(tab, btn)
    except Exception:
        pass

    body = None
    for attempt in range(1, 5):
        # 等滑块面板出图
        ok = False
        for _ in range(20):
            time.sleep(0.5)
            ok = bool(tab.run_js(
                "return !!(document.querySelector('.verify-sub-block img')"
                " && document.querySelector('.verify-img-panel img'));"))
            if ok:
                break
        if not ok:
            logger.info(f'52cv第{attempt}次：滑块面板没出图')
            break
        # 面板有入场动画，图和滑块位置要等稳定；实测刚出图就拖必然失败
        time.sleep(1.6)
        try:
            bgsrc = tab.run_js("var i=document.querySelector('.verify-img-panel img');"
                               "return i?i.src:null;")
            pcsrc = tab.run_js("var i=document.querySelector('.verify-sub-block img');"
                               "return i?i.src:null;")
            bgimg = cv2.imdecode(np.frombuffer(b64png(bgsrc), np.uint8), cv2.IMREAD_COLOR)
            pcimg = cv2.imdecode(np.frombuffer(b64png(pcsrc), np.uint8), cv2.IMREAD_UNCHANGED)
            hole, px0 = find_hole(bgimg, pcimg)
        except Exception as e:
            logger.info(f'52cv第{attempt}次：取图/找缺口失败 {type(e).__name__}: {e}')
            return None
        if hole is None:
            logger.info(f'52cv第{attempt}次：缺口没算出来')
            return None
        disp = tab.run_js("var e=document.querySelector('.verify-img-panel');"
                          "return e?Math.round(e.getBoundingClientRect().width):0;") or 0
        scale = (disp or bgimg.shape[1]) / float(bgimg.shape[1])
        # 实测：拖动量 = 匹配到的缺口左边 x × (显示宽/原图宽)，不要再减拼图在 sprite 里的偏移，
        # 减了会偏 3~5px，正好把 0000 判成失败。
        target = hole * scale
        logger.info(f'52cv第{attempt}次：缺口 x={hole} 起点={px0} '
                    f'显示宽={disp} -> 目标位移 {target:.1f}px')
        mb = tab.run_js("var e=document.querySelector('.verify-move-block');"
                        "if(!e)return null;var r=e.getBoundingClientRect();"
                        "return [r.x+r.width/2,r.y+r.height/2];")
        if not mb:
            logger.info(f'52cv第{attempt}次：没找到滑块')
            break
        try:
            tab.actions.move_to((int(mb[0]), int(mb[1])))
            tab.actions.hold()
            time.sleep(0.2)
            moved = 0.0
            for i in range(1, 31):
                tgt = target * i / 30
                tab.actions.move(tgt - moved, 0, duration=0.02)
                moved = tgt
                time.sleep(0.015)
            time.sleep(0.25)
            tab.actions.release()
        except Exception as e:
            logger.info(f'52cv第{attempt}次：拖动异常 {type(e).__name__}: {e}')
            try:
                tab.actions.release()
            except Exception:
                pass
        # 等发码结果
        end = time.time() + 8
        while time.time() < end:
            try:
                pkt = tab.listen.wait(timeout=0.5)
            except Exception:
                pkt = None
            if not pkt:
                continue
            url = str(getattr(pkt, 'url', '') or '')
            if 'SMSVerificationCode' not in url:
                continue
            try:
                body = pkt.response.body
            except Exception:
                body = None
            break
        if body is not None:
            break
        logger.info(f'52cv第{attempt}次：滑块没过，换个新图再来')
        # 滑块组件自带 .verify-refresh：点一下会换图并把滑块复位，
        # 直接重拖同一张图只会越拖越偏（实测连拖 3 次都是同一个 x=121 且都失败）。
        tab.run_js("var e=document.querySelector('.verify-refresh');if(e)e.click();")
        time.sleep(2)
        if not tab.run_js("return !!document.querySelector('.verify-sub-block img')"):
            nb = _find(tab, 'css=button.msg_btn_user', timeout=3)
            if nb:
                try:
                    _click(tab, nb)
                except Exception:
                    pass
            time.sleep(2)
    try:
        tab.listen.stop()
    except Exception:
        pass
    if body is None:
        logger.info('52cv失败：没抓到发码响应')
        return None
    logger.info(f'----52cv{mask_phone(phone)}----：{body}')
    return body


def wjx(tab, browser, phone, dry_run=True):
    """156 问卷星 wjx（2026-12-22 实测）：https://www.wjx.cn/login.aspx

    链路：登录页切「验证码登录」tab -> `#txtMobile` 填手机号 -> 点「获取验证码」
    -> 弹阿里云验证码，但这里是**一键复选框**（`#aliyunCaptcha-checkbox-icon`，
    270×70 的「点击开始智能验证」），不是拼图也不是点选，点一下即过
    -> 站点自动发码 `POST /handler/sendsms.ashx?type=5&mob=…&capt=2`，响应体是纯文本 `1`。

    关键点：
    - 弹窗是阿里云，但 `#aliyunCaptcha-puzzle` 不存在（没有拼图），只有 checkbox，
      所以完全不用识图，点一下就行；
    - 一定要点 checkbox 图标本身，点外层「点击开始智能验证」区域只会触发 Verify 请求、
      弹窗不关；
    - 发码接口返回 `1`（不是 JSON），判成功看这个 1。
    """
    # safe_execute 里 window.max() 会把无头视口压到 ~774×498，tab 和按钮会错位
    try:
        tab.run_cdp('Emulation.setDeviceMetricsOverride', width=1440, height=1000,
                    deviceScaleFactor=1, mobile=False)
    except Exception:
        pass
    tab.get('https://www.wjx.cn/login.aspx', timeout=40)
    time.sleep(6)

    # 切「验证码登录」
    tab_pos = None
    for _ in range(12):
        tab_pos = tab.run_js("""
        var es=[].slice.call(document.querySelectorAll('a,span,div,li')).filter(function(e){
          var t=(e.innerText||'').trim();var r=e.getBoundingClientRect();
          return r.width>5&&r.height>5&&t==='验证码登录';});
        if(!es.length)return null;var r=es[0].getBoundingClientRect();
        return [r.x+r.width/2,r.y+r.height/2];
        """)
        if tab_pos:
            break
        time.sleep(1)
    if not tab_pos:
        logger.info('问卷星失败：没找到「验证码登录」tab')
        return None
    try:
        tab.actions.move_to((int(tab_pos[0]), int(tab_pos[1]))).click()
    except Exception:
        tab.run_js("""
        var es=[].slice.call(document.querySelectorAll('a,span,div,li')).filter(function(e){
          return (e.innerText||'').trim()==='验证码登录';});
        if(es.length)es[0].click();
        """)
    time.sleep(2.5)

    tel = _find(tab, 'css=#txtMobile', timeout=8)
    if not tel:
        logger.info('问卷星失败：没找到手机号输入框')
        return None
    try:
        tel.input(phone)
    except Exception:
        _fill(tel, phone)
    time.sleep(0.5)
    if dry_run:
        logger.info('问卷星 dry-run 通过')
        return None

    body = None
    for attempt in range(1, 4):
        tab.listen.start()
        gp = tab.run_js("""
        var es=[].slice.call(document.querySelectorAll('a,span,div,button')).filter(function(e){
          var t=(e.innerText||'').trim();var r=e.getBoundingClientRect();
          return r.width>5&&r.height>5&&t==='获取验证码';});
        if(!es.length)return null;var e=es[es.length-1];var r=e.getBoundingClientRect();
        return [r.x+r.width/2,r.y+r.height/2];
        """)
        if not gp:
            try: tab.listen.stop()
            except Exception: pass
            logger.info(f'问卷星第{attempt}次：没找到「获取验证码」')
            return None
        try:
            tab.actions.move_to((int(gp[0]), int(gp[1]))).click()
        except Exception:
            pass

        # 等阿里云 checkbox 出现，点它
        cb = None
        for _ in range(16):
            time.sleep(0.5)
            cb = tab.run_js("""
            var e=document.getElementById('aliyunCaptcha-checkbox-icon');
            if(!e)return null;var r=e.getBoundingClientRect();
            if(r.width<2)return null;
            return [Math.round(r.x+r.width/2), Math.round(r.y+r.height/2)];
            """)
            if cb:
                break
        if cb:
            try:
                tab.actions.move_to((int(cb[0]), int(cb[1]))).click()
                logger.info(f'问卷星第{attempt}次：已点阿里云复选框')
            except Exception as e:
                logger.info(f'问卷星第{attempt}次：点复选框异常 {type(e).__name__}')
        else:
            logger.info(f'问卷星第{attempt}次：没出现阿里云复选框')

        # 等发码响应
        end = time.time() + 10
        while time.time() < end:
            try:
                pkt = tab.listen.wait(timeout=0.5)
            except Exception:
                pkt = None
            if not pkt:
                continue
            url = str(getattr(pkt, 'url', '') or '')
            if 'sendsms' not in url:
                continue
            try:
                body = pkt.response.body
            except Exception:
                body = None
            break
        try:
            tab.listen.stop()
        except Exception:
            pass
        if body is not None:
            logger.info(f'----问卷星{mask_phone(phone)}----：{body}')
            return body
        logger.info(f'问卷星第{attempt}次：没抓到 sendsms 响应，重来')
        time.sleep(2)
    logger.info('问卷星失败：多次尝试没拿到发码响应')
    return None


# 本文件站点清单：新增站点函数后把名字加进这里，main.py 自动汇总
FUNCTIONS = [mathtool, editor135, cv52, wjx]
