"""Checks the NumPy implementations against simple spike-by-spike versions of the same algorithms."""
import struct

import numpy as np
import pytest

from pyNAVIS import Functions, Loaders, MainSettings, Savers, SpikesFile, Splitters


def make_settings(**kwargs):
    options = dict(num_channels=64, mono_stereo=1, on_off_both=1, address_size=2, ts_tick=1, verbose=False)
    options.update(kwargs)
    return MainSettings(**options)


def events(spikes_file):
    return list(zip(map(int, spikes_file.addresses), map(int, spikes_file.timestamps)))


@pytest.fixture(params=range(12))
def spikes(request):
    """Random files, both as lists and as the big-endian unsigned arrays that loadAEDAT returns."""
    rng = np.random.default_rng(request.param)
    size = int(rng.integers(50, 300))
    addresses = rng.integers(0, 256 if request.param % 3 else 12, size)
    timestamps = np.sort(rng.integers(0, 5000, size))
    if request.param % 2:
        return SpikesFile(addresses.tolist(), timestamps.tolist())
    return SpikesFile(addresses.astype(">u2"), timestamps.astype(">u4"))


@pytest.mark.parametrize("both", [0, 1])
def test_phase_lock(spikes, both):
    previous, expected = {}, []
    for address, timestamp in events(spikes):
        channel, polarity = address // 2, address % 2
        last = previous.get(channel)
        if (last == 0 and polarity == 1) or (both and last == 1 and polarity == 0):
            expected.append((channel, timestamp))
        previous[channel] = polarity
    assert events(Functions.phase_lock(spikes, make_settings(), both)) == expected


def test_phase_lock_without_phase_changes():
    assert events(Functions.phase_lock(SpikesFile([0, 0], [1, 2]), make_settings())) == []


@pytest.mark.parametrize("noise_threshold, bin_width", [(1, 1), (3, 0.04), (2.5, 0.02), (20, 0.3), (1000, 1)])
def test_segmenter_RT(spikes, noise_threshold, bin_width):
    fifo, expected = [0] * int(noise_threshold), []
    for i, (address, timestamp) in enumerate(events(spikes)):
        fifo = fifo[1:] + [timestamp]
        if timestamp - fifo[0] <= bin_width * 1000 and i + 1 >= noise_threshold:
            expected.append((address, timestamp))
    assert events(Splitters.segmenter_RT(spikes, noise_threshold, bin_width)) == expected


def test_segmenter_RT_rejects_empty_fifo():
    with pytest.raises(ValueError):
        Splitters.segmenter_RT(SpikesFile([1], [1]), 0, 1)


@pytest.mark.parametrize("left_right", [0, 1])
def test_stereo_to_mono(spikes, left_right):
    expected = [(a - 128 * left_right, t) for a, t in events(spikes) if a // 128 == left_right]
    assert events(Functions.stereo_to_mono(spikes, left_right, make_settings())) == expected


@pytest.mark.parametrize("reset", [True, False])
def test_extract_channels_activities(spikes, reset):
    # The first address is not the lowest one, so some of the results are negative
    channels = [5, 3, 9, 70]
    expected = [(a - 5 * reset, t) for a, t in events(spikes) if a in channels]
    assert events(Functions.extract_channels_activities(spikes, channels, reset)) == expected


@pytest.mark.parametrize("reset", [True, False])
@pytest.mark.parametrize("init, end", [(0, -1), (500, 3000), (-5, 2000)])
def test_manual_splitter(spikes, reset, init, end):
    expected = [(a, t) for a, t in events(spikes) if t >= init and (end == -1 or t <= end)]
    if reset:
        expected = [(a, t - expected[0][1]) for a, t in expected]
    result = Splitters.manual_splitter(spikes, make_settings(reset_timestamp=reset), init, end)
    assert events(result) == expected
    assert (result.min_ts, result.max_ts) == (expected[0][1], expected[-1][1])


@pytest.mark.parametrize("delay", [0, 700, -700])
def test_mono_to_stereo(spikes, delay):
    expected = events(spikes) + [(a + 128, t + delay) for a, t in events(spikes)]
    expected = sorted(((a, t - min(delay, 0)) for a, t in expected), key=lambda event: (event[1], event[0]))
    result = Functions.mono_to_stereo(spikes, make_settings(mono_stereo=0), delay)
    assert events(result) == expected
    assert (result.min_ts, result.max_ts) == (expected[0][1], expected[-1][1])


@pytest.mark.parametrize("address_size, address_format", [(2, ">H"), (4, ">L")])
@pytest.mark.parametrize("ts_tick", [1, 0.2, 80e-3])
def test_save_AEDAT(spikes, tmp_path, address_size, address_format, ts_tick):
    expected = b"".join(struct.pack(address_format, a) + struct.pack(">L", int(t // ts_tick)) for a, t in events(spikes))
    Savers.save_AEDAT(spikes, str(tmp_path / "out"), make_settings(address_size=address_size, ts_tick=ts_tick))
    assert (tmp_path / "out.aedat").read_bytes() == expected


@pytest.mark.parametrize("address, timestamp", [(70000, 1), (1, -1), (1, 2**32)])
def test_save_AEDAT_rejects_values_that_do_not_fit(tmp_path, address, timestamp):
    with pytest.raises(struct.error):
        Savers.save_AEDAT(SpikesFile([address], [timestamp]), str(tmp_path / "out"), make_settings())


def test_segmenter_RT_saves_AEDAT(tmp_path):
    settings = make_settings()
    result = Splitters.segmenter_RT(SpikesFile([1, 2, 3], [0, 5, 9]), 2, 1, return_save_both=2,
                                    path=str(tmp_path / "out"), settings=settings)
    assert events(Loaders.loadAEDAT(str(tmp_path / "out.aedat"), settings)) == events(result) == [(2, 5), (3, 9)]


def test_stereo_and_mono_conversions_return_arrays(spikes):
    for result in (Functions.stereo_to_mono(spikes, 0, make_settings()),
                   Functions.mono_to_stereo(spikes, make_settings(mono_stereo=0), 10)):
        assert isinstance(result.addresses, np.ndarray)
        assert isinstance(result.timestamps, np.ndarray)
