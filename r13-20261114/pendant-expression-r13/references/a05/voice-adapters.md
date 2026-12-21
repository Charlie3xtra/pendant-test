# A05 语音与模型替换层草案

版本 0.4.0-draft；既有语音资料核对日期 2026-11-13；无真实 API 调用与音频实测。级联主线仍是工程建议。当前优先更新调试/录音同意与留存，不借此新增供应商使用或真实录音权限；BLE 候选另有官方初查记录。

## 架构比较

| 路径 | 延迟与交互 | 成本构成 | 隐私与可控性 | 首轮适用性 |
| --- | --- | --- | --- | --- |
| 录音上传 → ASR → LLM → TTS | 串行阶段增加等待；按住说完的交互可接受程度待测；每阶段可单独重试 | 音频识别时长 + 文本输入/输出 + 合成时长/字符 + 记忆抽取检索 | 能人工核对 transcript；可单独换 ASR/TTS；每个服务都是独立数据接收者 | 建议主线，先把安全闭环做实 |
| 录音上传 → 多模态理解 → 提案 / TTS | 减少显式 ASR 阶段；不保证总延迟更低 | 音频输入/输出 token 或时长 + 文本工具往返 + 上下文 | 可能保留语调；必须单独获取可审查意图，音频理解和展示转写可能不同 | 适合与级联做盲测 |
| 双向实时语音 → 服务端工具提案 | 流式首音与打断有体验潜力；长期连接、缓冲、重连复杂 | 实际音频计量、会话上下文及空闲策略；不能只按说话秒数猜 | 设备无需持有供应商密钥；工具和预览交给自有后端；动作前禁止抢先播“已完成” | 待基础闭环稳定后评估，不要求挂件全天在线 |
| 自有服务器 ASR / LLM / TTS 的同接口组合 | 受 CPU/GPU、冷启动、并发影响 | 算力、显存、运维、备份、电费；不能称免费 | 原始数据可留自有环境；仍需模型许可、维护与访问隔离 | 可作隐私备选；不在 ESP32-S3 上运行大模型 |

官方能力证据：[OpenAI 音频路径](https://developers.openai.com/api/docs/guides/audio)、[Gemini Live](https://aistudio.google.com/docs/live-api)、[Qwen ASR](https://www.alibabacloud.com/help/en/model-studio/qwen-asr-api-reference)。表中适用性为本项目判断，不是厂商性能结论。

## 候选接入组合

| 候选 | 已核对的能力 | 必须先验证 |
| --- | --- | --- |
| OpenAI 音频 / 文本 / 实时接口 | 官方区分转写、语音生成与实时会话；工具调用由应用处理 | 地域与账号支持、中文人名、音频输出到设备格式、端点留存、生命周期 |
| Gemini Live + 自有门禁 | 官方列出音频转写、工具使用、打断等能力 | 模型版本/阶段、地域与条款、预览转写和实际理解一致性、会话恢复 |
| Qwen ASR + 可替换文本模型 + 可替换 TTS | 官方提供同步/异步路径及地域差异，列出中文与部分方言标签 | 选定地域和模型支持、实际口音精度、TTS 独立许可/声线质量；不因兼容 OpenAI SDK 就假定参数相同 |
| 自托管组合 | 本轮未选具体模型与许可证 | 仅当总控愿承担算力运维时做独立 PoC；不声称已具备 |

不能把供应商文档“支持”当作本服务器和收礼人所在地已可用。总控先提供实际服务地域、账号和数据可流向范围，再逐项对照 [OpenAI 支持地区](https://developers.openai.com/api/docs/supported-countries) 与 [Gemini 支持地区](https://aistudio.google.com/docs/available-regions)。不绕过地域或账号限制，不把 VPN 作为可行性保证。

生命周期风险：核对时 OpenAI 官方 TTS 页面已列出旧 `tts-1`、`tts-1-hd`、`gpt-4o-mini-tts` 的弃用与 2027-01-06 停止日期，并提示迁移涉及 API 工作流变化。因此不把旧模型名写入产品契约；启动接入实验前重新核对当前可用路径。[官方 TTS 页面](https://developers.openai.com/api/docs/guides/text-to-speech)

## 自有适配接口提案

接口是应用内部抽象，不直接等同任何厂商 SDK。生产凭据只在服务端密钥管理中；设备/手机只持有自有服务最小权限凭据。

```text
SpeechIn.transcribe(AudioRef, locale_hint?, deadline, trace)
  -> Transcript{text, segments[], alternatives?, uncertainty[], provider_request_id, usage}
IntentModel.interpret(ContextBundle, Transcript|AudioRef, tool_schemas, deadline)
  -> ChatReply | IntentCandidate | Clarification | Refusal
SpeechOut.synthesize(approved_text, VoiceProfile, OutputSpec, deadline)
  -> AudioRef{codec, sample_rate, channels, bytes, duration_ms, checksum, usage}
MemoryModel.extract(owned_turn_refs, extraction_schema, base_epoch)
  -> MemoryCandidate[]
Embeddings.embed(authorized_texts, embedding_version)
  -> Vector[]{dimension, version}
```

AudioRef 必含 owner、object_ref、sha256、codec、sample_rate_hz、channels、duration_ms、consent_ref、expires_at；这里 expires_at 只指音频访问引用的有效期，区别于动作 proposal_expires_at。不接受模型任意 URL。供应商需要文件时由后端鉴权读取并按最小期限提交，不公开用户音频地址。若服务仅接受 URL，要单次/短时授权与访问审计，不能把公开 OSS 地址当长期方案。

`OutputSpec` 与 A03 对齐扬声器播放能力；录音可先提案为单声道 PCM16、16 kHz、按住录音最多 30 秒，实际取决于麦克风、内存和上传能力，A05 不锁死硬件。该假设的未压缩数据量为 `16000 × 2 × 30 = 960000 bytes`，不含封装；Wi-Fi/BLE 分块须独立测量。音频格式不能仅改文件扩展名，转码由适配层显式处理。

每个适配器声明 capability manifest：支持模态、语言、流式、取消、参数 schema、输出 codec、可用声线、用量单位、区域、留存选项和最大输入。供应商缺失置信度时返回 null，不虚构可比较分数；模型 ID、API 版本、SDK 版本在实验后锁定于测试清单，L0 不安装依赖。

错误统一为 AUTH_CONFIG、UNSUPPORTED_INPUT、RATE_LIMITED、PROVIDER_TIMEOUT、PROVIDER_UNAVAILABLE、INVALID_OUTPUT、CONTENT_REJECTED、CANCELLED。格式错误最多做一次受限修复，仍失败则澄清，不执行。失败切换供应商前检查用户同意和允许地域，不因自动容灾把原始音频发给新数据处理方。

## 延迟与成本评估办法

建议验收目标：从松开录音到完整文字预览，稳定 Wi-Fi 条件下 p50 ≤ 4 秒、p95 ≤ 10 秒；超过 15 秒显示进度与取消入口。目标尚未验证，不是承诺；记录录音上传、ASR、检索、LLM、权限解析、预览下发各阶段及失败样本，弱网单独分组，不能把超时剔除后报均值。

15 秒是进度提示候选。调用方的 caller_wait_timeout_ms 从该次等待请求发出到响应/停止等待，用本地单调时钟；服务端的 server_execution_budget_ms / server_execution_deadline 另从完整 turn 持久化受理计到完整回复/澄清/拒绝/提案，具体包含阶段和恢复规则待协商；动作确认另看服务端 proposal_expires_at。原 A01 60000 与 A05 30000 均未确定属于哪种 AI 时钟，起止也待协商，不能合并为一个超时参数或直接分配。录音时长 30 秒与上传等待 30 秒、p50/p95 指标亦独立。

本地停止等待不等于服务端取消、业务发送或自动重试；服务端超预算也不证明上游计算已终止，迟到输出不得自动转成动作。先查询原任务/动作状态；显式取消需独立回执。以上时钟都不自动延长 proposal_expires_at，重建提案必须重新预览确认。适配器的 deadline 入参只表达服务端预算传播提案，不代表每个供应商已支持可靠取消。

流式“首 token”不等于“用户能确认的完整预览”。TTFA 为聊天首段可听音频，action_preview_latency 为动作完整预览，commit_latency 为实体确认到服务端接受，delivery_latency 为确认到远端实际呈现，四者分别计量。

级联单轮成本公式：`C = ASR用量×费率 + 文本输入token×费率 + 文本输出token×费率 + TTS用量×费率 + 抽取/向量/存储/网络 + 失败重试`；实时路径改用供应商实际音频及上下文计量。金额按计费单位换算，分别标币种、汇率日期、区域、缓存费率；每人每日轮次和录音时长来自测试负载，不预设朋友数量。预算不足降级为文字回复或暂停云端请求，不能降级确认/权限，也不能关闭朋友发现与日志。

本轮不报每月金额：实际供应商、地域、模型、用量与预算均未定。[OpenAI 官方计费表](https://developers.openai.com/api/docs/pricing)仅作候选核价入口；下一阶段应记录测试时价格快照和原始 usage。

## 声线、主动播报与隐私

- VoiceProfile 按用户映射，可更换供应商与声线；撤回声线授权后停用原配置、清理可识别的合成缓存，并用有许可的预置声线回退。缓存键包含 owner、voice_revision、consent_epoch 和文本摘要，跨用户不共享私人语音。
- 不根据赠送者录音自动克隆朋友或赠送者声音；亲唱录音用于唱片播放的许可不等于可克隆声线。定制声线需本人同意、用途与保留期记录及供应商资格；提供清楚的 AI 合成标识。[官方声线要求](https://developers.openai.com/api/docs/guides/text-to-speech)
- 类别开关为 greeting/weather/news/behavior，默认 false；闹钟由用户已确认的 alarm 计划触发。天气新闻需获准工具返回来源、地点粒度、observed_at 和 valid_until；缓存过期就标记过期，不编实时天气新闻。
- 请求记忆、位置、音频分别授权；天气不应默认上传精确 GPS。主动播报受静默时段、每日上限、设备静音设置控制，后台调试不能强行打开。
- 最新决定：排错录音上传自有服务器，按最终保留期自动删除；retention_days 只保留 14/30 两候选，当前 null，无生产默认。旧 7 天/成功即删/失败 24h 留存案被覆盖。激活介绍后本人真实知情确认的调试可持续至撤回，未确认不启用；隐私告知不是授权。诊断上传与音频读取/导出逐 scope 最小化，撤回/到期先禁访问，再分层删除；失败重试不延长原期限，也不能标已全部删除。详见 consent-retention.md。供应商处理是另一数据接收边界，不能把“不用于训练”等同“无留存”。[OpenAI 数据控制](https://developers.openai.com/api/docs/guides/your-data)
