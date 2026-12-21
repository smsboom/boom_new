# boom

按网站分组的短信验证码自动化脚本仓库。**仅用于自有手机号的合规测试**，禁止用于他人号码。

## 安装

```bash
pip install -r requirements.txt
```

浏览器由 DrissionPage 驱动：GitHub Actions 使用 `/opt/google/chrome/google-chrome`（ubuntu-latest 预装 Chrome）；本地运行需确保能找到 Chrome 或 Edge，且为无头模式。

## 文件结构

| 文件 | 说明 |
|---|---|
| `common.py` | 浏览器创建、日志、成功判定、CSV 结果写入 |
| `site01.py` | 站点函数 1-10 |
| `site02.py` | 站点函数 11-20 |
| `site03.py` | 站点函数 21-30 |
| `site04.py` | 站点函数 31-40 |
| `site05.py` | 站点函数 41-50 |
| `site06.py` | 站点函数 51-60 |
| `site07.py` | 站点函数 61-70 |
| `site08.py` | 站点函数 71-80 |
| `site09.py` | 站点函数 81-90 |
| `site10.py` | 站点函数 91-100 |
| `site11.py` | 站点函数 101-110 |
| `site12.py` | 站点函数 111-120 |
| `site13.py` | 站点函数 121-130 |
| `site14.py` | 站点函数 131-140 |
| `site15.py` | 站点函数 141-150 |
| `site16.py` | 站点函数 151 |
| `main.py` | 入口，支持选择性运行 |
| `.github/workflows/input.yaml` | GitHub Actions 手动触发配置 |
| `result.csv` | 运行结果（追加，Excel 可直接打开） |
| `boom.log` | 运行日志（追加，单次运行以 RUN START 分隔） |

## 本地运行

```bash
python main.py --list                          # 查看站点序号，不运行
python main.py 19934565544                     # 默认 dry-run：只检查元素，不发短信
python main.py 19934565544 --confirm           # 真实发送
python main.py 19934565544 --scope 7            # 只跑第 7 个站点
python main.py 19934565544 --scope 11-20        # 跑第 11 到 20 个
python main.py 19934565544 --scope 21-30        # 跑第 21 到 30 个
python main.py 19934565544 --scope 31-40        # 跑第 31 到 40 个
python main.py 19934565544 --scope 41-50        # 跑第 41 到 50 个
python main.py 19934565544 --scope 51-60        # 跑第 51 到 60 个
python main.py 19934565544 --scope 61-70        # 跑第 61 到 70 个
python main.py 19934565544 --scope 71-80        # 跑第 71 到 80 个
python main.py 19934565544 --scope 81-90        # 跑第 81 到 90 个
python main.py 19934565544 --scope 91-100       # 跑第 91 到 100 个
python main.py 19934565544 --scope 101-110      # 跑第 101 到 110 个
python main.py 19934565544 --scope 111-120      # 跑第 111 到 120 个
python main.py 19934565544 --scope 121-130      # 跑第 121 到 130 个
python main.py 19934565544 --scope 131-140      # 跑第 131 到 140 个
python main.py 19934565544 --scope 141-150      # 跑第 141 到 150 个
python main.py 19934565544 --scope 151        # 跑第 151 个
python main.py 19934565544 --scope tyyp         # 按站点名跑一个
python main.py 19934565544 --scope tyyp,baidu   # 跑多个
```

`--scope` 支持：`all`（默认，全部 150 个）、单个序号、范围 `a-b`、站点名、逗号分隔多个（序号 / 范围 / 名字可混用，自动去重）。本地不加 `--confirm` 时只检查页面元素，不会发送短信。

## GitHub Actions

Actions → 左侧 `run_boom` → **Run workflow**，填手机号即可全量运行；`scope` 可填 `7`、`11-20`、`21-30`、`31-40`、`tyyp` 等，不填则跑全部。云端手动触发视为已确认，会真实发送。

运行结果在三个地方可见：
- **Run main.py** 步骤：实时打印每个站点的成功 / 失败与耗时
- **Show results in log** 步骤：回显本次运行日志和 CSV 最近 10 行
- **Artifacts**（Summary 页最底部）：下载 `result.csv` 和 `boom.log`

## 结果与判定

`result.csv` 每行一条：运行时间、手机号（仅后四位）、站点、状态（✅ 成功 / ❌ 失败）、耗时、返回或错误。文件持续追加，编码 `utf-8-sig`，Excel 双击打开中文不乱码。

`boom.log` 持续追加，每次运行前写入 `========== RUN START 时间 ==========`，回显时只显示最后一次运行的内容。

成功与否由 `common.py` 的 `judge_success()` **按响应内容判断**，不只看有没有拿到响应：
- 失败标志：`CaptchaRequired` / `需要验证码` / `图形验证码` / `RSP_CODE:6006` / `risk_control` / `isRisk:1` / `频次限制` / `安全限制` 等
- 成功标志：`success:true` / `errno:0` / `RSP_CODE:0000` / `result:0` / `smscode_len` / `发送成功` 等

站点风控和接口格式会变，若出现新的响应格式无法归类，把响应内容贴出来补一条规则即可。

## 优先组与跳过名单（2026-12-21）

`--scope all` 时先跑优先组（`main.py` 的 `PRIORITY`，共 15 个：baichuan、flowus、meike、zol、sony、baidu、xueqiu、webcsdn、acfun、jiuma、ibaotu、idcyq、edraw、yunshu、mathtool），再跑其余站点。原因：同一出口 IP 跑到后面信誉下降，验证码/风控更容易失败（实测前 38 个成功率约 63%，最后 38 个约 37%）；敏感站点放前面先过。序号和按名选择不受影响。

以下站点函数开头直接返回失败、不运行具体代码（原代码保留，删掉首行即可恢复）：
- 长期长超时失败：elecfans、tuanjie、businessai、madmen、wjs、guhai
- 重复站点（保留第一次出现的）：znz、wanxing2、doudou2
- 站点失效/无手机号入口（2026-12-21 实测）：lmt、yun88、youtang、hikvision、amishow、pic49、niaogebiji、doudou、baoyueai、paikev、kaola、lifevc、qyer、feemoo、moyan、jfbym、cnki、yuewen、bce、ysw、ahm、jiuwo、xcar、aiwengke、ppword、maopaoya、mijiazhi、luca、tongyi

成功判定已修正假成功：空响应/“错误”/明确失败内容（如操作失败、SendSms failed）判失败；空响应体站点（网易云游戏、xmind、婚车网）按 HTTP 状态码判定。下方成功率为全部历史统计，含修正前的假成功记录，仅供参考。

## 站点清单

状态为人工结论（✅/❌/⚠️ + 说明），成功率为 `result.csv` 全部历史按站点统计（成功次数 / 总次数），站点风控随时可能变化。

### `site01.py`（1-10）

| # | 函数 | 站点 | 状态 | 成功率 |
|---|---|---|---|---|
| 1 | aliyun | 阿里云 | ✅ | 71.4%（10/14） |
| 2 | baidu | 百度 | ❌ 失败 | 31.6%（6/19） |
| 3 | fenghuang | 凤凰网 | ✅ | 61.5%（8/13） |
| 4 | ltyp | 联通云盘 | ✅ | 50.0%（8/16） |
| 5 | tyyp | 天翼云盘 | ✅ | 75.0%（12/16） |
| 6 | xhs | 小红书 | ❌ 代码错误 | 50.0%（5/10） |
| 7 | xueqiu | 雪球 | ✅ | 63.6%（7/11） |
| 8 | juliang | 巨量 | ✅ | 70.0%（7/10） |
| 9 | tuxi | 兔喜 | ✅ | 88.9%（8/9） |
| 10 | shuidichou | 水滴筹 | ✅ 首页弹窗填号+勾协议+获取验证码（verify-code-send），Actions 实测 code:0 | 54.5%（6/11） |

### `site02.py`（11-20）

| # | 函数 | 站点 | 状态 | 成功率 |
|---|---|---|---|---|
| 11 | doubao | 豆包 | ❌ 代码错误 | 50.0%（4/8） |
| 12 | kye | 跨越速运 | ✅ 短信登录+勾协议+腾讯防水墙拼图（sprite裁切+slide_match），Actions 实测 code:0 | 42.9%（3/7） |
| 13 | webcsdn | CSDN 学院 | ✅ | 85.7%（6/7） |
| 14 | huoshanyq | 火山引擎 | ✅ 手机号+勾协议+获取验证码（mixtureLogin -> SendTelCode），Actions 实测 | 70.0%（7/10） |
| 15 | juren | 巨人网络 | ✅ | 100.0%（6/6） |
| 16 | kzxy | 孔子学院 | ✅ | 100.0%（6/6） |
| 17 | mita | 秘塔写作猫 | ✅ | 50.0%（4/8） |
| 18 | nfby | 南方泵业 | ✅ | 66.7%（6/9） |
| 19 | ydyp | 移动云盘 | ✅ 手机号+勾选 .code-sms-check-img-wrap+获取验证码，等5秒过阿里云滑块；Actions 实测 | 40.0%（6/15） |
| 20 | yiche | 易车 | ✅ | 100.0%（6/6） |

### `site03.py`（21-30）

| # | 函数 | 站点 | 状态 | 成功率 |
|---|---|---|---|---|
| 21 | leyuan233 | 233乐园 | ❌ 图形验证码风控 | 0.0%（0/5） |
| 22 | qyiliao | q医疗 | ✅ | 100.0%（5/5） |
| 23 | lmt | 指南者 | ❌ 已跳过（直接返回失败） | 25.0%（2/8） |
| 24 | sd | 闪德 | ✅ | 100.0%（5/5） |
| 25 | sftc | 顺丰同城 | ✅ | 100.0%（5/5） |
| 26 | wyyyx | 网易云游戏 | ✅ | 62.5%（5/8） |
| 27 | wjs | 网经社 | ❌ 已跳过（直接返回失败） | 18.2%（2/11） |
| 28 | ycy | 异次元 | ✅ | 100.0%（5/5） |
| 29 | yun88 | 云88 | ❌ 已跳过（直接返回失败） | 0.0%（0/7） |
| 30 | znz | 指南者(znz) | ❌ 已跳过（直接返回失败） | 0.0%（0/5） |


### `site04.py`（31-40）

| # | 函数 | 站点 | 状态 | 成功率 |
|---|---|---|---|---|
| 31 | aippt | AI PPT | ✅ 免费注册→切换短信验证码登录 | 27.3%（3/11） |
| 32 | aihaoji | AI好记 | ✅ aihaoji.com 右上「注册/登录」→ 验证码登录 → 手机号 → 获取验证码 → 阿里云拼图（先验校准表+分段实测，残差压到 3px 内）→ /api/v1/user/mobile/send_sms；首轮偶发 10310「验证码选择不正确」需重开一次，按 send_sms 的 code 0 判成功；Actions 实测 | 11.8%（4/34） |
| 33 | wanxing | 万兴 | ✅ 账号中心验证码登录 | 55.6%（5/9） |
| 34 | jiuyou | 九游 | ✅ 协议弹窗 + 接口判成功 | 75.0%（6/8） |
| 35 | youtang | 右糖 | ❌ 已跳过（直接返回失败） | 11.1%（1/9） |
| 36 | dmxm | 大米小米 | ✅ | 100.0%（6/6） |
| 37 | sina | 手机新浪 | ❌ 需要 MFA 验证 | 12.5%（1/8） |
| 38 | hikvision | 海康威视 | ❌ 已跳过（直接返回失败） | 0.0%（0/7） |
| 39 | wysz | 网易数字 | ✅ | 100.0%（6/6） |
| 40 | amishow | 跨境 | ❌ 已跳过（直接返回失败） | 0.0%（0/7） |

### `site05.py`（41-50）

| # | 函数 | 站点 | 状态 | 成功率 |
|---|---|---|---|---|
| 41 | acfun | AcFun | ✅ acfun.cn/reg/：手机号 → 勾 #reg-agree-item → 真实点击 span.get-text-code（JS click 无效，只认 CDP 鼠标事件；无头视口要先固定成 1440×1000 并把按钮 scrollIntoView，否则安全区只剩 774×498 会点空）→ /rest/web/login/sms/send 返回 {"result":0}；风控回 400002 表示要滑块，重开页面再来；Actions 实测 | 75.0%（6/8） |
| 42 | latexlive | LaTeX Live | ✅ 注册+阿里云滑块（云端 IP 通过） | 100.0%（5/5） |
| 43 | baoyueai | 包月AI | ❌ 已跳过（直接返回失败） | 0.0%（0/5） |
| 44 | cotticoffee | 库迪咖啡 | ✅ 联营合作页发码（本地会要图形验证码，云端 IP 通过） | 100.0%（5/5） |
| 45 | qingtu | 氢图 | ✅ 手机号→下一步 | 100.0%（5/5） |
| 46 | flowus | FlowUs息流 | ✅ 桌面视口右上角登录/注册→使用验证码登录→手机号→继续/注册，/captchas 发码；Actions 实测 | 55.6%（5/9） |
| 47 | pic49 | 演图网 | ❌ 已跳过（直接返回失败） | 0.0%（0/5） |
| 48 | ibiling | 笔灵AI | ✅ 手机号登录 | 100.0%（5/5） |
| 49 | doudou | 逗逗游戏 | ❌ 已跳过（直接返回失败） | 0.0%（0/6） |
| 50 | wenxiaobai | 问小白 | ✅ 手机号登录+腾讯防水墙 | 100.0%（5/5） |



### `site06.py`（51-60）

| # | 函数 | 站点 | 状态 | 成功率 |
|---|---|---|---|---|
| 51 | jiuma | 九马AI | ✅ `POST /front/user/sendLoginSmsCode` → code:200 | 71.4%（5/7） |
| 52 | dcbbs | 佰策地产文库 | ✅ `POST /Reg.aspx/GetUserSMSCode` → OK | 100.0%（5/5） |
| 53 | talkfun | 欢拓云 | ✅ ddddocr OCR → `POST /sms/send/captcha` → code:0 | 62.5%（5/8） |
| 54 | eventwang | 活动汪 | ✅ 右上角登录→手机短信登录→阿里云滑块→`POST /User/getRegistMobileVerify` | 75.0%（6/8） |
| 55 | paikev | 派克配音 | ❌ 已跳过（直接返回失败） | 0.0%（0/5） |
| 56 | ppt001 | 灵感严选 | ✅ 快速登录→弹窗右上角电脑图标→验证码登录→手机号→获取验证码（sendValidateCode）；Actions 实测 | 50.0%（3/6） |
| 57 | pdfjm | 笔熊分享 | ✅ `POST /api/tool/sendCodeOther` → code:1 | 60.0%（3/5） |
| 58 | meike | 美刻云直播 | ✅ 姓名张三+手机号+协议→获取验证码→阿里云 SLIDING 拖到最右→phone-code 发送成功；Actions 实测 | 44.4%（4/9） |
| 59 | souyun | 搜韵 | ✅ `POST /api/sms/v2/sendCode` → status:ok | 100.0%（5/5） |
| 60 | sdoc | 超级文档 | ✅ 手机号→继续→勾协议→发送验证码，DDP 倒计时判定 | 50.0%（3/6） |

### `site07.py`（61-70）

| # | 函数 | 站点 | 状态 | 成功率 |
|---|---|---|---|---|
| 61 | yiihuu | 翼狐(翼虎) | ✅ iframe 手机号→阿里云滑动条→`POST passport.../js-api.php` | 71.4%（5/7） |
| 62 | kaola | 考拉 | ❌ 已跳过（直接返回失败） | 0.0%（0/6） |
| 63 | heimaohui | 黑猫会 | ✅ `POST /api/userv2/sendCaptcha` → code:0 发送成功 | 100.0%（6/6） |
| 64 | c3yun | 3C云 | ❌ 干扰线图形验证码，ddddocr 识别不准 | 0.0%（0/7） |
| 65 | jcloud | 交大云 | ✅ `POST /api/contrib/captcha/` → 脱敏手机号 | 100.0%（6/6） |
| 66 | bemfa | 巴法云 | ✅ 注册即发码 `POST /v3/regisPhone` → code:0 | 100.0%（6/6） |
| 67 | youyan3d | 有言 | ✅ 其他登录方式→勾协议→`POST /user/mobile/send_sms_code/` | 75.0%（6/8） |
| 68 | qgyyzs | 环球医疗器械 | ✅ JSONP `/SendSmsYzm` → 发送成功 | 66.7%（4/6） |
| 69 | zuiyouliao | 最有料 | ✅ `POST /sendCode` → 操作成功 | 100.0%（6/6） |
| 70 | cttamsc | 乒协 | ✅ `POST /api/sms/sendMsg` → code:100 成功 | 66.7%（4/6） |

### `site08.py`（71-80）

| # | 函数 | 站点 | 状态 | 成功率 |
|---|---|---|---|---|
| 71 | renrendoc | 人人文库 | ✅ reg.html：#Content_txtMobile 手机号 → 点 #spansend 激活 → 算术图形码（原图 250×62，页面上缩到 100×33，取原图 ddddocr 多形态投票+符号归一，只提交形如 a+b 的结果，读不全就换一张）→ sendCode.html code:200；Actions 实测 | 25.0%（3/12） |
| 72 | gapc | 广州心理协会 | ✅ 纯接口 token→`user_verify_smscode` | 100.0%（9/9） |
| 73 | fanli | 返利网 | ✅ 4位图形码多尺度OCR；首次不发包等3秒再点；JSONP status:1 成功；Actions 实测 | 90.0%（9/10） |
| 74 | lifevc | 丽芙家居 | ❌ 已跳过（直接返回失败） | 11.1%（1/9） |
| 75 | qyer | 穷游网 | ❌ 已跳过（直接返回失败） | 0.0%（0/13） |
| 76 | haier | 海尔招聘 | ✅ base64 图验证码 a8 重试 | 70.0%（7/10） |
| 77 | abiz | 百卓 ERP | ✅ ddddocr.slide_match 定位百度 fcaptcha + 动态显示宽拖动，retCode 0；Actions 实测 | 50.0%（6/12） |
| 78 | guhai | 股海网 | ❌ 已跳过（直接返回失败） | 6.2%（1/16） |
| 79 | todesk | ToDesk | ✅ uc.todesk.com/mobile/login 手机号+协议+下一步 → vue-slider（0.86 缩放 + 拟人轨迹）→ 验证码已发送；Actions 实测 | 27.3%（3/11） |
| 80 | zol | 中关村在线 | ✅ service.zol.com.cn/user/login.php 短信登录：手机号+腾讯防水墙文字点选（sprite 字形多尺度+±12°旋转模板匹配）→ 获取动态密码 → quickSendCodeV2 info:ok；Actions 实测 | 21.4%（3/14） |

### `site09.py`（81-90）

| # | 函数 | 站点 | 状态 | 成功率 |
|---|---|---|---|---|
| 81 | onezh | 第一展会网 | ✅ 注册页图片验证码 OCR→`registerCode.asp` `states:ok` | 50.0%（3/6） |
| 82 | sony | 索尼中国 | ✅ login.sonystyle.com.cn/selfcare/register.html 新注册页：手机号+协议 → 阿里云拼图（非线性拖动，边拖边读拼图 x 闭环逼近；缺口用亮度-饱和度+轮廓梯度定位）→ /api/portal/user/sms/send code:200；Actions 实测 | 50.0%（4/8） |
| 83 | alo7 | 爱乐奇 | ✅ 点「立即注册」→ 图片验证码 ddddocr → POST /uniform_account/register/sms_verify_code 发激活码（本地实测通过） | 60.0%（6/10） |
| 84 | hstong | 华盛通 | ✅ 字符验证码 OCR→`rest/login/sms/code` `success:True` | 100.0%（5/5） |
| 85 | ibaotu | 包图网 | ✅ 阿里云纯滑动条拖到最右→`sendOutCodeNew` `status:1` | 71.4%（5/7） |
| 86 | moyan | 莫言AI | ❌ 已跳过（直接返回失败） | 0.0%（0/5） |
| 87 | mockplus | 慕客 | ✅ 阿里云滑动条按轨道宽拖 320px→`captchaVerifyResult:True` | 50.0%（3/6） |
| 88 | madmen | 广告狂人 | ❌ 已跳过（直接返回失败） | 0.0%（0/5） |
| 89 | feemoo | feemoo | ❌ 已跳过（直接返回失败） | 0.0%（0/5） |
| 90 | sspai | 少数派 | ✅ sspai.com/login：input.phone__input 填号 → 「登录 / 注册」→ 阿里云「点击验证」复选框（#aliyunCaptcha-checkbox-icon，点一下即过）→ /api/v1/user/phone/verify/code/login/verify/code/send 返回 error:0；风控升级成拼图时有闭环拖动兜底；Actions 实测 | 87.5%（7/8） |


### `site10.py`（91-100）

| # | 函数 | 站点 | 状态 | 成功率 |
|---|---|---|---|---|
| 91 | cnki | 中国知网 | ❌ 已跳过（直接返回失败） | 0.0%（0/5） |
| 92 | idcyq | 艺点意创 | ⚠️ 本地图形码 OCR 通过，云端未复现 | 33.3%（2/6） |
| 93 | jfbym | 金币云商 | ❌ 已跳过（直接返回失败） | 0.0%（0/5） |
| 94 | onezhlogin | 第一展会网（登录） | ✅ 原 d10 链路：`ValidateCodeReg.asp` 图 OCR → `#gaincode` → `{'states':'ok','message':'发送成功!'}` | 100.0%（5/5） |
| 95 | jsdesign | 即时设计 | ✅ js.design/login?type=register&by=phone：手机号（React 需 CDP 真实按键）+ 勾协议 → 下一步 → .get-code-btn → 阿里云拼图（缺口=亮度-饱和度+轮廓梯度 z 分数，滑块非线性映射用边拖边读拼图 x 闭环逼近）→ /backend/api/user/v1/authenticate/code/sms code:0；Actions 实测 | 16.7%（1/6） |
| 96 | jlc | 嘉立创 | ❌ 原 `#nc_1_n1z` 已下线，改阿里云滑条后仍风控 `102280` | 0.0%（0/5） |
| 97 | elecfans | 电子发烧友 | ❌ 已跳过（直接返回失败） | 0.0%（0/5） |
| 98 | niaogebiji | 鸟哥笔记 | ❌ 已跳过（直接返回失败） | 60.0%（3/5） |
| 99 | tuanjie | 团结网 | ❌ 已跳过（直接返回失败） | 0.0%（0/5） |
| 100 | zcool | 站酷 | ✅ 阿里云纯滑动条拖 336px → `{'result':True}` | 100.0%（5/5） |


### `site11.py`（101-110）

| # | 函数 | 站点 | 状态 | 成功率 |
|---|---|---|---|---|
| 101 | wanxing2 | 万兴科技 | ❌ 已跳过（直接返回失败） | 100.0%（5/5） |
| 102 | edraw | 亿图脑图 | ✅ 登录 iframe（`account.edrawsoft.cn/auth.html`）→ 手机验证 + 勾 `img.protocal-checkbox` → `mobile-captcha/send`（iframe 内须 JS 点击） | 85.7%（6/7） |
| 103 | cmdi | 中国医疗器械信息网 | ✅ 补齐用户名/密码/单位 + 勾注册声明后点 `span.hqyzm` → `/sms/getCode.do` `验证码已发送！` | 100.0%（5/5） |
| 104 | hepdxs | 中国大学生在线 | ⚠️ Authing 验证码登录 tab → 本地 `{'code':200,'message':'发送成功'}`，云端切 tab 后未抓到包 | 16.7%（1/6） |
| 105 | yonghong | 永洪社区 | ✅ Discuz 先弹图片验证码（`#image_verify_code` OCR）→ 再点一次 → `{'code':200,'data':'smssuccess'}` | 100.0%（5/5） |
| 106 | sangfor | 深信服合作伙伴门户 | ✅ 图形验证码是 blob 图（canvas 取字节 + OCR）→ 填图形码 → `sendMobileCaptchaRegister` | 100.0%（5/5） |
| 107 | modao | 墨刀 | ✅ `auth_box` 默认微信扫码，点 `div.login-way-icon.tel` 切手机登录 → `{'success':'验证码发送成功'}` | 100.0%（5/5） |
| 108 | doudou2 | 逗逗游戏伙伴 | ❌ 已跳过（直接返回失败） | 0.0%（0/4） |
| 109 | yuewen | 阶跃星辰（跃文） | ❌ 已跳过（直接返回失败） | 0.0%（0/4） |
| 110 | hhax | 韩红爱心慈善基金会 | ✅ 点选式文字验证用 ddddocr detection+classification 定位并按序真实点选（元素相对偏移），验证通过后再次点发送 → `{'code':0,'msg':'success'}` | 83.3%（5/6） |

### `site12.py`（111-120）

| # | 函数 | 站点 | 状态 | 成功率 |
|---|---|---|---|---|
| 111 | ccf | 中国计算机学会 | ⚠️ 注册页改版为 Vue SPA，原滑块下线，填表链路保留待适配 | 20.0%（1/5） |
| 112 | ysw | 钻石网 | ❌ 已跳过（直接返回失败） | 0.0%（0/5） |
| 113 | yunshu | 云书网 | ✅ 腾讯防水墙文字点选：ddddocr 检测+beta 逐字识别，拟人点选后确定；识别失败自动刷新重试 | 62.5%（5/8） |
| 114 | tjbb | 天天 | ✅ tjbb.com/user.php?act=register：#mobile_phone 手机号 + 数字图形码（112×37，captcha_verify.php?captcha=is_register_phone，必须页面内 canvas 取图，requests 直链拿到的是另一张）+ #captcha + #zphone → /sms.php?act=send&flag=register 返回 code:2；码面斜线干扰用「原图/2x/Otsu/反色 × 默认/ranges6」投票+同形字母折数字，每轮重载页面取新码；Actions 实测 | 14.3%（1/7） |
| 115 | ydl | 心理 | ✅ 两道图形码用 ele.src() 缓存取图+ddddocr 破解；未注册 Step1 后即发短信，已注册走短信登录第二道码 | 62.5%（5/8） |
| 116 | bacaoo | 拔草 | ✅ 真实 UA+首页 warm 绕 405，img.src 取图+ddddocr 过 4 位混合码，POST getcode error:0 发码成功 | 42.9%（3/7） |
| 117 | bce | 百度智能云 | ❌ 已跳过（直接返回失败） | 0.0%（0/5） |
| 118 | ziyi | 紫一商城 | ✅ 勾协议+img.src()缓存取图+ddddocr → POST /verify/sms.html code:0 发送成功 | 33.3%（2/6） |
| 119 | yunda | 韵达 | ✅ shadow DOM 填号→拼图滑块 ddddocr slide_match 定位+CDP 拟人拖→sendMessageValidImage code:200 | 83.3%（5/6） |
| 120 | fila | 斐乐 FILA | ❌ 原图形码下线，改弹极验 4 代滑块（轨迹加密），不硬攻 | 0.0%（0/5） |

### `site13.py`（121-130）

| # | 函数 | 站点 | 状态 | 成功率 |
|---|---|---|---|---|
| 121 | wutong58 | 58同城 | ❌ 点发送返回 code:2630 风控挑战（challengeToken），强风控不硬攻 | 44.4%（4/9） |
| 122 | bookschina | 中图网 | ❌ 点发送弹阿里云 CHECK_BOX 勾选验证（VerifyResult:False），不硬攻 | 0.0%（0/6） |
| 123 | yougou | 优购 | ❌ 点发送触发极验 slide3 滑块（api.geevisit.com），不硬攻 | 0.0%（0/6） |
| 124 | pinduoduo | 多多买菜 | ❌ 本地发码成功，云端 IP 触发 54001 需图形验证码 | 0.0%（0/8） |
| 125 | kongfz | 孔夫子旧书网 | ❌ 注册入口改版，点击后无 #phone 弹窗 | 0.0%（0/6） |
| 126 | jiuwo | 酒窝 | ❌ 已跳过（直接返回失败） | 0.0%（0/6） |
| 127 | ahm | 安徽博物院 | ❌ 已跳过（直接返回失败） | 0.0%（0/6） |
| 128 | xcar | 爱卡 | ❌ 已跳过（直接返回失败） | 0.0%（0/8） |
| 129 | hua | 花礼网 | ✅ 后台自动过极验 → POST /SmsAuthenCode/SendV3 返回「验证码已经发送到」 | 75.0%（6/8） |
| 130 | meifeiyi | 美非遗 | ✅ www.meifeiyi.com 右上「免费注册」（reg_fun 弹 aui 层，内嵌同源 reg.html）→ #phone_id 手机号 → #huoqu 免费获取验证码 → POST / m=wxsite&mod=reg&a=code&tel=… 返回 code:200 msg:success；接口参数在 body 里，需按 postData 匹配；Actions 实测 | 14.3%（1/7） |

### `site14.py`（131-140）

> 老脚本迁移，dry-run 实测元素定位。

| # | 函数 | 站点 | 状态 | 成功率 |
|---|------|------|------|--------|
| 131 | aiwengke | ai问客 | ❌ 已跳过（直接返回失败） | 0.0%（0/7） |
| 132 | kimi | KIMI | ✅ platform.kimi.com/login 手机号+网易易盾拼图滑块（本地实测通过） | 87.5%（7/8） |
| 133 | ppword | ppword | ❌ 已跳过（直接返回失败） | 0.0%（0/7） |
| 134 | xmind | xmind.cn | ✅ 阿里云点击复选框（run_js rect 修复），本地实测发码成功 | 50.0%（4/8） | 20.0%（1/5） |
| 135 | yunjibang | 云机帮 | ✅ anji-plus 拼图滑块（captcha.solve_slider），Actions 实测 code:0 | 50.0%（5/10） |
| 136 | jieqinwang | 婚车网 | ⚠️ 老脚本迁移，待实测 | 100.0%（7/7） |
| 137 | taoxinyun | 桃心云 | ✅ 控件改版适配（placeholder 定位），本地实测 R:0 Code:0 | 87.5%（7/8） |
| 138 | zhubajie | 猪八戒 | ✅ 填号+勾协议+点发送（接口 /api/register/sendregistercode，本地实测 success:True） | 50.0%（5/10） |
| 139 | baichuan | 百川 | ✅ 登录->手机号->阿里云滑块（captcha.solve_slider + CCORR 缺口检测），本地实测滑块通过 | 21.7%（5/23） |
| 140 | qingting | 蜻蜓 | ✅ 登录弹窗左上角电脑图标→注册 tab→填表单发码（errorno:0），Actions 实测成功 | 44.4%（4/9） |

### `site15.py`（141-150）

| # | 函数 | 站点 | 状态 | 成功率 |
|---|------|------|------|--------|
| 141 | businessai | businessai | ❌ 已跳过（直接返回失败） | 0.0%（0/7） |
| 142 | luca | luca | ❌ 已跳过（直接返回失败） | 0.0%（0/7） |
| 143 | minimax | MiniMax | ✅ 腾讯防水墙 iframe 拼图（run_js rect 修复），本地实测 success | 50.0%（4/8） | 25.0%（1/4） | 0.0%（0/1） |
| 144 | ms | ModelScope | ✅ 注册页 iframe 内表单：tel.input+原生 setter 提交 React 状态->勾协议->点发送->unify_process.do 发码（XHR hook 验证），本地实测请求已发出 | 87.5%（7/8） |
| 145 | maopaoya | 冒泡鸭 | ❌ 已跳过（直接返回失败） | 0.0%（0/7） |
| 146 | shangliao | 商量 | ⚠️ 老脚本迁移，待实测 | 0.0%（0/7） |
| 147 | mijiazhi | 蜜汁ai | ❌ 已跳过（直接返回失败） | 0.0%（0/7） |
| 148 | tongyi | 通义星辰 | ❌ 已跳过（直接返回失败） | 0.0%（0/7） |
| 149 | zaomeng | 造梦次元 | ✅ dreama.fun/mine 登录→range 拼图滑块（value=gap_x-piece_x0），Actions 实测 code:0 | 40.0%（4/10） |
| 150 | feishu | 飞书 | ✅ ask.feishu.cn/guest 打开等 5 秒：登录框自动弹出就用，没弹点右上角小头像唤起 → 手机号 → 勾隐私政策 → 发送验证码 → /accounts/auth/code/apply 返回 code:0；须伪装桌面 UA（否则风控 4401）；Actions 实测 | 10.0%（1/10） |
| 151 | mathtool | 睿知云 | ⚠️ 新建待验证（本地 sendSMS 返回 result:False，服务端待确认） | 80.0%（4/5） |

新增站点：在对应 `site0N.py` 末尾追加 `func(tab, browser, phone, dry_run=True)` 形式的函数，再到 `main.py` 的 `SITES` 清单里登记即可。失败的函数保留位置，在日志里打印失败原因，不影响其他站点运行。
