# QX 资源统一管理

当前入口：`quantumultx` 分支。最新配置使用英文节点/策略组/资源标签及中文注释，四份分流入口使用 dist/en 对应资源；原中文资源继续保留。IP 归属地显示使用原 ip-api.com 接口（lang=en）及仓库 scripts/geo-location-en-v2.js。资源更新由此仓库人工维护、保留版本和哈希，不自动追随上游分支。

本次91个上游快照为89个业务脚本、1个资源解析器及1个占位GIF；另有4个自有补丁。日常主配置本地分流由120条降至26条，78条迁到远程，16条重复项删除。原4434条的内嵌回退包不作为日常入口。

| 位置 | 用途 |
|---|---|
| `dist/*.list` | 原13份分类规则、日常总规则 `ManagedCore.list`、补充 `CustomRoutes.list`、旧版兼容总规则 `Managed.list` |
| `dist/rewrite/Managed.snippet` | 9组功能保留重写的实际远程入口，不包含私人调试域名或证书 |
| `vendor/作者/仓库/版本/` | 91个上游资源审计快照（含解析器与GIF），原字节、来源、已有许可证和源码入口 |
| `scripts/patches/哈希/` | 4个自有捕获、空响应和兼容补丁；QX可直接通过本仓库URL读取 |
| `audit/managed-resources.json` | 全部原地址、固定版本、哈希、镜像地址和外部例外 |
| `audit/managed-patches.json` | 自有补丁的版本与哈希 |
| `managed.conf.template` | 无节点认证、无订阅、无证书的公开主配置模板 |

## 外部例外

本次逐项核对原6项外部依赖，当前默认分支原文与已固定版本SHA256全部相同，未发现较固定版更新的内容；结果见[更新对照](external-update-check.json)。这不是文件最后修改日期的查询。

按使用者“未明确拒绝分发则复制”的要求，网易、闲鱼、京东比价、资源解析器和占位GIF这5项已收进本仓库，原业务代码未改。没有将未找到许可证写成作者已经授权，原注释、来源及个人研究声明保留。

唯一外部固定代码入口是`kokoryh/Script`的12306脚本：其README明确写“本仓库禁止Fork，除非是用于提交PR”，因此未复制。规则和脚本入口集中管理，不使用转址或动态eval掩盖外部依赖。

## 许可与来源

镜像文件不改动上游业务代码，原注释及内嵌组件声明保留；各版本目录保存许可证全文和完整源码入口。GPL/AGPL项目的对应源码入口指向相同固定提交或发布标签，而非滚动分支。不同组件继续适用各自许可证，未给整个聚合仓库统一重新授权。作者README中另有使用/传播范围声明的，在 `vendor/UPSTREAM_NOTICES.md` 保留相关原文及出处。

分流列表、HTTP匹配规则和脚本的原来源也见原有两份审计锁文件。`Managed.snippet`是原生规则转换后的副本；规则内包含业务域名，不包含个人节点、订阅、Cookie、证书或本机调试域名。

## 私有主配置

当前日常分组：16组精简为11组。Final、流媒体、社交媒体等入口手动选择自建或机场；`机场自动`与`机场美国自动`内部使用url-latency-benchmark检测，后者仅匹配美国机场节点。两组使用check-interval=600、tolerance=50、alive-checking=false；按HTTP响应延迟择优，容差用于减少小幅波动造成的切换，空闲时不强制定时测速。自建两组继续使用available，候选仍只有自建节点，IX 优先于直连，每层 A1 排在 E2 前，NovixLink 排在所属层末尾，不自动切机场。OpenAI默认仍手选具体美国自建节点；手动选择机场美国备用后才由其内部自动检测，出口可能随测速结果变化。

`其他国外流媒体`并入`流媒体`。国内影音与苹果服务的规则直接用direct，广告规则直接用reject；iOS更新拦截单独使用`iOSUpdate.list`（默认启用、规则直接reject）。删除这四个策略组及其引用，首页不增加开关。不使用未确认的hidden参数；其他三项的动作需编辑规则，iOS更新则只需在分流资源列表取消勾选“iOS更新拦截”，完成更新后再启用。旧版四个组即使还显示，也不再控制已固定动作的远程规则。

最新私有包只提供一个日常入口：`主配置.conf`。

- 四个远程分流：`iOSUpdate.list`→`GoogleNonAI.list`→`CustomRoutes.list`→`ManagedCore.list`，前两项各自独立启停，普通补充放远程，同策略重复项去掉。
- `filter_local`只保留私网、个人域名/IP、已知冲突的优先项，以及geoip/final。具体规则留在私有包，不公开个人域名/IP。
- 一个远程重写：`dist/rewrite/Managed.snippet`，保留原9组功能，主配置不再重复内嵌1719条重写。MITM主机名和证书仍在私有配置里。
- 私有迁移审查记录逐条去向，并比较现有规则中的域名及其www子域。不能把有限域名对照当作对任意未来域名或QX设备行为的证明。

节点、订阅、证书、DNS及策略保持原值（解析器托管地址除外）。自建按 IX A1、IX E2、IX NovixLink、直连 A1、直连 E2、直连 NovixLink 顺序选择，机场与AI手动，TikTok重写关闭。原4434条本地分流的内嵌回退版本保留在上一版目录，不混放在新包中让用户误选。

## iOS更新拦截独立停用

当前链接为`https://raw.githubusercontent.com/TixXie/rule/quantumultx/dist/iOSUpdate.list`，原4条更新域名拦截不再包含在日常ManagedCore总规则中。启用此独立资源时拦截；停用时不再由本配置的其他分流规则阻断这些域名。取消勾选后保存并稍等，再重新检查系统更新。

旧Managed.list保持原样，避免旧配置自动更新资源后被动放开更新。必须使用新版主配置（或把旧总规则地址换为ManagedCore并增加独立iOS资源）；仅给旧Managed配置增加单独链接，再停用该链接，旧总规则仍会拦截。构建器保留已存在独立资源的enabled=false选择，不在重建时强制重新开启。

## 校验与更新

导入兼容修正：用户报告HTTPS测速URL在第5行被客户端判为malformed，当前默认改用官方示例采用的HTTP形式：`server_check_url=http://www.gstatic.com/generate_204`。生成器同时检查测速地址内部空白、URL格式及该客户端的HTTP兼容约束；这不是QX原生解析器，不代表所有版本的HTTPS支持结论或设备导入验收。资源下载地址仍按其原协议保留。

`[policy]`中的`static=Final,...`是策略组定义，行位置不决定分流优先级；真正的未匹配流量兜底是`[filter_local]`末尾的`final, Final`。无需通过移动Final组来修复第5行测速URL错误。

```bash
python3 tools/check_managed_resources.py
python3 tools/check_managed_resources.py --remote --report /私有或临时目录/发布验证.json
```

仅下载或读取并比对哈希，不执行业务脚本。更新先审查来源、许可证和差异，重新固定版本与哈希，再生成分流和私有包。修改根目录分类列表后，先运行`tools/compile_rules.py`，再用已验证功能包运行`tools/build_managed_qx.py`重新合并；只编译分类列表不会自动更新Managed.list。日常远程优先包再用`tools/build_remote_first_qx.py`从上一版已验证远程配置生成（用`--private-domains-file /私有目录/个人域名保留.json`提供不得公开的个人域名），重新拆分本地例外并更新CustomRoutes和远程重写；不要手工把私人完整配置拷进仓库。

首页精简版在上述流程最后运行`tools/build_compact_qx.py --source /私有目录/远程优先包 --output /私有目录/首页精简包 --airport-mode url-latency-benchmark`。它接受已有主配置，统一处理分组和所有dist分流策略字段，保留域名/网段顺序，并去掉固定动作组的全部引用。该模式也是当前默认值；需要机场按候选顺序故障切换时可显式使用available。`main.conf.template`及旧生成过程保留原精简审计行为，不能把它们当作当前日常分组模板；当前模板为managed.conf.template。

业务API、BoxJS/Sub-Store远程界面、用户安装的插件以及运行时下载不因入口镜像而全部变成本仓库内容。静态核验不是设备导入或全部App功能验收，也不构成无恶意保证。
