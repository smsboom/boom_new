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
python main.py 19934565544 --scope tyyp         # 按站点名跑一个
python main.py 19934565544 --scope tyyp,baidu   # 跑多个
```

`--scope` 支持：`all`（默认，全部 30 个）、单个序号、范围 `a-b`、站点名、逗号分隔多个（序号 / 范围 / 名字可混用，自动去重）。本地不加 `--confirm` 时只检查页面元素，不会发送短信。

## GitHub Actions

Actions → 左侧 `run_boom` → **Run workflow**，填手机号即可全量运行；`scope` 可填 `7`、`11-20`、`21-30`、`tyyp` 等，不填则跑全部。云端手动触发视为已确认，会真实发送。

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

状态来源：site01/site02 为 2026-12-06 20:37:58 云端运行结果，site03 为 2026-12-07 本地无头运行结果。**成功率为 `result.csv` 全部历史记录按站点统计**（成功次数 / 总次数），站点风控随时可能变化。

### `site01.py`（1-10）

| # | 函数 | 站点 | 状态 | 成功率 |
|---|---|---|---|---|
| 1 | aliyun | 阿里云 | ✅ | 55.6%（5/9） |
| 2 | baidu | 百度 | ❌ 失败 | 20.0%（2/10） |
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
| 19 | ydyp | 移动云盘 | ❌ 失败 | 20.0%（1/5） |
| 20 | yiche | 易车 | ✅ | 100.0%（2/2） |

### `site03.py`（21-30）

| # | 函数 | 站点 | 状态 | 成功率 |
|---|---|---|---|---|
| 21 | leyuan233 | 233乐园 | ❌ 图形验证码风控 | - |
| 22 | qyiliao | q医疗 | ✅ | - |
| 23 | lmt | 指南者 | ✅ | - |
| 24 | sd | 闪德 | ✅ | - |
| 25 | sftc | 顺丰同城 | ✅ | - |
| 26 | wyyyx | 网易云游戏 | ❌ 无头弹窗无法激活 | - |
| 27 | wjs | 网经社 | ✅ | - |
| 28 | ycy | 异次元 | ✅ | - |
| 29 | yun88 | 云88 | ❌ 接口未捕获 | - |
| 30 | znz | 指南者(znz) | ✅ | - |

> 注：site03 状态来自 2026-12-07 本地无头实测（手机号尾号 5585）。`leyuan233` 接口返回"请求发送验证码过于频繁，触发图形验证码"；`wyyyx` 无头模式登录弹窗无法激活；`yun88` 短信接口未捕获且按钮易失效。三个站点保留原逻辑/结构，待后续重测。

> 注：`xhs` 和 `doubao` 这次是代码里的 `NameError: name '安全限制' is not defined`，不是站点风控；把日志里的 `{安全限制}` 改成普通字符串即可重测。

新增站点：在对应 `site0N.py` 末尾追加 `func(tab, browser, phone, dry_run=True)` 形式的函数，再到 `main.py` 的 `SITES` 清单里登记即可。失败的函数保留位置，在日志里打印失败原因，不影响其他站点运行。
