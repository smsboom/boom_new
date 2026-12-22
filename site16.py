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


# 本文件站点清单：新增站点函数后把名字加进这里，main.py 自动汇总
FUNCTIONS = [mathtool, editor135]
