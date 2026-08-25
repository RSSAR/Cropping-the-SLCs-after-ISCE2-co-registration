#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
get_s1_bbox.py

Calculate Sentinel-1 stack bounding boxes for ISCE2 stackSentinel.py.

Supports:
  - Sentinel-1 *.SAFE directories
  - Sentinel-1 *.zip products

Outputs:
  1. Maximum/union extent of the whole stack
  2. Common overlap extent among all acquisition dates
  3. A ready-to-copy stackSentinel.py -b argument

BBox order:
    South North West East (SNWE)

Example:
    python get_s1_bbox.py ../SLC
    python get_s1_bbox.py ../SLC --margin 0.01
"""

import argparse
import re
import sys
import zipfile
from collections import defaultdict
from pathlib import Path
import xml.etree.ElementTree as ET


DATE_RE = re.compile(r"_(\d{8})T\d{6}_")


def local_name(tag):
    """Remove XML namespace."""
    return tag.split("}")[-1]


def get_date(name):
    """Extract YYYYMMDD acquisition date from Sentinel-1 filename."""
    m = DATE_RE.search(name)
    if not m:
        raise ValueError(f"Cannot extract acquisition date from: {name}")
    return m.group(1)


def extent_from_xml(xml_bytes):
    """
    Extract extent from Sentinel-1 annotation geolocation grid.

    Returns:
        (south, north, west, east)
    """
    root = ET.fromstring(xml_bytes)

    lats = []
    lons = []

    for elem in root.iter():
        if local_name(elem.tag) != "geolocationGridPoint":
            continue

        lat = None
        lon = None

        for child in elem:
            name = local_name(child.tag)

            if name == "latitude":
                try:
                    lat = float(child.text)
                except (TypeError, ValueError):
                    pass

            elif name == "longitude":
                try:
                    lon = float(child.text)
                except (TypeError, ValueError):
                    pass

        if lat is not None and lon is not None:
            lats.append(lat)
            lons.append(lon)

    if not lats or not lons:
        raise RuntimeError("No geolocationGridPoint found")

    # Simple check for antimeridian cases
    if max(lons) - min(lons) > 180:
        raise RuntimeError(
            "Product appears to cross the antimeridian; "
            "this script does not currently handle that case."
        )

    return min(lats), max(lats), min(lons), max(lons)


def merge_union(extents):
    """
    Union bounding rectangle.

    Each extent:
        south, north, west, east
    """
    return (
        min(x[0] for x in extents),
        max(x[1] for x in extents),
        min(x[2] for x in extents),
        max(x[3] for x in extents),
    )


def merge_common(extents):
    """Common intersection bounding rectangle."""
    south = max(x[0] for x in extents)
    north = min(x[1] for x in extents)
    west = max(x[2] for x in extents)
    east = min(x[3] for x in extents)

    if south >= north or west >= east:
        raise RuntimeError(
            "No common overlap exists among all acquisition dates."
        )

    return south, north, west, east


def extent_from_safe(path):
    """Read all Sentinel-1 annotation XML files from a SAFE directory."""
    annotation_dir = path / "annotation"

    if not annotation_dir.exists():
        raise RuntimeError(f"annotation directory not found: {path}")

    xml_files = sorted(annotation_dir.glob("*.xml"))

    if not xml_files:
        raise RuntimeError(f"No annotation XML found: {path}")

    extents = []

    for xml_file in xml_files:
        try:
            extents.append(extent_from_xml(xml_file.read_bytes()))
        except Exception:
            continue

    if not extents:
        raise RuntimeError(f"No usable annotation XML: {path}")

    return merge_union(extents)


def extent_from_zip(path):
    """Read Sentinel-1 annotation XML files directly from ZIP."""
    extents = []

    with zipfile.ZipFile(path, "r") as zf:
        # Only annotation/*.xml; excludes calibration/noise subdirectories.
        names = [
            n for n in zf.namelist()
            if re.search(r"/annotation/[^/]+\.xml$", n, flags=re.I)
        ]

        for name in names:
            try:
                extents.append(extent_from_xml(zf.read(name)))
            except Exception:
                continue

    if not extents:
        raise RuntimeError(f"No usable annotation XML: {path}")

    return merge_union(extents)


def find_products(path):
    """Find SAFE directories and Sentinel-1 ZIP files."""
    path = Path(path)

    if not path.exists():
        raise FileNotFoundError(path)

    if path.is_file():
        if path.suffix.lower() == ".zip":
            return [path]
        raise ValueError(f"Unsupported input file: {path}")

    safes = [
        p for p in path.rglob("*.SAFE")
        if p.is_dir()
    ]

    zips = [
        p for p in path.rglob("*.zip")
        if p.is_file()
        and p.name.upper().startswith(("S1A_", "S1B_", "S1C_"))
    ]

    products = safes + zips
    products.sort(key=lambda p: p.name)

    return products


def fmt_bbox(bbox):
    """Format SNWE bbox."""
    return " ".join(f"{v:.6f}" for v in bbox)


def main():
    parser = argparse.ArgumentParser(
        description=(
            "Calculate Sentinel-1 maximum and common-overlap bounding boxes "
            "for ISCE2 stackSentinel.py."
        ),
        formatter_class=argparse.RawTextHelpFormatter,
        epilog=(
            "Examples:\n"
            "  python get_s1_bbox.py ../SLC\n"
            "  python get_s1_bbox.py ../SLC --margin 0.01\n\n"
            "BBox order used by stackSentinel.py:\n"
            "  South North West East (SNWE)\n"
        ),
    )

    parser.add_argument(
        "slc_dir",
        help="Directory containing Sentinel-1 SAFE/ZIP products",
    )

    parser.add_argument(
        "--margin",
        type=float,
        default=0.0,
        help=(
            "Shrink common-overlap bbox inward by this many degrees "
            "(default: 0.0)"
        ),
    )

    args = parser.parse_args()

    products = find_products(args.slc_dir)

    if not products:
        print("ERROR: No Sentinel-1 SAFE/ZIP products found.")
        return 1

    print(f"\nFound {len(products)} Sentinel-1 product(s).\n")

    # Multiple slices on the same acquisition date are merged first.
    date_extents = defaultdict(list)
    failed = []

    for product in products:
        try:
            date = get_date(product.name)

            if product.is_dir():
                extent = extent_from_safe(product)
            else:
                extent = extent_from_zip(product)

            date_extents[date].append(extent)

            print(
                f"{date}  "
                f"S={extent[0]:.6f} "
                f"N={extent[1]:.6f} "
                f"W={extent[2]:.6f} "
                f"E={extent[3]:.6f}  "
                f"{product.name}"
            )

        except Exception as e:
            failed.append((product, str(e)))

    if not date_extents:
        print("\nERROR: No usable Sentinel-1 products.")
        return 2

    # Merge multiple slices belonging to the same date.
    per_date = {
        date: merge_union(extents)
        for date, extents in date_extents.items()
    }

    dates = sorted(per_date)

    # Maximum extent over entire stack.
    maximum = merge_union(list(per_date.values()))

    # Common overlap among all dates.
    common = merge_common(list(per_date.values()))

    # Optional inward margin.
    if args.margin > 0:
        s, n, w, e = common

        common = (
            s + args.margin,
            n - args.margin,
            w + args.margin,
            e - args.margin,
        )

        if common[0] >= common[1] or common[2] >= common[3]:
            raise RuntimeError("--margin is too large.")

    print("\n" + "=" * 72)
    print(f"Number of acquisition dates: {len(dates)}")

    print("\nMAXIMUM / UNION EXTENT (SNWE)")
    print(fmt_bbox(maximum))

    print("\nCOMMON OVERLAP (SNWE)")
    print(fmt_bbox(common))

    print("\nRecommended for stackSentinel.py:")
    print(f"-b '{fmt_bbox(common)}'")

    print("\nExample:")
    print(
        "stackSentinel.py "
        "... "
        f"-b '{fmt_bbox(common)}' "
        "-W slc"
    )

    print("=" * 72)

    if failed:
        print("\nWARNING: Failed products:")
        for p, err in failed:
            print(f"  {p}: {err}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
