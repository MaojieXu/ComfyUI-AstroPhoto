# 天文测试节点

仓库根运行 `uv run --frozen --group test-nodes pytest -q src/astrophoto_software/test/tests`。CI 的 Astronomy node algorithms and batches 分组和根 pytest 均收集。需要 astroalign、SciPy 和 scikit-image，无需 Siril。只用临时 FITS 和显式装配的测试环境。

星场固定种子，星心允许半个输出像素的插值偏差。平滑背景按归一坐标构造，采样窗口引入的误差限 1e-4。线性计算按 float32 精度核对，掩膜逐像素核对。批量样本逐帧对照单次正式执行，单独的数值测试核对公式。这里不证明浏览器呈现或真实客户端读图。
