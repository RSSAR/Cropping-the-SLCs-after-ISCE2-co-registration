# Cropping the SLCs after ISCE2 Co-registration

A utility for cropping an **ISCE2 topsStack `merged/` directory** by geographic latitude/longitude bounds after Sentinel-1 SLC co-registration.

The tool is intended to prepare a smaller region of interest for subsequent InSAR processing, including workflows such as MintPy or DS-InSAR analysis.

> Current repository note: the executable distributed here is `crop_stack_by_lalo.pyc` (compiled Python bytecode). The original source file is not currently included in this repository.

## What the tool crops

The program works on an ISCE2 `topsStack` merged directory and crops both:

- merged SLC products;
- associated geometry products.

The target area is specified with a geographic bounding box.

## Bounding-box convention

The bounding box order is:

```text
South North West East
```

or:

```text
S N W E
```

Example:

```text
34.96 35.13 92.72 93.60
```

## Requirements

The compiled program expects the following command-line tools to be available in `PATH`:

- `gdal_translate`
- `gdal2isce_xml.py`

These are typically provided through GDAL and an ISCE2 environment.

Because the repository currently contains a `.pyc` file rather than source code, the Python version used to execute it must also be compatible with the bytecode version.

## Basic usage

The program's built-in usage follows this form:

```bash
python crop_stack_by_lalo.py \
    --infile <merged_dir> \
    --outfile <output_dir> \
    --bbox S N W E
```

Example:

```bash
python crop_stack_by_lalo.py \
    --infile ./merged \
    --outfile ./merged_crop \
    --bbox 34.96 35.13 92.72 93.60
```

If you are using the compiled file in this repository, the actual invocation depends on whether your Python environment can execute that `.pyc` directly.

## Main arguments

| Argument | Description |
| --- | --- |
| `--infile` | Input ISCE2 `merged/` directory containing SLC and geometry products. |
| `--outfile` | Output directory for the cropped products. |
| `--bbox S N W E` | Geographic crop region in degrees: south, north, west, east. |

## Expected workflow

A typical workflow is:

```text
Sentinel-1 SLCs
      ↓
ISCE2 topsStack co-registration
      ↓
merged/
      ↓
crop_stack_by_lalo
      ↓
merged_crop/
      ↓
MintPy / DS-InSAR / other downstream analysis
```

Cropping after co-registration can significantly reduce disk usage and downstream processing cost when only a small region of interest is needed.

## How the crop window is determined

From the compiled program, the crop window is derived from the latitude and longitude rasters in the ISCE2 geometry products. The program references:

```text
lat.rdr.full.vrt
lon.rdr.full.vrt
```

The geographic `S N W E` limits are converted into an image-space crop window, after which GDAL is used to extract the corresponding raster subset.

## Output

The output directory contains the cropped subset of the selected ISCE2 merged products. Geometry metadata are regenerated as needed with `gdal2isce_xml.py` so that downstream ISCE2/MintPy-style workflows can continue to recognize the raster products correctly.

## Important notes

- Run the tool only after ISCE2 co-registration has produced a valid `merged/` directory.
- Make sure the requested bounding box actually overlaps the latitude/longitude coverage of the input geometry.
- Keep `gdal_translate` and `gdal2isce_xml.py` available in your shell `PATH`.
- Geographic bounds are given in degrees.
- For reproducibility and long-term maintenance, publishing the original `crop_stack_by_lalo.py` source file is strongly recommended instead of relying only on `.pyc` bytecode.

## Author

Shuai Wang  
China University of Mining and Technology
