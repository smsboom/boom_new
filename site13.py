# -*- coding: utf-8 -*-
"""site13.py：站点 121-130（原 input.py 的 a13~j13）。

复用 site10 的通用件：`_find / _click / _js / _fill / _send_any / _wait_pkt`。
2026-12-11 本地无头逐站探查：121 58同城 / 124 多多买菜 / 128 爱卡 / 129 花礼网
本地真实发码成功；其余改版或风控（中图网阿里云勾选、优购极验、酒窝图形码、
孔夫子注册入口失效、安徽博物院 NWAF405、美非遗注册入口改版）。
"""
import json
import time

from common import logger, mask_phone
from site10 import _find, _click, _js, _fill, _send_any, _wait_pkt

STATIC = ['.js', '.css', '.png', '.jpg', '.jpeg', '.gif', '.svg', '.woff', '.ttf',
          '.ico', '.map', '.webp', 'data:', 'blob:']


def _listen(tab, keywords, timeout=12, click=None):
    """全量监听 + 先 start 再点击（请求瞬间发出，点击后再 start 会漏光）。
    云端 4.1.1.4 必须用 p.request.url，本地 4.1.0.4 的 p.url 云端不可靠。"""
    tab.listen.start()
    if click is not None:
        if hasattr(click, 'click'):
            _click(click)
        else:
            click()
    end = time.time() + timeout
    hit = None
    while time.time() < end and hit is None:
        try:
            p = tab.listen.wait(timeout=2, count=1)
        except Exception:
            continue
        if not p:
            continue
        try:
            u = (p.request.url or '').lower()
        except Exception:
            u = ''
        if not u or any(x in u for x in STATIC):
            continue
        if any(k.lower() in u for k in keywords):
            try:
                hit = p.response.body if p.response else None
            except Exception:
                hit = None
    try:
        tab.listen.stop()
    except Exception:
        pass
    return hit


def _ok_body(site, body, keywords, fail_words=()):
    if body is None:
        logger.info(f'{site}失败：未抓到发码响应'); return None
    s = str(body)
    for w in fail_words:
        if w in s:
            logger.info(f'{site}失败：{s[:120]}'); return None
    if any(k in s for k in keywords):
        logger.info(f'{site}成功：{s[:160]}'); return body
    logger.info(f'{site}失败：响应不符 {s[:120]}')
    return None


# ---------------------------------------------------------------- 121
def wutong58(tab, browser, phone, dry_run=True):
    """121 58同城（原 a13）：`#mask_body_item_phonenum` + `#mask_body_item_getcode`，
    需先勾协议 `#isSelProto`。接口 `GET /58/mobile/getcode` JSONP 返回 `code:0 动态码已发送`。"""
    tab.get('https://passport.58.com/reg/', timeout=35)
    time.sleep(2.5)
    tel = _find(tab, '#mask_body_item_phonenum', timeout=6)
    btn = _find(tab, '#mask_body_item_getcode', timeout=6)
    if dry_run:
        logger.info('58同城 dry-run 通过' if tel and btn else '58同城 dry-run：元素缺失'); return None
    if not (tel and btn):
        logger.info('58同城失败：未找到手机号/发送按钮'); return None
    _fill(tel, phone)
    tab.run_js("var e=document.querySelector('#isSelProto');if(e)e.click();")
    for sel in ('#mask_body_item_username', '#mask_body_item_password', '#mask_body_item_newpassword'):
        el = tab.ele('css=' + sel, timeout=1)
        if el:
            _fill(el, 'testuser9012' if 'username' in sel else 'abc123456')
    body = _listen(tab, ['mobile/getcode'], timeout=12, click=btn)
    return _ok_body('58同城', body, ['"code":0', '"code": 0', '动态码已发送'],
                    ['"code":1', '需要验证码', 'risk', '频繁'])


# ---------------------------------------------------------------- 122
def bookschina(tab, browser, phone, dry_run=True):
    """122 中图网：https://www.bookschina.com/RegUser/Register.aspx

    表单：#phone + #password/#rePassword + 「获取验证码」，点它先弹**阿里云智能验证**
    （「请完成安全验证 / 确认您不是机器人」勾选框）。

    实测关键点（Register.js 里看出来的）：
      发码是 `POST /ashx/RegisterApi.ashx`，参数
        {imgcode, action:'wap_valid_smssend', telephone, aliyData, aliyToken, aliySessionId, aliySig}
      其中 aliy* 四个字段由阿里云 SDK 回调写进 `window.aliyParam`。
      在无头环境里设备校验能过（cloudauth/verify 都 Success、勾选框也会变 checked），
      但 `aliyParam.aliySig` 始终为空 -> 站点回 `{'Status':10500,'Msg':'验证失败,请重试！'}`。
      图片验证码那条路也不行（带上 imgcode 仍 10500），说明站点只认 aliySig。

    所以这里：点发码 -> 等阿里云勾选框 -> 轮询 aliyParam.aliySig ->
      拿到就调页面自己的 sendCode()（绕过弹层对按钮的遮挡）；
      拿不到就把原因写进日志，不硬凑成功。
    """
    tab.get('https://www.bookschina.com/RegUser/Register.aspx', timeout=35)
    time.sleep(2.5)
    tel = _find(tab, '#phone', timeout=6)
    btn = _find(tab, '#getPhoneCode', timeout=6)
    if not (tel and btn):
        logger.info('中图网失败：未找到手机号/发送按钮'); return None
    _fill(tel, phone)
    for sel in ('#password', '#rePassword'):
        el = tab.ele('css=' + sel, timeout=1)
        if el:
            try:
                _fill(el, 'abc123456')
            except Exception:
                pass
    if dry_run:
        logger.info('中图网 dry-run 通过'); return None

    def _click_send():
        try:
            _click(btn)
        except Exception:
            try:
                tab.run_js("var e=document.querySelector('#getPhoneCode');if(e)e.click();")
            except Exception:
                pass

    _click_send()
    # 等阿里云弹层 + 真实鼠标点一下勾选框
    time.sleep(2.5)
    box = _find(tab, '#aliyunCaptcha-checkbox-body', timeout=5)
    if box:
        bx, by = box.rect.location
        bw, bh = box.rect.size
        cx, cy = bx + bw / 2.0, by + bh / 2.0
        try:
            tab.run_cdp('Input.dispatchMouseEvent', type='mouseMoved', x=float(cx), y=float(cy),
                        button='left', buttons=0, clickCount=1)
            time.sleep(0.2)
            tab.run_cdp('Input.dispatchMouseEvent', type='mousePressed', x=float(cx), y=float(cy),
                        button='left', buttons=1, clickCount=1)
            time.sleep(0.1)
            tab.run_cdp('Input.dispatchMouseEvent', type='mouseReleased', x=float(cx), y=float(cy),
                        button='left', buttons=0, clickCount=1)
        except Exception:
            pass

    # 轮询阿里云回填的签名
    sig = ''
    for _ in range(20):
        time.sleep(0.5)
        try:
            st = tab.run_js("try{return String((window.aliyParam||{}).aliySig||'');}catch(e){return '';}")
        except Exception:
            st = ''
        if st:
            sig = st
            break
    if not sig:
        logger.info('中图网失败：阿里云智能验证未回填 aliySig（无头环境 SDK 不回调），站点必然回 10500')
        try:
            tab.listen.stop()
        except Exception:
            pass
        return None
    logger.info(f'中图网：阿里云签名已回填（{sig[:16]}…）')

    # 直接调用页面自己的 sendCode()，避免弹层遮挡按钮
    tab.listen.start()
    ok = None
    try:
        ok = tab.run_js("try{ sendCode(); return 'ok'; }catch(e){ return 'ERR '+e.message; }")
    except Exception:
        ok = None
    logger.info(f'中图网：调用 sendCode() -> {ok}')
    body = None
    end = time.time() + 12
    while time.time() < end:
        try:
            pkt = tab.listen.wait(timeout=1)
        except Exception:
            continue
        if not pkt:
            continue
        if 'RegisterApi' in str(pkt.url):
            try:
                body = pkt.response.body
            except Exception:
                body = None
            if body is not None:
                break
    try:
        tab.listen.stop()
    except Exception:
        pass
    if body is None:
        logger.info('中图网失败：没拿到 RegisterApi 响应'); return None
    logger.info(f'----中图网{mask_phone(phone)}----：{str(body)[:200]}')
    try:
        if isinstance(body, dict) and body.get('Succeed'):
            return body
    except Exception:
        pass
    return None


# ---------------------------------------------------------------- 123
def yougou(tab, browser, phone, dry_run=True):
    """123 优购：https://passport.yougou.com/register.jhtml

    注册页 #reg_mobile_ + #getMsgSpan（先弹协议层 a.layui-layer-btn1 要点掉），
    点「获取验证码」触发**极验 slide3 拼图滑块**（api.geevisit.com）：
    按拟人轨迹拖 .geetest_slider_button 到缺口方向，能否过取决于极验服务端风控。
    """
    # 老的 register.jhtml 已 302 回主站，改成从首页点右上角「注册」
    tab.get('https://www.yougou.com/', timeout=35)
    time.sleep(3)
    try:
        tab.run_js("""
return (function(){
  var all=document.querySelectorAll('a,span,div'), hit=null;
  for (var i=0;i<all.length;i++){
    var e=all[i], t=(e.innerText||'').trim(), r=e.getBoundingClientRect();
    if (t==='注册' && r.width>0 && r.height>0 && r.y<120) hit=e;
  }
  if(hit) hit.click();
})()""")
    except Exception:
        pass
    time.sleep(3)
    ag = _find(tab, 'css=a.layui-layer-btn1', timeout=2)
    if ag:
        _click(ag)
        time.sleep(1)
    tel = _find(tab, '#reg_mobile_', timeout=6)
    btn = _find(tab, '#getMsgSpan', timeout=6)
    if not (tel and btn):
        logger.info('优购失败：未找到手机号/发送按钮'); return None
    _fill(tel, phone)
    for sel in ('#reg_password_', '#reg_password2'):
        el = tab.ele('css=' + sel, timeout=1)
        if el:
            try:
                _fill(el, 'abc123456')
            except Exception:
                pass
    try:
        tab.run_js("['rules','rules2'].forEach(function(id){var e=document.getElementById(id);"
                   "if(e&&!e.checked)e.click();});")
    except Exception:
        pass
    if dry_run:
        logger.info('优购 dry-run 通过'); return None

    tab.listen.start()
    _click(btn)
    time.sleep(3.5)

    # 极验滑块：找盒子底部按钮
    geo = None
    for _ in range(20):
        time.sleep(0.5)
        try:
            g = tab.run_js("""
return (function(){
  var box=document.querySelector('[class*=geetest_box]');
  if(!box) return '';
  var br=box.getBoundingClientRect();
  if(br.width<100) return '';
  var cands=[].slice.call(box.querySelectorAll('*')).filter(function(e){
    var r=e.getBoundingClientRect();
    return r.width>=30 && r.height>=18 && r.top > br.top + br.height - 90;
  });
  if(!cands.length) return '';
  cands.sort(function(a,b){var ra=a.getBoundingClientRect(),rb=b.getBoundingClientRect();
    return rb.width*rb.height - ra.width*ra.height;});
  var e=cands[0], r=e.getBoundingClientRect();
  return JSON.stringify({x:r.left+r.width/2, y:r.top+r.height/2, w:r.width, track:br.width});
})()""")
        except Exception:
            g = None
        if g:
            geo = json.loads(g)
            break
    if geo:
        try:
            total = max(20.0, float(geo['track']) - float(geo['w']))
            cx, cy = float(geo['x']), float(geo['y'])

            def _mouse(kind, x, y, buttons=1):
                tab.run_cdp('Input.dispatchMouseEvent', type=kind, x=float(x), y=float(y),
                            button='left', buttons=int(buttons), clickCount=1)

            _mouse('mouseMoved', cx, cy, 0)
            time.sleep(0.15)
            _mouse('mousePressed', cx, cy, 1)
            time.sleep(random.uniform(0.1, 0.2))
            n = random.randint(30, 40)
            cur = 0.0
            for i in range(1, n + 1):
                p = i / float(n)
                e = 1 - (1 - p) ** 2
                target = total * min(1.02, e)
                dx = target - cur
                _mouse('mouseMoved', cx + cur + dx, cy + random.uniform(-0.6, 0.6), 1)
                cur += dx
                time.sleep(random.uniform(0.02, 0.05))
            _mouse('mouseReleased', cx + total, cy, 0)
            logger.info(f'优购：已拖动极验滑块 {total:.0f}px')
        except Exception as ex:
            logger.info(f'优购滑块异常：{type(ex).__name__}: {ex}')
    else:
        logger.info('优购：未出现极验滑块')

    # 只认真正的发码接口 getMobileCode；geevisit 的 validate 只是验证码这一关
    def _wait_sms(sec):
        out = None
        end = time.time() + sec
        while time.time() < end:
            try:
                pkt = tab.listen.wait(timeout=1)
            except Exception:
                continue
            if not pkt:
                continue
            u = str(pkt.url)
            if 'getMobileCode' in u:
                try:
                    out = pkt.response.body
                except Exception:
                    out = None
                if out is not None:
                    break
            elif 'geevisit' in u:
                try:
                    logger.info(f'优购：极验返回 {str(pkt.response.body)[:120]}')
                except Exception:
                    pass
        return out

    body = _wait_sms(8)
    if body is None:
        # 极验过了但站点没自动发，再点一次发送
        try:
            _click(btn)
        except Exception:
            try:
                tab.run_js("var e=document.querySelector('#getMsgSpan');if(e)e.click();")
            except Exception:
                pass
        body = _wait_sms(10)
    try:
        tab.listen.stop()
    except Exception:
        pass
    if body is None:
        logger.info('优购失败：未拿到发码响应（极验 validate 有了但站点没发码）')
        return None
    logger.info(f'----优购{mask_phone(phone)}----：{str(body)[:200]}')
    return body


# ---------------------------------------------------------------- 124
def pinduoduo(tab, browser, phone, dry_run=True):
    """124 多多买菜：mdkd.pinduoduo.com/login

    2026-12-23 实测：
      SPA 首屏：#mobile（placeholder 手机号）+ button.rocket-btn「获取验证码」。
      点发送 -> POST /sixers/api/verifyCode/sendVerifyCode
        成功   -> {'success': True, 'errorCode': 1000000, ...}
        已发过 -> {'success': False, 'errorCode': 2000000, 'errorMsg': '验证码已发送...'}
        风控   -> errorCode 54001：前端把 result.verifyAuthToken 存 sessionStorage，
                  派发 FLOATING_CAPTCHA 事件，弹**极验滑块**（.geetest_box），
                  过滑块后前端自动带 VerifyAuthToken 重发。

    修复：54001 时等极验滑块出现并按拟人轨迹拖动，再等重发响应。
    """
    import random

    tab.get('https://mdkd.pinduoduo.com/login', timeout=40)
    time.sleep(5)   # SPA 首屏要几秒
    tel = _find(tab, 'css=#mobile', timeout=8)
    btn = _find(tab, 'text=获取验证码', timeout=6)
    if dry_run:
        logger.info('多多买菜 dry-run 通过' if tel and btn else '多多买菜 dry-run：元素缺失'); return None
    if not (tel and btn):
        logger.info('多多买菜失败：未找到手机号/发送按钮'); return None
    _fill(tel, phone)
    time.sleep(0.5)

    def _wait_send(sec=10):
        """等 sendVerifyCode 响应。"""
        end = time.time() + sec
        while time.time() < end:
            try:
                p = tab.listen.wait(timeout=0.5)
            except Exception:
                continue
            if not p:
                continue
            if 'sendVerifyCode' in str(p.request.url):
                try:
                    return p.response.body
                except Exception:
                    return None
        return None

    def _solve_geetest():
        """极验滑块：找 .geetest_box 底部滑块，按拟人轨迹拖动。"""
        geo = None
        for _ in range(20):
            time.sleep(0.5)
            try:
                g = tab.run_js("""
return (function(){
  var box=document.querySelector('[class*=geetest_box]');
  if(!box) return '';
  var br=box.getBoundingClientRect();
  if(br.width<100) return '';
  var cands=[].slice.call(box.querySelectorAll('*')).filter(function(e){
    var r=e.getBoundingClientRect();
    return r.width>=30 && r.height>=18 && r.top > br.top + br.height - 90;
  });
  if(!cands.length) return '';
  cands.sort(function(a,b){var ra=a.getBoundingClientRect(),rb=b.getBoundingClientRect();
    return rb.width*rb.height - ra.width*ra.height;});
  var e=cands[0], r=e.getBoundingClientRect();
  return JSON.stringify({x:r.left+r.width/2, y:r.top+r.height/2, w:r.width, track:br.width});
})()""")
            except Exception:
                g = None
            if g:
                geo = json.loads(g)
                break
        if not geo:
            logger.info('多多买菜：未出现极验滑块')
            return False
        try:
            total = max(20.0, float(geo['track']) - float(geo['w']))
            cx, cy = float(geo['x']), float(geo['y'])

            def _mouse(kind, x, y, buttons=1):
                tab.run_cdp('Input.dispatchMouseEvent', type=kind, x=float(x), y=float(y),
                            button='left', buttons=int(buttons), clickCount=1)

            _mouse('mouseMoved', cx, cy, 0)
            time.sleep(0.15)
            _mouse('mousePressed', cx, cy, 1)
            time.sleep(random.uniform(0.1, 0.2))
            n = random.randint(30, 40)
            cur = 0.0
            for i in range(1, n + 1):
                p = i / float(n)
                e = 1 - (1 - p) ** 2
                target = total * min(1.02, e)
                dx = target - cur
                _mouse('mouseMoved', cx + cur + dx, cy + random.uniform(-0.6, 0.6), 1)
                cur += dx
                time.sleep(random.uniform(0.02, 0.05))
            _mouse('mouseReleased', cx + total, cy, 0)
            logger.info(f'多多买菜：已拖动极验滑块 {total:.0f}px')
            return True
        except Exception as ex:
            logger.info(f'多多买菜滑块异常：{type(ex).__name__}: {ex}')
            return False

    def _is_success(s):
        return ("'success': True" in s or '"success": true' in s.replace(' ', '')
                or ('success' in s and 'True' in s and '1000000' in s))

    tab.listen.start()
    try:
        for attempt in range(1, 5):
            _click(btn)
            body = _wait_send(10)
            if body is None:
                logger.info(f'多多买菜第{attempt}次：没抓到发码响应')
                continue
            s = str(body)
            logger.info(f'----多多买菜{mask_phone(phone)}----：{s[:200]}')
            if _is_success(s):
                return body
            if '2000000' in s or '已发送' in s:
                logger.info('多多买菜：验证码已发过（冷却中）')
                return None
            if '54001' in s:
                logger.info(f'多多买菜第{attempt}次：54001 风控，过极验滑块')
                if _solve_geetest():
                    time.sleep(2)
                    body2 = _wait_send(10)
                    if body2 is not None:
                        s2 = str(body2)
                        logger.info(f'----多多买菜{mask_phone(phone)}----：{s2[:200]}')
                        if _is_success(s2):
                            return body2
                continue
            logger.info(f'多多买菜第{attempt}次：响应未达成功条件')
            return None
        return None
    finally:
        try:
            tab.listen.stop()
        except Exception:
            pass


# ---------------------------------------------------------------- 125
def kongfz(tab, browser, phone, dry_run=True):
    """125 孔夫子旧书网：https://www.kongfz.com/

    入口藏在顶栏下拉里：鼠标移到「登录 / 注册」上才展开，里面是「免费注册」。
    坑：下拉项默认 display:none（高度 0），按可见性过滤会把它们全过滤掉；
        `tab.actions.move_to` 也未必能让 CSS :hover 生效。
    因此这里三级降级：
      1) 直接从页面里找带「注册」的 <a href>，能拿到地址就直接跳过去（最稳）；
      2) 对「登录 / 注册」容器链补发 mouseenter/mouseover + 真实鼠标移动；
      3) 展开后点高度 >0 的「免费注册 / 注册」节点。
    进去后：填手机号 -> 点发送 -> 抓发码响应。
    """
    # 0) 注册页其实在独立的登录域：login.kongfz.com/register/index.html
    REG_URL = 'https://login.kongfz.com/register/index.html?returnUrl=http%3A%2F%2Fuser.kongfz.com%2F'
    tab.get(REG_URL, timeout=35)
    time.sleep(3)
    tel = None
    for sel in ('#phone', 'css=input[placeholder*="手机"]', 'css=input[name*="mobile"]',
                'css=input[id*="phone"]', 'css=input[type="tel"]'):
        tel = _find(tab, sel, timeout=2)
        if tel:
            break

    tab.get('https://www.kongfz.com/', timeout=35) if tel is None else None
    if tel is None:
        time.sleep(2.5)

    # 1) 先找静态注册链接
    href = ''
    try:
        href = str(tab.run_js("""
return (function(){
  var as=document.querySelectorAll('a[href]');
  for (var i=0;i<as.length;i++){
    var a=as[i], t=(a.innerText||'').trim();
    if (t.indexOf('注册')>=0 && /reg|register|signup|zhuce/i.test(a.href)) return a.href;
  }
  return '';
})()""") or '')
    except Exception:
        href = ''
    if href.startswith('http'):
        logger.info(f'孔夫子：直接用注册链接 {href[:60]}')
        tab.get(href, timeout=30)
        time.sleep(2.5)

    # 2) 还没手机号框，就走 hover 展开
    tel = None
    for sel in ('#phone', 'css=input[placeholder*="手机"]', 'css=input[name*="mobile"]',
                'css=input[id*="phone"]', 'css=input[type="tel"]'):
        tel = _find(tab, sel, timeout=2)
        if tel:
            break
    if not tel:
        try:
            tab.run_js("""
return (function(){
  var all=document.querySelectorAll('a,div,span,li'), hit=null;
  for (var i=0;i<all.length;i++){
    var e=all[i], t=(e.innerText||'').trim(), r=e.getBoundingClientRect();
    if (r.width>0 && t.length<=12 && t.indexOf('登录')>=0 && t.indexOf('注册')>=0) hit=e;
  }
  if(!hit) return false;
  var p=hit;
  for (var k=0;k<4 && p;k++){
    ['mouseenter','mouseover'].forEach(function(ev){
      p.dispatchEvent(new MouseEvent(ev,{bubbles:true,cancelable:true}));
    });
    p=p.parentElement;
  }
  return true;
})()""")
        except Exception:
            pass
        time.sleep(1.8)
        for txt in ('免费注册', '注册'):
            try:
                ok = tab.run_js("""
return (function(){
  var kw=%s, all=document.querySelectorAll('a,span,div,li'), hit=null;
  for (var i=0;i<all.length;i++){
    var e=all[i], t=(e.innerText||'').trim(), r=e.getBoundingClientRect();
    if (t===kw && r.height>0 && r.width>0) hit=e;
  }
  if(!hit) return false;
  hit.click(); return true;
})()""" % json.dumps(txt))
            except Exception:
                ok = False
            if ok:
                logger.info(f'孔夫子：已点「{txt}」')
                break
            time.sleep(0.4)
        time.sleep(2.5)
        for sel in ('#phone', 'css=input[placeholder*="手机"]', 'css=input[name*="mobile"]',
                    'css=input[id*="phone"]', 'css=input[type="tel"]'):
            tel = _find(tab, sel, timeout=2)
            if tel:
                break

    if dry_run:
        logger.info('孔夫子 dry-run 通过' if tel else '孔夫子 dry-run：注册入口未出现')
        return None
    if not tel:
        logger.info('孔夫子失败：没进到注册表单（链接/hover 都没拿到手机号框）'); return None
    _fill(tel, phone)

    btn = None
    for txt in ('发送验证码', '获取验证码', '免费获取验证码', '发送'):
        btn = _find(tab, 'text=' + txt, timeout=2)
        if btn:
            break
    tab.listen.start()
    if btn:
        _click(btn)
    else:
        try:
            tab.run_js("""
return (function(){
  var all=document.querySelectorAll('a,button,span,div'), hit=null;
  for (var i=0;i<all.length;i++){
    var e=all[i], t=(e.innerText||'').trim(), r=e.getBoundingClientRect();
    if (r.width>0 && /^(发送验证码|获取验证码|免费获取验证码|发送)$/.test(t)) hit=e;
  }
  if(hit) hit.click();
})()""")
        except Exception:
            pass

    body = None
    end = time.time() + 12
    while time.time() < end:
        try:
            pkt = tab.listen.wait(timeout=1)
        except Exception:
            continue
        if not pkt:
            continue
        u = str(pkt.url).lower()
        if any(k in u for k in ('sendcode', 'getcode', 'sms', 'code', 'sendmsg')):
            try:
                body = pkt.response.body
            except Exception:
                body = None
            if body is not None:
                break
    try:
        tab.listen.stop()
    except Exception:
        pass
    if body is None:
        logger.info('孔夫子失败：未抓到发码响应'); return None
    logger.info(f'----孔夫子{mask_phone(phone)}----：{str(body)[:200]}')
    s = str(body)
    if ('发送成功' in s or '成功' in s or '"code":0' in s.replace(' ', '')
            or "'code': 0" in s or 'true' in s.lower()):
        return body
    return None


# ---------------------------------------------------------------- 126


# ---------------------------------------------------------------- 127


# ---------------------------------------------------------------- 128


# ---------------------------------------------------------------- 129
def hua(tab, browser, phone, dry_run=True):
    """129 花礼网（原 i13）：`#phone` + `#getcode`，点发送后站点后台自动过极验
    （`api.geetest.com` 返回 `result:success`，`checkgeetestcaptcha` 二次验证成功），
    随后 `POST /SmsAuthenCode/SendV3` 返回 `Datas.Message` 含"验证码已经发送到"即真发码。"""
    tab.get('https://www.hua.com/Passport/Register/', timeout=35)
    time.sleep(2)
    tel = _find(tab, '#phone', timeout=6)
    btn = _find(tab, '#getcode', timeout=6)
    if dry_run:
        logger.info('花礼网 dry-run 通过' if tel and btn else '花礼网 dry-run：元素缺失'); return None
    if not (tel and btn):
        logger.info('花礼网失败：未找到手机号/发送按钮'); return None
    _fill(tel, phone)
    body = _listen(tab, ['SendV3'], timeout=15, click=btn)
    return _ok_body('花礼网', body, ['验证码已经发送', 'DataStatus": 0', '发送成功'],
                    ['已被使用', '频繁', '失败'])


# ---------------------------------------------------------------- 130
def meifeiyi(tab, browser, phone, dry_run=True):
    """130 美非遗（2026-12-22 实测）：https://www.meifeiyi.com/

    注册页 reg.html 表单：#phone_id 手机号、#huoqu「免费获取验证码」。
    填号点发送会走到：
        POST https://www.meifeiyi.com/   m=wxsite&mod=reg&a=code&tel=<手机号>
    返回 {"code":"200","codeid":6386,"msg":"success"}。

    主路径直接开 reg.html（表单完整独立，不依赖 artDialog 弹窗/iframe，
    无头环境里弹窗加载不稳定）；首页「免费注册」弹窗只作兜底。
    发送只要求手机号，不勾《会员服务协议》也能发（那条协议只在点「注册」时校验）。
    """
    # 主路径：直接开注册页（表单完整、独立，不依赖 artDialog 弹窗/iframe，
    # 无头环境里弹窗加载不稳定，2026-12-22 改为直接开 reg.html）
    tab.get('https://www.meifeiyi.com/reg.html', timeout=40)
    time.sleep(2.5)
    tel = _find(tab, '#phone_id', timeout=8)

    # 兜底：reg.html 直接打开失败时，才走首页「免费注册」弹窗
    # （artDialog 弹层内嵌同源 iframe，DrissionPage 的 tab.ele 可直接穿透）
    if not tel:
        logger.info('美非遗：reg.html 直接打开未找到表单，改走首页弹窗')
        tab.get('https://www.meifeiyi.com/', timeout=40)
        time.sleep(3)
        reg = _find(tab, 'text=免费注册', 'css=a[href*="reg_fun"]', timeout=5)
        if reg:
            _click(reg)
        else:
            try:
                tab.run_js('reg_fun && reg_fun()')
            except Exception:
                pass
        for _ in range(12):
            time.sleep(0.8)
            tel = _find(tab, '#phone_id', timeout=1)
            if tel:
                break

    if not tel:
        logger.info('美非遗失败：注册表单（#phone_id）未出现')
        return None
    _fill(tel, phone)
    time.sleep(0.5)
    btn = _find(tab, '#huoqu', timeout=5)
    if dry_run:
        logger.info('美非遗 dry-run 通过' if btn else '美非遗 dry-run：未找到发送按钮'); return None
    if not btn:
        logger.info('美非遗失败：未找到「免费获取验证码」'); return None
    # 发码接口是 `POST https://www.meifeiyi.com/`，参数全在 body 里
    # （m=wxsite&mod=reg&a=code&tel=...），URL 上看不出来，只能匹配 postData。
    body = None
    tab.listen.start()
    try:
        _click(btn)
        end = time.time() + 12
        while time.time() < end and body is None:
            try:
                p = tab.listen.wait(timeout=2, count=1)
            except Exception:
                continue
            if not p:
                continue
            try:
                u = (p.request.url or '').lower()
            except Exception:
                u = ''
            if any(x in u for x in STATIC):
                continue
            try:
                pd = str(p.request.postData or '')
            except Exception:
                pd = ''
            if 'a=code' in pd or 'mod=reg' in pd or 'tel=' in pd:
                try:
                    body = p.response.body
                except Exception:
                    body = None
    finally:
        try: tab.listen.stop()
        except Exception: pass
    if body is None:
        logger.info('美非遗失败：未拿到发码响应'); return None
    txt = str(body)
    logger.info(f'----美非遗{mask_phone(phone)}----：{txt[:200]}')
    if "'code': '200'" in txt or '"code":"200"' in txt.replace(' ', '') or 'success' in txt:
        return body
    return None

# 本文件站点清单：新增站点函数后把名字加进这里，main.py 自动汇总
FUNCTIONS = [wutong58, bookschina, yougou, kongfz, hua, meifeiyi]  # pinduoduo 已下线：风控不给发，2026-12-23用户决定
