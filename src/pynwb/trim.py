"""Create a smaller copy of an NWB file by shrinking large datasets.

When an NWB file is large and cannot be read or validated, sharing it to debug the problem is
burdensome, and the error is rarely caused by the size of the datasets. This module writes a copy of
the file in which datasets with more than a given number of elements keep only a small leading
portion of their values. The original shape is kept, the remaining values are set to zero, and the
dataset is compressed so that it takes little space. Groups, attributes, links, references, data
types, and small datasets are kept, so the copy keeps the structure of the original file and is small
enough to share.
"""
import os
import sys
from argparse import ArgumentParser
from pathlib import Path

import h5py
import numpy as np
from h5py import h5r, h5s

DEFAULT_MAX_ELEMENTS = 1000


def _leading_selection(shape, max_elements):
    """Return slices selecting a leading portion of ``shape`` with at most ``max_elements`` elements.

    Leading dimensions are reduced first so that, e.g., the number of channels of a time series
    (the last dimension) is kept when possible.
    """
    kept = list(shape)
    for i in range(len(kept)):
        if int(np.prod(kept, dtype=np.int64)) <= max_elements:
            break
        others = int(np.prod(kept[:i] + kept[i + 1:], dtype=np.int64))
        kept[i] = max(1, min(kept[i], max_elements // max(others, 1)))
    return tuple(slice(0, k) for k in kept)


def _ref_kind(dtype):
    return h5py.check_dtype(ref=dtype)


def _contains_reference(dtype):
    if _ref_kind(dtype) is not None:
        return True
    if dtype.fields is not None:
        return any(_contains_reference(dtype.fields[name][0]) for name in dtype.fields)
    return False


def _iter_indices(shape):
    if len(shape) == 0:
        yield ()
    else:
        yield from np.ndindex(shape)


def _product(ranges):
    if not ranges:
        yield ()
        return
    for rest in _product(ranges[1:]):
        for v in ranges[0]:
            yield (v,) + rest


def _expand_blocks(blocklist, ndim):
    points = []
    for block in blocklist:
        starts = [int(v) for v in block[0]]
        ends = [int(v) for v in block[1]]
        ranges = [range(a, b + 1) for a, b in zip(starts, ends)]
        points.extend(_product(ranges))
    return points


class _Copier:
    def __init__(self, src, dst, max_elements):
        self.src = src
        self.dst = dst
        self.max_elements = max_elements
        # source object address -> path of the first hard link to that object in the destination
        self.copied = {}
        # deferred reference rewrites: (source object, attribute name or None for dataset data)
        self.deferred = []
        self.shrunk = []

    # -- structure -------------------------------------------------------------------------
    def copy_attrs(self, src_obj, dst_obj):
        for name, value in src_obj.attrs.items():
            dst_obj.attrs[name] = value
            if isinstance(value, (h5py.Reference, h5py.RegionReference)) or _contains_reference(
                np.asarray(value).dtype
            ):
                self.deferred.append((src_obj, name))

    def copy_children(self, src_group, dst_group, group_path):
        for name in src_group:
            link = src_group.get(name, getlink=True)
            path = group_path + "/" + name
            if isinstance(link, h5py.ExternalLink):
                dst_group[name] = h5py.ExternalLink(link.filename, link.path)
                continue
            if isinstance(link, h5py.SoftLink):
                dst_group[name] = h5py.SoftLink(link.path)
                continue
            obj = src_group.get(name)
            addr = h5py.h5o.get_info(obj.id).addr
            if addr in self.copied:
                dst_group[name] = self.dst[self.copied[addr]]
                continue
            self.copied[addr] = path
            if isinstance(obj, h5py.Group):
                new_group = dst_group.create_group(name)
                self.copy_attrs(obj, new_group)
                self.copy_children(obj, new_group, path)
            elif isinstance(obj, h5py.Dataset):
                self.copy_dataset(obj, dst_group, name, path)
            else:
                self.src.copy(obj, dst_group, name)

    def copy_dataset(self, src_dset, dst_group, name, path):
        shape = src_dset.shape
        large = (
            shape is not None
            and len(shape) > 0
            and src_dset.size > self.max_elements
            and not path.startswith("/specifications/")
            and not _contains_reference(src_dset.dtype)
        )
        if large:
            # Keep the shape so that links, indices, and dimension checks stay valid, but store only a
            # leading sample of the values and compress the rest, which is filled with zeros (or the
            # fill value) and therefore takes very little space.
            chunks = tuple(max(1, min(s, 1024) if i == 0 else s) for i, s in enumerate(shape))
            dst_dset = dst_group.create_dataset(
                name, shape=shape, dtype=src_dset.dtype, chunks=chunks, compression="gzip", compression_opts=4
            )
            lead = _leading_selection(shape, self.max_elements)
            dst_dset[lead] = src_dset[lead]
            self.shrunk.append((path, shape, tuple(sl.stop for sl in lead)))
            self.copy_attrs(src_dset, dst_dset)
            return

        kwargs = {}
        if src_dset.chunks is not None and shape:
            kwargs["chunks"] = src_dset.chunks
            kwargs["maxshape"] = src_dset.maxshape
            for key in ("compression", "compression_opts", "shuffle", "fletcher32", "scaleoffset"):
                value = getattr(src_dset, key)
                if value:
                    kwargs[key] = value
        if src_dset.fillvalue is not None and not _contains_reference(src_dset.dtype) and src_dset.dtype.kind != "O":
            kwargs["fillvalue"] = src_dset.fillvalue

        dst_dset = dst_group.create_dataset(name, shape=shape, dtype=src_dset.dtype, **kwargs)
        if shape is not None and src_dset.size > 0:
            if shape == ():
                dst_dset[()] = src_dset[()]
            else:
                dst_dset[...] = src_dset[...]
        if _contains_reference(src_dset.dtype):
            self.deferred.append((src_dset, None))
        self.copy_attrs(src_dset, dst_dset)

    # -- references ------------------------------------------------------------------------
    def _dest_for(self, ref, src_holder):
        target = h5r.dereference(ref, src_holder.id)
        if target is None:
            return None
        return self.copied.get(h5py.h5o.get_info(target).addr)

    def _map_reference(self, ref, src_holder):
        if not ref:
            return ref
        dst_path = self._dest_for(ref, src_holder)
        if dst_path is None:
            return ref
        dst_obj = self.dst[dst_path]
        if not isinstance(ref, h5py.RegionReference):
            return dst_obj.ref
        return self._map_region(ref, src_holder, dst_obj)

    def _map_region(self, ref, src_holder, dst_obj):
        target = h5r.dereference(ref, src_holder.id)
        space = h5r.get_region(ref, target)
        ndim = len(dst_obj.shape)
        if space.get_select_type() == h5s.SEL_POINTS:
            points = [tuple(int(c) for c in p) for p in space.get_select_elem_pointlist()]
        elif space.get_select_type() == h5s.SEL_HYPERSLABS:
            points = _expand_blocks(space.get_select_hyper_blocklist(), ndim)
        else:
            return dst_obj.regionref
        kept = [p for p in points if all(c < n for c, n in zip(p, dst_obj.shape))]
        if not kept:
            kept = [tuple(0 for _ in dst_obj.shape)]
        sid = h5s.create_simple(dst_obj.shape)
        sid.select_elements(np.asarray(kept, dtype=np.uint64).reshape(len(kept), ndim))
        return h5r.create(dst_obj.id, b".", h5r.DATASET_REGION, sid)

    def _rewrite_value(self, value, dtype, holder):
        if isinstance(value, (h5py.Reference, h5py.RegionReference)):
            return self._map_reference(value, holder)
        if _ref_kind(dtype) is not None:
            if isinstance(value, np.ndarray):
                out = np.array(value, dtype=dtype, copy=True)
                for idx in _iter_indices(value.shape):
                    out[idx] = self._map_reference(value[idx], holder)
                return out
            return self._map_reference(value, holder)
        if dtype.fields is not None and _contains_reference(dtype):
            arr = np.array(value, copy=True)
            for name in dtype.fields:
                ftype = dtype.fields[name][0]
                if _contains_reference(ftype):
                    arr[name] = self._rewrite_value(arr[name], ftype, holder)
            return arr
        return value

    def fix_references(self):
        for src_obj, attr in self.deferred:
            dst_path = None if src_obj.name == "/" else self.copied.get(h5py.h5o.get_info(src_obj.id).addr)
            if src_obj.name != "/" and dst_path is None:
                continue
            dst_obj = self.dst if dst_path is None else self.dst[dst_path]
            if attr is None:
                value = src_obj[()] if src_obj.shape == () else src_obj[...]
                new_value = self._rewrite_value(value, src_obj.dtype, src_obj)
                if src_obj.shape == ():
                    dst_obj[()] = new_value
                else:
                    new_value = np.asarray(new_value)
                    dst_obj[...] = new_value[tuple(slice(0, n) for n in dst_obj.shape)]
            else:
                value = src_obj.attrs[attr]
                dst_obj.attrs.modify(attr, self._rewrite_value(value, np.asarray(value).dtype, src_obj))


def trim_file(path, output_path=None, max_elements=DEFAULT_MAX_ELEMENTS, overwrite=False):
    """Write a smaller copy of an NWB HDF5 file in which large datasets are shrunk.

    :param path: Path of the NWB file to trim.
    :param output_path: Path of the trimmed copy. Defaults to ``<stem>_trim<suffix>`` next to the input file.
    :param max_elements: Datasets with more than this many elements keep at most this many of their leading values.
    :param overwrite: Overwrite ``output_path`` if it already exists.
    :return: A list of ``(dataset path, shape, kept shape)`` tuples for the datasets whose stored values
        were reduced, where ``kept shape`` is the shape of the leading portion of values that was kept.
    """
    path = Path(path)
    if output_path is None:
        output_path = path.with_name(path.stem + "_trim" + path.suffix)
    output_path = Path(output_path)
    if max_elements < 1:
        raise ValueError("max_elements must be at least 1")
    if output_path.resolve() == path.resolve():
        raise ValueError("The output path must be different from the input path: %s" % path)
    if output_path.exists() and not overwrite:
        raise FileExistsError("Output file already exists: %s. Use overwrite=True to replace it." % output_path)
    if not h5py.is_hdf5(path):
        raise ValueError("Not an HDF5 file: %s. Only NWB files stored in HDF5 can be trimmed." % path)

    tmp_path = output_path.with_name(output_path.name + ".tmp")
    try:
        with h5py.File(path, "r") as src, h5py.File(tmp_path, "w") as dst:
            copier = _Copier(src, dst, max_elements)
            copier.copy_attrs(src, dst)
            copier.copy_children(src, dst, "")
            copier.fix_references()
            shrunk = copier.shrunk
        os.replace(tmp_path, output_path)
    finally:
        if tmp_path.exists():
            tmp_path.unlink()
    return shrunk


def _default_output(path):
    p = Path(path)
    return str(p.with_name(p.stem + "_trim" + p.suffix))


def trim_cli():
    """Command line interface for :func:`trim_file`."""
    parser = ArgumentParser(
        prog="pynwb-trim",
        description=(
            "Create a smaller copy of an NWB file for sharing and debugging by shrinking datasets with more "
            "than --max-elements elements. The original file is not modified."
        ),
    )
    parser.add_argument("path", type=str, help="NWB file to trim")
    parser.add_argument(
        "-o", "--output", dest="output", type=str, default=None,
        help="path of the trimmed copy (default: <name>_trim<suffix> next to the input file)",
    )
    parser.add_argument(
        "--max-elements", dest="max_elements", type=int, default=DEFAULT_MAX_ELEMENTS,
        help="datasets with more than this many elements are shrunk (default: %d)" % DEFAULT_MAX_ELEMENTS,
    )
    parser.add_argument("-f", "--overwrite", dest="overwrite", action="store_true", help="overwrite the output file")
    args = parser.parse_args()

    output = args.output if args.output is not None else _default_output(args.path)
    try:
        shrunk = trim_file(args.path, output, max_elements=args.max_elements, overwrite=args.overwrite)
    except (OSError, ValueError) as e:
        print("Error: %s" % e, file=sys.stderr)
        sys.exit(1)

    print("Wrote %s (%d bytes) from %s (%d bytes)." % (
        output, os.path.getsize(output), args.path, os.path.getsize(args.path)))
    if shrunk:
        print("Shrunk %d dataset(s):" % len(shrunk))
        for name, old, new in shrunk:
            print("  %s: %s -> %s" % (name, old, new))
    else:
        print("No datasets had more than %d elements." % args.max_elements)

if __name__ == "__main__":
    trim_cli()
