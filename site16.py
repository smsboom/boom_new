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

# 本文件站点清单：新增站点函数后把名字加进这里，main.py 自动汇总
FUNCTIONS = [mathtool]
