# layout_check 基准测试结果

状态：passed_with_validation_adaptation。正式重复 1 次，整套预热 0 次。

SunSpider 用时越低越好。Octane 分数越高越好。当前只有原版基线，不能据此声称 GC 优化收益。

| 套件 | 测试 | 中位数 | 最小值 | 最大值 | 单位 |
|---|---|---:|---:|---:|---|
| sunspider | 3d-cube | 13.144 | 13.144 | 13.144 | ms |
| sunspider | 3d-morph | 17.272 | 17.272 | 17.272 | ms |
| sunspider | 3d-raytrace | 11.450 | 11.450 | 11.450 | ms |
| sunspider | access-binary-trees | 7.844 | 7.844 | 7.844 | ms |
| sunspider | access-fannkuch | 26.577 | 26.577 | 26.577 | ms |
| sunspider | access-nbody | 11.989 | 11.989 | 11.989 | ms |
| sunspider | access-nsieve | 13.488 | 13.488 | 13.488 | ms |
| sunspider | bitops-3bit-bits-in-byte | 6.121 | 6.121 | 6.121 | ms |
| sunspider | bitops-bits-in-byte | 12.261 | 12.261 | 12.261 | ms |
| sunspider | bitops-bitwise-and | 6.889 | 6.889 | 6.889 | ms |
| sunspider | bitops-nsieve-bits | 10.802 | 10.802 | 10.802 | ms |
| sunspider | controlflow-recursive | 4.980 | 4.980 | 4.980 | ms |
| sunspider | crypto-aes | 11.730 | 11.730 | 11.730 | ms |
| sunspider | crypto-md5 | 5.431 | 5.431 | 5.431 | ms |
| sunspider | crypto-sha1 | 5.125 | 5.125 | 5.125 | ms |
| sunspider | date-format-tofte | 21.943 | 21.943 | 21.943 | ms |
| sunspider | date-format-xparb | 14.669 | 14.669 | 14.669 | ms |
| sunspider | math-cordic | 14.885 | 14.885 | 14.885 | ms |
| sunspider | math-partial-sums | 12.405 | 12.405 | 12.405 | ms |
| sunspider | math-spectral-norm | 6.003 | 6.003 | 6.003 | ms |
| sunspider | regexp-dna | 58.114 | 58.114 | 58.114 | ms |
| sunspider | string-base64 | 14.833 | 14.833 | 14.833 | ms |
| sunspider | string-fasta | 16.052 | 16.052 | 16.052 | ms |
| sunspider | string-tagcloud | 19.880 | 19.880 | 19.880 | ms |
| sunspider | string-unpack-code | 36.784 | 36.784 | 36.784 | ms |
| sunspider | string-validate-input | 9.090 | 9.090 | 9.090 | ms |
| sunspider | TOTAL | 389.760 | 389.760 | 389.760 | ms |

协议与限制：

- SunSpider 使用原始 1.0.1 输入和自定义 QJS 驱动，每个测试独立进程。报告时间包括解析及执行，不包括进程启动、读文件和运行时销毁。不能与官方浏览器分数直接对比。
- 3d-raytrace 原始字符串长度校验在本机 QuickJS 上为 20969，原期望 20970。驱动保留原始错误记录，并在计时外用原始校验通过的 Node/V8 输出对照全部 2700 个颜色分量，绝对误差上限 1e-14。该项属于数值校验兼容通过，不能记为原始校验通过。
- Octane 使用原始 run.js 和默认预热配置，保留 15 个套件以及 2 个延迟分数。错误或缺项直接判失败，不生成有效总分。
- Windows 下 os.now 的实现使用墙上时钟。实验期间避免校时；延迟分数属于工作负载响应指标，不能直接作为 GC 停顿。
- process_wall_ms 另含进程启动、加载与退出。Octane 每个子分数对应同一个整套进程，该列不能逐行相加。
- 完整版本、二进制及适配器哈希见 metadata.json，原始输出见 logs。
