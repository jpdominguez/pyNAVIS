#################################################################################
##                                                                             ##
##    Copyright C 2018  Juan P. Dominguez-Morales                              ##
##                                                                             ##
##    This file is part of pyNAVIS.                                            ##
##                                                                             ##
##    pyNAVIS is free software: you can redistribute it and/or modify          ##
##    it under the terms of the GNU General Public License as published by     ##
##    the Free Software Foundation, either version 3 of the License, or        ##
##    (at your option) any later version.                                      ##
##                                                                             ##
##    pyNAVIS is distributed in the hope that it will be useful,               ##
##    but WITHOUT ANY WARRANTY; without even the implied warranty of           ##
##    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.See the              ##
##    GNU General Public License for more details.                             ##
##                                                                             ##
##    You should have received a copy of the GNU General Public License        ##
##    along with pyNAVIS.  If not, see <http://www.gnu.org/licenses/>.         ##
##                                                                             ##
#################################################################################


import numpy as np
import time
import os

from .functions import Functions
from .savers import Savers
from .objects import SpikesFile

class Splitters:

    @staticmethod
    def manual_splitter(spikes_file, settings, init, end = -1, return_save_both = 0, output_format = '.aedat', path=None):
        """
        Extract a portion of the input SpikesFile file.

        Parameters:
                spikes_file (SpikesFile): Input file.
                init (int): First timestamp from which to start extracting. 
                end (int): Last timestamp from which to stop extracting. 
                settings (MainSettings): Configuration parameters for the input file.
                return_save_both (int, optional): Set it to 0 to return the resultant SpikesFile, to 1 to save the SpikesFile in the output path, and to 2 to do both.
                output_format (string, optional): Output format of the file. Currently supports '.aedat', '.csv', ".txt" and ".txt_rel". See the Savers class for more information.
                path (string, optional): Path where the output file will be saved. Format should not be specified. Not needed if return_save_both is set to 0.

        Returns:
                SpikesFile: SpikesFile containing the extracted portion of the input file. Returned only if return_save_both is either 0 or 2.
        """

        #THIS IS NOT NEEDED IF TS ARE SORTED
        addresses = np.asarray(spikes_file.addresses)
        timestamps = np.asarray(spikes_file.timestamps)
        order = np.argsort(timestamps, kind='stable')
        addresses = addresses[order]
        timestamps = timestamps[order]

        if end == -1:
            end = timestamps[-1]

        a = np.searchsorted(timestamps, init, side='left')
        b = np.searchsorted(timestamps, end, side='right')

        spikes_file_new = SpikesFile([], [])
        spikes_file_new.adapted = getattr(spikes_file, 'adapted', False)
        spikes_file_new.addresses = addresses[a:b].tolist()
        spikes_file_new.timestamps = timestamps[a:b]

        if settings.reset_timestamp == True:
            minimum_ts = np.min(spikes_file_new.timestamps)
            spikes_file_new.timestamps = spikes_file_new.timestamps - minimum_ts
        spikes_file_new.min_ts = np.min(spikes_file_new.timestamps)
        spikes_file_new.max_ts = np.max(spikes_file_new.timestamps)
        if not settings.reset_timestamp:
            spikes_file_new.timestamps = spikes_file_new.timestamps.tolist()

        if return_save_both == 0:
            return spikes_file_new
        elif return_save_both == 1 or return_save_both == 2:
            Savers.save_as_any(spikes_file_new, path=path, output_format=output_format, settings=settings) 
            if return_save_both == 2:
                return spikes_file_new


    @staticmethod
    def segmenter_RT(spikes_file, noise_threshold, bin_width, return_save_both = 0, output_format = '.aedat', path=None, settings = None, verbose = False):
        """
        Removes background noise.

        A FIFO of size noise_threshold will be filling up with every spike. If the timestamp difference between the \
             first and the last spike in the FIFO is lower or equal than bin_width, then the most recent spike is saved.

        Parameters:
                spikes_file (SpikesFile): Input file.
                noise_threshold (int): Size of the FIFO. 
                bin_width (int): Time difference (in ms).
                return_save_both (int, optional): Set it to 0 to return the resultant SpikesFile, to 1 to save the SpikesFile in the output path, and to 2 to do both.
                output_format (string, optional): Output format of the file. Currently supports '.aedat', '.csv', ".txt" and ".txt_rel". See the Savers class for more information.
                path (string, optional): Path where the output file will be saved. Format should not be specified. Not needed if return_save_both is set to 0.
                settings (MainSettings, optional): Configuration parameters for the output file. Only needed when saving the output as an AEDAT file.
                verbose (boolean, optional): Set to True if you want the execution time of the function to be printed.

        Returns:
                SpikesFile: SpikesFile containing the processed input file. Returned only if return_save_both is either 0 or 2.
        """

        fifo_size = int(noise_threshold)
        if fifo_size < 1:
            raise ValueError("noise_threshold must be at least 1")

        if verbose == True: start_time = time.time()

        addresses = np.asarray(spikes_file.addresses)
        timestamps = np.asarray(spikes_file.timestamps)
        float_timestamps = timestamps.astype(np.float64)    # Avoids unsigned integer underflows.

        # Spikes are only evaluated once the FIFO has filled completely.
        indexes = np.arange(int(np.ceil(noise_threshold)) - 1, len(timestamps))

        # Compare each spike with the oldest one in the FIFO at that moment.
        elapsed = float_timestamps[indexes] - float_timestamps[indexes - fifo_size + 1]
        indexes = indexes[elapsed <= bin_width * 1000]

        spikes_filtered = SpikesFile(addresses[indexes], timestamps[indexes])  # SpikesFile where the output will be saved.
        spikes_filtered.adapted = getattr(spikes_file, 'adapted', False)
        spikes_filtered.addresses = spikes_filtered.addresses.tolist()
        spikes_filtered.timestamps = spikes_filtered.timestamps.tolist()

        if verbose == True: print('SEGMENTER_RT CALCULATION', time.time() - start_time)

        if return_save_both == 0:
            return spikes_filtered
        elif return_save_both == 1 or return_save_both == 2:
            Savers.save_as_any(spikes_filtered, path=path, output_format=output_format, settings=settings) 
            if return_save_both == 2:
                return spikes_filtered


    @staticmethod
    def automatic_splitter(spikes_file, noise_threshold, bin_width, path, settings, output_format = '.aedat'):
        """
        Generate a set of files from the one received as input based on the silences in between words/sounds. This function uses segmenter_RT.
        NOTE: more tests needed to confirm that it works in any case.
        
        Parameters:
                spikes_file (SpikesFile): Input file.                
                noise_threshold (int): Size of the FIFO. 
                bin_width (int): Time difference (in ms).
                path (string): Path where the output files will be saved. Format should not be specified.
                settings (MainSettings, optional): Configuration parameters for the output file. Only needed when saving the output as an AEDAT file.
                output_format (string, optional): Output format of the file. Currently supports '.aedat', '.csv', ".txt" and ".txt_rel". See the Savers class for more information.                
                
        Returns:
                None.
        """
        number_of_splits_generated = 0
        index_previous_split = 0
        new_spikes_file = SpikesFile([], [])
        spikes_filtered = Splitters.segmenter_RT(spikes_file,noise_threshold, bin_width, return_save_both = 0)

        num_spikes = len(spikes_filtered.timestamps)
        for i in range(1, num_spikes + 1):
            # Split at every silence of at least bin_width (ms, while timestamps are in microseconds), and after the last spike
            if i == num_spikes or spikes_filtered.timestamps[i] - spikes_filtered.timestamps[i-1] >= bin_width * 1000:
                new_spikes_file.addresses = spikes_filtered.addresses[index_previous_split:i]
                new_spikes_file.timestamps = spikes_filtered.timestamps[index_previous_split:i]
                index_previous_split = i
                number_of_splits_generated += 1

                Savers.save_as_any(new_spikes_file, os.path.join(path, "split") + str(number_of_splits_generated), output_format, settings)