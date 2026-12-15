"""Integrate with asymmetric rejection and a rejected fraction per pixel."""

from .imaging import image_node, number


def stack(env, folder, checkpoint, sigma_low, sigma_high, max_iterations):
    """Exclude alignment gaps from both the result and rejection denominator."""
    import numpy as np
    from astropy.stats import SigmaClip

    clip = SigmaClip(sigma_lower=sigma_low, sigma_upper=sigma_high, maxiters=max_iterations, stdfunc="mad_std")

    def combine(block):
        valid = np.isfinite(block)
        count = valid.sum(axis=0)
        data = clip(block, axis=0) if valid.all() else clip(np.ma.array(np.where(valid, block, 0.0), mask=~valid), axis=0)
        fraction = np.divide(count - data.count(axis=0), count, out=np.full(count.shape, np.nan), where=count > 0)
        return data.mean(axis=0).filled(np.nan), fraction

    return env.integrate(folder, checkpoint, combine, rejection=True)


NODE = image_node(
    "Sigma Clipping Stack",
    "Sigma 剔除叠加",
    "Integration",
    stack,
    (
        number("sigma_low", 3.0, 0.5, 10, 0.1, "下限", "Lower to reject dark outliers.", "降低以剔除偏暗样本。"),
        number("sigma_high", 3.0, 0.5, 10, 0.1, "上限", "Lower to reject bright outliers.", "降低以剔除偏亮样本。"),
        number("max_iterations", 5, 1, 20, 1, "迭代次数", "Limit repeated rejection.", "控制重复剔除次数。"),
    ),
    stack=True,
    auxiliary=("rejection_map", "剔除比例"),
)
