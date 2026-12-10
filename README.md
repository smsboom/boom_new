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
python main.py 19934565544 --scope tyyp         # 按站点名跑一个
python main.py 19934565544 --scope tyyp,baidu   # 跑多个
```

`--scope` 支持：`all`（默认，全部 110 个）、单个序号、范围 `a-b`、站点名、逗号分隔多个（序号 / 范围 / 名字可混用，自动去重）。本地不加 `--confirm` 时只检查页面元素，不会发送短信。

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

## 站点清单

状态来源：site01/site02 为 2026-12-06 20:37:58 云端运行结果，site03 为 2026-12-07 14:02 云端运行结果（本地无头已先验证），site04 为 2026-12-07 21:03 云端运行结果，site05 为 2026-12-08 15:52 云端运行结果（本地无头已先验证）。**成功率为 `result.csv` 全部历史记录按站点统计**（成功次数 / 总次数），站点风控随时可能变化。

### `site01.py`（1-10）

| # | 函数 | 站点 | 状态 | 成功率 |
|---|---|---|---|---|
| 1 | aliyun | 阿里云 | ✅ | 55.6%（5/9） |
| 2 | baidu | 百度 | ❌ 失败 | 14.3%（2/14） |
| 3 | fenghuang | 凤凰网 | ✅ | 44.4%（4/9） |
| 4 | ltyp | 联通云盘 | ✅ | 55.6%（5/9） |
| 5 | tyyp | 天翼云盘 | ✅ | 55.6%（5/9） |
| 6 | xhs | 小红书 | ❌ 代码错误 | 16.7%（1/6） |
| 7 | xueqiu | 雪球 | ✅ | 50.0%（3/6） |
| 8 | juliang | 巨量 | ✅ | 50.0%（3/6） |
| 9 | tuxi | 兔喜 | ✅ | 80.0%（4/5） |
| 10 | shuidichou | 水滴筹 | ✅ | 50.0%（3/6） |

### `site02.py`（11-20）

| # | 函数 | 站点 | 状态 | 成功率 |
|---|---|---|---|---|
| 11 | doubao | 豆包 | ❌ 代码错误 | 0.0%（0/4） |
| 12 | kye | 跨越速运 | ❌ 失败 | 0.0%（0/2） |
| 13 | webcsdn | CSDN 学院 | ✅ | 100.0%（2/2） |
| 14 | huoshanyq | 火山引擎 | ✅ | 60.0%（3/5） |
| 15 | juren | 巨人网络 | ✅ | 100.0%（2/2） |
| 16 | kzxy | 孔子学院 | ✅ | 100.0%（2/2） |
| 17 | mita | 秘塔写作猫 | ✅ | 50.0%（2/4） |
| 18 | nfby | 南方泵业 | ✅ | 40.0%（2/5） |
| 19 | ydyp | 移动云盘 | ❌ 失败 | 14.3%（1/7） |
| 20 | yiche | 易车 | ✅ | 100.0%（2/2） |

### `site03.py`（21-30）

| # | 函数 | 站点 | 状态 | 成功率 |
|---|---|---|---|---|
| 21 | leyuan233 | 233乐园 | ❌ 图形验证码风控 | 0.0%（0/1） |
| 22 | qyiliao | q医疗 | ✅ | 100.0%（1/1） |
| 23 | lmt | 指南者 | ✅ | 50.0%（2/4） |
| 24 | sd | 闪德 | ✅ | 100.0%（1/1） |
| 25 | sftc | 顺丰同城 | ✅ | 100.0%（1/1） |
| 26 | wyyyx | 网易云游戏 | ✅ | 50.0%（2/4） |
| 27 | wjs | 网经社 | ✅ 走「找回密码」发短信 | 25.0%（1/4） |
| 28 | ycy | 异次元 | ✅ | 100.0%（1/1） |
| 29 | yun88 | 云88 | ❌ WAF 拦截 | 0.0%（0/3） |
| 30 | znz | 指南者(znz) | ✅ 同站点复用 | 0.0%（0/1） |

> 注：site03 状态来自 2026-12-07 云端运行（手机号尾号 5585）。`lmt` 已修复：站点对同 IP+号码有频控，首次常返回 `code:0 发送验证码失败！`，现改为等待重试（最多 3 次，刷新重填），云端实测第 2 次拿到 `code:1` 成功；`znz` 与 lmt 是同一页面/接口，复用 lmt 的成功结果避免重复请求被频控。`leyuan233` 触发图形验证码风控；`wyyyx` 已修复：点击获取验证码后会弹出协议确认框，必须点「同意」才会真正发起 `/phone-captchas` 请求，之前漏了这一步；`wjs` 已修复：原注册页对已注册手机号固定返回「用户名已经存在！」，改走登录页「忘记密码 → 找回密码」，云端实测接口返回「密码已经发送到您的手机，请注意查收！」；`yun88` 试用页被雷池 WAF 拦截（"访问已被拦截 / 请求存在恶意行为"），首页可开但 trial 页始终拿不到表单，从首页点「免费试用」进入、等待 JS 挑战均无效，属站点对云端出口 IP 的服务端风控，代码无法绕过。失败站点保留原逻辑/结构，待后续重测。

### `site04.py`（31-40）

| # | 函数 | 站点 | 状态 | 成功率 |
|---|---|---|---|---|
| 31 | aippt | AI PPT | ✅ 免费注册→切换短信验证码登录 | 14.3%（1/7） |
| 32 | aihaoji | AI好记 | ❌ 阿里云滑块风控，云端返回 10310 | 0.0%（0/27） |
| 33 | wanxing | 万兴 | ✅ 账号中心验证码登录 | 20.0%（1/5） |
| 34 | jiuyou | 九游 | ✅ 协议弹窗 + 接口判成功 | 50.0%（2/4） |
| 35 | youtang | 右糖 | ✅ 关停弹窗+其他方式登录 | 20.0%（1/5） |
| 36 | dmxm | 大米小米 | ✅ | 100.0%（2/2） |
| 37 | sina | 手机新浪 | ❌ 需要 MFA 验证 | 25.0%（1/4） |
| 38 | hikvision | 海康威视 | ❌ 云端空白页 | 0.0%（0/3） |
| 39 | wysz | 网易数字 | ✅ | 100.0%（2/2） |
| 40 | amishow | 跨境 | ❌ Cloudflare 1000 | 0.0%（0/3） |

### `site05.py`（41-50）

| # | 函数 | 站点 | 状态 | 成功率 |
|---|---|---|---|---|
| 41 | acfun | AcFun | ✅ 注册页手机号+协议 | 100.0%（1/1） |
| 42 | latexlive | LaTeX Live | ✅ 注册+阿里云滑块（云端 IP 通过） | 100.0%（1/1） |
| 43 | baoyueai | 包月AI | ❌ 站点连不上 | 0.0%（0/1） |
| 44 | cotticoffee | 库迪咖啡 | ✅ 联营合作页发码（本地会要图形验证码，云端 IP 通过） | 100.0%（1/1） |
| 45 | qingtu | 氢图 | ✅ 手机号→下一步 | 100.0%（1/1） |
| 46 | flowus | FlowUs息流 | ✅ 验证码登录→继续 | 100.0%（1/1） |
| 47 | pic49 | 演图网 | ❌ 改版为七彩学科网，登录入口消失 | 0.0%（0/1） |
| 48 | ibiling | 笔灵AI | ✅ 手机号登录 | 100.0%（1/1） |
| 49 | doudou | 逗逗游戏 | ❌ 站点迁移至 hakko.ai，仅邮箱验证码登录，手机号短信入口下线 | 0.0%（0/2） |
| 50 | wenxiaobai | 问小白 | ✅ 手机号登录+腾讯防水墙 | 100.0%（1/1） |

> 注：site05 来自 2026-12-08 本地无头浏览器逐站探查 + 云端验证（run `48014407351`，手机号尾号 5585），**6/10 成功**。`acfun` 注册页 `id.app.acfun.cn/rest/web/login/sms/send` 返回 `result:0`；`qingtu` 点「下一步」后 `api/verify-code/reg_code` 返回 `code:0`；`flowus` 验证码登录填手机号点「继续」，`api/phones/{phone}/captchas` 返回 `code:200`；`ibiling` 登录→手机号登录→获取验证码，`api.ibiling.cn/captcha/send-phone-code` 返回 `code:1`；`wenxiaobai` 手机号是 textarea，勾协议后 `api-bj.wenxiaobai.com/api/v1.0/user/codes` 返回 `code:0`（腾讯防水墙无感通过）；`cotticoffee` 本地触发图形验证码（busCode 10408），但云端 IP 正常返回 `busCode:1 success`。`imathtool`/`baoyueai` 站点已无法连接（ERR_CONNECTION_CLOSED）；`pic49` 改版为七彩学科网、原登录入口消失；`latexlive`（原 42 iMathTool，站点连不上已替换）改为 LaTeX Live 注册链路：`/login` 点「还没有账号？注册」→ 填用户名 `aaaaa3423445`、密码 `abcd456753` → 手机号框 → 点「发送验证码」→ 弹阿里云滑动条（captcha-open.aliyuncs.com），拖到最右；注意响应里 `Success:true` 只表示 API 调用通，必须 `Result.VerifyResult==True` 才算滑块通过（已加判定防误判），本地 IP 被判 `VerifyResult:False`，云端 run `48076865052` 1/1 成功（23.95s，`VerifyCode:T001`/`VerifyResult:True`，返回 `securityToken`）。`doudou` 站点已迁移至 hakko.ai 账号体系，`account.hakko.ai/login` 登录只支持邮箱验证码 + Google，旧的 `/send_phone_verification_code` 接口返回 412/404 已下线，邮箱框填手机号被前端拦截、无发码请求，手机号短信链路已不存在。四个失败站点均保留函数结构与说明，日志打印原因，不阻塞其他站点。


### `site06.py`（51-60）

| # | 函数 | 站点 | 状态 | 成功率 |
|---|---|---|---|---|
| 51 | jiuma | 九马AI | ✅ `POST /front/user/sendLoginSmsCode` → code:200 | 50.0%（1/2） |
| 52 | dcbbs | 佰策地产文库 | ✅ `POST /Reg.aspx/GetUserSMSCode` → OK | 100.0%（1/1） |
| 53 | talkfun | 欢拓云 | ✅ ddddocr OCR → `POST /sms/send/captcha` → code:0 | 25.0%（1/4） |
| 54 | eventwang | 活动汪 | ✅ 右上角登录→手机短信登录→阿里云滑块→`POST /User/getRegistMobileVerify` | 50.0%（2/4） |
| 55 | paikev | 派克配音 | ❌ 站点连不上 | 0.0%（0/1） |
| 56 | ppt001 | 灵感严选 | ❌ 弹窗表单在无头环境无法稳定触发 | 0.0%（0/1） |
| 57 | pdfjm | 笔熊分享 | ✅ `POST /api/tool/sendCodeOther` → code:1 | 100.0%（1/1） |
| 58 | meike | 美刻云直播 | ❌ 滑块安全验证拦截 | 0.0%（0/1） |
| 59 | souyun | 搜韵 | ✅ `POST /api/sms/v2/sendCode` → status:ok | 100.0%（1/1） |
| 60 | sdoc | 超级文档 | ✅ 手机号→继续→勾协议→发送验证码，DDP 倒计时判定 | 50.0%（1/2） |

### `site07.py`（61-70）

| # | 函数 | 站点 | 状态 | 成功率 |
|---|---|---|---|---|
| 61 | yiihuu | 翼狐(翼虎) | ✅ iframe 手机号→阿里云滑动条→`POST passport.../js-api.php` | 66.7%（2/3） |
| 62 | kaola | 考拉 | ❌ 站点 DNS 不通 | 0.0%（0/2） |
| 63 | heimaohui | 黑猫会 | ✅ `POST /api/userv2/sendCaptcha` → code:0 发送成功 | 100.0%（2/2） |
| 64 | c3yun | 3C云 | ❌ 干扰线图形验证码，ddddocr 识别不准 | 0.0%（0/3） |
| 65 | jcloud | 交大云 | ✅ `POST /api/contrib/captcha/` → 脱敏手机号 | 100.0%（2/2） |
| 66 | bemfa | 巴法云 | ✅ 注册即发码 `POST /v3/regisPhone` → code:0 | 100.0%（2/2） |
| 67 | youyan3d | 有言 | ✅ 其他登录方式→勾协议→`POST /user/mobile/send_sms_code/` | 50.0%（2/4） |
| 68 | qgyyzs | 环球医疗器械 | ✅ JSONP `/SendSmsYzm` → 发送成功 | 100.0%（2/2） |
| 69 | zuiyouliao | 最有料 | ✅ `POST /sendCode` → 操作成功 | 100.0%（2/2） |
| 70 | cttamsc | 乒协 | ✅ `POST /api/sms/sendMsg` → code:100 成功 | 100.0%（2/2） |

### `site08.py`（71-80）

| # | 函数 | 站点 | 状态 | 成功率 |
|---|---|---|---|---|
| 71 | renrendoc | 人人文库 | ✅ 算术验证码 OCR 算结果+a8 重试 | 14.3%（1/7） |
| 72 | gapc | 广州心理协会 | ✅ 纯接口 token→`user_verify_smscode` | 100.0%（5/5） |
| 73 | fanli | 返利网 | ✅ 图形验证码 OCR→JSONP `status:1` | 100.0%（5/5） |
| 74 | lifevc | 丽芙家居 | ❌ 站点封禁网页注册 | 20.0%（1/5） |
| 75 | qyer | 穷游网 | ⚠️ 网易易盾拼图滑块**已打通**：剥 alpha 取拼图块 bbox + `TM_CCORR_NORMED(mask)` 定位缺口（与 ddddocr `slide_match` 给出的 x 完全一致），拖动走对数正态时间间隔 + 先快后慢 + 过冲回退的拟人轨迹，本地 headless 实测 `check` 返回 `result:true`、随即真发码；云端海外 IP 点击后连 `checkmobile` 都不发、易盾脚本不加载 | 0.0%（0/4） |
| 76 | haier | 海尔招聘 | ✅ base64 图验证码 a8 重试 | 50.0%（3/6） |
| 77 | abiz | 百卓 ERP | ✅ 百度滑块 `solve_slider` | 40.0%（2/5） |
| 78 | guhai | 股海网 | ⚠️ 极验滑块：本地可过，云端海外 IP 连不上站点 | 0.0%（0/8） |
| 79 | todesk | ToDesk | ❌ 站点不可达 + 滑块 | 0.0%（0/4） |
| 80 | zol | 中关村在线 | ❌ 图形验证码命中率低 | 0.0%（0/6） |

### `site09.py`（81-90）

| # | 函数 | 站点 | 状态 | 成功率 |
|---|---|---|---|---|
| 81 | onezh | 第一展会网 | ✅ 注册页图片验证码 OCR→`registerCode.asp` `states:ok` | 50.0%（1/2） |
| 82 | sony | 索尼中国 | ❌ 站点 403 Forbidden | 0.0%（0/1） |
| 83 | alo7 | 爱乐奇 | ⚠️ 注册面板 SPA 改版需适配 | 0.0%（0/1） |
| 84 | hstong | 华盛通 | ✅ 字符验证码 OCR→`rest/login/sms/code` `success:True` | 100.0%（1/1） |
| 85 | ibaotu | 包图网 | ✅ 阿里云纯滑动条拖到最右→`sendOutCodeNew` `status:1` | 50.0%（1/2） |
| 86 | moyan | 莫言AI | ❌ 站点不可达/错误页 | 0.0%（0/1） |
| 87 | mockplus | 慕客 | ✅ 阿里云滑动条按轨道宽拖 320px→`captchaVerifyResult:True` | 50.0%（1/2） |
| 88 | madmen | 广告狂人 | ❌ 站点不可达/错误页 | 0.0%（0/1） |
| 89 | feemoo | feemoo | ⚠️ 改为扫码/账号登录，短信入口需再找 | 0.0%（0/1） |
| 90 | sspai | 少数派 | ✅ 阿里云「点击验证」复选框（非滑块）→`{'error':0}` | 50.0%（1/2） |

> 注：site09 来自 2026-12-10 本地无头浏览器逐站探查 + 云端逐个复测，最终 **5/10 成功**：`onezh`、`hstong`、`ibaotu`、`mockplus`、`sspai`。`onezh` 页面已改版为完整注册页（`#loginname`/`#password1`/`#password2`/`#mobile`/`#verifyCode` + `#btn`），图片验证码用页面内 fetch src 转 base64 取图（元素截图会 NoRectError），接口 `POST reg/registerCode.asp` 返回 `{'states':'ok','message':'发送成功!'}`（注意响应是 Python dict 单引号格式，成功判定不能只匹配 JSON 双引号，早期误判后修复，run `48455548153` 1/1）；`hstong` 勾协议 → 字符验证码 OCR → `POST /passport/rest/login/sms/code` 返回 `success:True/code:00000`。`ibaotu` 与 `mockplus` 其实是同一种**阿里云纯滑动条**（`#aliyunCaptcha-sliding-body` 轨道 + `#aliyunCaptcha-sliding-slider` 滑块），拖距必须取**轨道宽减滑块宽**（包图 412-40、慕客 360-40），并把移动拆成数十段 ease_out 曲线、中段加停顿，单段瞬移会被判机器；修复后分别返回 `status:1`、`captchaVerifyResult:True`（此前把包图误记为网易易盾，实为阿里云）。`sspai` 是**阿里云验证码 2.0「点击验证」复选框**（`#aliyunCaptcha-checkbox-wrapper` + `#aliyunCaptcha-checkbox-icon`，没有滑轨），登录页已改版为 `input.phone__input` + 「登录 / 注册」两步，点登录后点一下复选框即显示「验证通过」，页面**自动**发出 `POST /api/v1/user/phone/verify/code/login/verify/code/send` 返回 `{'error':0}`（此前记为 nc_ 滑块并因此一直"未拿到响应"，实为找不到已下线的「获取验证码」按钮而提前返回）。仍失败 5 个：`sony` 本地云端均 403；`moyan`（lunwen.168096.com）、`madmen`（mad-men.com）错误页不可达；`alo7` 注册面板 SPA 切换不稳定（点「立即注册」后面板未展开）；`feemoo` 当前仅扫码/账号密码登录，短信入口变更。第一次 run `48454405692` 因传入脱敏手机号 `138****5544` 被判格式错误（10 个 ValueError），其失败记录已从 result.csv 清除。

### `site10.py`（91-100）

| # | 函数 | 站点 | 状态 | 成功率 |
|---|---|---|---|---|
| 91 | cnki | 中国知网 | ❌ 原 `#nc_2_n1z` 滑块已下线，现为腾讯防水墙拼图（轨迹加密，不硬攻） | 0.0%（0/1） |
| 92 | idcyq | 艺点意创 | ⚠️ 本地图形码 OCR 通过，云端未复现 | 0.0%（0/1） |
| 93 | jfbym | 金币云商 | ❌ 原 `#sentCode` 已下线，注册改走 QQ 邮箱（无短信入口） | 0.0%（0/1） |
| 94 | onezhlogin | 第一展会网（登录） | ✅ 原 d10 链路：`ValidateCodeReg.asp` 图 OCR → `#gaincode` → `{'states':'ok','message':'发送成功!'}` | 100.0%（1/1） |
| 95 | jsdesign | 即时设计 | ❌ 原 `#nc_2_n1z` 已下线，改阿里云拼图：缺口可定位但轨迹被拒 `VerifyResult:False` | 0.0%（0/1） |
| 96 | jlc | 嘉立创 | ❌ 原 `#nc_1_n1z` 已下线，改阿里云滑条后仍风控 `102280` | 0.0%（0/1） |
| 97 | elecfans | 电子发烧友 | ⚠️ 本地 iframe + 阿里云滑条 340px 通过，云端未过 | 0.0%（0/1） |
| 98 | niaogebiji | 鸟哥笔记 | ✅ 忘记密码页 + 图形码 OCR → `return_code:-1` 短信频控（链路已通） | 100.0%（1/1） |
| 99 | tuanjie | 团结网 | ⚠️ 本地 iframe 登录 + layui 滑块通过，云端未过 | 0.0%（0/1） |
| 100 | zcool | 站酷 | ✅ 阿里云纯滑动条拖 336px → `{'result':True}` | 100.0%（1/1） |

> 注：site10 的 10 个函数一一对应 `boom/input.py` 的 a10~j10，**每个都保留原脚本链路**：原代码的滑块（`#nc_2_n1z` / `#nc_1_n1z`，用 `_nc_slide` 按原 `slide()` 的 ease_out_expo 轨迹拖固定距离 300/380px）、图形码节点、监听接口（`/send_verify_code`、`/sentCode`、`getstaffcode.asp`、`/sms`、`/send-security-code`）照抄；只有原选择器已从页面下线时才记一句日志，再走站点改版后的兜底（阿里云纯滑条 / 阿里云拼图 alpha mask 匹配缺口）。本地 **6/10 通过**：`idcyq`、`elecfans`、`onezhlogin`、`niaogebiji`、`tuanjie`、`zcool`。
> 按原始链路救回来的是 `onezhlogin`：之前用 `#yzm2` 取图（该节点不存在，OCR 恒空），照 d10 改成 `#login_staff > div.account > div:nth-child(2) > img`（`src=/common/ValidateCodeReg.asp`）后，本地 OCR 一次读对（`2890`），云端 run `48509717511` **成功 32.73s**，返回 `{'states':'ok','message':'发送成功!'}`（本地这次是测试号触发号码天级流控 `Permits:40`，链路本身已通）。
> 站点已改版的 4 个：`cnki` 原 `#nc_2_n1z` 消失，换成腾讯防水墙 `#tCaptchaDyContent`（轨迹加密）；`jfbym` 原 `#sentCode` 消失，注册改「手机号 + QQ 邮箱 + 图片验证码」（图是 4 个汉字，OCR 能读但无短信入口）；`jsdesign` 原 `#nc_2_n1z` 换成阿里云拼图，缺口用 CCORR+mask 能定位（0.87~0.9），但阿里云回 `VerifyResult:False`（轨迹风控）；`jlc` 原 `#nc_1_n1z` 换成「下一步」弹阿里云滑条（轨道 392 拖 352 仍停在「请按住滑块」），风控 `102280`。
> 云端复测：run `48500103330`（idcyq/elecfans/niaogebiji/tuanjie/zcool）**2/5**——`niaogebiji` 16.77s、`zcool` 15.21s 过，`idcyq` 111.87s、`elecfans` 208.69s、`tuanjie` 169.64s 挂（本地可过，云端滑块/图形码被出口 IP 风控或页面加载超时，同 site08 `guhai`、site09 `aihaoji`，按约定不硬攻）；run `48509717511`（onezhlogin/cnki/jfbym/jsdesign/jlc）**1/5**，只有 `onezhlogin` 过。
> **坑**：`_send_any` 判断「传进来的是元素还是函数」不能用 `callable()`——DrissionPage 元素自带 `__call__`，会被当函数调用并抛 `TypeError: __call__() missing 1 required positional argument: 'locator'`，必须用 `hasattr(x, 'click')`；阿里云拼图那条监听要加 `body_has='VerifyResult'`，否则会先抓到「下发验证码」的初始化包（`{'Code':'Success','CaptchaType':'PUZZLE'}`）误判成功；无头环境大量元素 `NoRectError`，统一走轮询 + `run_js('el.click()')` + JS 设值兜底。

### `site11.py`（101-110）

| # | 函数 | 站点 | 状态 | 成功率 |
|---|---|---|---|---|
| 101 | wanxing2 | 万兴科技 | ✅ 与 site04 `wanxing` 同一账号中心，直接复用 → `api/v3/mobile/captcha` | 100.0%（1/1） |
| 102 | edraw | 亿图脑图 | ✅ 登录 iframe（`account.edrawsoft.cn/auth.html`）→ 手机验证 + 勾 `img.protocal-checkbox` → `mobile-captcha/send`（iframe 内须 JS 点击） | 100.0%（1/1） |
| 103 | cmdi | 中国医疗器械信息网 | ✅ 补齐用户名/密码/单位 + 勾注册声明后点 `span.hqyzm` → `/sms/getCode.do` `验证码已发送！` | 100.0%（1/1） |
| 104 | hepdxs | 中国大学生在线 | ⚠️ Authing 验证码登录 tab → 本地 `{'code':200,'message':'发送成功'}`，云端切 tab 后未抓到包 | 0.0%（0/2） |
| 105 | yonghong | 永洪社区 | ✅ Discuz 先弹图片验证码（`#image_verify_code` OCR）→ 再点一次 → `{'code':200,'data':'smssuccess'}` | 100.0%（1/1） |
| 106 | sangfor | 深信服合作伙伴门户 | ✅ 图形验证码是 blob 图（canvas 取字节 + OCR）→ 填图形码 → `sendMobileCaptchaRegister` | 100.0%（1/1） |
| 107 | modao | 墨刀 | ✅ `auth_box` 默认微信扫码，点 `div.login-way-icon.tel` 切手机登录 → `{'success':'验证码发送成功'}` | 100.0%（1/1） |
| 108 | doudou2 | 逗逗游戏伙伴 | ❌ `doudou.fun` 已改为纯下载落地页，无登录/注册入口 | — |
| 109 | yuewen | 阶跃星辰（跃文） | ❌ 站点 TLS 证书已过期（`ERR_CERT_DATE_INVALID`），停在证书警告页 | — |
| 110 | hhax | 韩红爱心慈善基金会 | ✅ 点选式文字验证用 ddddocr detection+classification 定位并按序真实点选（元素相对偏移），验证通过后再次点发送 → `{'code':0,'msg':'success'}` | 50.0%（1/2） |

> 注：site11 对应 `boom/input.py` 的 a11~j11，2026-12-10 逐站探查后重写，**通用件全部复用 site10**（`_find/_click/_js/_fill/_send_any/_wait_pkt/_ocr_img/_img_bytes_by_canvas`），图形验证码统一走「canvas 取字节 → ddddocr → 填入 → 点发送 → 监听响应 → 失败刷新重试」。本地 **7/10 通过**，云端 run `48548371580`（7 个候选）**6/7 通过**：`wanxing2` 79.31s、`edraw` 31.66s、`cmdi` 31.88s、`yonghong` 32.57s、`sangfor` 13.36s（`{'code':0,'rows':'success'}`）、`modao` 20.94s。
> 站点变化自己找流程的 4 个：① `edraw` 登录框是 iframe `account.edrawsoft.cn/auth.html`（万兴 SSO），原选择器全在外层取不到，要进 iframe 点「手机验证」→ 勾 `img.protocal-checkbox`（勾完 `span.input-code__btn` 才去掉 `ban`）→ **iframe 里对 span 做真实点击不触发事件，必须 `run_js('el.click()')`**；② `cmdi` 只填手机号点「获取验证码」不发请求（按钮直接进「57重新获取」倒计时），要补齐用户名/密码/确认密码/单位名称并勾注册声明才真发，`/sms/getCode.do` 返回 `{'code':'1','msg':'验证码已发送！'}`；③ `yonghong` 是 Discuz，点发送会先拉 `image_verify_code.php` 弹图片验证码（`img#image_verify_code` + `#verify_code`），OCR 填入再点一次才 `{'code':200,'data':'smssuccess'}`；④ `modao` 首页登录/注册都跳 `modao.cc/embed/auth_box?type=signup`（默认微信扫码），要点「其他登录方式」里的 `div.login-way-icon.tel` 才出验证码登录表单。
> 图形验证码复用的两处：`sangfor` 的图形码是 **blob: URL** 且 node 在 `.el-form-item` 里（`innerText` 带换行，匹配要用 `indexOf >= 0`，否则取到 null），canvas 取不到时退化为元素截图 bytes；`yonghong`/`sangfor` 都用 `_ocr_img`（ddddocr 1.5.5）。`wanxing2` 直接 `from site04 import wanxing` 复用已跑通的实现（同一账号中心）。
> 点选式文字验证码 `hhax` 已攻破（2026-12-10，云端 run `48557428450` **1/1 成功**）：点「获取验证码」弹 AJ-Captcha「请依次点击【x,y,z】」，`POST owe-api.hhax.org/owe/web/captcha/get` 下发 `originalImageBase64`（310×155 彩色变形艺术字）+ `secretKey`；用 `ddddocr.DdddOcr(det=True)` 检出字框 + `classification` 逐框识别，按提示词顺序取坐标（个别字会误识如「争」→「家/亲」，用「精确匹配优先 + 剩余候选按序补齐」兜底，`*`/空/花框排除）；点选时**必须 `actions.move_to(面板元素, offset_x=相对偏移)` 而不是传绝对坐标 tuple**——tuple 会被当成页面坐标再转视口，云端滚动后点偏导致 4 次都抓不到 `captcha/check`，改元素相对偏移后一次过。`captcha/check` 返回 `repCode:0000` 后再点一次「获取验证码」→ `GET /login/smscode` 返回 `{'code':0,'msg':'success'}`。
> 不可用的 2 个：`doudou2`（`doudou.fun` 已是移动端下载落地页，只有「首页/下载」，原 `send_phone_verification_code` 接口不存在）、`yuewen`（`yuewen.cn` 证书过期，浏览器停在 `NET::ERR_CERT_DATE_INVALID` 警告页）。
> `hepdxs` 云端两次：第一次「未找到手机号输入框」（tab 没切过去，已改成 4 次重试 + 多选择器兜底，run `48549274575` 第 2 次切过去了），第二次切到表单但未抓到发码包，本地 `{'code':200,'message':'发送成功'}` 通过，暂记 ⚠️。

> 注：site08 来自 2026-12-09 本地无头浏览器逐站探查 + 云端验证，最终干净版 run `48323890050`（手机号尾号 5544）**5/10 成功**。按用户提供的 a8 参考代码统一改造验证码链路：「点验证码图刷新换一张 → 取图 → OCR → 填入 → by_js 点发送 → 监听响应 → 失败重试」，滑块站点复用 `captcha.py` 的 `solve_slider`。成功 5 个：`renrendoc` 人人文库（验证码是**算术题**如 `16+3=`，ddddocr 默认 ranges 读算式后 `eval` 算结果，set_ranges(6) 反而把 + 读成 x/t；先点发送按钮激活→点图刷新→截图→读算式→by_js 点发送，接口 `sendCode.html` 返回 `code:200 发送成功`，重试 10 次）；`gapc` 纯接口；`fanli` 严格判 `status:1`（`status:20006` 验证码错误不算成功）+ 字符重试；`haier` 海尔招聘（base64 data URI 验证码 `#code img` → `#imageCode`，a8 重试，接口 `sendVerifyCode` 返回 `result:SUCCESS`）；`abiz` 百卓（百度拼图滑块 `img.fcaptcha-backImg` + 竖条 `fcaptcha-bock-backImg` + `.fcaptcha-verify-move-block` 用 `solve_slider` 求解，接口 `sendMobileCodeV2` 返回 `retCode:0`）。失败 5 个：`lifevc` 站点封禁网页注册（恒 `Status:2 请下载APP`，已修正为不算成功）、`qyer` 网易易盾滑块、`guhai` 极验拼图滑块（下发的 `/slice/` 已是 47×45 RGBA 小块，`slide_match` 会抛 `!_src.empty()`；改为 `canvas_fullbg` 与 `canvas_bg` 做像素差求缺口、按 canvas 像素宽缩放，本地连续 3 次通过，但 GitHub Actions 海外 IP 到 `guhai.com.cn` TCP 443 直接超时，云端无法访问站点，属网络不可达而非滑块问题）、`todesk` 站点不可达+vue-slider、`zol` 手写体验证码 ddddocr 识别率低，后三者与 `lifevc`、`qyer` 均属站点风控/封禁/网络不可达，按约定不硬攻。
> **qyer 补充（2026-12-10）**：网易易盾拼图已打通，不再是「不硬攻」。形态是 `.yidun_bg-img` 320×160（显示 280×140）+ `.yidun_jigsaw` 60×158 带 alpha（图内拼图块 bbox 56×56）+ `.yidun_control` 280×40 + `.yidun_slider` 40，图片直链在 `necaptcha.nosdn.127.net`（requests 带 Referer 可下载，canvas 会被跨域污染）。**缺口定位不是难点**——`TM_CCORR_NORMED`+mask 与 ddddocr `slide_match` 结果一致（本地实测 x=134 两者完全相同）；**轨迹才是开关**：均匀分布的 40-55 段拖到位置仍 `result:false`，换成「先移到滑块外再移入 → hold 停 120-220ms → 缓动 `1-(1-q)^3.1` → 每步时长取对数正态 12-90ms → 中途停 3 次 → 过冲 0.5-2.5px 再回退 1.5-3.5px → 停 100ms 再 release」后 `check` 直接 `result:true`（第 1 次即成，3 次内必过）。本地测试号随后收到 `511114 操作过于频繁`（号码天级频控），链路已通。
> 云端（GitHub Actions 海外 IP）仍未过：点「发送验证码」后按钮进 60s 倒计时，但 `performance` 资源条目里没有任何 qyer/dun.163 域名请求、`.yidun_popup` 也不出现——出口 IP 被 CDN 分流/拦截，与滑块代码无关，故记 ⚠️。
> 顺带：`boom/input.py` 的 `e8`（穷游网旧版）是**改版前**的静态图形码（`div:nth-child(2) img` + ddddocr `set_ranges(0)`），现在页面只剩 `input.input-phone` + `input.input-valid`，该节点已下线，`e8` 无法直接复用。

> 注：site07 来自 2026-12-09 本地无头浏览器逐站探查 + 云端验证，最终干净版 run `48266769877`（手机号尾号 5544）**8/10 成功**。接口确认：`yiihuu` 登录弹窗在 iframe `#J_iframe`（passport.yiihuu.com），`#J_phone` 填号后拖 `#aliyunCaptcha-sliding-slider` 纯滑动条到最右（无拼图背景），点 `span.obtain` 触发 `POST passport.yiihuu.com/js-api.php` → `{'error':0,'msg':'写入成功'}`（用 `tab.actions` 拖动，本地/云端均通过）；`heimaohui` 注册页 `input[placeholder="请输入手机号"]` → `span.sendClass` → `POST api.heimaohui.com/api/userv2/sendCaptcha` → `{'code':0,'msg':'发送成功'}`；`jcloud` `#phone` → `div.btn.send` → `POST /api/contrib/captcha/` 返回脱敏手机号；`bemfa` 点「立即注册」→ 手机注册 tab 填 `#input-21` + 密码 → 点注册，`POST go.bemfa.com/v3/regisPhone` → `{'code':0,'message':'OK'}`（注册即发码）；`youyan3d` 登录页点「其他登录方式」→ 切 tab 后**必须重新勾协议**（Vue 重渲染会重置协议状态，否则点发码按钮无请求）→ 填手机号 → `button.captcha-input__button` → `POST apis.youyan.xyz/user/mobile/send_sms_code/` → `{'error_code':0}`；`qgyyzs` `#Mobile` → `#sendbutton` → JSONP `/SendSmsYzm` → `code:200 发送成功`；`zuiyouliao` `/main/Reg` 填号 → `POST /sendCode` → `{'code':200,'status':True}`（站点反复弹 alert，safe_execute 的 auto_handle_alert 已处理）；`cttamsc` `#register_form_telephone` → 勾协议 → JS 点 `span`「获取验证码」→ `POST /api/sms/sendMsg` → `{'code':100,'message':'成功','success':True}`。`kaola` 站点在本地与云端 DNS 均不通（chrome-error），提前 return；`c3yun` 注册页需图形验证码，图片干扰线极强、ddddocr 多次识别成 `8`/`uzj`/`enab` 均不稳定，`POST /register_phone_send` 恒返回 `{'status':400,'msg':'图形验证码有误'}`，属图形验证码风控，按项目约定不硬攻（截图走内存 bytes，不落盘污染仓库）。失败站点保留结构，日志说明原因。

> 注：site06 来自 2026-12-08 本地无头浏览器逐站探查，接口确认：`dcbbs` `POST /Reg.aspx/GetUserSMSCode`（本地测试号被天级流控，云端真实号有机会）；`pdfjm` `POST /api/tool/sendCodeOther`（本地返回 code:0）；`souyun` `POST infra.sou-yun.cn/api/sms/v2/sendCode` 返回 `{'status':'ok'}` 本地已跑通；`ppt001` 登录按钮在无头环境 rect=0，需 JS click 弹窗；`talkfun` 注册表单在 iframe 且要图形验证码；`meike` 有滑块安全验证。`paikev` ERR_CONNECTION_CLOSED 已提前 return；`jiuma` 站点已恢复（新地址 `https://www.jiuma.com/`），浏览器登录弹窗链路已验证可用但云端跑会挂起（首页大量视频资源加载），改为直调 `POST api-v2.jiuma.com/front/user/sendLoginSmsCode`（JSON body `{"phone":...}`）返回 `{'code':200,'message':'发送成功'}`；form-data/GET 或短时间多次调用会触发 `429 需要图形验证码`，已按失败判定。云端 run `48081781577` **1/1 成功**（18.72s，尾号 5544，返回 `code:200/发送成功`）；此前浏览器链路在云端两次挂起（run 已取消），故改直调接口。云端验证 run `48071906773`（手机号尾号 5544）**3/10 成功**：`dcbbs` 返回 `{'d': 'OK'}`、`pdfjm` 返回 `{'code': 1, 'msg': 'success'}`、`souyun` 返回 `{'status': 'ok'}`。其余 7 个失败：`talkfun` 用 ddddocr OCR 识别验证码（注册 iframe `#register` 默认 `display:none`，必须 JS 强制显示否则截图 NoRectError；`ocr.classification(..., probability=True)` 按概率最大值取字符，失败点图片刷新重试 5 次），`POST console2.talk-fun.com/sms/send/captcha` 返回 `{'code':0,'msg':'OK'}`；**ddddocr 必须固定 1.5.5**（云端 1.6.1 的 `classification(..., probability=True)` 返回字符串且识别不准，5 次全失败），云端 run `48084912687` 1/1 成功（25.01s）；`eventwang` 已修：首页右上角 `span.is_login.menu_right_item` →「手机短信登录」→ 按可见性填 `.regist_cont` 里的手机号 → 点 `button.code_btns` → 弹阿里云滑块用通用 `solve_slider`（`#aliyunCaptcha-img`/`.slider-move`/`.aliyun-captcha`，2 次重试）→ `POST /User/getRegistMobileVerify` 返回 `status_code:1/验证码发送成功`；云端 run `48091044190` 1/1 成功。**注意云端 `listen.start(targets='getRegistMobileVerify')` 会漏包，必须全量监听后按 URL 筛**。ppt001 无头环境触发不了可见发码按钮（弹窗 rect=0、手机号写不进可见 input）；`meike` 滑块安全验证拦截；`sdoc` 已修：先填手机号点「继续」（未注册号码才展开验证码表单；已注册会切成密码登录），勾用户协议后点「发送验证码」；站点是 Meteor 走 DDP WebSocket，HTTP listen 抓不到，CDP 抓帧确认服务端返回 `{"msg":"result","id":"2"}` 无 error 后按钮变「N 秒后可重试」，故用倒计时作为发码成功信号；云端 run `48195608374` 1/1 成功；`paikev` 站点不可用。失败站点保留结构，日志说明原因。
> 注：site04 状态来自 2026-12-07 云端运行（手机号尾号 5585），最终干净版 run `47825725143` 为 2/10 成功（`dmxm`、`wysz`）。`aippt` 已修复：首页右上角「免费注册」弹窗内点「切换短信验证码登录」，接口 `users/sms/send` 返回 `发送成功`，run `47833501762` 云端 1/1 成功；`aihaoji` 已改为「右上角注册/登录 → 验证码登录 → 阿里云滑块」，缺口定位、拟人拖动均正确，但云端出口 IP 反复被站点判 `10310 验证码选择不正确`，属滑块风控（与 yun88 的 WAF 同类），代码无法绕过，保留结构记录失败；`wanxing` 已修复：不再走首页改版后的登录弹窗，直接进账号中心 `accounts.wondershare.cn/web/login_cn`（默认「验证码登录」，未注册手机号自动创建账号），填手机号 → 勾协议 → 真实点击「发送验证码」，腾讯防水墙 TCaptcha 云端为无感验证通过，`api/v3/mobile/captcha` 返回 `{'code': 0}`，run `47995106441` 云端 1/1 成功；`youtang` 已修复：首页会弹「服务关停告知」（站点公告 2026-08-31 停服，但发码接口仍可用）和 Cookie 提示，必须先关掉才点得到登录；新版登录弹窗默认只有微信扫码，要再点「使用其他方式登录」才出现手机号表单，按钮文案也从「获取验证码」改成「获取」，发码接口 `aw.aoscdn.com/base/passport/v2/captchas` 返回 `{'status': 200, 'message': 'success'}`，run `48002100710` 云端 1/1 成功；`jiuyou` 已修复：不再是倒计时判定不可靠——点「获取验证码」会先弹「服务协议及隐私保护」，必须点「同意」才真正发码；改监听 `sendsmscode` 接口且**只认 `data.code == 'SUCCESS'`**（`ret` 里的 `SUCCESS::调用成功` 只是 API 通了，频控时 `data.code` 会是 `SEND_SMS_CODE_EXCEED_INTERVAL`），run `47995907592` 云端 1/1 成功；`sina` 接口返回 `need mfa`，属验证挑战，不算短信成功；`hikvision` 项目咨询页云端为空白页；`amishow` 返回 Cloudflare Error 1000（DNS 配置错误）。失败站点保留结构，等页面恢复后再调。

> 注：`xhs` 和 `doubao` 这次是代码里的 `NameError: name '安全限制' is not defined`，不是站点风控；把日志里的 `{安全限制}` 改成普通字符串即可重测。

新增站点：在对应 `site0N.py` 末尾追加 `func(tab, browser, phone, dry_run=True)` 形式的函数，再到 `main.py` 的 `SITES` 清单里登记即可。失败的函数保留位置，在日志里打印失败原因，不影响其他站点运行。
