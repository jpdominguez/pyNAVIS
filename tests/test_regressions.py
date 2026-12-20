import shutil

import matplotlib.pyplot as plt
import numpy as np
import pytest

from pyNAVIS import (DatasetGenerators, Functions, Loaders, LocalizationSettings, MainSettings, Plots, ReportFunctions,
                     Savers, SpikesFile, Splitters)
from pyNAVIS.objects import LocalizationFile

STEREO = "523Hz_stereo_64ch_ONOFF_addr2b_ts02"


@pytest.fixture
def stereo():
    return MainSettings(num_channels=64, mono_stereo=1, ts_tick=0.2, verbose=False)


@pytest.fixture
def mono():
    return MainSettings(num_channels=64, mono_stereo=0, ts_tick=0.2, verbose=False)


def adapted_file():
    """File whose timestamps are already in microseconds and do not start at 0."""
    spikes_file = SpikesFile(np.arange(256), np.arange(256) * 1000 + 50000)
    spikes_file.adapted = True
    return spikes_file


@pytest.mark.parametrize("plot", [Plots.spikegram, Plots.sonogram])
@pytest.mark.parametrize("derive", [
    lambda f, s: Functions.stereo_to_mono(f, 0, s),
    lambda f, s: Functions.stereo_to_mono(f, 1, s),
    lambda f, s: Functions.extract_channels_activities(f, [3, 4, 5]),
    lambda f, s: Splitters.segmenter_RT(Functions.stereo_to_mono(f, 0, s), 2, 5),
])
def test_plots_do_not_apply_ts_tick_twice(stereo, mono, plot, derive):
    result = derive(adapted_file(), stereo)
    original = np.array(result.timestamps)
    plot(result, mono)
    np.testing.assert_array_equal(result.timestamps, original - original.min())


def test_plots_still_adapt_files_that_were_not_adapted(stereo):
    spikes_file = SpikesFile([1, 2, 3], [100, 600, 1100])
    Plots.spikegram(spikes_file, stereo)
    np.testing.assert_array_equal(spikes_file.timestamps, [0, 100, 200])


def test_adapt_timestamps_without_reset(stereo):
    stereo.reset_timestamp = False
    spikes_file = SpikesFile(np.array([1, 2, 3]), np.array([1000, 5000, 3000]))
    Functions.order_SpikesFile(spikes_file, stereo)
    Functions.adapt_timestamps(spikes_file, stereo)
    np.testing.assert_array_equal(spikes_file.timestamps, [200, 600, 1000])
    assert (spikes_file.min_ts, spikes_file.max_ts) == (200, 1000)


def test_mono_to_stereo_from_AEDAT(test_files, mono, stereo):
    spikes_file = Loaders.loadAEDAT(str(test_files / "130Hz_mono_64ch_ONOFF_addr2b_ts02.aedat"), mono)
    Functions.adapt_timestamps(spikes_file, mono)
    result = Functions.mono_to_stereo(spikes_file, mono, delay=500)
    assert len(result.addresses) == 2 * len(spikes_file.addresses)
    Plots.spikegram(result, stereo)


def test_sonogram_from_CSV(test_files, stereo):
    spikes_file = Loaders.loadCSV(str(test_files / (STEREO + ".csv")))
    assert Plots.sonogram(spikes_file, stereo, return_data=True).sum() > 0


def test_automatic_splitter(tmp_path):
    settings = MainSettings(num_channels=64, mono_stereo=1, ts_tick=1, verbose=False)
    words = [list(range(start, start + 50, 5)) for start in (0, 100000, 200000)]
    Splitters.automatic_splitter(SpikesFile(list(range(30)), sum(words, [])), 2, 1, str(tmp_path), settings)
    saved = [Loaders.loadAEDAT(str(path), settings).timestamps.tolist() for path in sorted(tmp_path.iterdir())]
    # The first spike is discarded while the FIFO is filling, and the first one of each word because of the silence
    assert saved == [word[1:] for word in words]


def test_save_TXT_relativeTS_in_one_file(tmp_path):
    Savers.save_TXT_relativeTS(SpikesFile([7, 8, 9], [30, 10, 15]), str(tmp_path / "out"), split=False)
    assert (tmp_path / "out_relativeTS.txt").read_text() == "8, 0\n9, 5\n7, 15\n"


def test_generate_histogram_dataset(test_files, tmp_path, stereo):
    (tmp_path / "in").mkdir()
    shutil.copy(test_files / (STEREO + ".aedat"), tmp_path / "in")
    DatasetGenerators.generate_histogram_dataset(str(tmp_path / "in"), str(tmp_path / "out"), stereo)
    spikes_file = Loaders.loadAEDAT(str(test_files / (STEREO + ".aedat")), stereo)
    np.testing.assert_array_equal(np.loadtxt(tmp_path / "out" / (STEREO + ".aedat.csv")),
                                  np.bincount(spikes_file.addresses, minlength=256))
    assert plt.get_fignums() == []


@pytest.mark.filterwarnings("ignore:.*non-interactive.*", "ignore:.*non-GUI.*")
def test_mso_heatmap():
    Plots.mso_heatmap(LocalizationFile([0, 1, 1], [13, 14, 14], [1, 2, 3]), LocalizationSettings(13, 16, 16))


def test_PDF_report(test_files, tmp_path, stereo):
    ReportFunctions.PDF_report(str(test_files / (STEREO + ".aedat")), stereo, str(tmp_path / "report.pdf"))
    assert (tmp_path / "report.pdf").read_bytes().startswith(b"%PDF")


def test_adapt_timestamps_of_a_localization_file(stereo):
    localization_file = LocalizationFile([0, 1], [13, 14], [1000, 2000], [0], [5], [500])
    Functions.adapt_timestamps(localization_file, stereo)
    np.testing.assert_array_equal(localization_file.mso_timestamps, [100, 300])
    np.testing.assert_array_equal(localization_file.lso_timestamps, [0])


@pytest.mark.filterwarnings("ignore:.*non-interactive.*", "ignore:.*non-GUI.*")
def test_mso_localization_plot_leaves_gaps_without_spikes(stereo):
    stereo.ts_tick, stereo.bin_size = 2, 100
    # In microseconds: neuron 3 in the first bin, nothing in the second one and neuron 7 in the third one
    localization_file = LocalizationFile([3, 7, 7], [13, 13, 13], [0, 110, 125], [], [], [])
    for _ in range(2):  # ts_tick must be applied only once
        Plots.mso_localization_plot(localization_file, stereo, LocalizationSettings(13, 16, 16))
        np.testing.assert_array_equal(plt.gca().lines[0].get_ydata(), [3, np.nan, 7])


@pytest.mark.filterwarnings("ignore:.*non-interactive.*", "ignore:.*non-GUI.*")
def test_PDF_report_from_ZynqGrabber_file(test_files, tmp_path):
    settings = MainSettings(num_channels=32, mono_stereo=1, ts_tick=80e-3, bin_size=100000, verbose=False)
    ReportFunctions.PDF_report(str(test_files / "500Hz_head_sweep_stereo_32ch_ONOFF_zynq_decoded_events.txt"), settings,
                               str(tmp_path / "report.pdf"), add_localization_report=True,
                               localization_settings=LocalizationSettings(13, 16, 16))
    assert (tmp_path / "report.pdf").read_bytes().startswith(b"%PDF")
