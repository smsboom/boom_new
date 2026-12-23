# -*- coding: utf-8 -*-
"""站点函数 141-150（老脚本迁移：businessai/luca/minimax/ms/冒泡鸭/商量/蜜汁ai/通义星辰/造梦次元/飞书）。

统一约定同 site14：
- 签名 func(tab, browser, phone, dry_run=True)，浏览器生命周期由 common.safe_execute 管理
- dry_run=True 只检查关键元素，不点发送
- 真实运行 tab.listen 抓发码接口响应，交给 common.judge_success 判定
"""
import io
import json
import re
import time
import random

from common import logger, mask_phone
from site10 import _fill, _ocr_img  # _fill 原 site16 漏导入，合并时补上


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




def minimax(tab, browser, phone, dry_run=True):
    """143 minimax：account.minimax.cn/unified-login 填手机号 -> 点获取验证码 ->
    腾讯防水墙 tcaptcha iframe（#tcaptcha_iframe_dy）拼图滑块 -> 过验证后发码。

    2026-12-20 实测：页面改版，旧 chat.minimaxi.com 弹窗选择器失效，新页面：
    - 手机号 input[placeholder="请输入您的手机号"]（type=tel）
    - 发送按钮 xpath text=获取验证码
    - 点发送弹腾讯防水墙 iframe（turing.captcha.qcloud.com，aid=194275613，
      「拖动滑块完成拼图」），切进 iframe 用 ddddocr slide_match 定位缺口 +
      CDP 拟人拖动滑块；腾讯拼图轨迹有加密，过不去时明确报因
    - captcha 渲染对高频测试 IP 不稳定（概率性不渲染），多轮重试
    """
    import base64
    import random

    url = 'https://account.minimax.cn/unified-login'

    def open_form():
        tab.get(url, timeout=30)
        time.sleep(5)
        tel = None
        for _ in range(5):
            tel = _find(tab, 'css=input[placeholder="请输入您的手机号"]', timeout=3)
            if tel:
                break
            time.sleep(2)
        btn = _find(tab, 'xpath://button[contains(text(),"获取验证码")]', timeout=6)
        return tel, btn

    tel, btn = open_form()
    if not (tel and btn):
        logger.info('minimax失败：未找到手机号输入框/发送按钮'); return None
    tel.input(phone)
    if dry_run:
        logger.info('minimax dry-run 通过'); return None

    body = None
    for rnd in range(1, 4):
        tab.listen.start()
        _click(tab, btn)
        # 等腾讯 iframe 渲染（run_js 查 rect：DrissionPage 元素引用的 rect
        # 会失效返回 0，getBoundingClientRect 是准的）
        iframe = None
        for _ in range(15):
            time.sleep(1)
            rect = tab.run_js(
                "var e=document.querySelector('#tcaptcha_iframe_dy');"
                "if(!e) return null;"
                "var r=e.getBoundingClientRect();"
                "return r.width>0?[r.x,r.y,r.width,r.height]:null;")
            if rect:
                iframe = tab.ele('#tcaptcha_iframe_dy', timeout=2)
                break
        if not iframe:
            tab.listen.stop()
            logger.info(f'minimax第{rnd}轮：腾讯防水墙 iframe 未渲染（IP 风控），重载重试')
            if rnd < 3:
                tel, btn = open_form()
                if tel:
                    tel.input(phone)
                continue
            break

        # 切进 iframe，试解拼图滑块
        solved = False
        try:
            frame = tab.get_frame(iframe)
            time.sleep(2)
            imgs = frame.eles('xpath://img')
            big = []
            for im in imgs:
                try:
                    r = im.rect
                    if r.width > 50:
                        big.append((r.width * r.height, im))
                except Exception:
                    pass
            big.sort(key=lambda x: -x[0])
            if len(big) >= 2:
                # img.src 是远程图，直接 requests 下载
                import requests
                hdr = {'User-Agent': 'Mozilla/5.0',
                       'Referer': 'https://turing.captcha.qcloud.com/'}
                try:
                    raw_bg = requests.get(big[0][1].attr('src'), headers=hdr, timeout=12).content
                    raw_pc = requests.get(big[1][1].attr('src'), headers=hdr, timeout=12).content
                    import ddddocr
                    o = ddddocr.DdddOcr(det=False, ocr=False, show_ad=False)
                    r = o.slide_match(raw_pc, raw_bg, simple_target=True)
                    target = r.get('target') if isinstance(r, dict) else None
                    if target and len(target) >= 4:
                        gap_x = int(target[0])
                        logger.info(f'minimax腾讯拼图缺口 x={gap_x}')
                        # 滑块按钮：iframe 内找类名含 slider/btn 的可拖元素
                        slider = None
                        for sel in ('css=.tcaptcha-slider-btn', 'css=.sliderBtn',
                                   'css=[class*="slider-btn"]', 'css=[class*="sliderBtn"]'):
                            try:
                                slider = frame.ele(sel, timeout=2)
                                if slider:
                                    break
                            except Exception:
                                continue
                        if slider:
                            rect = slider.rect
                            # iframe 在主页面的偏移
                            ioff = iframe.rect.location
                            srect = slider.rect
                            cx = ioff.x + srect.x + srect.width / 2
                            cy = ioff.y + srect.y + srect.height / 2

                            def _mouse(t, x, y):
                                kw = dict(type=t, x=int(x), y=int(y), button='left', clickCount=1)
                                if t == 'mouseMoved':
                                    kw['buttons'] = 1
                                tab._run_cdp('Input.dispatchMouseEvent', **kw)
                            _mouse('mouseMoved', cx, cy)
                            _mouse('mousePressed', cx, cy)
                            time.sleep(0.15)
                            steps = 55
                            for i in range(1, steps + 1):
                                q = i / steps
                                ease = 1 - (1 - q) ** 2.2
                                _mouse('mouseMoved', cx + gap_x * ease, cy + random.randint(-1, 1))
                                time.sleep(random.uniform(0.01, 0.03))
                            time.sleep(0.2)
                            _mouse('mouseReleased', cx + gap_x, cy)
                            solved = True
                            logger.info('minimax：已拖动腾讯拼图滑块')
                except Exception as ex:
                    logger.info(f'minimax腾讯拼图求解异常：{type(ex).__name__}: {ex}')
        except Exception as ex:
            logger.info(f'minimax切 iframe 失败：{type(ex).__name__}: {ex}')

        # 抓发码响应（业务域名的）
        pkt = None
        deadline = time.time() + 12
        while time.time() < deadline:
            pkt = tab.listen.wait(timeout=2)
            if not pkt:
                continue
            try:
                u = pkt.request.url
            except Exception:
                continue
            if 'minimax' in u or 'hailuoai' in u:
                if 'captcha' not in u and 'qcloud' not in u:
                    break
            pkt = None
        tab.listen.stop()
        if pkt:
            try:
                body = pkt.response.body
            except Exception:
                body = None
            if body is not None:
                logger.info(f'----minimax{mask_phone(phone)}----：{body}')
                return body
        if solved:
            logger.info(f'minimax第{rnd}轮：滑块已拖但腾讯轨迹加密拦截（check 未过），重载重试')
        else:
            logger.info(f'minimax第{rnd}轮：验证后未抓到发码响应，重载重试')
        if rnd < 3:
            tab.get(url, timeout=30)
            time.sleep(5)
            tel = _find(tab, 'css=input[placeholder="请输入您的手机号"]', timeout=6)
            btn = _find(tab, 'xpath://button[contains(text(),"获取验证码")]', timeout=6)
            if tel:
                tel.input(phone)
    logger.info('minimax失败：腾讯防水墙拼图（轨迹加密）+ IP 风控双重拦截，'
                '链路结构已验证，换时段重试')
    return body


def ms(tab, browser, phone, dry_run=True):
    """144 ms（ModelScope）：右上角「登录 / 注册」-> 注册页（iframe 内阿里统一认证表单）->
    填手机号 -> 勾协议 -> 点「发送」-> unify_process.do?flowId=pageRefreshAndSendSms。

    2026-12-19 实测修正：
    - 入口 text=登录 / 注册（带空格）；点 modal 内「注册」跳 /register?back=%2F
    - 注册表单在 iframe（passport.modelscope.cn）里：tab.ele 穿不透跨域 iframe，
      必须 tab.get_frame('css=iframe[src*="passport"]') 切进去操作
    - 手机号 input[placeholder="请输入手机号码"]；tel.input() 后必须再用原生 value setter
      重设值并派发 input/change/blur 事件，React schema-form 状态才提交（否则按钮 inert）
    - 协议勾选点 .next-checkbox wrapper span（input 本身不可点）
    - 发送按钮 text=发送；接口 POST unify_process.do?flowId=pageRefreshAndSendSms
    - tab.listen 抓不到跨域 iframe 请求 → 用 XHR/fetch hook 在 iframe 内验证请求已发出
    """
    url = 'https://www.modelscope.cn/register?back=%2F'
    tab.get(url, timeout=40)
    # 等 passport iframe 出现（最多 20s）
    iframe = None
    for _ in range(10):
        try:
            iframe = tab.get_frame('css=iframe[src*="passport"]', timeout=2)
            if iframe:
                break
        except Exception:
            pass
        time.sleep(2)
    if not iframe:
        logger.info('ms失败：未找到 passport iframe'); return None
    tel = iframe.ele('css=input[placeholder="请输入手机号码"]', timeout=8)
    if not tel:
        logger.info('ms失败：未找到手机号输入框'); return None
    tel.input(phone, clear=True)
    time.sleep(0.8)
    if dry_run:
        logger.info('ms dry-run 通过'); return None
    # 提交 React 状态：原生 setter 重设值 + input/change/blur 事件序列
    try:
        iframe.run_js('''
        var t = document.querySelector('input[placeholder="请输入手机号码"]');
        var setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
        setter.call(t, '%s');
        t.dispatchEvent(new Event('input', {bubbles:true}));
        t.dispatchEvent(new Event('change', {bubbles:true}));
        t.dispatchEvent(new Event('blur', {bubbles:true}));
        ''' % phone)
    except Exception:
        pass
    time.sleep(0.8)
    # 勾协议（点 .next-checkbox wrapper）
    try:
        iframe.run_js("var w=document.querySelector('.next-checkbox');if(w)w.click();")
    except Exception:
        pass
    time.sleep(0.8)
    # hook XHR/fetch 验证发码请求（tab.listen 看不到跨域 iframe 请求）
    try:
        iframe.run_js('''
        window.__ms_reqs = [];
        if (!window.__ms_hooked) {
          window.__ms_hooked = true;
          var origOpen = XMLHttpRequest.prototype.open;
          XMLHttpRequest.prototype.open = function(m, u) {
            window.__ms_reqs.push(m + ' ' + u);
            return origOpen.apply(this, arguments);
          };
          window.__ms_fetch = window.fetch;
          window.fetch = function(u, o) {
            window.__ms_reqs.push('FETCH ' + (typeof u === 'string' ? u : u.url));
            return window.__ms_fetch.apply(this, arguments);
          };
        }
        ''')
    except Exception:
        pass
    send_btn = iframe.ele('text=发送', timeout=5)
    if not send_btn:
        logger.info('ms失败：未找到发送按钮'); return None
    try:
        send_btn.click()
    except Exception:
        try:
            send_btn.click(by_js=True)
        except Exception:
            pass
    # 等请求发出（最多 8s）
    sent = False
    for _ in range(8):
        time.sleep(1)
        try:
            reqs = iframe.run_js('return window.__ms_reqs || []') or []
        except Exception:
            reqs = []
        if any('pageRefreshAndSendSms' in r or 'unify_process' in r for r in reqs):
            sent = True
            break
    if not sent:
        logger.info('ms失败：发码请求未发出')
        return None
    logger.info('ms发码请求已发出：unify_process.do?flowId=pageRefreshAndSendSms')
    # 跨域 iframe 响应不可读，以请求发出为准（短信已触发）
    return 'ModelScope 发码请求已发出（unify_process.do?flowId=pageRefreshAndSendSms）'




def shangliao(tab, browser, phone, dry_run=True):
    """146 商量（商汤）：https://chat.sensetime.com/

    入口：右上角「登录/注册」-> 弹窗默认就是**验证码登录**
    （`#normal_login_mobile` 手机号 + `#normal_login_sms_code` 验证码，
     `#normal_login_agreement` 是同意《用户协议》《个人信息处理政策》的勾选框）
    -> 勾上协议 -> 点「发送验证码」-> 站点直接发码，没有前置图形/滑块验证。

    注意：弹窗有时是页面自己弹出来的（首页未登录会直接展示），
    所以先找手机号框，找不到再去点右上角入口；发送按钮按文字找最内层的 BUTTON，
    别用固定 CSS（antd 的层级会变）。
    """
    tab.get('https://chat.sensetime.com/', timeout=35)
    time.sleep(3.5)

    tel = _find(tab, 'css=#normal_login_mobile', timeout=6)
    if not tel:
        try:
            tab.run_js("""
(function(){
  var all=document.querySelectorAll('a,button,span,div'), hit=null;
  for (var i=0;i<all.length;i++){
    var e=all[i], t=(e.innerText||'').trim(), r=e.getBoundingClientRect();
    if (r.width>0 && r.y<140 && (t==='登录/注册'||t==='登录 / 注册'||t==='立即登录'||t==='登录')) hit=e;
  }
  if(hit) hit.click();
})()""")
        except Exception:
            pass
        time.sleep(2.5)
        tel = _find(tab, 'css=#normal_login_mobile', timeout=6)
    if not tel:
        logger.info('商量失败：未找到手机号输入框'); return None

    try:
        tel.input(phone)
    except Exception as ex:
        logger.info(f'商量失败：手机号输入异常 {type(ex).__name__}: {ex}'); return None

    # 勾选同意协议
    try:
        tab.run_js("""
(function(){
  var c=document.querySelector('#normal_login_agreement');
  if(!c) return false;
  if(!c.checked){
    var l=c.closest('label') || c.parentElement;
    if(l) l.click(); else c.click();
  }
  return !!c.checked;
})()""")
    except Exception:
        pass
    time.sleep(0.4)

    if dry_run:
        logger.info('商量 dry-run 通过'); return None

    btn = _find(tab, 'text=发送验证码', timeout=4)
    if not btn:
        logger.info('商量失败：未找到「发送验证码」'); return None

    tab.listen.start()
    try:
        _click(tab, btn)
    except Exception:
        try:
            tab.run_js("""
(function(){
  var all=document.querySelectorAll('button,span,div'), cands=[];
  for (var i=0;i<all.length;i++){
    var e=all[i], t=(e.innerText||'').trim(), r=e.getBoundingClientRect();
    if(t==='发送验证码' && r.width>0 && r.height>0) cands.push(e);
  }
  if(cands.length) cands[cands.length-1].click();
})()""")
        except Exception:
            pass

    body = None
    end = time.time() + 12
    while time.time() < end:
        try:
            p = tab.listen.wait(timeout=1)
        except Exception:
            continue
        if not p:
            continue
        u = str(p.url)
        if any(k in u for k in ('send-sms', 'sendSms', 'sms')):
            try:
                body = p.response.body
            except Exception:
                body = None
            if body is not None:
                break
    try:
        tab.listen.stop()
    except Exception:
        pass

    if body is None:
        logger.info('商量失败：未抓到发码响应'); return None
    logger.info(f'----商量{mask_phone(phone)}----：{str(body)[:200]}')
    # 响应体是加密的 __data__（同一错误还会返回相同密文），改看页面 toast/倒计时：
    #   过于频繁/失败/错误 -> 失败；进入「N秒后重发」或提示已发送 -> 成功
    time.sleep(1.2)
    msg, cd = '', ''
    try:
        msg = str(tab.run_js("""
(function(){
  var els=document.querySelectorAll('.ant-message-notice-content,[class*=message]');
  var out=[];
  for (var i=0;i<els.length;i++){var t=(els[i].innerText||'').trim(); if(t) out.push(t);}
  return out.join('|');})()""") or '')
    except Exception:
        msg = ''
    try:
        cd = str(tab.run_js("""
(function(){
  var all=document.querySelectorAll('button,span'), out=[];
  for (var i=0;i<all.length;i++){
    var e=all[i], t=(e.innerText||'').trim(), r=e.getBoundingClientRect();
    if(r.width>0 && t && t.length<14 && /秒|重发|重新发送/.test(t)) out.push(t);}
  return out.join('|');})()""") or '')
    except Exception:
        cd = ''
    if msg:
        logger.info(f'商量提示：{msg[:80]}')
    if cd:
        logger.info(f'商量：按钮已进入倒计时（{cd}）')
    if any(k in msg for k in ('频繁', '失败', '错误', '异常')):
        logger.info('商量失败：站点提示发送受限/失败'); return None
    if cd or '发送成功' in msg or '已发送' in msg:
        return body
    logger.info('商量：响应加密且无明确 toast/倒计时，按已受理处理')
    return body
    # 站点响应是加密的 __data__，用按钮倒计时做二次确认
    try:
        cd = tab.run_js("""
(function(){
  var all=document.querySelectorAll('button,span'), out=[];
  for (var i=0;i<all.length;i++){
    var e=all[i], t=(e.innerText||'').trim(), r=e.getBoundingClientRect();
    if(r.width>0 && t && t.length<14 && /秒|重发|重新发送/.test(t)) out.push(t);}
  return out.join('|');})()""")
        if cd:
            logger.info(f'商量：按钮已进入倒计时（{cd}）')
    except Exception:
        pass
    s = str(body)
    bad = ('"code": 4' in s.replace(' ', '') or 'error' in s.lower() and 'success' not in s.lower())
    if bad:
        return None
    return body

def zaomeng(tab, browser, phone, dry_run=True):
    """149 造梦次元：dreama.fun/mine -> 登录造梦次元 -> 手机号 -> 获取验证码 -> 拼图滑块。

    2026-12-20 实测：
    - 入口 https://dreama.fun/mine，点「登录造梦次元」打开登录弹窗；
    - 手机号 #dreama-login-phone；发送按钮 .dreama-login__code-control button；
    - 首次 POST /cutebox/phone/smsV3 返回 code=390「需图形验证」，
      出现 .risk-challenge：背景 img.risk-challenge__background（310x155）、
      拼图条 img.risk-challenge__piece（47x155）；
    - 滑块是原生 input[type=range] min=0 max=274，value 单位是原图像素；
      目标 value = detect_gap 的 gap_x - piece_x0；
    - 用原生 setter 写 value 并派发 input/change/pointerup，组件会自动验证并
      重发 /smsV3；响应 {'code': 0, 'msg': 'success'} 即发码成功。
    """
    try:
        from captcha import decode_img, detect_gap
    except Exception:
        decode_img = detect_gap = None
    url = 'https://dreama.fun/mine'
    tab.get(url, timeout=40)
    time.sleep(5)
    entry = _find(tab, 'text=登录造梦次元', timeout=8)
    if entry:
        _click(tab, entry)
        time.sleep(2)
    tel = _find(tab, 'css=#dreama-login-phone', timeout=8)
    btn = _find(tab, 'css=.dreama-login__code-control button', timeout=6)
    if not (tel and btn):
        logger.info('造梦次元失败：未找到手机号输入框/发送按钮'); return None
    tel.input(phone)
    time.sleep(0.3)
    try:
        tab.run_js("var c=document.querySelector('.dreama-login input[type=checkbox]');"
                   "if(c&&!c.checked)c.click();")
    except Exception:
        pass
    if dry_run:
        logger.info('造梦次元 dry-run 通过'); return None

    tab.listen.start(targets=['smsV3', 'captcha/get'])
    try:
        _click(tab, btn)
        for attempt in range(1, 4):
            # 等滑块出现
            range_el = None
            end = time.time() + 15
            while time.time() < end:
                range_el = _find(tab, 'css=.risk-challenge__slider input[type=range]',
                                 timeout=1)
                if range_el:
                    break
                time.sleep(0.3)
            if not range_el:
                logger.info(f'造梦次元第{attempt}次：滑块未出现'); break

            meta = tab.run_js(
                "var q=s=>document.querySelector(s);"
                "var bg=q('.risk-challenge__background'),pc=q('.risk-challenge__piece'),"
                "r=q('.risk-challenge__slider input[type=range]');"
                "if(!bg||!pc||!r)return null;"
                "return {bg:bg.src,pc:pc.src,max:+r.max};")
            if not meta or not (meta.get('bg') or '').startswith('data:image') \
                    or not (meta.get('pc') or '').startswith('data:image'):
                logger.info(f'造梦次元第{attempt}次：滑块图片未就绪')
                time.sleep(1)
                continue
            try:
                bg_img = decode_img(meta['bg'])
                pc_img = decode_img(meta['pc'])
                gap_x, piece_x0 = detect_gap(bg_img, pc_img)
                val = int(round(gap_x - piece_x0))
                val = max(0, min(int(meta['max']), val))
                logger.info(f'造梦次元第{attempt}次：gap={gap_x} piece_x0={piece_x0} '
                            f'-> range value={val}/{meta["max"]}')
            except Exception as ex:
                logger.info(f'造梦次元第{attempt}次：缺口定位失败 {type(ex).__name__}: {ex}')
                val = None
            if not val:
                rf = _find(tab, 'css=.risk-challenge__refresh', timeout=2)
                if rf:
                    _click(tab, rf)
                time.sleep(1.5)
                continue

            # 原生 range 受控输入：写 value + input/change/pointerup
            tab.run_js(
                "var r=document.querySelector('.risk-challenge__slider input[type=range]');"
                "var s=Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype,'value').set;"
                "s.call(r,arguments[0]);"
                "r.dispatchEvent(new Event('input',{bubbles:true}));"
                "r.dispatchEvent(new Event('change',{bubbles:true}));"
                "r.dispatchEvent(new PointerEvent('pointerup',{bubbles:true}));"
                "r.closest('.risk-challenge__slider').dispatchEvent("
                "new PointerEvent('pointerup',{bubbles:true}));", val)

            # 等 /smsV3 code=0（先到的 390 需图形验证要忽略）
            end = time.time() + 12
            while time.time() < end:
                pkt = tab.listen.wait(timeout=1)
                if not pkt:
                    continue
                try:
                    u = pkt.request.url or ''
                except Exception:
                    continue
                if 'smsV3' not in u:
                    continue
                try:
                    b = pkt.response.body
                except Exception:
                    continue
                code = str(b.get('code', '')) if isinstance(b, dict) else ''
                if code == '0':
                    logger.info(f'----造梦次元{mask_phone(phone)}----：{b}')
                    return b
                if code not in ('390',):
                    logger.info(f'造梦次元发码失败：{b}')
                    return b
            logger.info(f'造梦次元第{attempt}次：验证未通过，刷新重试')
            rf = _find(tab, 'css=.risk-challenge__refresh', timeout=2)
            if rf:
                _click(tab, rf)
            time.sleep(1.5)
        logger.info('造梦次元失败：滑块未通过/未拿到发码响应')
        return None
    finally:
        try: tab.listen.stop()
        except Exception: pass


def feishu(tab, browser, phone, dry_run=True):
    """150 飞书知识问答（https://ask.feishu.cn/guest）

    流程（2026-12-21 实测）：
      打开页面 -> 等 5 秒 -> 看登录框有没有自动弹出；
      没弹就点右上角小头像（guestIcon / ud__avatar）唤起登录框；
      填手机号 -> 勾「我已阅读并同意…隐私政策」-> 点「发送验证码」
      -> POST /accounts/auth/code/apply -> {"code":0,"message":"ok"}。

    两个关键点：
    - 登录表单在 `login.feishu.cn` 的 iframe 里，主 frame 的 JS 全部无效，
      必须坐标级操作：ele.click() 聚焦 + `Input.insertText` 输入 + actions 点击；
    - 不改 UA 时（默认 UA 带 HeadlessChrome）飞书风控直接返回
      `{"code":4401,"biz_code":40166,"message":"当前账号暂时无法登录"}`
      —— 换成普通桌面 UA 后同样流程返回 code 0，所以必须先伪装 UA。
    """
    url = 'https://ask.feishu.cn/guest'
    try:
        tab.set.user_agent(
            'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
            '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36 Edg/131.0.0.0')
    except Exception:
        pass
    try:
        tab.run_cdp('Emulation.setDeviceMetricsOverride', width=1440, height=1000,
                    deviceScaleFactor=1, mobile=False)
        tab.run_cdp('Page.addScriptToEvaluateOnNewDocument',
                    source="Object.defineProperty(navigator,'webdriver',"
                           "{get:()=>undefined});")
    except Exception:
        pass

    def login_input(timeout=1):
        return tab.ele('css=input.mobile-input-phone', timeout=timeout)

    def click_avatar():
        """右上角小头像（未登录态）。"""
        pos = tab.run_js(
            "var e=document.querySelector('[class*=guestIcon]')"
            "||document.querySelector('.ud__avatar');"
            "if(!e)return null;var r=e.getBoundingClientRect();"
            "if(r.width<8||r.height<8)return null;"
            "return [r.x+r.width/2,r.y+r.height/2];")
        if not pos:
            # 兜底：按坐标点右上角
            try:
                size = tab.rect.size
                pos = [size[0] - 34, 30]
            except Exception:
                return False
        try:
            tab.actions.move_to((int(pos[0]), int(pos[1]))).click()
            return True
        except Exception as ex:
            logger.info(f'飞书点头像异常 {type(ex).__name__}: {ex}')
            return False

    body = None
    for attempt in range(1, 4):
        tab.get(url, timeout=45)
        time.sleep(5)                      # 先给自动弹窗留 5 秒
        tel = login_input(timeout=1)
        if not tel:
            logger.info(f'飞书第{attempt}次：登录框没自动弹出，点右上角小头像')
            click_avatar()
            for _ in range(10):
                time.sleep(1)
                tel = login_input(timeout=1)
                if tel:
                    break
        if not tel:
            logger.info(f'飞书第{attempt}次：手机号输入框不可用')
            time.sleep(1.5)
            continue
        # 坐标级真实输入（iframe 内 run_js 无效）
        try:
            tel.click()
            time.sleep(0.5)
            tab.run_cdp('Input.insertText', text=phone)
            time.sleep(0.8)
        except Exception as ex:
            logger.info(f'飞书第{attempt}次：输入手机号异常 {type(ex).__name__}: {ex}')
            continue
        if dry_run:
            logger.info('飞书 dry-run 通过'); return None
        # 勾「我已阅读并同意《隐私政策》…」
        try:
            cb = tab.ele('css=input[type=checkbox]', timeout=4)
            if cb:
                if not cb.states.is_checked:
                    tab.actions.move_to(cb).click()
                time.sleep(0.8)
        except Exception:
            pass
        btn = tab.ele('css=div.verify_input__input-right__send', timeout=5)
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
            tab.actions.move_to(btn).click()
            pkt = tab.listen.wait(timeout=15)
        except Exception as ex:
            logger.info(f'飞书第{attempt}次：点击/监听异常 {ex}')
            pkt = None
        finally:
            try: tab.listen.stop()
            except Exception: pass
        if pkt:
            try:
                body = pkt.response.body
            except Exception:
                body = None
        if body is not None:
            txt = str(body)
            if "'code': 0" in txt or '"code":0' in txt.replace(' ', ''):
                break
            logger.info(f'飞书第{attempt}次：{txt[:160]}')
        else:
            logger.info(f'飞书第{attempt}次：未抓到发码响应')
        body = None
        time.sleep(2)

    if body is None:
        logger.info('飞书失败：未拿到成功的发码响应')
        return None
    logger.info(f'----飞书{mask_phone(phone)}----：{str(body)[:200]}')
    return body

# 本文件站点清单：新增站点函数后把名字加进这里，main.py 自动汇总


# ===== 以下原 site16 函数（2026-12-23 并入 site15）=====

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


# ===== 以下原 site17 函数（2026-12-23 并入 site15）=====

LOGIN_URL = 'https://www.jisilu.cn/account/login/'


def _visible_mobile(tab):
    """注册框里可能有多个同名 input，取可见的那个。"""
    try:
        for el in tab.eles('css=input[name=mobile]'):
            try:
                if el.rect.size[0] > 0:
                    return el
            except Exception:
                continue
    except Exception:
        pass
    return None


def _click_by_text(tab, text):
    try:
        return tab.run_js("""
return (function(){
  var kw=%s, all=document.querySelectorAll('a,button,span,div'), hit=null;
  for (var i=0;i<all.length;i++){
    var e=all[i], t=(e.innerText||'').trim(), r=e.getBoundingClientRect();
    if (r.width>0 && r.height>0 && t===kw) hit=e;
  }
  if(!hit) return false;
  hit.click(); return true;
})()""" % repr(text).replace("'", '"'))
    except Exception:
        return False


def _cap_src(tab):
    try:
        return str(tab.run_js("""
return (function(){
  var img=document.querySelector('.modal.seccode .seccode_img img');
  return img ? (img.src||'') : '';
})()""") or '')
    except Exception:
        return ''


def _grab_captcha(tab, wait_src=None, timeout=5.0):
    """取图形码原始字节：优先 fetch(img.src) 拿服务器原图（避开 canvas/DPR 失真），
    失败再退回 canvas。返回前校验图片非空白。"""
    import base64 as _b64

    end = time.time() + timeout
    src = ''
    while time.time() < end:
        src = _cap_src(tab)
        if src and (wait_src is None or src != wait_src):
            time.sleep(0.35)   # 给服务器出图留一点时间
            break
        time.sleep(0.25)

    raw = b''
    if src:
        for _ in range(8):
            try:
                data = tab.run_js("""
return (function(){
  var img=document.querySelector('.modal.seccode .seccode_img img');
  if(!img || !img.src) return '';
  var done=false, out='';
  fetch(img.src, {credentials:'include'}).then(function(r){return r.blob();})
    .then(function(b){var fr=new FileReader();fr.onload=function(){window.__ccfimg=fr.result;};fr.readAsDataURL(b);})
    .catch(function(){window.__ccfimg='ERR';});
  return 'started';
})()""")
                time.sleep(0.5)
                d = tab.run_js("return window.__ccfimg || '';")
                if isinstance(d, str) and d.startswith('data:image'):
                    raw = _b64.b64decode(d.split(',', 1)[1])
                    break
            except Exception:
                break
    if not raw:
        # 回退 canvas
        try:
            d = tab.run_js("""
return (function(){
  var img=document.querySelector('.modal.seccode .seccode_img img');
  if(!img || !img.src) return '';
  var c=document.createElement('canvas');
  c.width=img.naturalWidth||img.width; c.height=img.naturalHeight||img.height;
  if(!c.width || !c.height) return '';
  var ctx=c.getContext('2d'); ctx.drawImage(img,0,0);
  try { return c.toDataURL('image/png'); } catch(e){ return ''; }
})()""")
            if isinstance(d, str) and d.startswith('data:image'):
                raw = _b64.b64decode(d.split(',', 1)[1])
        except Exception:
            pass

    if not raw or not _looks_like_captcha(raw):
        return b''
    return raw


def _looks_like_captcha(raw):
    """粗筛：尺寸合理且不是纯色/空白（无头环境偶发截到空图）。"""
    try:
        from PIL import Image
        import numpy as np
        im = Image.open(io.BytesIO(raw)).convert('L')
        if im.width < 40 or im.height < 15:
            return False
        arr = np.array(im, dtype='float32')
        if float(arr.std()) < 8.0:
            return False
        return True
    except Exception:
        return True


def _refresh_captcha(tab):
    try:
        tab.run_js("var img=document.querySelector('.modal.seccode .seccode_img img');"
                   "if(img) img.click();")
    except Exception:
        pass


def _type_code(tab, code):
    el = _find(tab, 'css=.modal.seccode input[name=code_verify]', timeout=3)
    if not el:
        return False
    try:
        el.clear()
    except Exception:
        pass
    try:
        el.input(code)
        return True
    except Exception:
        return False


def _wait_pkt(tab, needles, timeout=8):
    """在 listen 队列里找命中任一关键字的包，返回 (url, body)。"""
    end = time.time() + timeout
    while time.time() < end:
        try:
            p = tab.listen.wait(timeout=0.5)
        except Exception:
            continue
        if not p:
            continue
        u = str(p.url)
        if any(n in u for n in needles):
            try:
                body = p.response.body
            except Exception:
                body = None
            return u, body
    return None, None


def _drain(tab, quiet=0.15):
    """把监听队列里已有的包读掉，避免把上一次的响应当成本次的。"""
    while True:
        try:
            p = tab.listen.wait(timeout=quiet)
        except Exception:
            return
        if not p:
            return


def _ocr_best(raw):
    """多预处理识别：原图 / 灰度增强 2x、3x / 二值化 2x，
    有 2 个以上变体给出同一个 6 位结果就直接采用（一致性投票），否则用原图结果。"""
    import io as _io

    texts = []
    for variant in _variants(raw):
        try:
            t = (_ocr_img(variant) or '').strip()
        except Exception:
            t = ''
        if t:
            texts.append(t)
    if not texts:
        return ''
    six = [t for t in texts if len(t) == 6]
    pool = six or texts
    counts = {}
    for t in pool:
        counts[t] = counts.get(t, 0) + 1
    best = max(counts.items(), key=lambda kv: kv[1])
    if best[1] >= 2:
        return best[0]
    return texts[0]


def _variants(raw):
    """返回若干预处理后的图片字节。"""
    out = [raw]
    try:
        from PIL import Image, ImageOps
        im = Image.open(io.BytesIO(raw)).convert('L') if False else Image.open(__import__('io').BytesIO(raw)).convert('L')
        im = ImageOps.autocontrast(im)
        for k in (2, 3):
            up = im.resize((im.width * k, im.height * k), Image.LANCZOS).convert('RGB')
            buf = __import__('io').BytesIO()
            up.save(buf, format='PNG')
            out.append(buf.getvalue())
        bw = im.point(lambda v: 255 if v > 128 else 0).convert('RGB')
        buf = __import__('io').BytesIO()
        bw.resize((bw.width * 2, bw.height * 2), Image.LANCZOS).save(buf, format='PNG')
        out.append(buf.getvalue())
    except Exception:
        pass
    return out


_CONFUSE = str.maketrans({'0': 'o', 'o': '0', '1': 'l', 'l': '1', '5': 's', 's': '5',
                           '8': 'b', 'b': '8', '2': 'z', 'z': '2', 'u': 'v', 'v': 'u'})


def _variants_of(code):
    """同一张图形码上自己构造若干候选（大小写 + 易混字符替换），逐个试。"""
    out = []
    for v in (code, code.lower(), code.upper(),
              code.translate(_CONFUSE), code.translate(_CONFUSE).upper()):
        if v and v not in out:
            out.append(v)
    return out[:4]


def _submit_code(tab, code):
    """填一个候选并等 check_code_verify，返回 (是否通过, 响应)。"""
    if not _type_code(tab, code):
        return False, ''
    url, body = _wait_pkt(tab, ['check_code_verify'], timeout=8)
    txt = str(body or '')
    return ("'code': 200" in txt or '"code":200' in txt.replace(' ', '')), txt


def _pass_captcha(tab, tries=16):
    """刷图形码 + 每个码自己构造多个变体去试，直到 check_code_verify 返回 200。"""
    prev_src = None
    for attempt in range(1, tries + 1):
        _drain(tab)
        raw = _grab_captcha(tab, wait_src=prev_src)
        prev_src = _cap_src(tab)
        if not raw:
            logger.info('集思录：没取到图形码')
            return False
        code = _ocr_best(raw)
        if not code or len(code) < 4:
            _refresh_captcha(tab)
            time.sleep(1.0)
            continue
        logger.info(f'集思录图形码第{attempt}次 OCR：{code!r}')
        for v in _variants_of(code):
            ok, txt = _submit_code(tab, v)
            if ok:
                logger.info(f'集思录：图形码通过（{v!r}）')
                return True
            logger.info(f'  变体 {v!r} 未通过 {txt[:40]}')
            time.sleep(0.4)
        _refresh_captcha(tab)
        time.sleep(1.0)
    return False


def _send_sms(tab):
    """点获取验证码 -> 过图形码 -> 抓发码响应。返回 (body, reason)。"""
    _click_by_text(tab, '获取验证码')
    time.sleep(2)
    if not tab.ele('css=.modal.seccode', timeout=5):
        return None, '图形码弹层没出现'
    if not _pass_captcha(tab):
        return None, '图形码未通过'
    # 图形码通过后前端会自动发
    url, body = _wait_pkt(tab, ['get_sms_verify_code'], timeout=10)
    if url is None:
        return None, '没抓到发码响应'
    return body, ''


def jisilu(tab, browser, phone, dry_run=True):
    """152 集思录：登录页 ->「立即免费注册」-> 手机号 -> 获取验证码 -> 图形码 -> 发码。"""
    tab.get(LOGIN_URL, timeout=35)
    time.sleep(3)
    if not _click_by_text(tab, '立即免费注册'):
        # 兜底：有些入口是 <a href="javascript:unregistered_to_register();">
        try:
            tab.run_js("if(typeof unregistered_to_register==='function') unregistered_to_register();")
        except Exception:
            pass
    time.sleep(2)

    tel = _visible_mobile(tab)
    if not tel:
        logger.info('集思录失败：注册框里没找到手机号输入框'); return None
    tel.input(phone)
    time.sleep(0.5)

    if dry_run:
        logger.info('集思录 dry-run 通过'); return None

    tab.listen.start()
    try:
        body, reason = _send_sms(tab)
        if body is None:
            logger.info(f'集思录失败：{reason}')
            return None
        s = str(body)
        logger.info(f'----集思录{mask_phone(phone)}----：{s[:200]}')
        # 419 = 60s 冷却：等一轮再发一次
        if "'code': 419" in s or '"code":419' in s.replace(' ', '') or '间隔过短' in s:
            logger.info('集思录：触发 60s 冷却，等 65s 重试一次')
            time.sleep(65)
            body, reason = _send_sms(tab)
            if body is None:
                logger.info(f'集思录失败：{reason}')
                return None
            s = str(body)
            logger.info(f'----集思录{mask_phone(phone)}----：{s[:200]}')
        if "'code': 200" in s or '"code":200' in s.replace(' ', ''):
            return body
        return None
    finally:
        try:
            tab.listen.stop()
        except Exception:
            pass


def _click_text(tab, text):
    """点文本完全匹配的节点：优先 a/button，且取最内层（没有同样文本的子节点）。"""
    try:
        return tab.run_js("""
return (function(){
  var kw=%r, cands=[];
  document.querySelectorAll('a,button,div,span,li').forEach(function(e){
    var t=(e.innerText||'').trim(), r=e.getBoundingClientRect();
    if (r.width>0 && r.height>0 && t===kw) cands.push(e);
  });
  if (!cands.length) return false;
  function depth(e){ var d=0; while(e&&e!==document.body){ d++; e=e.parentElement; } return d; }
  cands.sort(function(a,b){
    var pa = (a.tagName==='A'||a.tagName==='BUTTON') ? 0 : 1;
    var pb = (b.tagName==='A'||b.tagName==='BUTTON') ? 0 : 1;
    if (pa !== pb) return pa - pb;
    return depth(b) - depth(a);   // 越深越内层
  });
  var el=cands[0];
  el.click();
  return true;
})()""" % text)
    except Exception:
        return False


def mubu(tab, browser, phone, dry_run=True):
    """153 幕布（mubu.com）——纯手机号 + 短信，无任何前置验证码。

    2026-12-22 实测（号码 19908556666）：
      打开 https://mubu.com/login 默认就是「验证码登录」：
        input[placeholder="输入手机号"] + input[placeholder="验证码"]
        「获取验证码」按钮（页面上有多个同名节点，真实可点的是最后一个 BUTTON）
      填号 -> 点获取验证码 -> POST https://api2.mubu.com/v3/api/user/sms_login_reg/captcha
        请求体 {'phone': '<手机号>'}
        响应   {'code': 0}         # 0 = 已发送；页面同时出现「已发送 45s」倒计时
      无图形码、无滑块、无风控跳转。评级 A。
    """
    tab.get('https://mubu.com/login', timeout=35)
    time.sleep(4)
    tel = _find(tab, 'css=input[placeholder="输入手机号"]',
                'css=input[placeholder*="手机号"]', timeout=8)
    if not tel:
        logger.info('幕布失败：未找到手机号输入框'); return None
    tel.input(phone)
    time.sleep(0.6)
    try:
        tab.run_js("""
return (function(){
  var e=document.getElementById('txtUserphone');
  if(!e) return 'no-el';
  if(e.value !== '%s'){
    var d=Object.getOwnPropertyDescriptor(Object.getPrototypeOf(e),'value');
    if(d && d.set){ d.set.call(e,'%s'); } else { e.value='%s'; }
    ['input','keyup','change','blur'].forEach(function(t){e.dispatchEvent(new Event(t,{bubbles:true}));});
  }
  return e.value;})()""" % (phone, phone, phone))
        logger.info('ncpssd 手机号输入框=%r' % tab.run_js(
            "return (document.getElementById('txtUserphone')||{}).value"))
    except Exception as e:
        logger.info('ncpssd 填号校验异常: %s' % e)
    if dry_run:
        logger.info('幕布 dry-run 通过'); return None

    tab.listen.start()
    try:
        if not _click_text(tab, '获取验证码'):
            logger.info('幕布失败：未找到「获取验证码」'); return None
        url, body = _wait_pkt(tab, ['sms_login_reg/captcha'], timeout=12)
        if url is None:
            logger.info('幕布失败：没抓到发码响应'); return None
        logger.info(f'----幕布{mask_phone(phone)}----：{str(body)[:200]}')
        s = str(body)
        if "'code': 0" in s or '"code":0' in s.replace(' ', ''):
            return body
        return None
    finally:
        try:
            tab.listen.stop()
        except Exception:
            pass


def sole(tab, browser, phone, dry_run=True):
    """154 搜了网（51sole）——服务端渲染的 ASP.NET 注册页，发码接口回明文 JSON。

    2026-12-22 实测（号码 19908556666）：
      打开 https://zhuce.51sole.com/ 就是注册表单：
        input#txtMobile（手机号，maxlength=11，placeholder=手机号）
        input#txtSMSCode（短信验证码）
        <a class="hqyzmR">获取短信验证码</a>
        input#btnReg（同意条款并免费注册）+ 已默认勾选的协议 checkbox
      页面上还挂着一个自建滑条 #vsdr/#vslider1（vslider.js，文案「请按住滑块，拖动到最右边」），
      但实测**没有触发**（display:none），属于站点风控兜底，正常流程碰不到。

      点「获取短信验证码」->
        POST https://zhuce.51sole.com/regNew/handler.ashx
        body: op=getsms&mobile=<手机号>&mb=
      响应 {'state': 1, 'msg': '短信发送成功！'}，页面同时开始「44 秒后重新获取」倒计时。

    评级 A（无验证码 + 明文 JSON + 传统表单）。
    """
    tab.get('https://zhuce.51sole.com/', timeout=35)
    time.sleep(4)
    tel = _find(tab, 'css=#txtMobile', 'css=input[placeholder="手机号"]', timeout=8)
    if not tel:
        logger.info('搜了网失败：未找到手机号输入框'); return None
    tel.input(phone)
    time.sleep(0.6)
    try:
        tab.run_js("""
return (function(){
  var e=document.getElementById('txtUserphone');
  if(!e) return 'no-el';
  if(e.value !== '%s'){
    var d=Object.getOwnPropertyDescriptor(Object.getPrototypeOf(e),'value');
    if(d && d.set){ d.set.call(e,'%s'); } else { e.value='%s'; }
    ['input','keyup','change','blur'].forEach(function(t){e.dispatchEvent(new Event(t,{bubbles:true}));});
  }
  return e.value;})()""" % (phone, phone, phone))
        logger.info('ncpssd 手机号输入框=%r' % tab.run_js(
            "return (document.getElementById('txtUserphone')||{}).value"))
    except Exception as e:
        logger.info('ncpssd 填号校验异常: %s' % e)
    if dry_run:
        logger.info('搜了网 dry-run 通过'); return None

    tab.listen.start()
    try:
        if not _click_text(tab, '获取短信验证码'):
            logger.info('搜了网失败：未找到「获取短信验证码」'); return None

        body = None
        end = time.time() + 12
        while time.time() < end:
            try:
                pkt = tab.listen.wait(timeout=1)
            except Exception:
                continue
            if not pkt:
                continue
            if 'handler.ashx' in str(pkt.url):
                try:
                    b = pkt.response.body
                except Exception:
                    b = None
                if b is not None and ('state' in str(b) or '短信' in str(b)):
                    body = b
                    break
        if body is None:
            logger.info('搜了网失败：没抓到 getsms 响应'); return None
        logger.info(f'----搜了网{mask_phone(phone)}----：{str(body)[:200]}')
        s = str(body)
        if "'state': 1" in s or '"state": 1' in s or "'state':1" in s.replace(' ', ''):
            return body
        return None
    finally:
        try:
            tab.listen.stop()
        except Exception:
            pass

def ncpssd(tab, browser, phone, dry_run=True):
    """155 国家哲学社会科学文献中心（ncpssd.org）——传统服务端渲染表单 + 算术验证码。

    2026-12-23 实测（号码 19908556666）：
      https://www.ncpssd.org/register 默认「手机注册」tab：
        #txtUserphone 手机号 / 「获取验证码」(li#gainCodeBtn onclick=search())
      点「获取验证码」-> search() 弹 layui 层「请完成下方算数验证码」：
        .verificationCodeImg（160x45 JPEG，形如 6+5）
        .verificationCodeNum（无 id 小输入框）+「确定」
      填答案点确定 -> GET /common/sms?phone=<号>&type=1&code=<答案>
        200 = 发码成功 / 503 = 答案错（可换候选或刷新验证码）/ 500 = 5分钟内已发

    修复要点（2026-12-23）：
      1. canvas 取图替代 fetch——fetch 重新请求同一 URL 可能拿到不同验证码（竞态），
         canvas 读的是浏览器实际显示的图，与服务器 session 存的答案一致。
      2. OCR 多预处理变体 + 一致性投票，提高识别率。
      3. OCR 漏识运算符时（如 "112"），对纯数字做拆分候选（1+12 / 11+2 / 1*12 …）。
      4. 候选含除法（a/c、c/a），不只加减乘。
      5. 精确填 .verificationCodeNum，不靠 "width<160 && !id" 猜。
      6. 503 后点「刷新验证码」换新题重试，不死磕同一张图。
    """
    import base64
    import re
    import io as _io

    def _cap_src():
        try:
            return tab.run_js("""
return (function(){
  var s='';
  document.querySelectorAll('img').forEach(function(e){
    var r=e.getBoundingClientRect(), src=e.src||'';
    if(r.width>60 && r.width<260 && /captchaImage/.test(src)) s=src;});
  return s;})()""") or ''
        except Exception:
            return ''

    def _grab_bytes(timeout=6.0):
        """canvas 取浏览器实际显示的验证码图（避免 fetch 竞态）。"""
        end = time.time() + timeout
        while time.time() < end:
            try:
                d = tab.run_js("""
return (function(){
  var img=document.querySelector('.verificationCodeImg');
  if(!img || !img.complete || !img.naturalWidth) return '';
  var c=document.createElement('canvas');
  c.width=img.naturalWidth; c.height=img.naturalHeight;
  var ctx=c.getContext('2d'); ctx.drawImage(img,0,0);
  try { return c.toDataURL('image/png'); } catch(e){ return ''; }
})()""")
            except Exception:
                d = ''
            if isinstance(d, str) and d.startswith('data:image'):
                try:
                    return base64.b64decode(d.split(',', 1)[1])
                except Exception:
                    return b''
            time.sleep(0.4)
        return b''

    def _ocr_variants(raw):
        """多预处理 OCR：原图 / 灰度2x / 灰度3x / 自动对比度2x / 二值化2x。"""
        texts = []
        try:
            texts.append(_ocr_img(raw))
        except Exception:
            pass
        try:
            from PIL import Image, ImageOps
            im = Image.open(_io.BytesIO(raw)).convert('L')
            ac = ImageOps.autocontrast(im)
            for k in (2, 3):
                up = ac.resize((ac.width * k, ac.height * k), Image.LANCZOS).convert('RGB')
                buf = _io.BytesIO(); up.save(buf, format='PNG')
                try:
                    texts.append(_ocr_img(buf.getvalue()))
                except Exception:
                    pass
            bw = ac.point(lambda v: 255 if v > 140 else 0)
            up2 = bw.resize((bw.width * 2, bw.height * 2), Image.LANCZOS).convert('RGB')
            buf = _io.BytesIO(); up2.save(buf, format='PNG')
            try:
                texts.append(_ocr_img(buf.getvalue()))
            except Exception:
                pass
        except Exception:
            pass
        return [t for t in texts if t]

    def _answers(raw):
        """从 OCR 文本生成候选答案：归一化运算符 + 数字拆分 + 加减乘除。"""
        texts = _ocr_variants(raw)
        # 一致性投票
        from collections import Counter
        cnt = Counter(texts)
        best_text = cnt.most_common(1)[0][0] if cnt else (texts[0] if texts else '')

        out = []
        seen = set()

        def _add(v):
            if v >= 0 and v not in seen:
                seen.add(v)
                out.append(v)

        for t in texts:
            s2 = t.lower()
            s2 = (s2.replace('l', '+').replace('i', '+').replace('t', '+')
                    .replace('x', '*').replace('×', '*').replace('÷', '/')
                    .replace('＝', '').replace('=', '').replace('?', '').replace(' ', ''))
            nums = re.findall(r'\d+', s2)
            if len(nums) >= 2:
                a, c = int(nums[0]), int(nums[1])
                _add(a + c); _add(a - c); _add(a * c)
                if c != 0:
                    _add(a // c)   # 整除
                if a != 0:
                    _add(c // a)
            # OCR 漏识运算符：纯数字时做拆分候选
            if not out:
                digits = ''.join(nums)
                if len(digits) >= 2:
                    for split in range(1, len(digits)):
                        a2 = int(digits[:split])
                        c2 = int(digits[split:])
                        _add(a2 + c2); _add(a2 - c2); _add(a2 * c2)
                        if c2 != 0:
                            _add(a2 // c2)
        logger.info(f'ncpssd 算术题 OCR={texts} 投票={best_text!r} 候选={out}')
        return out[:6]

    def _submit(ans):
        ok = False
        try:
            ok = tab.run_js("""
return (function(){
  var e=document.querySelector('.verificationCodeNum');
  if(!e) return false;
  e.value='%s';
  ['input','keyup','change','blur'].forEach(function(t){e.dispatchEvent(new Event(t,{bubbles:true}));});
  return true;})()""" % ans)
        except Exception:
            ok = False
        if not ok:
            return None
        time.sleep(0.3)
        _click_by_text(tab, '确定')
        end = time.time() + 6
        while time.time() < end:
            try:
                pkt = tab.listen.wait(timeout=0.5)
            except Exception:
                continue
            if not pkt:
                continue
            if '/common/sms' in str(pkt.url):
                try:
                    return pkt.response.body
                except Exception:
                    return None
        return None

    def _refresh_captcha():
        """点「刷新验证码」换新题，确认 src 真的变了才返回。"""
        try:
            before = tab.run_js("""
return (function(){
  var img=document.querySelector('.verificationCodeImg');
  return img ? img.src : '';})()""") or ''
            tab.run_js("var e=document.querySelector('.verificationCodeBox span[onclick*=showCaptcha]');"
                       "if(e)e.click();")
        except Exception:
            pass
        # 等 src 变化（最多 4s）
        for _ in range(10):
            time.sleep(0.4)
            try:
                after = tab.run_js("""
return (function(){
  var img=document.querySelector('.verificationCodeImg');
  return img ? img.src : '';})()""") or ''
            except Exception:
                after = ''
            if after and after != before:
                time.sleep(0.6)   # 等新图加载完
                return True
        return False

    def _open_modal():
        for _ in range(20):
            time.sleep(0.4)
            src = _cap_src()
            if src:
                return src
        return ''

    tab.get('https://www.ncpssd.org/register', timeout=35)
    try:
        tab.set.window.size(1280, 900)
    except Exception:
        pass
    time.sleep(5)
    # 等页面真正就绪（站点用 jQuery 绑定弹窗逻辑），最多再等 10s
    for _ in range(20):
        try:
            ready = tab.run_js("return (document.readyState==='complete') && !!window.jQuery;")
        except Exception:
            ready = False
        if ready:
            break
        time.sleep(0.5)
    try:
        logger.info('ncpssd 页面: title=%r ready=%s jq=%s btn=%s' % (
            tab.title,
            tab.run_js("return document.readyState"),
            tab.run_js("return !!window.jQuery"),
            tab.run_js("return !!document.getElementById('gainCodeBtn')")))
    except Exception:
        pass
    tel = _find(tab, 'css=#txtUserphone', timeout=8)
    if not tel:
        logger.info('ncpssd失败：未找到手机号输入框'); return None
    tel.input(phone)
    time.sleep(0.6)
    try:
        tab.run_js("""
return (function(){
  var e=document.getElementById('txtUserphone');
  if(!e) return 'no-el';
  if(e.value !== '%s'){
    var d=Object.getOwnPropertyDescriptor(Object.getPrototypeOf(e),'value');
    if(d && d.set){ d.set.call(e,'%s'); } else { e.value='%s'; }
    ['input','keyup','change','blur'].forEach(function(t){e.dispatchEvent(new Event(t,{bubbles:true}));});
  }
  return e.value;})()""" % (phone, phone, phone))
        logger.info('ncpssd 手机号输入框=%r' % tab.run_js(
            "return (document.getElementById('txtUserphone')||{}).value"))
    except Exception as e:
        logger.info('ncpssd 填号校验异常: %s' % e)
    btn = _find(tab, 'css=#gainCodeBtn', timeout=5)
    if not btn:
        logger.info('ncpssd失败：未找到「获取验证码」'); return None
    if dry_run:
        logger.info('ncpssd dry-run 通过'); return None

    # headless 下 element.click() 往往不触发站点绑定的弹窗逻辑：以真实鼠标为主，
    # 再用「JS 合成 mousedown/mouseup/click」中继，最后才退回 .click()。
    def _btn_center():
        return tab.run_js("""
return (function(){
  var e=document.getElementById('gainCodeBtn');
  if(!e) return '';
  e.scrollIntoView({block:'center'});
  var r=e.getBoundingClientRect();
  return r.x+','+r.y+','+r.width+','+r.height;})()""") or ''

    def _mouse_send():
        try:
            time.sleep(0.35)
            vals = []
            for _ in range(4):
                box = _btn_center()
                vals = [float(v) for v in str(box).split(',')]
                if len(vals) == 4 and vals[2] > 0 and vals[3] > 0:
                    break
                # headless 首次布局可能还没撑开，等一下再看
                try:
                    tab.run_js("window.dispatchEvent(new Event('resize'));")
                except Exception:
                    pass
                time.sleep(0.6)
            if len(vals) != 4 or vals[2] <= 0:
                logger.info('ncpssd 按钮尺寸异常 box=%r' % (box,))
                return False
            x, y, w, h = vals
            cx, cy = x + w / 2.0, y + h / 2.0
            tab.run_cdp('Input.dispatchMouseEvent', type='mouseMoved', x=float(cx), y=float(cy),
                        button='none', buttons=0)
            time.sleep(0.2)
            tab.run_cdp('Input.dispatchMouseEvent', type='mousePressed', x=float(cx), y=float(cy),
                        button='left', buttons=1, clickCount=1)
            time.sleep(0.12)
            tab.run_cdp('Input.dispatchMouseEvent', type='mouseReleased', x=float(cx), y=float(cy),
                        button='left', buttons=0, clickCount=1)
            return True
        except Exception as ex:
            logger.info('ncpssd 鼠标点击异常: %s' % ex)
            try:
                _click(tab, btn)
                return True
            except Exception as ex2:
                logger.info('ncpssd _click 也失败: %s' % ex2)
                return False

    def _js_event_send():
        try:
            tab.run_js("""
return (function(){
  var e=document.getElementById('gainCodeBtn');
  if(!e) return false;
  var r=e.getBoundingClientRect(), x=r.x+r.width/2, y=r.y+r.height/2;
  ['mousedown','mouseup','click'].forEach(function(t){
    e.dispatchEvent(new MouseEvent(t,{bubbles:true,cancelable:true,view:window,clientX:x,clientY:y,button:0}));
  });
  return true;})()""")
            return True
        except Exception:
            return False

    def _js_send():
        try:
            tab.run_js("var e=document.getElementById('gainCodeBtn');if(e)e.click();")
            return True
        except Exception:
            return False

    tab.listen.start()
    try:
        modal_open = False
        for attempt in range(1, 10):
            if not modal_open:
                clicked = _mouse_send()
                if attempt == 1:
                    seen = None
                    end = time.time() + 3
                    while time.time() < end:
                        try:
                            pkt = tab.listen.wait(timeout=0.5)
                        except Exception:
                            continue
                        if pkt and '/common/check/phone' in str(pkt.url):
                            seen = str(pkt.url)
                            break
                    if seen is None:
                        try:
                            logger.info('ncpssd 诊断: clicked=%s check/phone=无 页面尾=%r' % (
                                clicked, str(tab.run_js("return document.body.innerText.slice(-120)"))[:120]))
                        except Exception:
                            pass
                    else:
                        logger.info('ncpssd 诊断: check/phone 已发出 %s' % seen[:90])
                src = _open_modal()
                if not src:
                    _js_event_send()
                    src = _open_modal()
                if not src:
                    _js_send()
                    src = _open_modal()
                if not src:
                    logger.info(f'ncpssd第{attempt}次：没出现算术验证码弹窗')
                    continue
                modal_open = True
            raw = _grab_bytes()
            if not raw:
                _refresh_captcha()
                continue
            for ans in _answers(raw):
                body = _submit(ans)
                if body is None:
                    continue
                logger.info(f'----ncpssd{mask_phone(phone)}----：{str(body)[:200]}')
                s3 = str(body)
                if "'result': True" in s3 or '"result": true' in s3:
                    return body
                if '今日验证码发送已达上限' in s3:
                    logger.info('ncpssd：该号今日发送已达上限（链路是通的，明日再发）')
                    return None
                if '验证码5分钟内有效' in s3:
                    logger.info('ncpssd：5 分钟内已发过（冷却中）')
                    return None
                if '503' in s3 or '安全认证失败' in s3:
                    continue
                return None
            # 候选全 503：点「刷新验证码」换新题再试（弹窗不关，避免叠加 layer）
            logger.info(f'ncpssd第{attempt}次：候选全 503，刷新验证码换新题')
            if not _refresh_captcha():
                # 刷新没换图：关掉弹窗重开（避免叠加 layer）
                try:
                    tab.run_js("""
return (function(){
  var layers=document.querySelectorAll('.layui-layer');
  for (var i=0;i<layers.length;i++){
    var btn=layers[i].querySelector('.layui-layer-btn a');
    if(btn && (btn.innerText||'').trim()==='关闭'){ btn.click(); return true; }
  }
  return false;})()""")
                except Exception:
                    pass
                time.sleep(1.5)
                modal_open = False
                continue
        return None
    finally:
        try:
            tab.listen.stop()
        except Exception:
            pass


def cjbform(tab, browser, phone, dry_run=True):
    """157 超级表单 chaojibiaodan（2026-12-23 实测）：https://www.chaojibiaodan.com/register.html

    注册页结构（传统 jQuery 站，非 SPA）：
      `#nickName` 名称 / `#mobile` 手机号 / `#mobileCode` 手机验证码 / `#password` 密码 /
      `#confirmPassword` 确认密码 / `#captcha` **图形验证码** / `#agreeServiceAgreem` 协议 /
      `#submit-btn` 注册。

    关键点：**发短信不需要图形验证码**，图形码只在最后点「注册」时才校验。
    所以只要填手机号、点「获取验证码」就会真发：
      `POST /getVerifyCode.json` -> `{"respCode":"0000","respMsg":"发送成功！"}`
      （前面还有一发 `POST /checkMobileIsExists.json` -> {"respCode":"0","respMsg":"该手机号没有注册"}）

    坑：这个站的发码 XHR 用 `tab.listen` 抓不到（同样的会话里其它站都能抓到，这里恒为 0 条），
    所以改成「页面内 hook 记录 XHR/fetch」，点完直接从 `window.__reqs` 里取响应，稳。
    """
    HOOK = r"""
window.__reqs = [];
(function(){
  var OX = window.XMLHttpRequest;
  function W(){ var x = new OX(); var o = x.open; var s = x.send;
    x.open = function(m,u){ this.__m=m; this.__u=u; return o.apply(x, arguments); };
    x.send = function(b){ var self=this;
      this.addEventListener('load', function(){
        window.__reqs.push({m:self.__m, u:String(self.__u).slice(0,200),
                            body:String(self.responseText||'').slice(0,400)});
      });
      return s.apply(x, arguments); };
    return x; }
  window.XMLHttpRequest = W;
  if (window.fetch) {
    var of = window.fetch;
    window.fetch = function(u, opt){
      return of.apply(this, arguments).then(function(r){
        try{ r.clone().text().then(function(t){
          window.__reqs.push({m:(opt&&opt.method)||'GET', u:String(u).slice(0,200), body:String(t).slice(0,400)});
        }); }catch(e){}
        return r;
      });
    };
  }
})();
"""
    try:
        tab.run_cdp('Emulation.setDeviceMetricsOverride', width=1440, height=1000,
                    deviceScaleFactor=1, mobile=False)
        tab.run_cdp('Page.addScriptToEvaluateOnNewDocument', source=HOOK)
    except Exception:
        pass

    tab.get('https://www.chaojibiaodan.com/register.html', timeout=40)
    tel = None
    for _ in range(20):
        time.sleep(1)
        tel = _find(tab, 'css=#mobile', timeout=2)
        if tel:
            break
    if not tel:
        logger.info('超级表单失败：没找到手机号输入框')
        return None
    try:
        tel.input(phone)
    except Exception:
        _fill(tel, phone)
    time.sleep(0.6)
    if dry_run:
        logger.info('超级表单 dry-run 通过')
        return None

    body = None
    for attempt in range(1, 4):
        tab.run_js("window.__reqs = [];")
        pos = tab.run_js("""
        var es=[].slice.call(document.querySelectorAll('button,a,span,div')).filter(function(e){
          var t=(e.innerText||'').trim();var r=e.getBoundingClientRect();
          return r.width>5&&r.height>5&&t==='获取验证码';});
        if(!es.length)return null;var e=es[es.length-1];var r=e.getBoundingClientRect();
        return [Math.round(r.x+r.width/2), Math.round(r.y+r.height/2)];
        """)
        if not pos:
            logger.info(f'超级表单第{attempt}次：没找到「获取验证码」')
            return None
        try:
            tab.actions.move_to((int(pos[0]), int(pos[1]))).click()
        except Exception as e:
            logger.info(f'超级表单第{attempt}次：点击异常 {type(e).__name__}: {e}')
        # 等 hook 里出现 getVerifyCode 的响应
        end = time.time() + 10
        while time.time() < end:
            time.sleep(0.5)
            reqs = tab.run_js("return window.__reqs || [];") or []
            for r in reqs:
                if 'getVerifyCode' in str(r.get('u', '')):
                    body = r.get('body')
                    break
            if body:
                break
        if body:
            break
        logger.info(f'超级表单第{attempt}次：没抓到发码响应，重试')
        time.sleep(2)

    if not body:
        logger.info('超级表单失败：多次尝试没拿到发码响应')
        return None
    # 顺手把响应从字符串还原成 dict，方便日志/判定
    try:
        parsed = json.loads(body)
    except Exception:
        parsed = body
    logger.info(f'----超级表单{mask_phone(phone)}----：{parsed}')
    # 只有 respCode=0000 才是真发出去；9000 是「操作频繁」，不能当成功
    if isinstance(parsed, dict):
        code = str(parsed.get('respCode', ''))
        if code and code != '0000':
            logger.info(f'超级表单：站点拒绝发码（respCode={code} {parsed.get("respMsg")}）')
            return None
    return parsed


def hanyi(tab, browser, phone, dry_run=True):
    """156 汉仪字库（hanyi.com.cn）——首页弹窗注册：手机号 + 图形识别码 + 短信验证码 + 设置密码。

    2026-12-23 实测（号码 19908556666，已实际发出）：
      打开 https://www.hanyi.com.cn/ -> 点右上登录图标 `img[src*=login]`
        弹窗内先点「注册」tab（a，文本正好是「注册」）
        出现 4 个输入框：手机号 / 请输入右侧图中的识别码 / 请输入验证码 / 设置密码
      图形识别码：<img src="https://www.hanyi.com.cn/api/captcha/image?t=…">（100x30 PNG）
      点「发送验证码」->
        POST https://www.hanyi.com.cn/api/captcha/sms
        form: tel=%2B86<手机号>&type=Register&captcha=<识别码>
        成功 -> {'status': True, 'message': '验证码通过'}
        失败 -> {'Exception': True, 'ExceptionMessage': '识别码错误，请您重新填写'}（同时换一张图）

    评分：B（普通英数图形码，ddddocr 基本一两把就过；发码接口明文 JSON）。
    """
    import base64

    def _set_by_placeholder(keyword, value):
        """按 placeholder 关键字写值（原生 setter + 事件），返回写入结果。"""
        try:
            return tab.run_js("""
return (function(){
  var els=document.querySelectorAll('input');
  for(var i=0;i<els.length;i++){
    var e=els[i], r=e.getBoundingClientRect();
    if(r.width>0 && (e.placeholder||'').indexOf(%r)>=0){
      var d=Object.getOwnPropertyDescriptor(Object.getPrototypeOf(e),'value');
      if(d && d.set){ d.set.call(e,%r); } else { e.value=%r; }
      ['input','keyup','change','blur'].forEach(function(t){e.dispatchEvent(new Event(t,{bubbles:true}));});
      return e.value; } }
  return 'none';})()""" % (keyword, value, value))
        except Exception:
            return None

    def _cap_src():
        try:
            return tab.run_js("""
return (function(){
  var imgs=document.querySelectorAll('img');
  for(var i=0;i<imgs.length;i++){
    if(/captcha\\/image/.test(imgs[i].src||'')) return imgs[i].src; }
  return '';})()""") or ''
        except Exception:
            return ''

    def _fetch_bytes(src):
        try:
            tab.run_js("""
window.__cap='';
fetch(%r,{credentials:'include'}).then(function(r){return r.blob();})
 .then(function(b){var fr=new FileReader();fr.onload=function(){window.__cap=fr.result;};fr.readAsDataURL(b);})
 .catch(function(){window.__cap='ERR';});""" % src)
        except Exception:
            return b''
        for _ in range(20):
            time.sleep(0.25)
            try:
                d = tab.run_js("return window.__cap||'';")
            except Exception:
                d = ''
            if isinstance(d, str) and d.startswith('data:image'):
                try:
                    return base64.b64decode(d.split(',', 1)[1])
                except Exception:
                    return b''
            if d == 'ERR':
                return b''
        return b''

    def _click_send():
        try:
            return tab.run_js("""
return (function(){
  var all=document.querySelectorAll('a,div,span,button'), hit=null;
  for(var i=0;i<all.length;i++){
    var e=all[i], t=(e.innerText||'').trim(), r=e.getBoundingClientRect();
    if(r.width>0 && /^(发送验证码|获取验证码|重新发送)$/.test(t)) hit=e; }
  if(!hit) return 'none'; hit.click(); return 'ok';})()""")
        except Exception:
            return 'none'

    tab.get('https://www.hanyi.com.cn/', timeout=35)
    time.sleep(5)
    # 1) 点右上登录图标
    try:
        tab.run_js("""
return (function(){
  var imgs=document.querySelectorAll('img');
  for(var i=0;i<imgs.length;i++){
    if(/login/.test(imgs[i].src||'')){ imgs[i].click(); return 'ok'; } }
  return 'none';})()""")
    except Exception:
        pass
    time.sleep(2.5)

    # 2) 切到「注册」tab
    try:
        tab.run_js("""
return (function(){
  var all=document.querySelectorAll('a,div,span,button'), hit=null;
  for(var i=0;i<all.length;i++){
    var e=all[i], t=(e.innerText||'').trim(), r=e.getBoundingClientRect();
    if(r.width>0 && t==='注册') hit=e; }
  if(!hit) return 'none'; hit.click(); return 'ok';})()""")
    except Exception:
        pass
    time.sleep(2.5)

    # 3) 确认注册表单在
    if _set_by_placeholder('手机号', phone) in (None, 'none'):
        logger.info('hanyi失败：未找到手机号输入框'); return None
    _set_by_placeholder('设置密码', 'Abc123456')
    if dry_run:
        logger.info('hanyi dry-run 通过'); return None

    tab.listen.start()
    try:
        for attempt in range(1, 11):
            src = _cap_src()
            if not src:
                logger.info('hanyi：没找到图形识别码图片'); break
            raw = _fetch_bytes(src)
            code = _ocr_img(raw) if raw else ''
            logger.info(f'hanyi 识别码第{attempt}次 OCR：{code!r}')
            if not code:
                _click_send()
                time.sleep(1.5)
                continue
            _set_by_placeholder('识别码', code)
            time.sleep(0.4)
            if _click_send() == 'none':
                logger.info('hanyi失败：没找到「发送验证码」'); break
            body = None
            end = time.time() + 7
            while time.time() < end:
                try:
                    pkt = tab.listen.wait(timeout=0.5)
                except Exception:
                    continue
                if pkt and 'captcha/sms' in str(pkt.url):
                    try:
                        body = pkt.response.body
                    except Exception:
                        body = None
                    break
            if body is None:
                time.sleep(1.2)
                continue
            logger.info(f'----hanyi{mask_phone(phone)}----：{str(body)[:200]}')
            s = str(body)
            if 'Exception' not in s and "'status': True" in s:
                return body
            # 识别码错 -> 图会自动换一张，继续
            time.sleep(1.2)
        return None
    finally:
        try:
            tab.listen.stop()
        except Exception:
            pass


# 本文件站点清单：新增站点函数后把名字加进这里，main.py 自动汇总
def jinshuju(tab, browser, phone, dry_run=True):
    """158 金数据 jinshuju（2026-12-23 实测）：https://jinshuju.net/signup

    打开 signup 会 302 到 `/signin`（金数据是「未注册手机号自动建号」，所以登录页就是注册入口）：
      手机号 `input[placeholder*="手机号"]` + 手机验证码 `input[placeholder*="手机验证码"]` + 「获取验证码」

    点获取验证码：
      `POST https://jinshuju.net/mobile_verifications` -> **HTTP 201** + `{"cooling_time": 60}`
      201 表示已下发，cooling_time 是 60 秒冷却（响应里没冷却字段就是没发出去）。

    没有图形码 / 没有滑块，纯 JSON，判成功看 status=201 且 body 带 cooling_time。
    """
    for attempt in range(1, 4):
        tab.get('https://jinshuju.net/signup', timeout=40)
        tel = None
        for _ in range(20):
            time.sleep(1)
            tel = _find(tab, 'css=input[placeholder*="手机号"]', timeout=2)
            if tel:
                break
        if not tel:
            logger.info(f'金数据第{attempt}次：没找到手机号输入框')
            continue
        try:
            tel.input(phone)
        except Exception:
            _fill(tel, phone)
        time.sleep(0.8)
        if dry_run:
            logger.info('金数据 dry-run 通过')
            return None

        tab.listen.start(targets='mobile_verifications')
        pkt = None
        try:
            pos = tab.run_js("""
            var es=[].slice.call(document.querySelectorAll('button,a,span,div')).filter(function(e){
              var t=(e.innerText||'').trim();var r=e.getBoundingClientRect();
              return r.width>5&&r.height>5&&/获取验证码|发送验证码|获取短信验证码/.test(t)&&t.length<14;});
            if(!es.length)return null;var e=es[es.length-1];var r=e.getBoundingClientRect();
            return [Math.round(r.x+r.width/2), Math.round(r.y+r.height/2)];
            """)
            if not pos:
                logger.info(f'金数据第{attempt}次：没找到「获取验证码」')
                continue
            tab.actions.move_to((int(pos[0]), int(pos[1]))).click()
            pkt = tab.listen.wait(timeout=12)
        except Exception as e:
            logger.info(f'金数据第{attempt}次：点击/监听异常 {type(e).__name__}: {e}')
        finally:
            try:
                tab.listen.stop()
            except Exception:
                pass

        if not pkt:
            logger.info(f'金数据第{attempt}次：没抓到 mobile_verifications 响应')
            time.sleep(2)
            continue
        try:
            body = pkt.response.body
        except Exception:
            body = None
        status = None
        try:
            status = pkt.response.status
        except Exception:
            pass
        logger.info(f'----金数据{mask_phone(phone)}----：status={status} {body}')
        # 201 + cooling_time 才算真发出去
        if isinstance(body, dict) and body.get('cooling_time'):
            return body
        if status == 201:
            return body
        logger.info(f'金数据第{attempt}次：返回不符合成功条件')
        time.sleep(2)
    logger.info('金数据失败：多次尝试没发出去')
    return None


def nowcn(tab, browser, phone, dry_run=True):
    """159 时代互联 now.cn（2026-12-23 实测）：https://www.now.cn/user/register

    注册页（Next.js + 阿里云验证码）：
      邮箱 / 密码 / 确认密码 / **手机号 `input[placeholder*="手机号码"]`** /
      **短信验证码** / 「发送验证码」按钮 / 「立即注册」。

    点「发送验证码」会先弹阿里云验证码，实测 `CaptchaType = SLIDING`（360×40 轨道 + 40×40 滑块），
    拖到底即过，随后真发码：
      `POST https://www.now.cn/api/user/GetVerifyCode` -> `{"RequestId":"…","minute":15}`
      （minute=15 是 15 分钟冷却，说明已下发）

    坑：滑块面板是异步插入的，点完按钮要轮询等 `#aliyunCaptcha-sliding-slider` 出现再拖；
    拖动量 = 轨道宽 - 滑块宽（实测 320px）。
    """
    for attempt in range(1, 4):
        tab.get('https://www.now.cn/user/register', timeout=40)
        tel = None
        for _ in range(20):
            time.sleep(1)
            tel = _find(tab, 'css=input[placeholder*="手机号码"]',
                        'css=input[placeholder*="手机号"]', timeout=2)
            if tel:
                break
        if not tel:
            logger.info(f'时代互联第{attempt}次：没找到手机号输入框')
            continue
        try:
            tel.input(phone)
        except Exception:
            _fill(tel, phone)
        time.sleep(0.8)
        if dry_run:
            logger.info('时代互联 dry-run 通过')
            return None

        tab.listen.start(targets='GetVerifyCode')
        body = None
        try:
            bp = tab.run_js("""
            var es=[].slice.call(document.querySelectorAll('button,a,span,div')).filter(function(e){
              var t=(e.innerText||'').trim();var r=e.getBoundingClientRect();
              return r.width>5&&r.height>5&&t==='发送验证码';});
            if(!es.length)return null;var e=es[es.length-1];var r=e.getBoundingClientRect();
            return [Math.round(r.x+r.width/2), Math.round(r.y+r.height/2)];
            """)
            if not bp:
                logger.info(f'时代互联第{attempt}次：没找到「发送验证码」')
                continue
            tab.actions.move_to((int(bp[0]), int(bp[1]))).click()

            # 等滑块出现
            geo = None
            for _ in range(16):
                time.sleep(0.5)
                geo = tab.run_js("""
                var s=document.getElementById('aliyunCaptcha-sliding-slider');
                var b=document.getElementById('aliyunCaptcha-sliding-body');
                if(!s||!b)return null;
                var rs=s.getBoundingClientRect(), rb=b.getBoundingClientRect();
                if(rs.width<2)return null;
                return {x:Math.round(rs.x), y:Math.round(rs.y), w:Math.round(rs.width),
                        h:Math.round(rs.height), travel:Math.round(rb.width-rs.width)};
                """)
                if geo:
                    break
            if not geo:
                logger.info(f'时代互联第{attempt}次：没等到阿里云滑块')
                continue
            # 拖到底
            tab.actions.move_to((int(geo['x'] + geo['w'] / 2), int(geo['y'] + geo['h'] / 2)))
            tab.actions.hold()
            time.sleep(0.25)
            moved = 0
            steps = 40
            for i in range(1, steps + 1):
                tgt = geo['travel'] * i / steps
                dx = tgt - moved
                moved = tgt
                tab.actions.move(dx, random.uniform(-0.4, 0.4), duration=0.02)
                time.sleep(0.012)
            time.sleep(0.3)
            tab.actions.release()
            logger.info(f'时代互联第{attempt}次：滑块已拖 {geo["travel"]}px')

            pkt = tab.listen.wait(timeout=12)
            if pkt:
                try:
                    body = pkt.response.body
                except Exception:
                    body = None
        except Exception as e:
            logger.info(f'时代互联第{attempt}次：异常 {type(e).__name__}: {e}')
        finally:
            try:
                tab.listen.stop()
            except Exception:
                pass

        if body:
            logger.info(f'----时代互联{mask_phone(phone)}----：{body}')
            if isinstance(body, dict) and (body.get('minute') or body.get('RequestId')):
                return body
            return body
        logger.info(f'时代互联第{attempt}次：没抓到 GetVerifyCode 响应')
        time.sleep(2)
    logger.info('时代互联失败：多次尝试没发出去')
    return None


FUNCTIONS = [minimax, ms, shangliao, zaomeng, feishu,
             mathtool, editor135, cv52, wjx,
             jisilu, mubu, sole, ncpssd, cjbform, jinshuju, hanyi, nowcn]
# businessai 已下线；原 site16/site17 函数 2026-12-23 并入本文件，16/17 只留框架
