# boom_new 协作规则（所有 agent 必读）

- **运行结果不回推仓库**（2026-12-23 用户决定）：workflow 里没有
  提交回推步骤，permissions 是 contents: read。
  统计由 smsbox 服务器读 Actions job 日志解析，不依赖 result.csv、
  boom.log、README。**不要恢复回推步骤**，它会和代码提交冲突、
  覆盖其他 agent 的改动。
- 改代码前先拉最新 main，改完立即提交；一个文件一个 agent 负责，
  main.py / common.py / README 单一负责人，避免互相覆盖。
- 站点清单以各 siteNN.py 末尾的 FUNCTIONS 为准；下线站点从
  FUNCTIONS 移除即可，函数代码可保留。
- 单站超时封顶 90 秒（common.py SITE_TIMEOUT），超时算失败跳过。
- **不要加国外站**（2026-12-26 用户决定）：伊朗/印度/孟加拉/哈萨克/
  俄罗斯等国外站点国内手机号收不到短信，已下线 16 个
  （aloghesti/andarz/aptekaplus/balad/cafebazaar/drnext/findclone/
  gisheh7/mrbilit/nobat/okala/workindia/flipkart/udaan/bdtickets/gapim），
  不要恢复，也不要再从 salvo-endpoints 等国外清单批量搬站。
  新站必须用国内 1 开头手机号实测能收到才加进 FUNCTIONS。
- **不要加政府/事业单位站**（2026-12-26 用户决定）：fjszws/zyjy/
  ncpssd/hepdxs/kzxy/cdrtc 已下线，不要恢复。
