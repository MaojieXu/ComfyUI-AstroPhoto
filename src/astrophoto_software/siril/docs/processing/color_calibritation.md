<a id="color-calibration"></a>

# Color Calibration

Siril offers three ways to retrieve the colors of your image:

- [Manual calibration](color-calibration/manual.md#manual-color-calibration)
- [Photometric Color Calibration](color-calibration/pcc.md#photometric-color-calibration),
  also called PCC.
- [Spectrophotometric Color Calibration](color-calibration/spcc.md#spectrophotometric-color-calibration),
  also called SPCC. This is the most accurate and recommended method

Here, "retrieve" means re-balancing the RGB channels to get as close as possible
to the true colors of the shot object.

**Tip**

PCC and SPCC are two methods that require a [plate-solved image](../astrometry/platesolving.md#platesolving).
It is not possible to access these tools without this prerequisite.
