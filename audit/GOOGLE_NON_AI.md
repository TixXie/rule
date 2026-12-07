# Google 非 AI 独立分流

资源链接：<https://raw.githubusercontent.com/TixXie/rule/quantumultx/dist/GoogleNonAI.list>

此资源使用现有「美国节点」，可在分流资源列表单独启停，无新增首页策略组。顺序为 iOSUpdate → GoogleNonAI → CustomRoutes → ManagedCore。资源包含不同策略的例外，不能设置 force-policy。

Google 搜索的地区域名来自 [Google 官方支持域名](https://www.google.com/supported_domains)，常用服务包括 YouTube、视频/CDN、Gmail、地图、Drive 及通用 Google API。来源快照及域名维护在 `google-routing-domains.json`；未按 Google ASN/IP 整段分流，避免影响同云的其他业务。

Gemini、AI Studio、NotebookLM、Vertex、Code Assist、Antigravity 等核心域名继续 OpenAI。Vertex 地区前缀按 [Google Cloud 端点文档](https://docs.cloud.google.com/gemini-enterprise-agent-platform/resources/locations) 的地区清单生成独立域名；新增地区需要维护清单。永久 AI 例外同时加入 ManagedCore，停用 Google 资源不会移除 AI 路由。

沿用 Google/YouTube 原广告拒绝以及安全浏览直连例外。资源还复制原有 Google 精确域名规则的对应动作，以覆盖精确规则优先的匹配模式。原 accounts.youtube.com 本地例外移入 CustomRoutes，启用时走美国节点，停用时恢复自动选择。

这是域名级分流。共享登录、静态资源随普通服务处理；搜索域名内置 AI 无法仅靠域名与普通搜索区分。未新增 MITM。

私有包在现有 E2 扩容包上仅调整两个策略组、远程入口和上述 YouTube 本地例外。最新顺序为 IX A1 → IX E2 → IX NovixLink → 直连 A1 → 直连 E2 → 直连 NovixLink，适用于全部非 URL 测速组及 server_local；同类保留原顺序，其余组、节点、订阅、DNS 和证书保持一致。包内原配置备份为最初未整理版本，上版整理配置另存备份，二者明确区分。

```sh
python3 tools/google_non_ai_resource.py
python3 tools/check_google_routes.py
python3 tools/check_managed_resources.py
python3 tools/build_google_non_ai_qx.py --source /私有目录/上一版 --output /私有目录/新版 --original-backup /私有目录/最初未整理.conf
```

路由检查覆盖启用/停用、顺序/类型优先/后缀具体程度三种静态模型；不等于 QX 原生导入和设备业务验收。私有输出、配置和证书不能加入 Git。

## 电脑新增分流同步

`tools/desktop_route_additions.py` 保存用户要求同步的 17 条网站分流和 13 条 AI 分流，私有打包工具将其加入 filter_local。Mapbox 的原 Google 组映射为现有美国节点；365vpn.org 使用后缀规则覆盖根域及子域。Gemini 补充域名与 AI 关键词使用 OpenAI；Colab 和 Developer Profiles 同时保留明确域名，避免类型优先匹配时被 Google 通用后缀先匹配。未增加首页组、订阅、重写、MITM 或任务，已有分流行保留。

新增路由检查在 Google 独立资源启用和停用、三种匹配模型下共 180 项断言。该次电脑规则增补与当时更新前逐段比对，仅 filter_local 增加这 30 条及说明注释，其他段和两份备份保持原字节。

## 英文名称、中文注释与 IP 显示

最新主配置通过 tools/english_qx.py 同步转换策略组、节点标签、资源标签及规则策略引用，注释保持中文；四个 dist/en 规则与中文规则的选择器逐条相同，只修改策略名称。原中文资源不变。

IP 显示使用 ip-api.com 的 lang=en 响应，scripts/geo-location-en.js 仅格式化国旗、国家、城市、运营商、IP、地区和时区。格式化脚本在模拟数据下验证正常、缺省字段、错误 JSON、服务失败及 HTTP 错误，不代表设备端 API 连通性与 UI 验收。

所有非 URL 测速组中的具体节点均按 IX 优先、层内 A1/E2/NovixLink 排序；组引用和测速组参数保留。OpenAI 初始候选改为美国 IX A1，已保存的手选状态可能仍需在客户端手动切换。
