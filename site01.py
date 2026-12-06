import time
from common import logger

def aliyun(tab, browser, phone, dry_run=True):
    tab.get('https://account.aliyun.com/register/qr_register.htm')
    time.sleep(3)
    frame = tab.get_frame('alibaba-register-box')
    frame.ele('#mobile').input(phone)
    if dry_run:
        logger.info('阿里云 dry-run 通过'); return None
    tab.listen.start(targets='registerLegacy')
    frame.ele('text=获取验证码').click()
    res = tab.listen.wait(timeout=10).response.body
    logger.info(f'----阿里云----：{res}'); return res

def baidu(tab, browser, phone, dry_run=True):
    tab.get('https://www.baidu.com/')
    tab.ele('css=#s-top-loginbtn').click(by_js=True)
    tab.ele('css=#TANGRAM__PSP_11__changeSmsCodeItem').click(by_js=True)
    tab.ele('css=#TANGRAM__PSP_11__smsPhone').input(phone)
    if dry_run:
        logger.info('百度 dry-run 通过'); return None
    tab.listen.start(targets='api/senddpass')
    tab.ele('css=#TANGRAM__PSP_11__smsTimer').click(by_js=True)
    res = tab.listen.wait(timeout=10).response.body
    logger.info(f'----百度----：{res}'); return res

def fenghuang(tab, browser, phone, dry_run=True):
    tab.get('https://user.ifeng.com/register/')
    pe = 'css=#root > div > div.index_main_x8Om1.clearfix.w1000 > div.index_formContent_IsGlh > div.index_box_tjcy1 > div.index_formList_miyat > div > div.index_innerWrapper_bc67f > div.index_userName_tlg6E.clearfix > label > div > div > input[type=text]'
    se = 'css=#root > div > div.index_main_x8Om1.clearfix.w1000 > div.index_formContent_IsGlh > div.index_box_tjcy1 > div.index_formList_miyat > div > div.index_innerWrapper_bc67f > div.index_vCode_SojNC.clearfix > div'
    tab.ele(pe).input(phone)
    if dry_run:
        logger.info('凤凰网 dry-run 通过'); return None
    tab.listen.start(targets='sendsms')
    tab.ele(se).click()
    res = tab.listen.wait(timeout=10).response.body
    logger.info(f'----凤凰网----：{res}'); return res

def ltyp(tab, browser, phone, dry_run=True):
    tab.get('https://pan.wo.cn/login')
    tab.ele('css=#pane-2 > form > div:nth-child(1) > div > div > input').input(phone)
    if dry_run:
        logger.info('联通云盘 dry-run 通过'); return None
    tab.listen.start(targets='sendMessageCodeBase')
    tab.ele('css=#pane-2 > form > div:nth-child(2) > div > div > div > span > span > div > div:nth-child(1)').click()
    res = tab.listen.wait(timeout=10).response.body
    logger.info(f'----联通云盘----：{res}'); return res

def tyyp(tab, browser, phone, dry_run=True):
    tab.get('https://cloud.189.cn/web/login.html')
    time.sleep(1)
    # 无头模式下 #j-jump-sms 位于隐藏的账号登录面板，普通 click 会报
    # "该元素没有位置及大小"，必须用 by_js=True 强制点击
    tab.ele('css=#tab-pw > span').click(by_js=True)
    time.sleep(0.5)
    tab.ele('css=#j-jump-sms').click(by_js=True)
    time.sleep(0.5)
    tab.ele('css=#dynamicUserName').input(phone)
    if dry_run:
        logger.info('天翼云盘 dry-run 通过'); return None
    tab.listen.start(targets='/sendSmsCode.do')
    tab.ele('css=#j-msg-verifyCode').click(by_js=True)
    res = tab.listen.wait(timeout=10).response.body
    logger.info(f'----天翼云盘----：{res}'); return res
