<a id="main-toolbar"></a>

# Main Toolbar

The main toolbar is located at the bottom of Siril's main window. It provides
quick access to display controls, analysis tools and basic image transformation
commands.

<a id="id1"></a>

The Siril main toolbar.

**Note**

The toolbar is only active when an image is loaded in memory.

<a id="display-group"></a>

## Display Group

<a id="display-mode"></a>

### Display mode

The first control is a drop-down menu button showing the current display mode
(`Linear` by default). Clicking it opens the list of all visual modes
available in Siril:

- **Linear** — direct rendering of pixel values. This is the reference mode.
- **Logarithm** — applies a logarithmic transfer function, compressing bright
  areas and bringing out faint details.
- **Square root** — applies a square root transfer function, a gentler
  alternative to the logarithm.
- **Squared** — applies a quadratic transfer function, boosting bright areas
  at the expense of the shadows.
- **Asinh** — applies an inverse hyperbolic sine transfer function, offering a
  smooth and natural-looking stretch.
- **AutoStretch** — automatically computes and applies a stretch for a
  visually pleasing result. A **High definition** sub-option is available to
  increase the precision of the stretch computation.
- **Histogram** — applies a stretch based on the image histogram for a
  balanced display.

**Warning**

Only **Linear** mode (with both visualisation sliders at their minimum and
maximum positions) reflects the true pixel values. All other modes are
purely visual aids. Stretch the histogram before exporting to an external
tool.

<a id="channel-linking"></a>

### Channel linking

Immediately to the right of the mode selector is a toggle button showing a
chain link icon.

- **Closed chain** — the R, G and B channels are linked in AutoStretch mode.
- **Broken chain** — the channels are stretched independently.

<a id="visual-rendering-group"></a>

## Visual Rendering Group

<a id="negative-view"></a>

### Negative view

Toggles the display between the normal view and the **negative view** of the
image. Useful for detecting subtle artefacts or faint gradients.

<a id="false-colour-rainbow-colormap"></a>

### False colour / rainbow colormap

Toggles between normal display and a **false colour rendering** (rainbow
palette). This mode helps visualise intensity variations across the image more
clearly.

<a id="astrometry-group"></a>

## Astrometry Group

<a id="object-annotation"></a>

### Object annotation

- **Left-click** — displays the names of celestial objects if WCS (World
  Coordinate System) information is available in the image.
- **Right-click** — opens the list of available astrometric catalogues to
  select the annotation source.

<a id="celestial-grid"></a>

### Celestial grid

Shows or hides the **celestial coordinate grid** (right ascension /
declination) if WCS information is available in the image.

<a id="analysis-group"></a>

## Analysis Group

<a id="photometry-psf"></a>

### Photometry / PSF

Switches to [photometry / PSF mode](../Photometry.md#photometry). In this mode:

- A click on a star performs a PSF (Point Spread Function) fit and displays
  the photometric parameters.
- If a sequence is loaded, a **right-click** on the displayed image applies
  the PSF/photometry analysis to the entire sequence.

<a id="intensity-profile-cut"></a>

### Intensity profile cut

Activates the [intensity profile cut tool](../Intensity-Profiling.md#intensity-profiling):
draw a segment between two points on the image to display a graph of the pixel
values along that line.

<a id="zoom-group"></a>

## Zoom Group

<a id="zoom-out"></a>

### Zoom out

Reduces the zoom factor (shrinks the displayed image). Usual keyboard
shortcut: `-`.

<a id="zoom-in"></a>

### Zoom in

Increases the zoom factor (enlarges the displayed image). Usual keyboard
shortcut: `+`.

<a id="fit-to-window"></a>

### Fit to window

Toggle button. When active, the image is **automatically scaled** to fill the
available area of the window.

<a id="actual-size-1-1"></a>

### Actual size — 1:1

Displays the image at its **actual size** (1 image pixel = 1 screen pixel).

<a id="geometric-transformations-group"></a>

## Geometric Transformations Group

<a id="rotate-90-counter-clockwise"></a>

### Rotate 90° counter-clockwise

Applies a **90° counter-clockwise rotation** to the image.

<a id="rotate-90-clockwise"></a>

### Rotate 90° clockwise

Applies a **90° clockwise rotation** to the image.

<a id="horizontal-mirror"></a>

### Horizontal mirror

Applies a **horizontal flip** (reflection about the vertical axis).

<a id="vertical-mirror"></a>

### Vertical mirror

Applies a **vertical flip** (reflection about the horizontal axis).

<a id="sequence-group"></a>

## Sequence Group

<a id="sequence-image-list"></a>

### Sequence image list

Shows or hides the **side panel listing the images in the current sequence**,
along with the registration data associated with each frame.
