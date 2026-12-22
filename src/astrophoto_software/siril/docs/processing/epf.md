<a id="edge-preserving-filters"></a>

# Edge Preserving Filters

Siril offers two edge preserving filters: OpenCV's implementation of the
Bilateral Filter, and a Guided Filter. Both of these filters can be used to
reduce noise, and both preserve sharp edges and strong gradients in the image.
The bilateral filter acts on a single image whereas the guided filter filters
the image using a guide image to identify structures. In the simplest use, the
guided filter acts in a self-guided manner by using the input image as the
guide image.

<a id="id1"></a>

Median dialog window.

The layout of the window dialog is quite simple and few settings are available.

- **Filter type**: Choose between the bilateral filter and the guided filter.
- **Diameter**: This defines the size of the filter kernel that will be used.
  When using the bilateral filter, setting a diameter of 0 will cause the
  filter kernel size to be set automatically based on the spatial sigma value.
  When using the guided filter this value must be set: a diameter of 0 will
  result in no filtering being done.
- **Sigma (spatial)**: This defines the spatial extent of the filter kernel. A
  larger value results in smoothing of noise over a greater image area, but is
  slower to compute. A smaller value results in more local smoothing and is
  faster to compute. Defaults are not set for the sigma values as the
  appropriate value may depend significantly on image characteristics, but it
  can be good to start with both sigma (spatial) and sigma (intensity) set to
  about 11.
- **Sigma (intensity)**: This defines the range of intensity variation to which
  the filter responds. A high value results in stronger filtering of noise but
  may result in loss of genuine detail; a low value reduces the filtering of
  noise, but will avoid loss of details with gentler gradients.
- **Guide image**: This allows selection of an image to use as a guide image
  when performing a guided filter. If the "self guided" check box is checked,
  the filter acts in self-guided mode using the input image as the guide image.
- **Modulation**: In Siril, modulation is a parameter between 0 and 1 mixing
  the original and processed images. A value of 1 keeps only the processed
  image, a value of 0 does not apply any edge-preserving filter at all.

<a id="id2"></a>

Showing the effect of changing the bilateral filter parameters. Note that the
exact values required will depend on the noise characteristics of your data.

**Tip**

The parameters to the two different filter types do not behave
identically, so when changing between bilateral and guided filters with
sigma parameters set, you should expect to see some change in the preview
result. The code applies a bit of compensation to the parameters provided to
minimize the difference in behaviour of the two filters for the same input
parameters but this is not exact (nor is it intended to be).

**Siril command line**

```text
epf [-guided] [-d=] [-si=] [-ss=] [-mod=] [-guideimage=]
```

Applies an edge preserving filter. By default a bilateral filter is applied; a guided filter can be specified using the argument **-guided**. The filter diameter defaults to 3 and can be set using **-d=**. Be careful with values of d greater than 20 as the algorithm can be computationally expensive.

The intensity filtering sigma value can be set using **-si=** and the spatial sigma value can be set using **-ss=**. Sigma values represent the difference in pixel values over which the filter acts strongly: for 32-bit images the value should be between 0 and 1.0, whereas for 16-bit images it should be between 0 and 65535. The defaults if not specified are for both to be set to 11. If **-d=0** is set then the filter diameter will be set automatically based on the value of **-ss**. *Note that when applying a guided filter, only* **-sc** *applies.*

When specifying a guided filter, a guide image may be set using **-guideimage=**. The default if no guide image is specified is to perform a self-guided filter. *Note: the guide image must have the same dimensions as the image to be filtered!*

The strength of the filter can be modulated using the **-mod=** argument. If mod = 1.0 the full effect of the filter will be applied; for mod less than 1.0 a proportion of the original image will be mixed with the result, and for mod = 0.0 no filtering will be applied
