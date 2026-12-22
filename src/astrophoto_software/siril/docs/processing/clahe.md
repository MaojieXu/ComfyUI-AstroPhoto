<a id="contrast-limited-adaptive-histogram-equalization-clahe"></a>

# Contrast-Limited Adaptive Histogram Equalization (CLAHE)

The CLAHE method is used to improve the contrast of images. It differs from
ordinary histogram equalization in that the adaptive method calculates multiple
histograms, each corresponding to a separate section of the image, and uses
them to redistribute the brightness values of the image. It can therefore
improve local contrast and enhance edge definition in each region of an image.

<a id="id1"></a>

Dialog box of the Contrast-Limited Adaptive Histogram Equalization filter.

**Tip**

This filter is a liveview filter. In other words, every change in the
settings is automatically visible on the screen, but this can be disabled by
unchecking the Preview button.

- The size of the tiles, in which the histograms are calculated, can be defined
  via a slider. By default it is set to 8.
- The Clip Limit is the option that prevents to overamplify noise in relatively
  homogeneous regions of an image. Then, the clipped part of the histogram that
  exceeds the clipping limit is redistributed equally among all the bins of
  the histogram.

**Tip**

This filter works better on non-linear data. It is recommended to stretch
the image before.

<a id="id2"></a>

An example of CLAHE filter applied to a non-linear data
with `Tiles Grid Size=21` and `Clip Limit=4.20`.

**Siril command line**

```text
clahe cliplimit tileSize
```

Equalizes the histogram of an image using Contrast Limited Adaptive Histogram Equalization.

**cliplimit** sets the threshold for contrast limiting.

**tilesize** sets the size of grid for histogram equalization. Input image will be divided into equally sized rectangular tiles
