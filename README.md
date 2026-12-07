# TixXie 的 Quantumult X 配置与规则

分支：`quantumultx`。普通流量 **IX 优先，IX 内 A1 优先于 E2，直连在后；机场手动启用、内部自动检测**；AI 的默认首个候选为美国 IX A1，手动启用机场美国备用后才使用其内部自动检测。

Google 搜索、YouTube 等普通服务通过独立 [GoogleNonAI.list](https://raw.githubusercontent.com/TixXie/rule/quantumultx/dist/GoogleNonAI.list) 使用「美国节点」，可像 iOS 更新资源一样单独停用；Google AI 核心域名保留 OpenAI，广告拒绝与安全浏览例外保留。不要给该资源设置 force-policy。详见 [Google 分流说明](audit/GOOGLE_NON_AI.md)。

最新包的节点名、策略组名和资源标签为英文，注释保留中文；英语策略资源在 `dist/en/`，原中文资源继续保留。自定义 IP 归属地显示已按用户备用方案移除，使用 QX 默认状态显示。非 URL 测速组（含 OpenAI、Self Hosted）与 server_local 统一按上述顺序；两个机场 URL 测速组保持原参数。

日常使用[远程优先版](audit/MANAGED_RESOURCES.md)：四个远程分流资源（独立iOS更新拦截、独立Google非AI、补充分流、总规则）、一个远程重写资源；本地仅保留私网、个人例外、冲突优先规则和末尾兜底。91个上游资源快照及4个自有补丁在本仓库维护；只有明确禁止Fork的12306脚本仍用原作者固定版本。无私人资料的模板见`managed.conf.template`。下方`main.conf.template`仍保留为精简排错版。

最新日常配置将机场组改为自动检测，保留手动选择自建/机场的入口；流媒体合并为一组。国内影音、苹果服务、广告拦截直接固定原默认动作，iOS更新拦截单独使用`dist/iOSUpdate.list`，需要更新时取消勾选该资源即可；首页仍为11组。新总规则`dist/ManagedCore.list`不包含这4条拦截，旧Managed.list保留原逻辑。详见[资源管理说明](audit/MANAGED_RESOURCES.md)。

机场内部使用`url-latency-benchmark`：使用期间每600秒检查、50ms容差，空闲时不强制定时测速；自建两组继续使用`available`按候选顺序优先，全部 IX 在直连前，层内 A1 在 E2 前。机场仍需要在Final或业务组手动启用。

当前交付目录只有 `Latest/主配置.conf` 一份主配置；包放 `Packages`，旧版本放 `Archive`，接入维护工具放 `Maintenance`。订阅全部使用 `#UA=1` 和解析器，Final 显示在 TikTok 后。IP 查询 v2 在用户导入后仍未恢复显示，当前已移除自定义查询配置；旧脚本保留供历史配置使用。

## 文件分工

| 位置 | 内容 |
|---|---|
| 根目录 13 个 `.list` | 原有来源与作者注释，保留旧地址及追溯能力 |
| `dist/*.list` | 审查后生成的 QX 原生三字段规则 |
| `main.conf.template` | 主配置模板：策略、规则入口、DNS 默认值和任务，不含私人资料 |
| `audit/` | 实际引用内容的审查、来源、哈希与适用边界 |
| `tools/` | 规则编译、私有资料合并及公开资源校验 |

私人完整配置、订阅、VPS 认证、MITM 证书只放 Git 外。主模板不能直接当作含节点的完整配置导入。

需要原来增强功能时，另用[功能保留版](audit/FEATURE_PRESERVING.md)：恢复原启用的9个非TikTok模块，逐项修正已确认问题并固定脚本入口。它恢复较大的MITM范围，不与默认精简版混为同一安全范围。

## 生成配置

```bash
python3 tools/compile_rules.py
python3 tools/build_qx.py --input /私有目录/原始配置.conf --output /私有目录/QX优化包
```

默认内嵌原生规则，尚未推送 GitHub 也能用。发布 `dist/` 后可加 `--rules-source remote`，使用远程原生规则。

工具保留节点、订阅、证书材料，生成单独配置、原始备份和说明；拒绝将私人输出写进此仓库，输出目录自带忽略规则。

## 主备行为

- 普通两个组使用 QX 原生 `available`，只列真实自建节点，IX A1 → IX E2 → IX NovixLink → 直连 A1 → 直连 E2 → 直连 NovixLink，同类保留原顺序；不嵌套机场策略。
- 选择第一条可用候选，不按最低延迟选择。原生检测按使用及可用性触发，不承诺主动定时回切；IX 恢复后需要时手动测速刷新。
- 两层全不可用也不会自动启用机场；用户在 `Final` 或业务组手选机场。
- AI 和机场美国子组均为静态手选，不依赖 available 或自动测速。
- 不需要额外健康检查脚本；使用过上轮包时应关闭旧任务。
- 自建直连是境外自有代理，不是系统 `direct`；国内与私网才直接访问。

## 审查后的默认配置

第三方重写、本地地区改写和 MITM 主机名关闭；定位、京东比价、天气增强、Sub-Store、BoxJS、大型去广告解密合集不自动运行。基础广告域名拦截保留，详见 [安全审查报告](audit/SECURITY_REVIEW.md)。

旧 iOS 更新屏蔽按原配置保留，通过 `iOS更新` 组控制；需要正常检查安全补丁时选 `direct`。

直接导入生成的私有配置；无需安装新的任务脚本。静态检查不能替代真实 QX 导入、原生故障切换和业务验收。

```bash
python3 tools/check_resources.py
```

此命令仅下载校验固定解析器，不执行下载内容。未来远程变化需重审，“未发现明确恶意证据”不等于无木马保证。

功能版的固定脚本/数据还可用 `python3 tools/check_resources.py --features` 只读复核；其清单在 `audit/feature-resource-lock.json`，不含私人节点凭据。

完整私人配置始终在Git外交付，不替换设备上正在运行的QX配置。
