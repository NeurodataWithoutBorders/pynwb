import os
import subprocess
import sys
from tempfile import TemporaryDirectory

import h5py
import numpy as np

from pynwb import NWBHDF5IO, TimeSeries, validate
from pynwb.ecephys import ElectricalSeries
from pynwb.testing import TestCase
from pynwb.testing.mock.file import mock_NWBFile
from pynwb.trim import trim_file


class TestTrimFile(TestCase):

    def setUp(self):
        self.tmpdir = TemporaryDirectory()
        self.dir = self.tmpdir.name
        self.path = os.path.join(self.dir, "source.nwb")

        nwbfile = mock_NWBFile()
        device = nwbfile.create_device(name="device")
        group = nwbfile.create_electrode_group(
            name="group", description="description", location="location", device=device
        )
        for _ in range(4):
            nwbfile.add_electrode(
                x=1.0, y=2.0, z=3.0, imp=-1.0, location="location", filtering="filtering", group=group
            )
        region = nwbfile.create_electrode_table_region(region=list(range(4)), description="all")
        ts1 = TimeSeries(name="ts1", data=np.arange(20000.0).reshape(5000, 4), timestamps=np.arange(5000.0), unit="V")
        ts2 = TimeSeries(name="ts2", data=np.ones((5000, 4)), timestamps=ts1, unit="V")
        es = ElectricalSeries(name="es", data=np.ones((5000, 4)), electrodes=region, rate=1000.0)
        for ts in (ts1, ts2, es):
            nwbfile.add_acquisition(ts)
        rng = np.random.default_rng(0)
        for _ in range(50):
            nwbfile.add_unit(spike_times=np.sort(rng.uniform(0, 100, 100)))
        with NWBHDF5IO(self.path, "w") as io:
            io.write(nwbfile)

    def tearDown(self):
        self.tmpdir.cleanup()

    def test_trim_reduces_size_and_keeps_structure(self):
        out = os.path.join(self.dir, "trimmed.nwb")
        shrunk = trim_file(self.path, out)

        self.assertLess(os.path.getsize(out), os.path.getsize(self.path))
        self.assertIn("/acquisition/ts1/data", [s[0] for s in shrunk])

        with h5py.File(self.path, "r") as src, h5py.File(out, "r") as dst:
            # shapes are kept, so dimension checks and indices stay valid
            self.assertEqual(dst["acquisition/ts1/data"].shape, src["acquisition/ts1/data"].shape)
            self.assertEqual(dst["units/spike_times"].shape, src["units/spike_times"].shape)
            # a leading sample of the values is kept and the rest is zero
            np.testing.assert_array_equal(dst["acquisition/ts1/data"][:250, :], src["acquisition/ts1/data"][:250, :])
            self.assertTrue(np.all(dst["acquisition/ts1/data"][250:, :] == 0))
            # small datasets are copied unchanged
            np.testing.assert_array_equal(dst["units/id"][:], src["units/id"][:])
            # soft links stay soft links
            self.assertIsInstance(dst["acquisition/ts2"].get("timestamps", getlink=True), h5py.SoftLink)
            # references point to the objects in the new file
            target = dst["units/spike_times_index"].attrs["target"]
            self.assertEqual(dst[target].name, "/units/spike_times")
            table = dst["acquisition/es/electrodes"].attrs["table"]
            self.assertEqual(dst[table].name, "/general/extracellular_ephys/electrodes")

        with NWBHDF5IO(out, "r") as io:
            nwbfile = io.read()
            self.assertEqual(nwbfile.acquisition["ts1"].data.shape, (5000, 4))
            self.assertEqual(len(nwbfile.units), 50)
            self.assertEqual(len(nwbfile.acquisition["es"].electrodes), 4)
        self.assertEqual(validate(path=out), [])

    def test_default_output_path(self):
        shrunk = trim_file(self.path)
        self.assertTrue(os.path.exists(os.path.join(self.dir, "source_trim.nwb")))
        self.assertGreater(len(shrunk), 0)

    def test_source_is_not_modified(self):
        with open(self.path, "rb") as f:
            before = f.read()
        trim_file(self.path, os.path.join(self.dir, "trimmed.nwb"))
        with open(self.path, "rb") as f:
            self.assertEqual(f.read(), before)

    def test_existing_output_requires_overwrite(self):
        out = os.path.join(self.dir, "trimmed.nwb")
        trim_file(self.path, out)
        with self.assertRaises(FileExistsError):
            trim_file(self.path, out)
        trim_file(self.path, out, overwrite=True)

    def test_output_cannot_be_input(self):
        with self.assertRaises(ValueError):
            trim_file(self.path, self.path, overwrite=True)

    def test_invalid_max_elements(self):
        with self.assertRaises(ValueError):
            trim_file(self.path, os.path.join(self.dir, "trimmed.nwb"), max_elements=0)

    def test_not_hdf5(self):
        path = os.path.join(self.dir, "not_hdf5.nwb")
        with open(path, "w") as f:
            f.write("not an hdf5 file")
        with self.assertRaises(ValueError):
            trim_file(path, os.path.join(self.dir, "trimmed.nwb"))

    def test_references(self):
        path = os.path.join(self.dir, "refs.h5")
        with h5py.File(path, "w") as f:
            a = f.create_dataset("a", data=np.arange(5000.0))
            b = f.create_dataset("b", data=np.arange(20))
            f.create_dataset(
                "regions",
                data=np.array([a.regionref[3:6], a.regionref[4990:4995], b.regionref[[1, 2]]]),
                dtype=h5py.regionref_dtype,
            )
            dtype = np.dtype([("ref", h5py.ref_dtype), ("value", "i4")])
            compound = f.create_dataset("compound", (2,), dtype=dtype)
            compound[0] = (a.ref, 1)
            compound[1] = (b.ref, 2)
            f.attrs["ref"] = b.ref
            group = f.create_group("group")
            group["hard"] = b
            group["hard2"] = b

        out = os.path.join(self.dir, "refs_trim.h5")
        trim_file(path, out)
        with h5py.File(out, "r") as f:
            regions = [(f[r].name, f[r][r].tolist()) for r in f["regions"]]
            self.assertEqual(regions[0], ("/a", [3.0, 4.0, 5.0]))
            self.assertEqual(regions[1][0], "/a")
            self.assertEqual(regions[2], ("/b", [1, 2]))
            self.assertEqual([f[r["ref"]].name for r in f["compound"]], ["/a", "/b"])
            self.assertEqual([int(r["value"]) for r in f["compound"]], [1, 2])
            self.assertEqual(f[f.attrs["ref"]].name, "/b")
            self.assertEqual(
                h5py.h5o.get_info(f["group/hard"].id).addr, h5py.h5o.get_info(f["group/hard2"].id).addr
            )


class TestTrimCLI(TestCase):

    def test_cli(self):
        with TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "source.nwb")
            nwbfile = mock_NWBFile()
            nwbfile.add_acquisition(TimeSeries(name="ts", data=np.ones(5000), rate=1.0, unit="V"))
            with NWBHDF5IO(path, "w") as io:
                io.write(nwbfile)

            result = subprocess.run(
                [sys.executable, "-m", "pynwb.trim", path], capture_output=True, text=True
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(os.path.exists(os.path.join(tmpdir, "source_trim.nwb")))
            self.assertIn("Shrunk 1 dataset(s)", result.stdout)

            out = os.path.join(tmpdir, "other.nwb")
            args = [sys.executable, "-m", "pynwb.trim", path, "-o", out, "--max-elements", "100"]
            result = subprocess.run(args, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            result = subprocess.run(args, capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("already exists", result.stderr)
            result = subprocess.run(args + ["--overwrite"], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
