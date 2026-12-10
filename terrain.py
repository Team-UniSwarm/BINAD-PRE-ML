"""Stream the cells of an ESRI ASCII elevation grid and summarize valid samples."""
import hashlib
import math
from pathlib import Path


def summarize(path):
    digest = hashlib.sha256()
    header = {}
    total = missing = 0
    low, high, mean = math.inf, -math.inf, 0.
    with Path(path).open("rb") as source:
        for line in source:
            digest.update(line)
            words = line.split()
            if not words:
                continue
            key = words[0].decode("ascii").lower()
            if key in {"nrows", "ncols", "xllcorner", "yllcorner", "xllcenter", "yllcenter", "cellsize", "nodata_value"}:
                if total or len(words) != 2 or key in header:
                    raise ValueError("Malformed grid header")
                header[key] = float(words[1])
                if not math.isfinite(header[key]):
                    raise ValueError("Invalid grid header value")
                continue
            cols, rows = header.get("ncols", 0), header.get("nrows", 0)
            if cols != len(words) or rows <= 0 or not rows.is_integer() or header.get("cellsize", 0) <= 0:
                raise ValueError("Grid dimensions or cell size are invalid")
            if total >= cols * rows:
                raise ValueError("Extra grid rows")
            for word in words:
                value = float(word)
                total += 1
                if value == header.get("nodata_value", -9999):
                    missing += 1
                elif math.isfinite(value):
                    low, high = min(low, value), max(high, value)
                    mean += (value - mean) / (total - missing)
                else:
                    raise ValueError("Nonfinite grid sample")
    if not total or total != header["nrows"] * header["ncols"]:
        raise ValueError("Grid is incomplete")
    valid = total - missing
    return {"file": Path(path).name, "sha256": digest.hexdigest(), "cells": total,
            "nodata": missing, "min": low if valid else None, "max": high if valid else None,
            "mean": mean if valid else None, "cell_size": header["cellsize"]}
