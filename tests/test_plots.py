"""Generates every plot from real recordings and saves them as PNG files in tests/output, so that they can be reviewed."""
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pytest

from pyNAVIS import Functions, Loaders, LocalizationSettings, MainSettings, Plots, ReportFunctions, Splitters

OUTPUT = Path(__file__).resolve().parent / "output"

pytestmark = pytest.mark.filterwarnings("ignore:.*non-interactive.*", "ignore:.*non-GUI.*")


def save(name):
    """Saves the current figure, checking that it is not blank."""
    OUTPUT.mkdir(exist_ok=True)
    figure = plt.gcf()
    figure.savefig(OUTPUT / (name + ".png"), dpi=100)
    pixels = np.asarray(figure.canvas.buffer_rgba())
    assert pixels.std() > 0


def settings_for(mono_stereo, **kwargs):
    return MainSettings(num_channels=64, mono_stereo=mono_stereo, ts_tick=0.2, verbose=False, **kwargs)


def load(test_files, name, settings):
    spikes_file = Loaders.loadAEDAT(str(test_files / name), settings)
    Functions.adapt_timestamps(spikes_file, settings)
    return spikes_file


@pytest.fixture
def mono(test_files):
    settings = settings_for(0, bin_size=10000)
    return load(test_files, "130Hz_mono_64ch_ONOFF_addr2b_ts02.aedat", settings), settings


@pytest.fixture
def stereo(test_files):
    settings = settings_for(1, bin_size=20000)
    return load(test_files, "523Hz_stereo_64ch_ONOFF_addr2b_ts02.aedat", settings), settings


@pytest.fixture
def speech(test_files):
    settings = MainSettings(num_channels=64, mono_stereo=1, address_size=4, ts_tick=1, bin_size=20000, verbose=False)
    return load(test_files, "enun_stereo_64ch_ONOFF_addr4b_ts1.aedat", settings), settings


@pytest.fixture(scope="module")
def localization():
    path = Path(__file__).resolve().parents[1] / "src/examples/test_files/500Hz_head_sweep_stereo_32ch_ONOFF_zynq_decoded_events.txt"
    settings = MainSettings(num_channels=32, mono_stereo=1, ts_tick=80e-3, bin_size=100000, verbose=False)
    localization_settings = LocalizationSettings(mso_start_channel=13, mso_end_channel=16, mso_num_neurons_channel=16)
    spikes_file, localization_file = Loaders.loadZynqGrabberData(str(path), settings, localization_settings)
    return spikes_file, localization_file, settings, localization_settings


PLOTS = {
    "spikegram": Plots.spikegram,
    "sonogram": Plots.sonogram,
    "histogram_line": lambda f, s: Plots.histogram(f, s, bar_line=1),
    "histogram_bar": lambda f, s: Plots.histogram(f, s, bar_line=0),
    "average_activity": Plots.average_activity,
}


@pytest.mark.parametrize("plot", PLOTS)
@pytest.mark.parametrize("recording", ["mono", "stereo", "speech"])
def test_plot(request, recording, plot):
    PLOTS[plot](*request.getfixturevalue(recording))
    save(f"{recording}_{plot}")


@pytest.mark.parametrize("recording", ["stereo", "speech"])
def test_difference_between_LR(request, recording):
    Plots.difference_between_LR(*request.getfixturevalue(recording))
    save(f"{recording}_difference_LR")


@pytest.mark.parametrize("plot", ["spikegram", "sonogram"])
@pytest.mark.parametrize("left_right, side", [(0, "left"), (1, "right")])
def test_stereo_to_mono(stereo, left_right, side, plot):
    result = Functions.stereo_to_mono(stereo[0], left_right, stereo[1])
    PLOTS[plot](result, settings_for(0))
    save(f"stereo_to_mono_{side}_{plot}")


@pytest.mark.parametrize("plot", ["spikegram", "sonogram"])
def test_mono_to_stereo(mono, plot):
    PLOTS[plot](Functions.mono_to_stereo(*mono, delay=50000), settings_for(1))
    save(f"mono_to_stereo_{plot}")


def test_phase_lock(mono):
    Plots.spikegram(Functions.phase_lock(*mono), settings_for(0, on_off_both=0))
    save("phase_lock_spikegram")


def test_manual_splitter(mono):
    Plots.spikegram(Splitters.manual_splitter(*mono, init=100000, end=200000), mono[1])
    save("manual_splitter_spikegram")


def test_segmenter_RT(speech):
    Plots.spikegram(Splitters.segmenter_RT(speech[0], 20, 20), speech[1])
    save("segmenter_RT_spikegram")


def test_extract_channels_activities(mono):
    Plots.spikegram(Functions.extract_channels_activities(mono[0], range(40, 60), reset_addresses=False), mono[1])
    save("extract_channels_spikegram")


def test_CSV(test_files, stereo):
    spikes_file = Loaders.loadCSV(str(test_files / "523Hz_stereo_64ch_ONOFF_addr2b_ts02.csv"))
    Plots.sonogram(spikes_file, stereo[1])
    save("csv_sonogram")


def test_mso_heatmap(localization):
    Plots.mso_heatmap(localization[1], localization[3])
    save("mso_heatmap")


@pytest.mark.parametrize("plot", ["mso_spikegram", "mso_localization_plot", "mso_histogram"])
def test_mso_plots(localization, plot):
    getattr(Plots, plot)(*localization[1:])
    save(plot)


def test_PDF_report_with_localization(localization):
    OUTPUT.mkdir(exist_ok=True)
    spikes_file, localization_file, settings, localization_settings = localization
    ReportFunctions.PDF_report(spikes_file, settings, str(OUTPUT / "report.pdf"), add_localization_report=True,
                               localization_file=localization_file, localization_settings=localization_settings)
    assert (OUTPUT / "report.pdf").read_bytes().startswith(b"%PDF")
