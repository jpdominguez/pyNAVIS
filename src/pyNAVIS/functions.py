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

import time

import numpy as np

from .objects import LocalizationFile, SpikesFile
from .savers import Savers
from .utils import Utils


class Functions:

	@staticmethod
	def check_SpikesFile(spikes_file, settings):
		"""
        Checks if the spiking information contained in the SpikesFile is correct and prints "The loaded SpikesFile file has been checked and it's OK" if the file passes all the checks.

        Parameters:
                spikes_file (SpikesFile): File to check.
                settings (MainSettings): Configuration parameters for the file to check.

        Returns:
                None.

        Raises:
                TimestampOrderError: If the SpikesFile contains at least one timestamp which value is less than 0.
                TimestampOrderError: If the SpikesFile contains at least one timestamp that is lesser than its previous one.
                AddressValueError: If the SpikesFile contains at least one address less than 0 or greater than the num_channels that you specified in the MainSettings.
        Notes:
                If mono_stereo is set to 1 (stereo) in the MainSettings, then  addresses should be less than num_channels*2.

                If on_off_both is set to 1 (both) in the MainSettings, then addresses should be less than num_channels*2.

                If mono_stereo is set to 1 and on_off_both is set to 1 in the MainSettings, then addresses should be less than num_channels*2*2.
        """
		# Convert to numpy arrays
		addresses = np.asarray(spikes_file.addresses)
		timestamps = np.asarray(spikes_file.timestamps)

		# Check if all timestamps are greater than zero
		any_negative = np.any(timestamps < 0)

		if any_negative and settings.verbose:
			print("[Functions.check_SpikesFile] > TimestampOrderError: The SpikesFile file that you loaded has at least one timestamp that is less than 0.")

		# Check if each timestamp is greater than its previous one
		increasing_order = np.all(timestamps[:-1] <= timestamps[1:])

		if (not increasing_order) and settings.verbose:
			print("[Functions.check_SpikesFile] > TimestampOrderError: The SpikesFile file that you loaded has at least one timestamp whose value is lesser than its previous one.")

		# Calculate maximum number of addresses
		number_of_addresses = settings.num_channels * (settings.on_off_both + 1) * (settings.mono_stereo + 1)

		# Check if all addresses are between zero and the total number of addresses
		all_in_range = np.all((addresses >= 0) & (addresses < number_of_addresses))

		if (not all_in_range) and settings.verbose:
			print("[Functions.check_SpikesFile] > AddressValueError: The SpikesFile file that you loaded has at least one event whose address is either less than 0 or greater than the number of addresses that you specified.")

		# Check if all is OK
		all_ok = not any_negative and increasing_order and all_in_range

		if all_ok and settings.verbose:
			print("[Functions.check_SpikesFile] > The loaded SpikesFile file has been checked and it's OK")

		return not any_negative, increasing_order, all_in_range

	@staticmethod
	def check_LocalizationFile(localization_file, settings, localization_settings):
		"""
		Checks if the spiking information contained in the LocalizationFile is correct and prints "The loaded LocalizationFile file has been checked and it's OK" if the file passes all the checks.
		
		Parameters:
				localization_file (LocalizationFile): File to check.
				settings (MainSettings): Configuration parameters for the file to check.
				localization_settings (LocalizationSettings): Configuration parameters of the localization model for the file to check.

		Returns:
				None.
		
		Raises:
				TimestampOrderError: If the LocalizationFile contains at least one timestamp which value is less than 0.
				TimestampOrderError: If the LocalizationFile contains at least one timestamp that is lesser than its previous one.
				ChannelValueError: If the LocalizationFile contains at least one address less than mso_start_channel or greater than mso_end_channel that you specified in the LocalizationSettings.
				NeuronIDValueError: If the LocalizationFile contains at least one address less than 0 or greater than the mso_num_neurons_channel you specified in LocalizationSettings
		Notes:   
				If mso_start_channel is set to 33 and mso_end_channel is set to 36, there will be four possible channel values: [33, 36]
		"""

		# Check if all timestamps are greater than zero
		a = all(item >= 0  for item in localization_file.mso_timestamps)

		if not a:
			print("[Functions.check_LocalizationFile] > TimestampOrderError: The LocalizationFile file that you loaded has at least one timestamp that is less than 0.")

		# Check if each timestamp is greater than its previous one
		b = not any(i > 0 and localization_file.mso_timestamps[i] < localization_file.mso_timestamps[i-1] for i in range(len(localization_file.mso_timestamps)))

		if not b:
			print("[Functions.check_LocalizationFile] > TimestampOrderError: The LocalizationFile file that you loaded has at least one timestamp whose value is lesser than its previous one.")

		# Check if all channel values are between mso_start_channel and mso_end_channel
		c = all(item >= localization_settings.mso_start_channel and item <= localization_settings.mso_end_channel for item in localization_file.mso_channels)

		if not c:
			print("[Functions.check_LocalizationFile] > ChannelValueError: The LocalizationFile file that you loaded has at least one event whose channel value is either less than mso_start_channel or greater than mso_end_channel.")

		# Check if all neuron IDs are between zero and the number of mso_num_neurons_channel
		d = all(item >= 0 and item < localization_settings.mso_num_neurons_channel for item in localization_file.mso_neuron_ids)

		if not d:
			print("[Functions.check_LocalizationFile] > NeuronIDValueError: The LocalizationFile file that you loaded has at least one event whose neuron ID value is either less than zero or greater than mso_num_neurons_channel.")

		if a and b and c and d:
			print("[Functions.check_LocalizationFile] > The loaded LocalizationFile file has been checked and it's OK")

	@staticmethod
	def adapt_timestamps(spikes_file, settings):
		"""
		Subtracts the smallest timestamp of the timestamps list to all of the timestamps contained in the list (in order to start from 0)
		It also adapts timestamps based on the tick frequency (ts_tick in the MainSettings).

		Parameters:
		  		spikes_file (SpikesFile or LocalizationFile): File to adapt. In a LocalizationFile, the MSO and LSO timestamps are adapted together.
				settings (MainSettings): Configuration parameters for the file to adapt.

		Returns:
				adapted_timestamps:  Adapted timestamps list.
		"""
		if isinstance(spikes_file, LocalizationFile):
			mso_timestamps = np.asarray(spikes_file.mso_timestamps)
			lso_timestamps = np.asarray(spikes_file.lso_timestamps)
			if len(mso_timestamps) + len(lso_timestamps) == 0:
				print("[Functions.adapt_timestamps] > The LocalizationFile timestamps are empty")
				return

			minimum_ts = 0
			if settings.reset_timestamp:
				# Both populations share the same time origin
				minimum_ts = min(np.min(timestamps) for timestamps in (mso_timestamps, lso_timestamps) if len(timestamps) > 0)

			spikes_file.mso_timestamps = ((mso_timestamps - minimum_ts) * settings.ts_tick).astype(np.int64)
			spikes_file.lso_timestamps = ((lso_timestamps - minimum_ts) * settings.ts_tick).astype(np.int64)
			spikes_file.adapted = True
			return

		if len(spikes_file.timestamps)>0:
			# Convert to numpy array
			timestamps = np.asarray(spikes_file.timestamps)

			if settings.reset_timestamp:
				# Substract the minimum to all timestamps
				minimum_ts = spikes_file.min_ts
				adapted_timestamps = (timestamps - minimum_ts) * settings.ts_tick

				# Update the maximum and minimum values
				spikes_file.max_ts = (spikes_file.max_ts - minimum_ts) * settings.ts_tick
				spikes_file.min_ts = 0
			else:
				adapted_timestamps = timestamps * settings.ts_tick

				# Update the maximum and minimum values
				spikes_file.max_ts = np.max(adapted_timestamps)
				spikes_file.min_ts = np.min(adapted_timestamps)

			# Update the timestamps
			spikes_file.timestamps = adapted_timestamps.astype(dtype=np.dtype(">u" + str(settings.timestamp_size)))
			spikes_file.adapted = True
		else:
			print("[Functions.adapt_timestamps] > The SpikesFile timestamps are empty")


	@staticmethod
	def start_timestamps_at_zero(spikes_file, settings):
		"""
		Makes the timestamps of a SpikesFile start at 0. ts_tick is only applied if the timestamps were not adapted before, so that it is never applied twice.

		Parameters:
				spikes_file (SpikesFile): File to modify.
				settings (MainSettings): Configuration parameters for the file.

		Returns:
				None.
		"""
		if getattr(spikes_file, 'adapted', False) and len(spikes_file.timestamps) > 0:
			timestamps = np.asarray(spikes_file.timestamps)
			spikes_file.timestamps = timestamps - np.min(timestamps)
			spikes_file.min_ts = 0
			spikes_file.max_ts = np.max(spikes_file.timestamps)
		else:
			Functions.adapt_timestamps(spikes_file, settings)


	@staticmethod
	def order_SpikesFile(spikes_file, settings):
		# Indices that would sort the file
		indexes = np.argsort(spikes_file.timestamps)

		# Sort the arrays
		spikes_file.addresses = spikes_file.addresses[indexes]
		spikes_file.timestamps = spikes_file.timestamps[indexes]


	@staticmethod
	def phase_lock(spikes_file, settings, posNeg_both = 0):
		"""
		Performs the phase lock operation over a SpikesFile. This can only be performed to SpikeFiles with both ON and OFF addresses. The phaselock operation puts a spike in the output only when the spike train from a specific channel changes from ON (positive part of the signal) to OFF (negative part of the signal). This heavily reduces the number of spikes at the output.
		
		Parameters:
				spikes_file (SpikesFile): File used to perform the phase lock.
				settings (MainSettings): Configuration parameters of the input file.
				posNeg_both (int, optional): If set to 0, a spike is generated only when spike trains change from ON to OFF addresses. If set to 1, a spike is generated every time spike trains change from ON to OFF addresses or vice versa.

		Returns:
				SpikesFile:  Phase-locked SpikesFile.

		Raises:
				SettingsError: If the on_off_both parameter is not set to 1 (both) in the MainSettings.
		"""

		if settings.on_off_both == 1:
			addresses = np.asarray(spikes_file.addresses).astype(np.int64)
			timestamps = np.asarray(spikes_file.timestamps)
			channels = addresses // 2
			polarities = addresses % 2

			# Group the spikes by channel, keeping their original order within each channel
			order = np.argsort(channels, kind='stable')
			sorted_channels = channels[order]
			sorted_polarities = polarities[order]

			# Compare each spike with the previous one from the same channel
			same_channel = sorted_channels[1:] == sorted_channels[:-1]
			if posNeg_both:
				changes = sorted_polarities[1:] != sorted_polarities[:-1]
			else:
				changes = (sorted_polarities[:-1] == 0) & (sorted_polarities[1:] == 1)

			# Recover the original order of the selected spikes
			indexes = np.sort(order[1:][same_channel & changes])

			phase_locked_file = SpikesFile(channels[indexes], timestamps[indexes])
			phase_locked_file.adapted = getattr(spikes_file, 'adapted', False)
			phase_locked_file.addresses = phase_locked_file.addresses.tolist()
			phase_locked_file.timestamps = phase_locked_file.timestamps.tolist()
			return phase_locked_file
		else:
			print("[Functions.phase_lock] > SettingsError: this functionality cannot be applied to files that do not have ON/positive and OFF/negative addresses. Check the on_off_both setting for more information.")


	@staticmethod
	def stereo_to_mono(spikes_file, left_right, settings, return_save_both = 0, path = None, output_format = '.aedat'):
		"""
		Generates a mono AEDAT SpikesFile from a stereo SpikesFile.

		Parameters:
				spikes_file (SpikesFile): Input file.
				left_right (int): Set to 0 if you want to extract the left part of the SpikesFile, or to 1 if you want the right part.
				settings (MainSettings): Configuration parameters for the input file.
				return_save_both (int, optional): Set it to 0 to return the SpikesFile, to 1 to save the SpikesFile in the output path, and to 2 to do both.
				path (string, optional): Path where the output file will be saved. Format should not be specified. Not needed if return_save_both is set to 0.
				output_format (string, optional): Output format of the file. Currently supports '.aedat', '.csv', ".txt" and ".txt_rel". See the Savers class for more information.
				

		Returns:
				SpikesFile: SpikesFile containing the shift. Returned only if return_save_both is either 0 or 2.
		
		Raises:
				AttributeError: If the input file is a mono SpikesFile (settings.mono_stereo is set to 0).
		"""

		if settings.mono_stereo:
			addresses = np.asarray(spikes_file.addresses).astype(np.int64)
			timestamps = np.asarray(spikes_file.timestamps)

			# Select the spikes from the desired cochlea
			addresses_per_cochlea = settings.num_channels*(settings.on_off_both + 1)
			first_address = left_right*addresses_per_cochlea
			mask = (addresses >= first_address) & (addresses < first_address + addresses_per_cochlea)

			spikes_file_mono = SpikesFile(addresses[mask] - first_address, timestamps[mask].astype(np.int64))
			spikes_file_mono.adapted = getattr(spikes_file, 'adapted', False)

			if return_save_both == 0:
				return spikes_file_mono
			elif return_save_both == 1 or return_save_both == 2:
				Savers.save_as_any(spikes_file_mono, path=path, output_format=output_format, settings=settings)
				if return_save_both == 2:
					return spikes_file_mono

		else:
			print("[Functions.stereo_to_mono] > SettingsError: this functionality cannot be performed over a mono aedat file.")


	@staticmethod
	def mono_to_stereo(spikes_file, settings, delay = 0, return_save_both = 0, path = None, output_format = '.aedat'):
		"""
		Generates a stereo AEDAT SpikesFile from a mono SpikesFile with a specific delay between both.

		Parameters:
				spikes_file (SpikesFile): Input file.
				delay (int): Delay (microseconds) introduced between left and right spikes. Can be either negative or positive.
				settings (MainSettings): Configuration parameters for the input file.
				return_save_both (int, optional): Set it to 0 to return the SpikesFile, to 1 to save the SpikesFile in the output path, and to 2 to do both.
				path (string, optional): Path where the output file will be saved. Format should not be specified. Not needed if return_save_both is set to 0.
				output_format (string, optional): Output format of the file. Currently supports '.aedat', '.csv', ".txt" and ".txt_rel". See the Savers class for more information.

		Returns:
				SpikesFile: SpikesFile containing the shift. Returned only if return_save_both is either 0 or 2.
		
		Raises:
				SettingsError: If the input file is a stereo SpikesFile (settings.mono_stereo is set to 1).

		Note:	The timestamp of the left event is used as reference. Thus, the timestamp of the right event will be ts_right = ts_left + delay.
		"""

		if settings.mono_stereo == 0:
			addresses = np.asarray(spikes_file.addresses).astype(np.int64)
			timestamps = np.asarray(spikes_file.timestamps)
			if timestamps.dtype.kind == 'u':
				# Signed integers are needed to support negative delays
				timestamps = timestamps.astype(np.int64)

			new_addresses = np.concatenate((addresses, addresses + settings.num_channels*(settings.on_off_both+1)))
			new_timestamps = np.concatenate((timestamps, timestamps + delay))
			if delay < 0:
				new_timestamps = new_timestamps - delay

			# Sort by timestamp (and by address when timestamps are equal)
			order = np.lexsort((new_addresses, new_timestamps))
			spikes_file_new = SpikesFile(new_addresses[order], new_timestamps[order])
			spikes_file_new.adapted = getattr(spikes_file, 'adapted', False)

			if return_save_both == 0:
				return spikes_file_new
			elif return_save_both == 1 or return_save_both == 2:
				#settings_new = copy.deepcopy(settings)
				#settings_new.mono_stereo = 1
				Savers.save_as_any(spikes_file_new, path=path, output_format=output_format, settings=settings)
				if return_save_both == 2:
					return spikes_file_new

		else:
			print("[Functions.mono_to_stereo] > SettingsError: this functionality cannot be performed over a stereo aedat file.")


	@staticmethod
	def extract_channels_activities(spikes_file, addresses, reset_addresses = True, verbose = False):
		"""
		Extract information from a specific set of addresses from the SpikesFile.
		
		Parameters:
				spikes_file (SpikesFile): File to use.
				addresses (int[]): List of addresses to extract.
				reset_addresses (boolean, optional): If set to true, addresses IDs will start from 0. If not, they will keep their original IDs.
				verbose (boolean, optional): Set to True if you want the execution time of the function to be printed.

		Returns:
				SpikesFile:  SpikesFile containing only the information from the addresses specified as input from spikes_file.
		"""

		if verbose == True: start_time = time.time()
		all_addresses = np.asarray(spikes_file.addresses)
		all_timestamps = np.asarray(spikes_file.timestamps)

		mask = np.isin(all_addresses, list(addresses))
		selected_addresses = all_addresses[mask].astype(np.int64)
		selected_timestamps = all_timestamps[mask]
		if reset_addresses == True and len(selected_addresses) > 0:
			selected_addresses = selected_addresses - addresses[0]

		# Order by timestamp, keeping the original order when timestamps are equal
		order = np.argsort(selected_timestamps, kind='stable')
		new_spikes_file = SpikesFile(selected_addresses[order], selected_timestamps[order])
		new_spikes_file.adapted = getattr(spikes_file, 'adapted', False)
		new_spikes_file.addresses = new_spikes_file.addresses.tolist()
		new_spikes_file.timestamps = new_spikes_file.timestamps.tolist()
		if verbose == True: print('EXTRACT CHANNELS CALCULATION', time.time() - start_time)
		return new_spikes_file


	@staticmethod
	def ISI(spikes_file, verbose = False):
		"""
		Generates an array with the inter-spike intervals of the input SpikesFile.
		
		Parameters:
				spikes_file (SpikesFile or string): File or path to use.
				settings (MainSettings): Configuration parameters for the input file.
				verbose (boolean, optional): Set to True if you want the execution time of the function to be printed.

		Returns:
				int[]: inter-spike interval array.
		"""

		if verbose == True: start_time = time.time()

		isi_array = np.diff(spikes_file.timestamps)

		if verbose == True: print('ISI CALCULATION', time.time() - start_time)

		return isi_array