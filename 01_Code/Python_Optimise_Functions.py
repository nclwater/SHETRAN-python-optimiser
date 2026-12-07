# TODO:
#   - Consider (and test) whether the value of bad simulations should be set to +/-100 or whether 
#       this is too harsh a punishment. Perhaps RMSE max should be limited to the catchment depth.
#   - Add the number of runs to the optimisation csv? 

# --- Import Packages ---
import os
from datetime import datetime
import shutil
import pandas as pd
import subprocess
import re
import optuna
from scipy.stats import pearsonr
import numpy as np

# Import general SHETRAN functions:
import sys

sys.path.append("I:/SHETRAN_GB_2021/01_Scripts/SHETRAN_UK_Generic_Catchment_Setup_Scripts/")
import Functions_Model_Set_Up as SHE_setup
import Functions_Model_Visualisation as SHE_visualise


# import optuna  # https://optuna.readthedocs.io/en/stable/installation.html


# --- Define Functions ---

# --- LOAD FILES ---
# def load_recorded_flow(flow_path):
#     flow = pd.read_csv(flow_path, parse_dates=[0], skiprows=1, sep='\t|,', dayfirst=True, header=None,
#                        engine='python')  # header=None,
#     # engine=python allows multiple delimiters can be used
#     # Set the column names:
#     flow.columns = ['Date', 'Flow']
#     flow.set_index('Date', inplace=True)
#     flow['Flow'][flow['Flow'] < 0] = np.nan
#     return flow


# def load_recorded_level(level_path):
#     levels = pd.read_csv(level_path, parse_dates=[0], dayfirst=True, skiprows=1, header=None)
#     levels.columns = ['Date', 'Level']
#     levels.set_index('Date', inplace=True)
#     return levels


# def load_shetran_regular_discharge(flow_path, st=None):
#     flow = pd.read_csv(flow_path, skiprows=1, header=None)
#     if st is None:
#         # TODO - check why you have made this strange 12/1 date (UKCP18?).
#         st = "12/1/1980" if len(flow) >= 30000 else "1/1/1980"
#     flow.index = pd.date_range(start=st, periods=len(flow), freq='D')
#     flow.index.name = "Date"
#     flow.columns = ["Flow"]
#     return flow


# def load_shetran_regular_groundaterlevel(level_path, st=None):
#     level = pd.read_csv(level_path, skiprows=1, header=None)
#     if st is None:
#         # TODO - check why you have made this strange 12/1 date (UKCP18?).
#         st = "12/1/1980" if len(level) >= 30000 else "1/1/1980"
#     level.index = pd.date_range(start=st, periods=len(level), freq='D')
#     level.index.name = "Date"
#     level.columns = ["Depth"]
#     return level


# def load_shetran_h5(h5_path, element_number, h5_variable=None, start_date='01/01/1980'):
#     # This will only read outputs that are in list form (not grid).
#     # It also uses SwapDateFormat so that most (all?) types of date string should work.
#
#     # Open the H5 file:
#     with h5py.File(h5_path, 'r', driver='core') as hf:
#         # # Print the contents of the H5 file:
#         # for key in hf.keys():
#         #     print(key)
#         #     print(hf[key].keys())
#
#         # Automatically find the overland flow variable (this will not work if there are multiple '...ovr_flow' variables):
#         variables = hf["VARIABLES"].keys()
#         if h5_variable not in variables:
#             h5_variable = [v for v in variables if v.endswith(h5_variable[-8:])][0]
#
#         # if h5_variable is None:
#         #     variables = hf["VARIABLES"].keys()
#         #     h5_variable = [v for v in variables if v.endswith('ovr_flow')][0]
#         #     # print(hf["VARIABLES"]['  4 ovr_flow'].keys())
#         #     print(f'Possible variables are "{variables}".\n Selected "{h5_variable}" variable automatically. Check there are none similar.')
#
#         # Extract the overland flow variable:
#         h5_time = hf["VARIABLES"][h5_variable]['time'][:]
#         h5_values = hf["VARIABLES"][h5_variable]['value'][:]
#
#         # Convert time from hours into actual timestep units (so timestep of 24 will convert 24.0154hrs into 1 day
#         # h5_timestep = np.round(h5_time/timestep_hrs,0)
#
#         # Select only the element of interest:
#         if "ph_depth" in h5_variable:
#             # This grid does not contain the rivers, so the element number is too big. We need to work out the
#             # element number relative to the end of the list (rather than the start).
#             max_element_number = np.max(hf["CATCHMENT_SPREADSHEETS"]["SV4_numbering"][:])
#             inverse_element_number = max_element_number - element_number
#             python_element = h5_values.shape[0] - inverse_element_number
#             h5_timeseries = h5_values[python_element - 1, :]  # element_number is one higher than the python index
#
#         else:
#             h5_timeseries = h5_values[element_number - 1, :, :]  # element_number is one higher than the python index
#
#             # Find the main flow direction (i.e. the largest row of largest flows):
#             direction = np.argmax(abs(h5_timeseries.sum(
#                 axis=1)))  # (The axis=1 sums each row to a single number, producing a 1D array of sums, and then, argmax finds the index of the largest sum)
#
#             # Subset to only the main flow direction: (SHETRAN flows have 4 rows (S,W,N,E - maybe in different order)
#             h5_timeseries = abs(h5_timeseries[direction, :])
#
#         # Convert the hours into a date:
#         start_date = datetime.strptime(SwapDateFormat(start_date, True, '/'), '%Y/%m/%d').date()
#         h5_dates = [start_date + timedelta(hours=int(t)) for t in h5_time]
#
#         # Convert into dataframe:
#         df = pd.DataFrame({'date': h5_dates, 'value': h5_timeseries})
#         df.set_index('date', inplace=True)
#
#         return df


# --- GENERAL SHETRAN FUNCTIONS ---

def convert_to_float(value):
    """
    Function to attempt converting a string to float (for dealing with Soil Type parameter)
    """
    try:
        return float(value)
    except ValueError:
        return value


def read_library_file(lib_path):
    with open(lib_path, 'r') as file:
        return file.readlines()


def extract_xml_parameter(xml_line):
    """
    This will take a full line from the library file and return the parameter value.
     '<PrecipitationTimeSeriesData>43018_Precip.csv</PrecipitationTimeSeriesData>\n' --> '43018_Precip.csv'
    """
    return xml_line.split('>')[1].split('<')[0]


def extract_xml_chunk(LibraryFile_path: str, chunk_id: str):
    """
    :param LibraryFile_path str: path to a library file
    :param chunk_id str: SoilDetail or SoilProperty or VegetationDetail
    return a table (pandas DataFrame) of text section from the library file. Format will be mix of text and numeric.
    """

    # Read in the library file:
    lib_lines = read_library_file(LibraryFile_path)

    # Extract the section that we've interested in from the library file:
    chunk_lines = []
    for line in lib_lines:
        if f'<{chunk_id}>' in line:
            chunk_lines.append(extract_xml_parameter(line).split(','))

    # Convert the chunk to a dataframe:
    lib_df = pd.DataFrame(chunk_lines)
    lib_df.columns = [x.strip() for x in lib_df.iloc[0]]  # grab the first row for the header
    lib_df = lib_df[1:]  # take the data less the header row

    return lib_df


def count_landcover_uses(LibraryFile_path: str, type_column: str=None, as_area_percentage:bool=False, write_path=None):
    """
    This has been edited - do not use it for soils as it doesn't work.
    :param LibraryFile_path str: path to a library file
    :param chunk_id str: SoilDetail or VegetationDetail [NO LONGER USED]
    :param type_column str: The name of the soil or land cover type column (e.g. 'Soil Type' or 'Veg Type #' in older SHETRAN 'Soil Number' or 'Land Cover Number' in newer versions).
    return a pandas DataFrame of each subsurface soil type and the number of cells that it is used on.
    """

    # Load the soil map:
    lib_lines = read_library_file(LibraryFile_path)

    # if 'soil' in chunk_id.lower():
    #     map_id = '<SoilMap>'
    #     if type_column == None:
    #         type = 'Soil Type'
    #     else:
    #         type = type_column
    # else:
    # map_id = '<VegMap>'
    if type_column == None:
        type = 'Veg Type #'
    else:
        type = type_column

    for line in lib_lines:
        if '<VegMap>' in line:
            map_path = extract_xml_parameter(line)
            break
    map, _, _, _, _, _, _, _, _ = SHE_setup.read_ascii_raster(os.path.join(os.path.dirname(LibraryFile_path), map_path),
                                                       data_type=int, return_metadata=True, replace_NA=False)

    # Count the number of each value in map:
    unique_values, counts = np.unique(map, return_counts=True)
    count_dict = dict(zip(unique_values, counts))
    if -9999 in count_dict.keys():
        del count_dict[-9999]  # (Remove -9999)

    # # TROUBLESHOOTING:
    # print(count_dict)

    lib_df = extract_xml_chunk(LibraryFile_path, 'VegetationDetail')

    # Create a count of the number of times each element is used in the map:
    lib_df['Count'] = lib_df.iloc[:, 0].map(lambda x: count_dict.get(int(x.strip()), 0))

    # Trim to just the type and count columns:
    lib_df = lib_df[[type, 'Count']]

    # # TROUBLESHOOTING:
    # print(lib_df)

    # Group by the type:
    total_coverage = lib_df.groupby([type]).sum()

    # Order numerically:
    total_coverage = total_coverage.sort_index(key=lambda idx: idx.astype(int))

    # Check whether you need to write the data:
    write = True if write_path is not None else False
    
    # Convert to percentage of area if required:
    if as_area_percentage:
        mask_name = SHE_setup.get_library_parameter(LibraryFile_path, parameter_string='MaskFileName')
        lib_folder = os.path.dirname(LibraryFile_path)
        mask_path = os.path.join(lib_folder, mask_name)
        mask_area = SHE_visualise.mask_area(mask_path, valid=0)
        percentage_coverage = round(total_coverage / mask_area * 100, 1)
        percentage_coverage.columns = ['Percentage_coverage']
        if write:
            percentage_coverage.to_csv(write_path)
        return percentage_coverage
    else:
        total_coverage.columns = ['Total_coverage']
        if write:
            total_coverage.to_csv(write_path)
        return total_coverage


def count_soil_uses(LibraryFile_path: str, as_percentage: bool = False, write_path=None):
    """Count how many mapped soil columns contain each soil."""
    lib_lines = read_library_file(LibraryFile_path)

    # Find the soil-column map.
    map_path = None
    for line in lib_lines:
        if '<SoilMap>' in line:
            map_path = extract_xml_parameter(line)
            break

    if map_path is None:
        raise ValueError(f"No <SoilMap> entry found in {LibraryFile_path}")

    soil_map, *_ = SHE_setup.read_ascii_raster(
        os.path.join(os.path.dirname(LibraryFile_path), map_path),
        data_type=int,
        return_metadata=True,
        replace_NA=False
    )

    # Count the mapped occurrences of each soil-column category.
    categories, counts = np.unique(soil_map, return_counts=True)
    category_counts = {
        int(category): int(count)
        for category, count in zip(categories, counts)
        if int(category) != -9999
    }

    # Each soil layer receives the count of its parent column category.
    detail_df = extract_xml_chunk(LibraryFile_path, 'SoilDetail')
    detail_df['Column Category'] = pd.to_numeric(
        detail_df['Column Category'].str.strip()
    ).astype(int)
    detail_df['Soil Number'] = pd.to_numeric(
        detail_df['Soil Number'].str.strip()
    ).astype(int)
    detail_df['Count'] = detail_df['Column Category'].map(
        lambda category: category_counts.get(category, 0)
    )

    # Include soils with zero coverage too, using SoilProperty as the soil list.
    property_df = extract_xml_chunk(LibraryFile_path, 'SoilProperty')
    soil_numbers = pd.to_numeric(
        property_df['Soil Number'].str.strip()
    ).astype(int)

    total_coverage = (
        detail_df.groupby('Soil Number')['Count']
        .sum()
        .reindex(soil_numbers, fill_value=0)
        .to_frame(name='Total_coverage')
    )
    total_coverage.index.name = 'Soil Number'

    # Check whether you need to write the data:
    write = True if write_path is not None else False

    if as_percentage:
        total_coverage = total_coverage / total_coverage.sum()*100
        total_coverage = total_coverage.round(1)
        total_coverage.columns = ['Percentage_coverage']
        if write:
            total_coverage.to_csv(write_path)
        return total_coverage
    else:
        total_coverage.columns = ['Total_coverage']
        if write:
            total_coverage.to_csv(write_path)
        return total_coverage


# def SwapDateFormat(DateString, year_first=True, sep_character='/'): # MOVED TO SHE_setup
#     """
#     DateString: Date with format "1985-01-01" will be returned as "01/01/1985" ad vise versa
#     This could be combined with SwapDateFormat_list if you wanted.
#     """
#
#     # --- New method:
#     # Swap non-numerics to '-'
#     DateString = re.sub("[^0-9.]", '-', DateString)
#     # Split on '-' so that we can see whether year or day is first:
#     parts = DateString.split('-')
#     # Rejoin, potentially reversed, seperated by the desired character:
#     if (year_first & (len(parts[0]) < len(parts[2]))) or (not year_first & (len(parts[0]) > len(parts[2]))):
#         DateString_flipped = sep_character.join(list(reversed(DateString.split('-'))))
#     else:
#         DateString_flipped = sep_character.join(list(DateString.split('-')))
#
#     return DateString_flipped


'''
def SwapDateFormat(DateString, year_first=True, sep_character='/'):  # Moved to SHE_visualise
    """
    Function to swap date format between "dd-mm-yyyy" and "yyyy-mm-dd" (or with '/' instead of '-')

    This could be combined with SwapDateFormat_list if you wanted.
    param DateString: Date with format "dd-mm-yyyy" or "yyyy-mm-dd"
    param year_first: Boolean - True if the year is the first part of the date, else False
    param sep_character: The character to use to separate the date parts in the output string
    Note that the input date can use either '-' or '/' as a separator, but the output will use sep_character.
    """
    # Normalize input separator
    normalized_date = DateString.replace('/', '-')

    # Try to infer format from content
    for fmt in ('%d-%m-%Y', '%Y-%m-%d'):
        try:
            date_obj = datetime.strptime(normalized_date, fmt)
            break
        except ValueError:
            continue
    else:
        raise ValueError("Date format not recognized. Expected dd-mm-yyyy or yyyy-mm-dd with '-' or '/' separators.")

    # Output format
    if year_first:
        output_format = f'%Y{sep_character}%m{sep_character}%d'
    else:
        output_format = f'%d{sep_character}%m{sep_character}%Y'

    return date_obj.strftime(output_format)


def to_date(date): # Moved to SHE_visualise
    """
    Converts a date string into a datetime object.
    :param date: A string of a date - can me year first or last. Seperator can be '-' or '-'.
    :return: datetime object
    """
    formatted_date = SwapDateFormat(DateString=date, year_first=True, sep_character='/')
    date_date = datetime.strptime(formatted_date, "%Y/%m/%d")
    return date_date

def get_rundata_name_from_LibraryFile(library_path):
    """
    Use the library file name to get a rundata file name.
    """
    lib_name = os.path.split(library_path)[-1]
    sim_name = lib_name.split('_Library')[0]
    run_name = f'rundata_{sim_name}.txt'
    return run_name
'''


def delay_simulation_start(library_path, start_date, buffer_days=0):
    """
    TODO - make sure that this works and see whether just reading (skipping rows) and and writing as pandas dataframe is more efficient.
    WARNING - do not use this on files that you do not mind changing!
    Remove the start of the simulation by cropping (deleting) met data and changing the library file start date.
    This is designed for optimisation simulations run in parallel where the simulation data is copied to a new
     folder prior to being run, therefore leaving the initial data untouched. This is useful for when the simulation
     start is significantly earlier than the calibration period/s.
    This assumes that the met data start date matches the initial library file start date.
    This is quite slow to run - it would be better to just do it the once at the start of the optimisation process.
    Params:
        - library_path:
        - start_date: 'yyyy/mm/dd'
        - buffer_days: the number of days before the given start_date to begin the simulation. This is useful if
             supplying a date representing the beginning of the calibration period and you want to ensure there is
             an appropriate spinup period used before this.
    """

    # Read in the library file and extract the met data file names:
    library_text = read_library_file(library_path)
    met_inputs = [line for line in library_text if '.csv</' in line]
    met_inputs = list(set([extract_xml_parameter(met_input) for met_input in met_inputs]))  # (Remove duplicates)

    # Get the original simulation start date from the library file:
    d1 = SHE_visualise.to_date(SHE_visualise.get_library_date(library_path))
    d2 = SHE_visualise.to_date(start_date)
    # Get the difference between the two dates:
    # If the desired start if after the pre-set start then run through the met data, read it, crop it, and write it:
    d_diff = (d2 - d1).days - buffer_days
    if d_diff > 0:
        # print('FIXING by ', d_diff)

        for met_input in met_inputs:

            # Method 1 (quicker):
            met_path = os.path.join(os.path.split(library_path)[0], met_input)
            temp_path = os.path.join(os.path.split(library_path)[0], f'new_{np.random.randint(100000)}.csv')
            with open(met_path, "r") as fin, open(temp_path, "w") as fout:
                header = next(fin)  # Save the first line (header)
                fout.write(header)  # Write it to output
                for i, line in enumerate(fin):
                    if i >= d_diff:  # Skip first X data rows (after header)
                        fout.write(line)
            # Overwrite original file:
            shutil.move(temp_path, met_path)

            # Method 2 (easier to understand):
            # start = time.time()
            # x = pd.read_csv(r"S:\02 - Python Optimiser\02_Simulations\Comp1\43018_PET.csv", header=0, skiprows=3650)
            # x.to_csv(r"S:\02 - Python Optimiser\02_Simulations\Comp2\43018_PET.csv")
            # end = time.time()
            # print(end - start)

        # print(f'Setting library start date: {SHE_setup.SwapDateFormat(start_date)}, {library_path}')
        SHE_setup.set_library_date(library_path, start_date, start=True)


# --- CALCULATE OBJECTIVE FUNCTIONS ---

def min_max_normalise_levels(series):
    return (series - series.min()) / (series.max() - series.min())


def min_max_normalise_levels_on_other(series, series_to_normalise_against):
    return (series - series_to_normalise_against.min().values) / (
            series_to_normalise_against.max().values - series_to_normalise_against.min().values)


# --- EDIT INPUT AND LIBRARY FILES ---
def copy_library_inputs(
        library_filepath, new_folder,
        required_files=["<DEMMeanFileName>", "<DEMminFileName>", "<MaskFileName>",
                        "<VegMap>", "<SoilMap>", "<LakeMap>",
                        "<PrecipMap>", "<PeMap>", "<PrecipitationTimeSeriesData>",
                        "<EvaporationTimeSeriesData>", "<MaxTempTimeSeriesData>", "<MinTempTimeSeriesData>"],
        copy_library=True):
    """
    Copy the library file and all the required files to a new folder.
    :param: library_filepath: Path to the library file to copy from.
    :param: new_folder: Path to the new folder to copy to.
    :param: required_files: List of strings to search for in the library file to identify required files.
    """

    # Load in the library file and add relevant lines to a list:
    library_lines = []
    with open(library_filepath, "r") as library:
        for line in library:
            for rf in required_files:
                if line.startswith(rf):
                    library_lines.append(line)

    # Get the directory to copy from:
    old_folder = os.path.dirname(library_filepath)

    # Copy library file across:
    if copy_library:
        shutil.copyfile(library_filepath, os.path.join(new_folder, os.path.basename(library_filepath)))

    # Run through the files from the library file and copy them across to the new folder:
    for file in library_lines:
        file_name = file.split(">")[1].split("<")[0]
        shutil.copyfile(os.path.join(old_folder, file_name), os.path.join(new_folder, file_name))


# def edit_xml_variable(filepath, variable, value):
# # MOVED TO FUNCTIONS_MODEL_SET_UP
#     # Read file in read mode 'r'
#     with open(filepath, 'r') as file:
#         lines = file.readlines()

#     # Run through the contents and overwrite the relevant line with the new content, else write the existing line:
#     with open(filepath, 'w') as file:
#         for line in lines:
#             if line.startswith(f"<{variable}>"):
#                 file.writelines(f"<{variable}>{value}</{variable}>\n")
#             else:
#                 file.writelines(line)


# def set_library_date(library_path, date, start):
# MOVED TO FUNCTIONS_MODEL_SET_UP
#     # date: str - "dd/mm/yyyy"
#     # start: True or False depending on whether you want to edit the start or the end date
#     date = SHE_setup.SwapDateFormat(date, year_first=False, sep_character='/')
#     values = date.split("/")
#     prefix = "Start" if start else "End"
#     edit_xml_variable(filepath=library_path, variable=prefix + "Day", value=values[0])
#     edit_xml_variable(filepath=library_path, variable=prefix + "Month", value=values[1])
#     edit_xml_variable(filepath=library_path, variable=prefix + "Year", value=values[2])


def edit_xml_line(filepath, oldline, newline):
    # Ensure lines end with newlines:
    oldline = f'{oldline}\n'.replace('\n\n', '\n')
    newline = f'{newline}\n'.replace('\n\n', '\n')

    # Read file in read mode 'r'
    with open(filepath, 'r') as file:
        lines = file.readlines()

    # Run through the contents and overwrite the relevant line with the new content, else write the existing line:
    with open(filepath, 'w') as file:
        for line in lines:
            if line == oldline:
                file.writelines(newline)
                # print(newline)
            else:
                file.writelines(line)


# def edit_VSD(filepath):
#     # Append the following lines to the VSD file:
#     # Not sure that this is used anywhere...
#     with open(filepath, 'a') as file:
#         file.writelines(":VS17 - grid of types of head boundary conditions\n")
#         file.writelines("      6 00000\n")
#         file.writelines("      5 07000\n")
#         file.writelines("      4 07770\n")
#         file.writelines("      3 00770\n")
#         file.writelines("      2 00070\n")
#         file.writelines("      1 00000\n")
#         file.writelines(":VS18 - grid categories of head boundary conditions\n")
#         file.writelines("      6 00000\n")
#         file.writelines("      5 01000\n")
#         file.writelines("      4 01110\n")
#         file.writelines("      3 00110\n")
#         file.writelines("      2 00010\n")
#         file.writelines("      1 00000\n")


def visualisation_plan_swap_line(old_line, new_line, file_in, file_out=None, strip_ws=True):
    """
    old_line & new_line  - Strings of the full lines in the visualisation plan (without white space,
                            see strip_ws).
    file_out             - Do not specify  if you want to overwrite.
    strip_ws             - True/False depending on whether you want trailing white space to be matched and included
                            in output. - Default True, so do not include white space in old line (and probably not new
                             line, just for consistency).
    ALSO, consider whether there are multiple matches.

    TODO Make a replacement method based on line number instead of string matching.
    """

    if file_out is None:
        file_out = file_in

    with open(file_in, 'r') as vis:

        replacement = ""
        change_checker = 0

        for line in vis:

            if strip_ws:
                line = line.rstrip()

            changes = line.replace(old_line, new_line)

            if line != changes:
                change_checker += 1
            replacement = replacement + changes + "\n"

    with open(file_out, "w") as new_vis:
        new_vis.write(replacement)

    if change_checker == 0:
        return "WARNING: No changes made"


def visualisation_plan_remove_item(item_number, vis_file_in=str, vis_file_out=None):
    """
    Don't forget that if you use this is combination with the number altering that you need to match the altered number.
    If you are removing multiple items, remove the higher numbers first.
    item_number can be a string or integer.
    Do not specify file_out if you want to overwrite.
    """

    if vis_file_out == None:
        vis_file_out = vis_file_in

    with open(vis_file_in, 'r') as vis:
        updated_text = ""
        number_corrector = 0

        for line in vis:
            line = line.strip().split(" : ")

            # IF the line starts with item then skip ('item' will be written later)
            if line[0] == "item":
                continue

            # IF the line starts with NUMBER, decide whether to read or write:
            if line[0][0:len(line[0]) - 2] == "NUMBER":

                # IF it is the number of interest read the next line too, not writing either
                # and add one to the index corrector:
                if line[0][-1] == str(item_number):
                    next(vis)
                    number_corrector += 1

                # IF a different number:
                if line[0][-1] != str(item_number):
                    new_number = int(line[0][-1]) - number_corrector
                    line[0] = str(line[0][0:len(line[0]) - 1] + str(new_number))
                    updated_text = updated_text + 'item \n' + " : ".join(line) + "\n" + next(vis)

            # If neither, just copy the line:
            else:
                updated_text = updated_text + " : ".join(line) + "\n"

    with open(vis_file_out, "w") as new_vis:
        new_vis.write(updated_text)

    if new_number == 0:
        return "WARNING: No lines were edited"


def clean_visualisation_plan(vis_plan_filepath):  # , clear_level=False

    # if clear_level:
    #     for n in [6, 5, 4, 3, 2, 1]:
    #         visualisation_plan_remove_item(item_number=n, vis_file_in=vis_plan_filepath)
    # else:
    for n in [6, 5, 4, 3, 1]:
        visualisation_plan_remove_item(item_number=n, vis_file_in=vis_plan_filepath)

    visualisation_plan_swap_line(old_line="GRID_OR_LIST_NO^7 : TIMES^8 : ENDITEM",
                                 new_line="GRID_OR_LIST_NO^7 : TIMES^9 : ENDITEM",
                                 file_in=vis_plan_filepath)

    visualisation_plan_swap_line(
        old_line="NUMBER^1 : NAME^ph_depth : BASIS^grid_as_grid : SCOPE^squares :  EXTRA_DIMENSIONS^none",
        new_line="NUMBER^1 : NAME^ph_depth : BASIS^grid_as_list : SCOPE^squares :  EXTRA_DIMENSIONS^none",
        file_in=vis_plan_filepath)


def add_groundwater_output_to_rundata(element_numbers, groundwater_points_filepath, rundata_filepath):
    """
    This function will write inputs that allow us to output groundwater levels directly to text files.
    This saves having to load groundwater level data from the H5 file and is done by creating a text file
     containing the element number(s) we are interested in:
        water-table.txt:
            element number
            number_of_points 2
            29
            32
     These are then accessed via a link in the rundata.txt file:
        52: Water Table points
        water-table.txt
     Timeseries are then returned through a text file:
        output_WaterTable_Element29.txt:
            Time(hours), Water Table depth (m below ground)
              0.03,      0.00
             24.11,      0.00
             48.11,      0.00

     This will also need item 51 adding in.

     TODO: This currently only works with a single element number, it would be good to do it with multiple.

     element_numbers: String or list of strings.
    """

    # 0. Misc...
    number_of_outputs = isinstance(element_numbers, list)
    if number_of_outputs:
        number_of_outputs = len(element_numbers)
    else:
        number_of_outputs = 1

    # 1. Create text file containing the element numbers:
    with open(groundwater_points_filepath, "w") as file:
        file.write("element number\n")
        file.write(f"number_of_points {number_of_outputs}\n")
        if number_of_outputs > 1:
            for element in element_numbers:
                file.write(f"{element}\n")
        else:
            file.write(f"{element_numbers}\n")

    # 2. Create the link in the rundata.txt
    SHE_setup.edit_RunData_line(rundata_filepath, 51, 'Reservoir-outlet', ' ')  # You need to add this, but it is empty.
    SHE_setup.edit_RunData_line(rundata_filepath, 52, 'Water Table points',
                                os.path.basename(groundwater_points_filepath))
    #
    # SHE_setup.edit_RunData_line(rundata_filepath=rundata_filepath, element_number=51,
    #                   entry=' ', element_text='Reservoir-outlet')
    # SHE_setup.edit_RunData_line(rundata_filepath=rundata_filepath, element_number=52,
    #                   entry=os.path.basename(groundwater_points_filepath), element_text='Water Table points')


# --- SET UP A BASEFLOW BOUNDARY FOR SHETRAN ---

def SwapDateFormat_list(dates: list):
    """
    dates: a list of dates to be converted into yyyy/mm/dd format
    Essentially the only difference between this and SwapDateFormat is that this is on a list...
    """
    return [SHE_setup.SwapDateFormat(date, True, '/') for date in dates]


def bfb_scrape_catchment_grid(vsd_filepath):
    """
    This returns a grid/map of column types that can be used for inputting base flow through certain cells.
    This is normally stored in the VSD file in :VS08c. However, if there is only a single column type (same soils
    and same depths) then this is not needed and so is not produce by the prepare.exe.
    Instead, this can be taken from the FRD file (:FR34). VS08 states how many soil catatories (i.e. column types)
    there are and therefore whether the grid is displayed in VS08a or whether it needs to be taken from FR34.

    :param vsd_filepath:
    :return: grid/map of column types
    """
    with open(vsd_filepath, 'r') as vsd:
        vsd_lines = vsd.readlines()

    # Check whether there will be a VS08c;
    scrape_line = False
    for line in vsd_lines:
        # Scrape the line from the VS08 frame
        if line.startswith(':VS08 no.'):
            scrape_line = True
            continue
        # When scraping the line, check the 1st value, if it is greater than 1 then the VS08c frame will be there:
        if scrape_line:
            vs_grid = True if int(line.split()[0]) > 1 else False
            break  # Stop after checking the number of soil categories.

    scrape_line = False
    catchment_grid = []

    # If the VS08c grid is present, scrape the grid:
    if vs_grid:
        for line in vsd_lines:
            if line.startswith(':VS08c'):  # (":FR34"):
                scrape_line = True
                continue
            if line.startswith(':VS10'):  # ":FR35"):
                scrape_line = False
            if scrape_line:
                catchment_grid.append(line)

    # If not, take this from the FRD file:
    else:
        frd_path = vsd_filepath.replace('vsd', 'frd')
        with open(frd_path, 'r') as frd:
            frd_lines = frd.readlines()
        for line in frd_lines:
            if line.startswith(":FR34"):
                scrape_line = True
                continue
            if line.startswith(":FR35"):
                scrape_line = False
            if scrape_line:
                catchment_grid.append(line)

        # # Do not use following block as it seems to break the code.
        # # If there is no VS08c in the lines then add VS08c in. This may not be necessary, but do it for completeness:
        # # This is used multiple times in the function and so requires the additional check as to whether VS08c is there.
        # if not any('VS08c' in line for line in vsd_lines):
        #     with open(vsd_filepath, 'w') as vsd:
        #         for line in vsd_lines:
        #             if line.startswith(':VS10'):
        #                 vsd.writelines(':VS08c  soil and aquifer distribution grid\n')
        #                 print('PRINTING')
        #                 vsd.writelines(catchment_grid)
        #                 vsd.writelines(line)
        #             else:
        #                 vsd.writelines(line)

    return catchment_grid


def bfb_create_baseflow_grid(soil_types: list, vsd_filepath, active_cell_value):
    """
    The FRD file has a simple grid of 1's and 0's that are used to determine whether a cell is in the domain.
    The VSD file has a grid of column IDs that have details on their contents in the frame above. We need to check
     which soil columns contain the soil types that we want to apply the baseflow boundary to (listed in
     XXX_Optimise_Parameters.csv). We will then apply this filter to the grid extracted using bfb_scrape_catchment_grid.
    """
    # 1. Get the grid:
    vsd_grid = bfb_scrape_catchment_grid(vsd_filepath)

    # 2. Get the lookup values for the grid:
    VSD_catagories = []
    for soil_type in soil_types:
        VSD_catagories.extend(find_vds_soil_categories(vsd_filepath, soil_type))

    # 3. Swap grid values to 0s and 6s
    vsd_grid_modified = modify_vsd_grid(vsd_grid, VSD_catagories, active_cell_value)

    return vsd_grid_modified


def find_vds_soil_categories(vsd_filepath, target_value):
    """
    This code will look through the vsd file in frame :VS08a and return the soil column IDs that have base geologies
     matching those specified in the optimisation parameters csv. This could also be done using the <SoilDetails> part
     of the Library file.

    target_value should be a single string or integer - representing a soil column. You can look these up in the VSD
     and library files.
    """
    with open(vsd_filepath, 'r') as file:
        lines = file.readlines()

    # Get start of the :VS08a section:
    start_idx = next(i for i, line in enumerate(lines) if line.strip().startswith(':VS08a'))
    # Find the end of the :VS08a section: - this will either end with VS08c or VS10 (perhaps others too!)
    try:
        end_idx = next(i for i, line in enumerate(lines) if line.strip().startswith(':VS08c'))
    except:  # VS08c is not always present - it may only be used when there are multiple column types.
        end_idx = next(i for i, line in enumerate(lines) if line.strip().startswith(':VS10'))

    data_lines = lines[start_idx - 1 + 2:end_idx]

    # Check each 3-line group
    matching_categories = []
    for i in range(0, len(data_lines), 3):
        # Stop the loop on the last line:
        if i + 1 >= len(data_lines):
            break
        category_line = data_lines[i].strip().split()
        second_line = data_lines[i + 1].strip().split()

        if second_line[0] == target_value or int(second_line[0]) == target_value:
            matching_categories.append(int(category_line[0]))

    return matching_categories


# def bfb_update_catchment_grid(existing_grid, old_value, new_value):
#     """
#     Made redundant by modify_vsd_grid
#     """
#     new_grid = []
#     for line_number in range(len(existing_grid)):
#         rev_line_number = len(existing_grid) - line_number
#         line_split = (existing_grid[line_number].split(f" {str(rev_line_number)} "))
#         new_grid.append(
#             f"{line_split[0]} {str(rev_line_number)} {line_split[1].replace(str(old_value), str(new_value))}")
#     return new_grid


def modify_vsd_grid(grid_lines, matching_categories, active_cell_value):
    """
    Active cell value should be a 6 or a 1 for :VS17 and :VS18 respectively
    The format of this should normally be something like:
    :VS17 - grid of types of head boundary conditions
      8 0000000000000000000000
      7 0000660000006666000000
      6 0000666666666666600000
      5 0000666666666666660000
      4 0000666666666666666660
      3 0066666666600066600060
      2 0666600606000000000000
      1 0000000000000000000000
    Even if the VS08c has tabs, this should be a block without spaces. Spaces are only required when there are >9
    boundary conditions (as this would mean that values in the grid have double digits and therefore require tab
    separation). This code will read the lines differently depending on the number of soil columns, as this will
    affect the layout of VS08c.
    """
    modified_lines = []

    tab_format = True if (len(grid_lines[1][7:]) - len(grid_lines[1][7:].replace(' ', ''))) > 7 else False

    for line in grid_lines:
        new_grid_data = ""

        # Separate the row number and the grid data
        row_number = line[:7]  # includes spaces to preserve alignment
        grid_data = line[7:].strip()

        # Replace each character in the grid data
        if not tab_format:
            for char in grid_data:
                # if char.isdigit():
                if int(char) in matching_categories:
                    new_grid_data += active_cell_value
                else:
                    new_grid_data += "0"
                # else:
                #     new_grid_data += char  # keep any non-digit characters unchanged, not sure when we need this...
        else:
            grid_split = grid_data.split()
            for number in grid_split:
                if int(number) in matching_categories:
                    new_grid_data += active_cell_value
                else:
                    new_grid_data += "0"

        # Recombine the row number and modified grid
        modified_lines.append(f"{row_number} {new_grid_data}\n")

    return modified_lines


def bfb_add_VS11_flowboundary(vsd_filepath):
    # This adds a 1 in the NVSBF slot of the VSD vs11 - this means that there is 1 base flow boundary.
    with open(vsd_filepath, 'r') as vsd:
        lines = vsd.readlines()
    copy_lines = True
    with open(vsd_filepath, 'w') as vsd:
        for line in lines:
            if copy_lines:
                if not line.startswith(":VS11"):
                    vsd.writelines(line)
                else:
                    vsd.writelines(line)
                    vsd.writelines(" 0    0    0    0    0    1    0    0\n")
                    copy_lines = False
            else:
                continue


def bfb_append_vs_frames(vsd_filepath, grid_1s, grid_6s):
    with open(vsd_filepath, 'a') as vsd:
        vsd.writelines(":VS17 - grid of types of head boundary conditions\n")  # 6s mean that there is a flow boundary
        for line in grid_6s:
            vsd.writelines(line)
        vsd.writelines(":VS18 - grid categories of head boundary conditions\n")  # 1s mean user defined.
        for line in grid_1s:
            vsd.writelines(line)


def bfb_create_input_bfb(bfb_filepath, times, values):
    """

    """
    if len(times) != len(values):
        print("ERROR, times and values must be lists of the same length. Times should be in format 'yyyy/mm/dd'")

    # Ensure the dates are in the right format:
    times = SwapDateFormat_list(times)

    # Reformt the values into decimal from scientific format (8dps is enough for >=1mm/day):
    values = ['{:.10f}'.format(v) for v in values]

    # Write the header:
    with open(bfb_filepath, 'w') as bfb:
        bfb.writelines(f"Bottom flow boundary: {len(times)}, m3s\n")
        # Write the flows:
        for entry in range(len(times)):
            string = times[entry].replace('/', '\t')
            bfb.writelines(f"{string}\t0\t0\t{values[entry]}\n")


# def edit_RunData_line(rundata_filepath, element_number, description, filename):
#     # Read the file contents
#     with open(rundata_filepath, 'r') as file:
#         lines = file.readlines()
#
#     # Handle and store the header/title line
#     header = lines[0].rstrip('\n')
#     lines = lines[1:]
#
#     # Create a list of tuples for easier manipulation (element_number, description, filename)
#     entries = []
#     i = 0
#     while i < len(lines):
#         if ":" in lines[i]:
#             try:
#                 num = int(lines[i].split(":")[0])
#                 desc = lines[i].strip()
#                 fname = lines[i+1].strip()
#                 entries.append((num, desc, fname))
#                 i += 2
#             except (ValueError, IndexError):
#                 i += 1  # Skip malformed block
#         else:
#             i += 1
#
#     # Replace or insert the new element
#     found = False
#     for idx, (num, _, _) in enumerate(entries):
#         if num == element_number:
#             entries[idx] = (element_number, f"{element_number}: {description}", filename)
#             found = True
#             break
#
#     if not found:
#         entries.append((element_number, f"{element_number}: {description}", filename))
#         entries.sort(key=lambda x: x[0])  # Keep entries ordered by element number
#
#     # Write back to file
#     with open(rundata_filepath, 'w') as file:
#         file.write(header + '\n')  # Write the preserved header
#         for _, desc, fname in entries:
#             file.write(desc + '\n')
#             file.write(fname + '\n')


def bfb_add_SHETRAN_baseflow_boundary(vsdfilepath, bfbfilepath, bfb_times, bfb_values, rundatafilepath, baseflow_soils):
    """
    This function will add a baseflow boundary to the SHETRAN inputs. It will:
        - Add a VS11 frame to the VSD file (if not already present) with 1 baseflow boundary
        - Create a grid of 1's and 6's in VS17 and VS18 respectively, where 6 indicates a baseflow boundary
            and 1 indicates user defined head boundary.
        - Create a BFB file with the times and values provided.
        - Edit the rundata file to include the BFB file as element 35.
    Params:
        - vsdfilepath: Path to the VSD file to edit.
        - bfbfilepath: Path to the BFB file to create.
        - bfb_times: List of times in 'yyyy/mm/dd' format.
        - bfb_values: List of baseflow values in CUMECS (you can use mmPERday_to_cumecs if you want help converting).
        - rundatafilepath: Path to the rundata file to edit.
        - baseflow_soils: List of soil types (as in the VSD file) to which the baseflow boundary should be applied.
    Note:
        - Ensure that the lengths of bfb_times and bfb_values are the same.
        - Ensure that the baseflow_soils are correctly specified as per the VSD file.
        - The function assumes that the VSD file is correctly formatted and that the necessary frames can be added.

    Example usage:
        bfb_add_SHETRAN_baseflow_boundary(
            vsdfilepath='path/to/file.vsd',  # Existing file
            bfbfilepath='path/to/file.bfb',  # Will be created
            bfb_times=['2020/01/01', '2020/02/01'],  # Dates of baseflows below
            bfb_values=[1.0, 2.5],  # Base flows in mm/day. Positive values indicate flow into the model. Values between will be linearly interpolated (?)
            rundatafilepath='path/to/rundata.txt',  # Path to existing run data file.
            baseflow_soils=['1', '2']  # Soil types as per the library file.
        )
    """

    bfb_add_VS11_flowboundary(vsd_filepath=vsdfilepath)
    grid1s = bfb_create_baseflow_grid(baseflow_soils, vsdfilepath,
                                      '1')  # bfb_scrape_catchment_grid(vsd_filepath=vsdfilepath)
    grid6s = bfb_create_baseflow_grid(baseflow_soils, vsdfilepath, '6')
    bfb_append_vs_frames(vsd_filepath=vsdfilepath, grid_1s=grid1s, grid_6s=grid6s)
    bfb_create_input_bfb(bfb_filepath=bfbfilepath, times=bfb_times, values=bfb_values)
    SHE_setup.edit_RunData_line(rundata_filepath=rundatafilepath, element_number=35,
                                description='column base flow boundary condition (BFB)',
                                filename=os.path.split(bfbfilepath)[-1])


def mmPERday_to_cumecs(value):
    """
    This is used in the BFB file to simplify the input - (mm/day are simpler to understand than cumecs), though this
     can be revised. 1 mm/day is 0.00000011574074 cumecs - this is added to the BFB as a scientific number, which
     isn't ideal, so we round it to 10 decimal places. If you round it to less than 10 then it starts to differ
     from the value in the mass balance (e.g. 0.0000001 is about 87% of 0.000000115).

    Base flow boundary units: The SHETRAN instructions state that this should be given in cumecs and we assume that
    this is for a whole cell. However, this seems to cause issues. Instead, BS and SB think that this should be given
    as m/s (or m3/s) for a single meter squared (so essentially still m/s).
    Evidence for this is that when the flow rate is entered in mm/day and then converted using the function below,
    the resulting value is matched very closely in the mass balance file (Cum. Aqu. Flow), which also gives flows
    in mm/day. There are some differences, one to be aware of is that if you are only applying the base flow boundary
    to some of the cells it will be approximately reduced by this number.
    """

    # convert from mm/day to m/day
    m = value / 1000

    # convert from m/day to m/s:
    m3s = m / (24 * 60 * 60)

    return round(m3s, 10)


# --- RUN SHETRAN ---
# def run_SHETRAN_skip_pause(exe_filepath, rundata_filepath, print_timestep=True, force_continue=False):
#     """
#     Add params...
#     """
#     if not force_continue:
#         subprocess.call([exe_filepath, '-f ', rundata_filepath])
#         return True
#     else:
#         successful_simulation = True
#         # Run the exe, passing outputs and errors to process so that they can be monitored
#         with Popen([exe_filepath, '-f ', rundata_filepath], stdout=PIPE, stderr=STDOUT,
#                    text=True) as process:  # stdin=PIPE
#             while successful_simulation:
#                 out = process.stdout.readline().lstrip()  # .decode('utf-8')
#
#                 # If user wants the timestep to be printed, print the output:
#                 if print_timestep:
#                     print(out)
#
#                 # Catch SHETRAN Pauses and skip to the next simulation:
#                 if out.startswith("Fortran Pause"):
#                     print('\n"FORTRAN PAUSE" detected. Exiting simulation.', flush=True, end="\n")
#                     successful_simulation = False
#                     process.kill()
#                     break  # process.terminate() # process.communicate('\n') # process.****()
#
#                 # Catch Fortran Errors and skip to the next simulation:
#                 if out.startswith("forrtl"):  # or out.startswith('forrtl')
#                     print(f'\n Error detected. Exiting simulation. Error: \n {out}', flush=True, end="\n")
#                     successful_simulation = False
#                     process.kill()
#                     break
#
#                 # Once finished, move on to the analysis:
#                 if out.startswith('Normal completion'):
#                     break
#         return successful_simulation


# --- OPTIMISATION SPECIFIC FUNCTIONS ---
def read_multiple_tables_from_csv(file_path, table_start_indicator='>'):
    """
    :param file_path:
    :param table_start_indicator:
    :return: tables and lines, so make sure to return this to two items (e.g. tables, _ = read_multiple_tables...)
    """

    with open(file_path, 'r') as file:
        lines = file.readlines()

    # When reading in files, it seems to always trip over the first character, so let's skip the first line as a title.
    lines = lines[1:]

    tables = []
    table_names = []
    table_data = []
    headers = None

    for line in lines:
        # Check if the line starts with the table indicator:
        if line.startswith(table_start_indicator):

            # If we have collected data for a previous table, save it:
            if table_data:
                df = pd.DataFrame(table_data, columns=headers)
                tables.append(df)
                table_data = []

            # Extract headers and remove the indicator
            headers = line.replace(table_start_indicator, '').strip().split(',')
            # # Extract the table name (first column name of the headers)
            # table_names.append(headers[0].lower())

        else:
            # Collect table rows
            table_data.append(line.strip().split(','))

    # Append the last table
    if table_data:
        df = pd.DataFrame(table_data, columns=headers)
        tables.append(df)

    for t in range(len(tables)):
        tables[t] = tables[t].loc[:, ~(tables[t] == '').all()]

    # Make table text lower case:
    # tables = [t.applymap(lambda x: x.lower() if isinstance(x, str) else x) for t in tables]

    # # Extract the table names from the tables - this is only used in one fuction, so I am adding it there:
    # table_names = [h.columns[0].lower().replace('-', '').strip() for h in tables]

    return tables, lines


def set_parameter_step_and_log(lo_float, up_float, linear_steps=10):
    """
    This will decide what step the parameter generator should use.
    if the lower bound is below 1 and the upper bound is >= 100 times larger, then it will be a logarithmic step,
    else it will be linear.
    This seems to work as expected, although a range of 0.01-100 grows logarithmically, but then plateaus.
    """
    # Only find step & log variables if using numbers and not strings:
    if type(lo_float) == str:  # (i.e. soil names)
        m_step = None
        m_log = False
    else:
        # Set the step to be used in the parameter selection:
        # if lo_float == 0:
        #     # e.g. 0-1, 0-50
        #     m_step = round(up_float / 20, 4)
        #     m_log = False

        # If the upper is 100 times larger than the lower, and the lower is between 0-1, then use a log scale:
        if (up_float / lo_float >= 100) and (lo_float > 0) and (lo_float < 1):
            # e.g 0.01-1 or 0.1-10
            m_step = None
            m_log = True
        # If not then set the steps to be linear with 10 steps between the upper and lower:
        # You can use more steps, but bare in mind that the number of combinations is number_of_steps^number_or_parameters.
        else:
            # e.g. -5-5, 0-50, 5-25, 0.1-0.6
            m_step = round((up_float - lo_float) / linear_steps, 4)
            m_log = False

    return m_step, m_log


def set_trial_parameters(name, lower, upper, original_value, trial, method_step=None, method_log=False):
    lower = convert_to_float(lower)
    upper = convert_to_float(upper)

    # If the inputs are still strings, then they are text, and not optimised, so return as is:
    if type(upper) == str:
        param = upper
    # If they are -9999 values in the optimisation_parameter csv then return original value:
    elif (abs(upper) == 9999) or (abs(lower) == 9999):
        param = original_value
    # Or if they are the same, then just return the upper value:
    elif upper == lower:
        param = upper
    # Else, find a suitable sample parameters based on linear/log and step:
    else:
        param = round(trial.suggest_float(name, lower, upper, step=method_step, log=method_log), 4)

    return str(param)


def find_table_from_list(table_list, table_identifier):
    """
    table_names was previously specified, but it can just be determined here instead.
    """
    table_names = [h.columns[0].lower().replace('-', '').strip() for h in table_list]

    for x in range(len(table_names)):
        if table_identifier.lower() in table_names[x]:
            table = table_list[x]
    return table


def build_parameter_optimisation_file(library_file_path):
    """
    :name GW_Datum_Adjuster: Use to flip the GW data from level (m above datum / sea level) to depth. Use 0 if already depth.
    """
    library_file_text = read_library_file(library_file_path)

    output_path = library_file_path.split('Lib')[0] + 'Optimise_Parameters.csv'

    # Extract the important bits and write to a csv:
    with open(output_path, "w") as file:
        file.write('Optimisation Parameter File\n')
        file.write(
            '>CALIBRATION DATA,Path,File Name,Calibration Element Number,Calibration_Start_Date,Calibration_End_Date,Validation_Start_Date,Validation_End_Date,GW_Datum_Adjuster,Notes\n')
        file.write('Flow Data,./,,NA,,,,,NA,-\n')
        file.write('Level Data,./,,,,,NA,NA,0,Leave "File Name" "Calibration Element Number" "Calibration_Start_Date" and "Calibration_End_Date" empty if not using groundwater levels.\n')

        # Soils
        file.write(
            '>SOIL OPTIMISATION ---,Upper or Lower Bound,Soil Number,Soil Type,Saturated Water Content,Residual Water Content,Saturated Conductivity (m/day),vanGenuchten- alpha (cm-1),vanGenuchten-n,Notes\n')
        soils = [line for line in library_file_text if line.startswith(f'<SoilProperty>')]
        for soil in soils:
            # Split the string to seperate any notes from the library file:
            soil_split = soil.strip().split('</SoilProperty>')
            # Format the note so that it doesn't have any commas or tags, or set as a dash if there isn't a note:
            note = soil_split[1].replace(",", "").replace("#--", "").replace("--#", "").replace("<!--", "").replace(
                "-->", "").strip() if len(soil_split[1]) > 0 else "-"
            # Add the note to the soil text and then write them to the file:
            soil_text = f'{soil_split[0].replace("<SoilProperty>", "")},{note}\n'
            if 'Soil' in soil_text:
                continue
            else:
                file.write(f"<SoilProperty>,Upper,{soil_text}<SoilProperty>,Lower,{soil_text}")

        # Vegetation
        file.write(
            '>VEGETATION OPTIMISATION ---,Upper or Lower Bound,Veg Type #,Vegetation Type,Canopy Storage Capacity (mm),Leaf area Index,Maximum rooting depth(m),AE/PE at field capacity,Strickler overland flow coefficient,Notes\n')
        veg_lines = [line for line in library_file_text if line.startswith(f'<VegetationDetail>')]
        for veg in veg_lines:
            veg_parts = re.sub(r'VegetationDetail|[<>/\n ]', '', veg).split(',')
            if 'Veg' in veg_parts[0]:
                continue
            else:
                file.write(
                    f"VegetationDetail,Upper,{veg_parts[0]},{veg_parts[1]},{veg_parts[2]},{veg_parts[3]},{veg_parts[4]},{veg_parts[5]},{veg_parts[6]},-\n")
                file.write(
                    f"VegetationDetail,Lower,{veg_parts[0]},{veg_parts[1]},{veg_parts[2]},{veg_parts[3]},{veg_parts[4]},{veg_parts[5]},{veg_parts[6]},-\n")

        # Base Flow Boundary:
        file.write('>BASE FLOW BOUNDARY,Upper or Lower Bound,Flow (mm/day),Soil_Numbers,Notes\n')
        file.write('Base Flow Boundary,Upper,-9999,NA,-\n')
        file.write('Base Flow Boundary,Lower,-9999,NA,-\n')
        file.write('Soil Numbers to Optimise,NA,NA,-,-\n')  # Complete

        # Objective Functions:
        file.write('>OBJECTIVE FUNCTIONS,Use,Direction (maximize/minimize)\n')
        file.write('Flow_NSE,True,maximize\n')
        file.write('Flow_KGE,False,maximize\n')
        file.write('Level_RMSE,False,minimize\n')
        file.write('Level_Pearsons_Coefficient,False,maximize\n')
        file.write('Level_KGE,False,maximize\n')


def build_optimisation_report(completed_trials, performance_columns, multiobjective=False):
    # Get a list of the parameters used in the trials:
    parameters_optimised = []
    for t in completed_trials:
        parameters_optimised.extend(t.params.keys())
    parameters_optimised = sorted(list(set(parameters_optimised)))

    # Build and fill an empty dataframe to hold the information:
    report = pd.DataFrame(columns=['Iteration'] + parameters_optimised + performance_columns)
    for iteration in range(len(completed_trials)):
        report.loc[iteration, 'Iteration'] = completed_trials[iteration].number  # ID
        if multiobjective:
            report.loc[iteration, performance_columns] = completed_trials[iteration].values
        else:
            report.loc[iteration, performance_columns] = completed_trials[iteration].value  # Performance
        for k, v in completed_trials[iteration].params.items():  # Parameter values
            report.loc[iteration, k] = round(v, 4)

    return report


def print_best_parameters(best_trial):
    print('Best trial:')
    print('Value: ', best_trial.value)
    print('Params: ')
    for key, value in best_trial.params.items():
        print(f'    {key}: {value}')


def is_numerical(s):
    """
    This function checks if a string can be converted to a float.
    :param s: The string to check.
    :return: True if the string can be converted to a float, False otherwise.
    """
    try:
        float(s)
        return True
    except ValueError:
        return False


def is_numerical_list(str_list):
    """
    This function checks if each string in a list can be converted to a float.
    :param str_list: A list of strings to check.
    :return: A list of booleans indicating whether each string can be converted to a float.
    """
    return [is_numerical(s) for s in str_list]


def objective_SHETRAN_MultiObjecive(trial: optuna.Trial,
                                    Uncalibrated_Simulation_Folder, Uncalibrated_LibraryFile_Name, simulation_name,
                                    Optimisation_Parameter_Tables, Optimisation_output_folder,
                                    Optimisation_Tracker_path,
                                    obj_function_results, software, Optimisation_simulation_start_date=None,
                                    blade=False, print_timestep=False,
                                    run_as_test=False,
                                    keep_simulation=False):  # , optimise_level=False, optimise_flow=True):
    """
    This function sets up the trial simulation, samples new soil and vegetation parameters, runs the simulation,
    and then returns the objective function values for the trial.

    Failed trials are scored as:
    - NSE: -10
    - KGE: -1
    - RMSE: 20 (always positive as simulation tries to minimise the absolute RMSE)
    - Pearson's: 0 (Unlikely to be set up correctly so do not use yet)

    :param trial: The optuna trial object.
    :param Uncalibrated_Simulation_Folder: The folder containing the uncalibrated simulation files (simulations
                will be run in subdirectories).
    :param Uncalibrated_LibraryFile_Name: The name of the uncalibrated library file.
    :param simulation_name: The name of the simulation. 
    :param Optimisation_Parameter_Tables: Parameters values loaded from the optimisation parameters CSV file
                using read_multiple_tables_from_csv.
    :param Optimisation_output_folder: The folder where the optimisation output files will be saved.
    :param Optimisation_Tracker_path: The path to the optimisation tracker file.
    :param obj_function_results: A list of the objective functions to be used in the calibration.
                These must match those in the CSV.
    :param software: The software folder (e.g., 'C:/SHETRAN_snow_4.5.2/').
    :param Optimisation_simulation_start_date: dd-mm-yyyy/None. The start date of the optimisation simulation.
                If None, it will be set to the start date of the uncalibrated library file.
    :param blade: If True, the simulation will be run in parallel on a Blade server.
    :param print_timestep: Whether to print the timestep during the simulation, this can be helpful for error checking.
    :param run_as_test: If True, the simulation will not be setup but not run, and the objective function values will
                be returned as zeros.
    :param keep_simulation: Set to True if you want to keep the simulation folder for troubleshooting.
    :return: A list of the objective function values for the trial.

    TODO - check whether date formats can be simplified so that they're not being switched around as much.
    """

    # Set the bounds for bad objective values so that these can be used as the return values for failed simulations:
    NSE_lim = -10
    KGE_lim = -1
    RMSE_lim = 20  # 20  # Always positive as RMSE returns the absolute (positive value) to minimise.
    PSC_lim = 0  # TODO - Think about whether this should be 0 or -1.
    Objective_function_limits = NSE_lim, KGE_lim, NSE_lim, KGE_lim, RMSE_lim, PSC_lim, KGE_lim

    # --- LOAD IN THE RECORDED RIVER FLOW DATA ---
    data_params = find_table_from_list(Optimisation_Parameter_Tables, 'Data')

    flow_file_path = data_params.loc[data_params.iloc[:, 0] == 'Flow Data', 'Path'].values[0]
    flow_file_name = data_params.loc[data_params.iloc[:, 0] == 'Flow Data', 'File Name'].values[0]
    flow_file_path = flow_file_path if len(flow_file_path) > 2 else Uncalibrated_Simulation_Folder
    target_flow = SHE_visualise.load_discharge(os.path.join(flow_file_path, flow_file_name))

    # Load in the calibration/validation dates to use in the calibration:
    Date_Flow_Cal_Start = data_params.loc[data_params.iloc[:, 0] == 'Flow Data', 'Calibration_Start_Date'].values[0]
    Date_Flow_Cal_End = data_params.loc[data_params.iloc[:, 0] == 'Flow Data', 'Calibration_End_Date'].values[0]
    Date_Flow_Val_Start = data_params.loc[data_params.iloc[:, 0] == 'Flow Data', 'Validation_Start_Date'].values[0]
    Date_Flow_Val_End = data_params.loc[data_params.iloc[:, 0] == 'Flow Data', 'Validation_End_Date'].values[0]

    # --- LOAD IN THE RECORDED GROUNDWATER LEVEL DATA ---
    level_file_name = data_params.loc[data_params.iloc[:, 0] == 'Level Data', 'File Name'].values[0]
    GW_element = data_params.loc[data_params.iloc[:, 0] == 'Level Data', 'Calibration Element Number'].values[0]

    # If the groundwater level calibration is being used then load in the rest of the relevant parameters:
    if len(level_file_name) > 0:
        # load in the element number to calibrate against:
        # GW_element = data_params.loc[data_params.iloc[:, 0] == 'Level Data', 'Calibration Element Number'].values[0]
        GW_datum_adjuster = data_params.loc[data_params.iloc[:, 0] == 'Level Data', 'GW_Datum_Adjuster'].values[0]

        # load in the groundwater timeseries:
        level_file_path = data_params.loc[data_params.iloc[:, 0] == 'Level Data', 'Path'].values[0]
        level_file_path = level_file_path if len(level_file_path) > 2 else Uncalibrated_Simulation_Folder
        target_level = SHE_visualise.load_recorded_groundwater_level(os.path.join(level_file_path, level_file_name))

        # If the recorded groundwater data is a level (above datnum), convert it to a depth using the value from csv:
        if float(GW_datum_adjuster) != 0:
            target_level.Level = float(GW_datum_adjuster) - target_level.Level

        # Load in the calibration/validation dates:
        Date_Level_Cal_Start = data_params.loc[data_params.iloc[:, 0] == 'Level Data', 'Calibration_Start_Date'].values[
            0]
        Date_Level_Cal_End = data_params.loc[data_params.iloc[:, 0] == 'Level Data', 'Calibration_End_Date'].values[0]
    else:
        Date_Level_Cal_Start = ''
        Date_Level_Cal_End = ''

    # --- LOAD IN THE BASEFLOW DATA TABLE ---
    baseflow_table = find_table_from_list(Optimisation_Parameter_Tables, 'Base')
    baseflow_soils = baseflow_table.loc[baseflow_table.iloc[:, 0] == 'Soil Numbers to Optimise', 'Soil_Numbers'].values[
        0]
    baseflow_soils = [s.strip() for s in baseflow_soils.split(';') if s.strip()]

    # # --- LOAD IN THE OBJECTIVE FUNCTION TABLE ---
    # objective_params = find_table_from_list(Optimisation_Parameter_Tables, 'OBJECTIVE')
    # obj_function_names, obj_function_direction = [], []
    # for i in range(len(objective_params.iloc[:, 0])):
    #     if 't' in objective_params.iloc[i, 1].lower():
    #         obj_function_names.append(objective_params.iloc[i, 0])
    #         obj_function_direction.append(objective_params.iloc[i, 2])

    # --- CHECK DATES MAKE SENSE --- These will be used to crop the simulation (and specify calibration/validation periods)
    # Get the earliest and latest dates - these will be used to crop the simulation around the optimisation period:
    date_list = [d for d in [Date_Flow_Cal_Start, Date_Flow_Cal_End, Date_Flow_Val_Start,
                             Date_Flow_Val_End, Date_Level_Cal_Start, Date_Level_Cal_End] if
                 len(d) == 10]  # Only incl. if provided
    min_date = min(date_list)
    max_date = max(date_list)

    # If the optimisation simulation start date is not specified, then use the start date of the uncalibrated library file:
    if Optimisation_simulation_start_date is None:
        Optimisation_simulation_start_date = SHE_setup.SwapDateFormat(
            SHE_visualise.get_library_date(os.path.join(Uncalibrated_Simulation_Folder, Uncalibrated_LibraryFile_Name)),
            year_first=True, sep_character='-')
    if SHE_visualise.to_date(min_date) < SHE_visualise.to_date(Optimisation_simulation_start_date):
        print(
            '--- WARNING --- CALIBRATION PERIOD EARLIER THAN MODEL START DATE (Optimisation_simulation_start_date), setting Optimisation_simulation_start_date to the library file start date.')
        Optimisation_simulation_start_date = SHE_setup.SwapDateFormat(
            SHE_visualise.get_library_date(os.path.join(Uncalibrated_Simulation_Folder, Uncalibrated_LibraryFile_Name)),
            year_first=True, sep_character='-')

    # --- SET UP THE TRIAL SIMULATION ---

    # Set the trial number to 'counter' which we will use to track the simulation:
    counter = trial.number

    # If running on the Blade, set the optimiser to run in parallel:
    if blade:
        # Create a new folder to run the simulation in:
        simulation_folder = os.path.join(Uncalibrated_Simulation_Folder, f"sim_{counter}/")
        if os.path.exists(simulation_folder):
            shutil.rmtree(simulation_folder)
        os.makedirs(simulation_folder)

        # Copy the library file and its linked inputs to the new folder:
        copy_library_inputs(
            library_filepath=os.path.join(Uncalibrated_Simulation_Folder, Uncalibrated_LibraryFile_Name),
            new_folder=simulation_folder)

    # If we are not running in parallel on a Blade then run simulations in the input folder with sequential IDs:
    else:
        # Set the simulation folder to be the same as the folder containing the input model files:
        simulation_folder = Uncalibrated_Simulation_Folder

    # Read in the original library file text:
    library_file_text = read_library_file(os.path.join(Uncalibrated_Simulation_Folder, Uncalibrated_LibraryFile_Name))

    # Create a library file that will be used in this run of the optimisation:
    temporary_LibraryFile_name = Uncalibrated_LibraryFile_Name.split(".")[0] + "_No" + str(counter) + ".xml"
    new_library_file = os.path.join(simulation_folder, temporary_LibraryFile_name)
    shutil.copy2(os.path.join(Uncalibrated_Simulation_Folder, Uncalibrated_LibraryFile_Name), new_library_file)

    # Change the initial conditions to 10 (this is probably around halfway down the soil columns).
    #   The default is often 0, which can be a bit unstable or take longer for the groundwater to equilibrialise.
    SHE_setup.edit_xml_variable(new_library_file, 'InitialConditions', '10')

    # Determine whether you are going to optimise level (obj functions or element no present) and/or flow:
    # edit_level = True if len(GW_element) > 0 else False
    optimise_level = True if len(
        [True for y in [x.lower() for x in obj_function_results] if 'level' in y]) > 0 else False
    optimise_flow = True if len([True for y in [x.lower() for x in obj_function_results] if 'flow' in y]) > 0 else False

    # --- SAMPLE NEW SOIL & VEGETATION PARAMETERS ---
    # Create a dictionary with strings that can be used for sub-setting the CSV tables and library file:
    parameter_details = {
        # parameter string that is common in CSV table names: [XML/csv parameter ID name, XML group name]
        'Soil': ['Soil Number', 'SoilProperty'],
        'Veg': ['Veg Type #', 'VegetationDetail']
    }

    # Loop through the parameter groups (soils/vegetation) and change the parameters accordingly
    for parameter_key, details in parameter_details.items():

        # # If only calibrating for groundwater, do not edit the vegetation parameters:
        # (removed as I think we may want to calibrate the vegetation regardless)
        # if (not optimise_flow) & optimise_level & (parameter_key == 'Veg'):
        #     continue

        # Extract the parameter details for the current group:
        # print('HERE')
        parameter_table = find_table_from_list(Optimisation_Parameter_Tables, parameter_key)
        # print('parameter_table:', parameter_table)
        # Get the name of the ID column:
        param_ID_column = details[0]
        # Get the name of the XML string that is used to identify the parameter (i.e. SoilProperty/VegetationDetail):
        param_XMLname = details[1]
        # Get the CSV column that holds the parameter's ID number (e.g. Veg/Soil Type numbers):
        param_ID_col = parameter_table[param_ID_column]
        # Get the CSV column that says whether it is an upper or lower bound:
        param_bounds = parameter_table['Upper or Lower Bound']

        # Iterate through the parameters in the CSV file that require changing (SoilProperties or VegetationDetails) :
        for parameter_ID in param_ID_col.unique():

            # # Skip parameter if: optimising levels not flows &  soil is listed in .csv under 'Soil Numbers to Optimise'.
            # Removed as I don't think this is needed.
            # if (not optimise_flow) & optimise_level & (parameter_ID not in baseflow_soils):
            #     continue

            # Get the original library file line:
            library_text_line = \
            [line for line in library_file_text if line.startswith(f'<{param_XMLname}>{parameter_ID},')][0]
            # Remove any notes from the line (after the closing tag) so that these are not mixed up with parameters::
            library_text_line_no_notes = library_text_line.split(f'</{param_XMLname}>')[0]
            # Extract the original parameter values:
            library_text_values = re.sub(rf'{param_XMLname}|[<>/\n ]', '', library_text_line_no_notes).split(',')
            # Sometimes there is a ',' in the library file before <\VegetationDetail> that cause empty values, remove these:
            library_text_values = [v for v in library_text_values if len(v) > 0]
            # Set up a new empty line:
            new_library_text_line = ''
            # Run through the parameters and swap them for new values if appropriate:
            for p in range(len(library_text_values)):
                # Get the parameter column number:
                param_col = p + 2

                # Get the parameter bounds and determine the best method for choosing value:
                p_lo = parameter_table[(param_ID_col == parameter_ID) & (param_bounds == 'Lower')].values[0, param_col]
                p_up = parameter_table[(param_ID_col == parameter_ID) & (param_bounds == 'Upper')].values[0, param_col]

                # Convert to floats
                low_float = convert_to_float(p_lo)
                high_float = convert_to_float(p_up)

                # Get values/settings for the method_step and method_log for setting the trial parameters:
                m_step, m_log = set_parameter_step_and_log(low_float, high_float)

                # Generate a new parameter (or keep the old one)
                parameter = set_trial_parameters(
                    name=f"{parameter_table.columns[param_col].replace(' ', '_')}_{str(parameter_ID)}",
                    lower=p_lo, upper=p_up, original_value=library_text_values[p],
                    trial=trial, method_step=m_step, method_log=m_log)

                # Add the parameter to the new XML line we are building
                new_library_text_line = ','.join([new_library_text_line, parameter])

            # Now that we have the parameter values, dd on the xml parameter group names:
            new_library_text_line = f'<{param_XMLname}>{new_library_text_line}</{param_XMLname}>\n'
            # Finally, remove unneeded decimals (so that the param_ID's match original):
            new_library_text_line = new_library_text_line.replace('>,', '>').replace('.0,', ',')

            # Swap the new line for the old line in the updated library file:
            edit_xml_line(filepath=new_library_file, oldline=library_text_line, newline=new_library_text_line)

    # Shorten the simulation to the relevant period for calibration:
    original_model_end = SHE_setup.SwapDateFormat(SHE_visualise.get_library_date(new_library_file, start=False), True,
                                                  '-')
    # If running on the Blade, you can overwrite the duplicated met inputs and edit the model start time:
    if blade:
        # if Optimisation_simulation_start_date > format_bfb_dates([SHE_visualise.get_library_date(new_library_file)])[0]:
        if SHE_visualise.to_date(Optimisation_simulation_start_date) > SHE_visualise.to_date(
                SHE_visualise.get_library_date(new_library_file)):
            # print(f'Cropping model start to {Optimisation_simulation_start_date}')
            delay_simulation_start(new_library_file, Optimisation_simulation_start_date, buffer_days=0)
    # Change the simulation end date if this is beyond the final calibration/validation date:
    if SHE_visualise.to_date(original_model_end) > SHE_visualise.to_date(max_date):
        # print(f'Cropping model end to {max_date}')
        SHE_setup.set_library_date(new_library_file, max_date, start=False)

    # --- RUN SHETRAN PREPARE.EXE AND EDIT SHETRAN INPUT FILES ---

    # Set up the simulation by running SHETRAN prepare.exe:
    # subprocess.call([software + "shetran-prepare-snow.exe", new_library_file])
    subprocess.call([software + "SHETRAN-Prepare.exe", new_library_file])

    # Edit the visualisation remove unnecessary outputs:
    # clear_level_outputs = not optimise_level
    clean_visualisation_plan(
        f"{simulation_folder}input_{simulation_name}_visualisation_plan.txt")  # clear_level=clear_level_outputs

    # --- WRITE GROUNDWATER IF ELEMENT NUMBER IS GIVEN ---
    # Set up a groundwater output to calibrate against or check/visualise (if level objective functions are false):
    if len(GW_element) > 0:
        add_groundwater_output_to_rundata(
            element_numbers=GW_element,
            groundwater_points_filepath=os.path.join(simulation_folder, 'input_GW_element_numbers.txt'),
            rundata_filepath=os.path.join(simulation_folder,
                                          SHE_setup.get_rundata_name_from_LibraryFile(new_library_file)))

    # --- ADD BASEFLOW BOUNDARY ---

    # Check whether 'baseflow_soils' (which contains a list of strings) contains all mumerical values:
    if all(is_numerical_list(baseflow_soils)):

        # Get the lower bound baseflow value:
        bfb_lower = baseflow_table[baseflow_table['Upper or Lower Bound'] == 'Lower']['Flow (mm/day)'].values[0]

        # If there is a base flow value provided that is not 0 or one of the 'blank' characters.
        if (len(bfb_lower) > 0) and (bfb_lower not in ['-', '0', '-9999', '-999']):

            # Create a baseflow parameter:
            base_flow_parameter = set_trial_parameters(
                name="base_flow_boundary",  # mm/day, converted later to cumecs)
                lower=bfb_lower,
                upper=baseflow_table[baseflow_table['Upper or Lower Bound'] == 'Upper']['Flow (mm/day)'].values[0],
                original_value='0',
                trial=trial)

            # Add the baseflow parameter to the simulation:s
            # Troubleshooting: both dates must be yyyy/mm/dd.
            if base_flow_parameter != 0:  # Changed from string to float as the value returned should be a float.
                bfb_add_SHETRAN_baseflow_boundary(
                    vsdfilepath=f"{simulation_folder}input_{simulation_name}_vsd.txt",
                    # frdfilepath=f"{simulation_folder}input_{simulation_name}_vsd.txt",
                    bfbfilepath=f"{simulation_folder}input_{simulation_name}_bfb.txt",
                    rundatafilepath=f"{simulation_folder}rundata_{simulation_name}.txt",
                    bfb_times=[Optimisation_simulation_start_date, "2080/12/31"],  # Set flow period if desired.
                    bfb_values=[mmPERday_to_cumecs(float(base_flow_parameter)),
                                mmPERday_to_cumecs(float(base_flow_parameter))],
                    baseflow_soils=baseflow_soils)

    #  --- RUN SHETRAN SIMULATION ---

    if run_as_test:  # Do not run the simulation, just give everything bad objective function values.
        f_NSE_cal, f_KGE_cal, f_NSE_val, f_KGE_val, RMSE, PSC, l_KGE_cal = Objective_function_limits
        # # Or a more complex method: # obj = random.randint(3, 9) # # Save Statistics: #
        # with open(Optimisation_Tracker_path, 'a') as file: #     file.write(f"{counter},{obj}\n")  # return obj

    else:
        os.chdir(software)  # For some reason SHETRAN often needs to be run from the software path!
        successful_simulation = SHE_setup.run_SHETRAN_skip_pause(
            exe_filepath='SHETRAN.exe',  # Shetran_20250423.exe will output a groundwater time series if asked.
            rundata_filepath=f"{simulation_folder}rundata_{simulation_name}.txt",
            print_timestep=print_timestep, force_continue=True)

        # --- GENERATE OBJECTIVE FUNCTION VALUES ---
        if successful_simulation:

            f_NSE_cal, f_KGE_cal, f_NSE_val, f_KGE_val, RMSE, PSC, l_KGE_cal = ['-']*7

            discharge_name = [f for f in os.listdir(simulation_folder) if '_discharge_sim_regulartimestep' in f][0]

            # --- RIVER FLOW
            if optimise_flow:
                # Load in the simulated river flow and calculate statistics:
                sim_flow = SHE_visualise.load_shetran_discharge(
                    os.path.join(simulation_folder, discharge_name),
                    simulation_start_date=SHE_setup.SwapDateFormat(
                        Optimisation_simulation_start_date, year_first=False, sep_character='/'),
                    outlet_only=True)

                pcal = SHE_visualise.obj_functions(recorded_timeseries=target_flow, simulated_timeseries=sim_flow,
                                                   period=[Date_Flow_Cal_Start, Date_Flow_Cal_End], return_flows=True)
                f_NSE_cal = pcal['NSE'][0]
                f_KGE_cal = pcal["KGE"][0]

                pval = SHE_visualise.obj_functions(recorded_timeseries=target_flow, simulated_timeseries=sim_flow,
                                                   period=[Date_Flow_Val_Start, Date_Flow_Val_End])
                f_NSE_val = pval['NSE'][0]
                f_KGE_val = pval["KGE"][0]

                # # TROUBLESHOOTING: sometimes it is useful to print the flows to check against what you expect:
                # pcal['Flows'].to_csv(f'S:/00 - Catchment Setups/Ben/Testing New SHETRAN/18003/flows_{counter}.csv')

            # --- GROUNDWATER LEVEL - Calculate if possible, only use is desired.
            # If the components are there to do a GW comparison then do this:
            if (len(level_file_name) > 0) and (len(GW_element) > 0) and (len(Date_Level_Cal_Start) > 0) and (
                    len(Date_Level_Cal_End) > 0):

                # Load in the SHETRAN generated groundwater level output (from watertable element):
                gwl = SHE_visualise.load_shetran_regular_groundater_level(
                    f'{simulation_folder}output_WaterTable_Element{GW_element}.txt',
                    st=Optimisation_simulation_start_date)

                # Calculate the RMSE using the raw timeseries data:

                # Method 1 - raw datasets
                return_merged_gw_levels = True
                Level_obj = SHE_visualise.obj_functions(
                    recorded_timeseries=target_level, simulated_timeseries=gwl,
                    period=[Date_Level_Cal_Start, Date_Level_Cal_End],
                    return_flows=return_merged_gw_levels)

                # # Method 2 - normalised against themselves:
                # Level_obj = obj_functions(recorded_discharge=min_max_normalise_levels(target_level.loc[d1:d2]),
                #                     simulated_discharge=min_max_normalise_levels(gwl.loc[d1:d2]),
                #                     period=[d1, d2], return_flows=True)

                # # Method 3 - normalised against the target flow:
                # Level_obj = obj_functions(
                #     recorded_discharge=min_max_normalise_levels(target_level.loc[d1:d2]),
                #     simulated_discharge=min_max_normalise_levels_on_other(gwl.loc[d1:d2], target_level.loc[d1:d2]),
                #     period=[d1, d2], return_flows=True)

                RMSE = Level_obj["RMSE"][0]
                PSC = Level_obj['PearsonsR']
                l_KGE_cal = Level_obj['KGE'][0]

                # If desired, save a csv of the merged (recorded/simulated) groundwater levels:
                if return_merged_gw_levels:
                    Level_obj['Flows'].to_csv(
                        os.path.join(Optimisation_output_folder,
                                     f'{simulation_name}_Merged_GW_levels_No{str(counter)}.csv'))

        else:
            f_NSE_cal, f_KGE_cal, f_NSE_val, f_KGE_val, RMSE, PSC, l_KGE_cal = \
                NSE_lim, KGE_lim, NSE_lim, KGE_lim, RMSE_lim, PSC_lim, KGE_lim  # Objective_function_limits

        # Limit all outputs to the limits of failed simulations:
        limit = True

        if limit:
            f_NSE_cal = '-' if f_NSE_cal == '-' else max(f_NSE_cal, NSE_lim)
            f_KGE_cal = '-' if f_KGE_cal == '-' else max(f_KGE_cal, KGE_lim)
            f_NSE_val = '-' if f_NSE_val == '-' else max(f_NSE_val, NSE_lim)
            f_KGE_val = '-' if f_KGE_val == '-' else max(f_KGE_val, KGE_lim)
            RMSE = '-' if RMSE == '-' else min(RMSE, RMSE_lim)
            PSC = '-' if PSC == '-' else max(PSC, PSC_lim)
            l_KGE_cal = '-' if l_KGE_cal == '-' else max(l_KGE_cal, KGE_lim)

        normalise_RMSE = True
        if normalise_RMSE:
            RMSE = '-' if RMSE == '-' else RMSE / 75
            # TODO: 75 IS TO NORMALISE RMSE TO THE SIMULATION DEPTH (IN THIS EXAMPLE IT WAS 75M DEEP).
            #  CHANGE THIS TO MATCH A DEPTH FROM THE LIBRARY FILE.

        obj_out = f'{f_NSE_cal},{f_KGE_cal},{f_NSE_val},{f_KGE_val},{RMSE},{PSC},{l_KGE_cal}'

        # --- TIDY UP ---

        # Save Library File, Discharge, and Groundwater Level Files:
        shutil.copy2(new_library_file, os.path.join(Optimisation_output_folder, temporary_LibraryFile_name))

        # If not already named, get a discharge file if one exists:
        discharge_name = [f for f in os.listdir(simulation_folder) if '_discharge_sim_regulartimestep' in f]
        if len(discharge_name) > 0:
            shutil.copy2(os.path.join(simulation_folder, discharge_name[0]),
                         os.path.join(Optimisation_output_folder,
                                      f'output_{simulation_name}_discharge_sim_regulartimestep_No{counter}.csv'))

        # If it exists, copy the groundwater level output file:
        if os.path.isfile(f'{simulation_folder}output_WaterTable_Element{GW_element}.txt'):
            shutil.copy2(f'{simulation_folder}output_WaterTable_Element{GW_element}.txt',
                         os.path.join(Optimisation_output_folder,
                                      f'output_{simulation_name}_GWlevel_sim_regulartimestep_No{counter}.csv'))

        # Save Statistics:
        with open(Optimisation_Tracker_path, 'a') as file:
            file.write(f"{counter},{obj_out}\n")

        if not keep_simulation:
            # Remove the simulation folder if running in parallel
            if blade:
                shutil.rmtree(simulation_folder, ignore_errors=True)  # Errors ignored incase it is not empty.
            # Remove the Library file from the simulation folder (needed if not on the blades):
            elif os.path.isfile(new_library_file):
                os.remove(new_library_file)

    # Return the required objective functions:
    # THIS LIST MUST MATCH THE ORDER IN THE CSV OPTIMISATION PARAMETERS AS THIS IS USED IN build_optimisation_report.
    obj_function_outputs = []
    for obj in obj_function_results:
        # TODO - test this lower limitting method and edit the lines above to make sure these values are being added to the reports.
        if 'flow_nse' in obj.lower():
            obj_function_outputs.append(f_NSE_cal)
        if 'flow_kge' in obj.lower():
            obj_function_outputs.append(f_KGE_cal)
        if 'rmse' in obj.lower():
            obj_function_outputs.append(RMSE)
        if 'pear' in obj.lower():
            obj_function_outputs.append(PSC)
        if 'level_kge' in obj.lower():
            obj_function_outputs.append(l_KGE_cal)
        if len(obj_function_outputs) == 0:
            obj_function_outputs = 'ERROR, no parameters to optimise, change ">OBJECTIVE FUNCTIONS ---"'

    return obj_function_outputs


def Optimise_Group_SHETRAN_MultiObjective(
        trial: optuna.Trial,
        Uncalibrated_Simulation_Folder,
        Uncalibrated_LibraryFile_Name,
        simulation_names: list,
        Optimisation_Parameter_Tables,
        Optimisation_output_folder,
        Optimisation_Tracker_path,
        obj_function_results,
        software,
        Optimisation_simulation_start_date=None,
        blade=False,
        print_timestep=False,
        run_as_test=False,
        keep_simulation=False):  # , optimise_level=False, optimise_flow=True):
    """
    Runs an optimisation on a set of catchments. The same parameters are used accross the group (so all will have the same).
    The trial performance will be calculated as the mean performance across the group.
    Parameter values will be taken from a group parameter file (in the parent folder of the simulations).
    Calibration/validation dates will be taken from individual catchment parameter files.
    It is important that the numbering of the parameters is consistent across all catchments as it is these (not the parameter name)
    that controles the asignment of parameter values.

    Failed trials are scored as:
    - NSE: -10
    - KGE: -1
    - RMSE: 20 (always positive as simulation tries to minimise the absolute RMSE)
    - Pearson's: 0

    This function sets up the trial simulation, samples new soil and vegetation parameters, runs the simulation,
    and then returns the objective function values for the trial.
    :param trial: The optuna trial object.
    :param Uncalibrated_Simulation_Folder: The folder containing the uncalibrated simulation files (simulations
                will be run in subdirectories).
    :param Uncalibrated_LibraryFile_Name: The name of the uncalibrated library file, leave as None until removed.
    :param simulation_name: The names of the simulations in the group. Should be a list of catchments with the same parent folder 
    :param Optimisation_Parameter_Tables: Parameters values loaded from the optimisation parameters CSV file
                using read_multiple_tables_from_csv. Should contain parameters for every optimisation parameter in the group
    :param Optimisation_output_folder: The folder where the optimisation output files will be saved.
    :param Optimisation_Tracker_path: The path to the optimisation tracker file.
    :param obj_function_results: A list of the objective functions to be used in the calibration.
                These must match those in the CSV.
    :param software: The software folder (e.g., 'C:/SHETRAN_snow_4.5.2/').
    :param Optimisation_simulation_start_date: dd-mm-yyyy/None. The start date of the optimisation simulation.
                If None, it will be set to the start date of the uncalibrated library file.
    :param blade: If True, the simulation will be run in parallel on a Blade server.
    :param print_timestep: Whether to print the timestep during the simulation, this can be helpful for error checking.
    :param run_as_test: If True, the simulation will not be setup but not run, and the objective function values will
                be returned as zeros.
    :param keep_simulation: Set to True if you want to keep the simulation folder for troubleshooting.
    :return: A list of the objective function values for the trial.
    
    TODO
        - Check whether date formats can be simplified so that they're not being switched around as much.
        - Consider adding the lower bound limiter from the single objective function.
    """

    # Set the bounds for bad objective values so that these can be used as the return values for failed simulations:
    NSE_lim = -10
    KGE_lim = -1
    RMSE_lim = 75  # Always positive as RMSE returns the absolute (positive value) to minimise.
    PSC_lim = -1
    Objective_function_limits = NSE_lim, KGE_lim, NSE_lim, KGE_lim, RMSE_lim, PSC_lim, KGE_lim

    Uncalibrated_LibraryFile_Name = None
    obj_function_result_list = []

    for simulation_name in simulation_names:

        Uncalibrated_LibraryFile_Name = os.path.join(Uncalibrated_Simulation_Folder,
                                                     f'{simulation_name}_LibraryFile.xml')

        # --- LOAD IN THE RECORDED RIVER FLOW DATA ---
        # GROUPdata_params = find_table_from_list(Optimisation_Parameter_Tables, 'Data')
        tables_simulation, _ = read_multiple_tables_from_csv(
            os.path.join(Uncalibrated_Simulation_Folder, f'{simulation_name}_Optimise_Parameters.csv'))
        data_parameters = find_table_from_list(tables_simulation, 'Data')

        # flow_file_path = data_parameters.loc[data_parameters.iloc[:, 0] == 'Flow Data', 'Path'].values[0]
        # flow_file_path = flow_file_path if len(flow_file_path) > 2 else Uncalibrated_Simulation_Folder
        flow_file_name = data_parameters.loc[data_parameters.iloc[:, 0] == 'Flow Data', 'File Name'].values[0]
        target_flow = SHE_visualise.load_discharge(os.path.join(Uncalibrated_Simulation_Folder, flow_file_name))

        # Load in the calibration/validation dates to use in the calibration:
        Date_Flow_Cal_Start = \
        data_parameters.loc[data_parameters.iloc[:, 0] == 'Flow Data', 'Calibration_Start_Date'].values[0]
        Date_Flow_Cal_End = \
        data_parameters.loc[data_parameters.iloc[:, 0] == 'Flow Data', 'Calibration_End_Date'].values[0]
        Date_Flow_Val_Start = \
        data_parameters.loc[data_parameters.iloc[:, 0] == 'Flow Data', 'Validation_Start_Date'].values[0]
        Date_Flow_Val_End = \
        data_parameters.loc[data_parameters.iloc[:, 0] == 'Flow Data', 'Validation_End_Date'].values[0]

        # --- LOAD IN THE RECORDED GROUNDWATER LEVEL DATA ---
        level_file_name = data_parameters.loc[data_parameters.iloc[:, 0] == 'Level Data', 'File Name'].values[0]
        GW_element = \
        data_parameters.loc[data_parameters.iloc[:, 0] == 'Level Data', 'Calibration Element Number'].values[0]

        # If the groundwater level calibration is being used then load in the rest of the relevant parameters:
        if len(level_file_name) > 0:
            # load in the element number to calibrate against:
            # GW_element = data_parameters.loc[data_parameters.iloc[:, 0] == 'Level Data', 'Calibration Element Number'].values[0]
            GW_datum_adjuster = \
            data_parameters.loc[data_parameters.iloc[:, 0] == 'Level Data', 'GW_Datum_Adjuster'].values[0]

            # load in the groundwater timeseries:
            level_file_path = data_parameters.loc[data_parameters.iloc[:, 0] == 'Level Data', 'Path'].values[0]
            level_file_path = level_file_path if len(level_file_path) > 2 else Uncalibrated_Simulation_Folder
            target_level = SHE_visualise.load_recorded_groundwater_level(os.path.join(level_file_path, level_file_name))

            # If the recorded groundwater data is a level (above datnum), convert it to a depth using the value from csv:
            if float(GW_datum_adjuster) != 0:
                target_level.Level = float(GW_datum_adjuster) - target_level.Level

            # Load in the calibration/validation dates:
            Date_Level_Cal_Start = \
            data_parameters.loc[data_parameters.iloc[:, 0] == 'Level Data', 'Calibration_Start_Date'].values[
                0]
            Date_Level_Cal_End = \
            data_parameters.loc[data_parameters.iloc[:, 0] == 'Level Data', 'Calibration_End_Date'].values[0]
        else:
            Date_Level_Cal_Start = ''
            Date_Level_Cal_End = ''

        # --- LOAD IN THE BASEFLOW DATA TABLE ---
        baseflow_table = find_table_from_list(Optimisation_Parameter_Tables, 'Base')
        baseflow_soils = \
        baseflow_table.loc[baseflow_table.iloc[:, 0] == 'Soil Numbers to Optimise', 'Soil_Numbers'].values[0]
        baseflow_soils = [s.strip() for s in baseflow_soils.split(';') if s.strip()]

        # # --- LOAD IN THE OBJECTIVE FUNCTION TABLE ---
        # objective_params = find_table_from_list(Optimisation_Parameter_Tables, 'OBJECTIVE')
        # obj_function_names, obj_function_direction = [], []
        # for i in range(len(objective_params.iloc[:, 0])):
        #     if 't' in objective_params.iloc[i, 1].lower():
        #         obj_function_names.append(objective_params.iloc[i, 0])
        #         obj_function_direction.append(objective_params.iloc[i, 2])

        # --- CHECK DATES MAKE SENSE --- These will be used to crop the simulation (and specify calibration/validation periods)
        # Get the earliest and latest dates - these will be used to crop the simulation around the optimisation period:
        date_list = [d for d in [Date_Flow_Cal_Start, Date_Flow_Cal_End, Date_Flow_Val_Start,
                                 Date_Flow_Val_End, Date_Level_Cal_Start, Date_Level_Cal_End] if
                     len(d) == 10]  # Only incl. if provided
        min_date = min(date_list)
        max_date = max(date_list)

        # If the optimisation simulation start date is not specified, then use the start date of the uncalibrated library file:
        if Optimisation_simulation_start_date is None:
            Optimisation_simulation_start_date = SHE_setup.SwapDateFormat(
                SHE_visualise.get_library_date(
                    os.path.join(Uncalibrated_Simulation_Folder, Uncalibrated_LibraryFile_Name)),
                year_first=True, sep_character='-')
        if SHE_visualise.to_date(min_date) < SHE_visualise.to_date(Optimisation_simulation_start_date):
            print(
                '--- WARNING --- CALIBRATION PERIOD EARLIER THAN MODEL START DATE (Optimisation_simulation_start_date), setting Optimisation_simulation_start_date to the library file start date.')
            Optimisation_simulation_start_date = SHE_setup.SwapDateFormat(
                SHE_visualise.get_library_date(
                    os.path.join(Uncalibrated_Simulation_Folder, Uncalibrated_LibraryFile_Name)),
                year_first=True, sep_character='-')

        # --- SET UP THE TRIAL SIMULATION ---

        # Set the trial number to 'counter' which we will use to track the simulation:
        counter = trial.number

        # If running on the Blade, set the optimiser to run in parallel:
        if blade:
            # Create a new folder to run the simulation in:
            simulation_folder = os.path.join(Uncalibrated_Simulation_Folder, f"sim_{counter}_{simulation_name}/")
            if os.path.exists(simulation_folder):
                shutil.rmtree(simulation_folder)
            os.makedirs(simulation_folder)

            # Copy the library file and its linked inputs to the new folder:
            copy_library_inputs(
                library_filepath=os.path.join(Uncalibrated_Simulation_Folder, Uncalibrated_LibraryFile_Name),
                new_folder=simulation_folder)

        # If we are not running in parallel on a Blade then run simulations in the input folder with sequential IDs:
        else:
            # Set the simulation folder to be the same as the folder containing the input model files:
            simulation_folder = Uncalibrated_Simulation_Folder

        # Read in the original library file text:
        library_file_text = read_library_file(
            os.path.join(Uncalibrated_Simulation_Folder, Uncalibrated_LibraryFile_Name))

        # Create a library file that will be used in this run of the optimisation:
        temporary_LibraryFile_name = os.path.basename(Uncalibrated_LibraryFile_Name).split(".")[0] + "_No" + str(
            counter) + ".xml"
        new_library_file = os.path.join(simulation_folder, temporary_LibraryFile_name)
        shutil.copy2(os.path.join(Uncalibrated_Simulation_Folder, Uncalibrated_LibraryFile_Name), new_library_file)

        # Change the initial conditions to 10 (this is probably around halfway down the soil columns).
        #   The default is often 0, which can be a bit unstable or take longer for the groundwater to equilibrialise.
        SHE_setup.edit_xml_variable(new_library_file, 'InitialConditions', '10')

        # Determine whether you are going to optimise level (obj functions or element no present) and/or flow:
        # edit_level = True if len(GW_element) > 0 else False
        optimise_level = True if len(
            [True for y in [x.lower() for x in obj_function_results] if 'level' in y]) > 0 else False
        optimise_flow = True if len(
            [True for y in [x.lower() for x in obj_function_results] if 'flow' in y]) > 0 else False

        # --- SAMPLE NEW SOIL & VEGETATION PARAMETERS ---
        # Create a dictionary with strings that can be used for sub-setting the CSV tables and library file:
        parameter_details = {
            # parameter string that is common in CSV table names: [XML/csv parameter ID name, XML group name]
            'Soil': ['Soil Number', 'SoilProperty'],
            'Veg': ['Veg Type #', 'VegetationDetail']
        }

        # Loop through the parameter groups (soils/vegetation) and change the parameters accordingly
        for parameter_key, details in parameter_details.items():

            # # If only calibrating for groundwater, do not edit the vegetation parameters:
            # (removed as I think we may want to calibrate the vegetation regardless)
            # if (not optimise_flow) & optimise_level & (parameter_key == 'Veg'):
            #     continue

            # Extract the parameter details for the current group:
            parameter_table = find_table_from_list(Optimisation_Parameter_Tables, parameter_key)
            # Get the name of the ID column:
            param_ID_column = details[0]
            # Get the name of the XML string that is used to identify the parameter (i.e. SoilProperty/VegetationDetail):
            param_XMLname = details[1]
            # Get the CSV column that holds the parameter's ID number (e.g. Veg/Soil Type numbers):
            param_ID_col = parameter_table[param_ID_column]
            # Get the CSV column that says whether it is an upper or lower bound:
            param_bounds = parameter_table['Upper or Lower Bound']

            # Iterate through the parameters in the CSV file that require changing (SoilProperties or VegetationDetails) :
            for parameter_ID in param_ID_col.unique():

                # # Skip parameter if: optimising levels not flows &  soil is listed in .csv under 'Soil Numbers to Optimise'.
                # Removed as I don't think this is needed.
                # if (not optimise_flow) & optimise_level & (parameter_ID not in baseflow_soils):
                #     continue

                # Get the original library file line:
                library_text_line = \
                [line for line in library_file_text if line.startswith(f'<{param_XMLname}>{parameter_ID},')][0]
                # Remove any notes from the line (after the closing tag) so that these are not mixed up with parameters::
                library_text_line_no_notes = library_text_line.split(f'</{param_XMLname}>')[0]
                # Extract the original parameter values:
                library_text_values = re.sub(rf'{param_XMLname}|[<>/\n ]', '', library_text_line_no_notes).split(',')
                # Sometimes there is a ',' in the library file before <\VegetationDetail> that cause empty values, remove these:
                library_text_values = [v for v in library_text_values if len(v) > 0]
                # Set up a new empty line:
                new_library_text_line = ''
                # Run through the parameters and swap them for new values if appropriate:
                for p in range(len(library_text_values)):
                    # Get the parameter column number:
                    param_col = p + 2

                    # Get the parameter bounds and determine the best method for choosing value:
                    p_lo = parameter_table[(param_ID_col == parameter_ID) & (param_bounds == 'Lower')].values[
                        0, param_col]
                    p_up = parameter_table[(param_ID_col == parameter_ID) & (param_bounds == 'Upper')].values[
                        0, param_col]

                    # Convert to floats
                    low_float = convert_to_float(p_lo)
                    high_float = convert_to_float(p_up)

                    # Get values/settings for the method_step and method_log for setting the trial parameters:
                    m_step, m_log = set_parameter_step_and_log(low_float, high_float)

                    # Generate a new parameter (or keep the old one)
                    parameter = set_trial_parameters(
                        name=f"{parameter_table.columns[param_col].replace(' ', '_')}_{str(parameter_ID)}",
                        lower=p_lo, upper=p_up, original_value=library_text_values[p],
                        trial=trial, method_step=m_step, method_log=m_log)

                    # Add the parameter to the new XML line we are building
                    new_library_text_line = ','.join([new_library_text_line, parameter])

                # Now that we have the parameter values, dd on the xml parameter group names:
                new_library_text_line = f'<{param_XMLname}>{new_library_text_line}</{param_XMLname}>\n'
                # Finally, remove unneeded decimals (so that the param_ID's match original):
                new_library_text_line = new_library_text_line.replace('>,', '>').replace('.0,', ',')

                # Swap the new line for the old line in the updated library file:
                edit_xml_line(filepath=new_library_file, oldline=library_text_line, newline=new_library_text_line)

        # Shorten the simulation to the relevant period for calibration:
        original_model_end = SHE_setup.SwapDateFormat(SHE_visualise.get_library_date(new_library_file, start=False),
                                                      True, '-')
        # If running on the Blade, you can overwrite the duplicated met inputs and edit the model start time:
        if blade:
            # if Optimisation_simulation_start_date > format_bfb_dates([SHE_visualise.get_library_date(new_library_file)])[0]:
            if SHE_visualise.to_date(Optimisation_simulation_start_date) > SHE_visualise.to_date(
                    SHE_visualise.get_library_date(new_library_file)):
                # print(f'Cropping model start to {Optimisation_simulation_start_date}')
                delay_simulation_start(new_library_file, Optimisation_simulation_start_date, buffer_days=0)
        # Change the simulation end date if this is beyond the final calibration/validation date:
        if SHE_visualise.to_date(original_model_end) > SHE_visualise.to_date(max_date):
            # print(f'Cropping model end to {max_date}')
            SHE_setup.set_library_date(new_library_file, max_date, start=False)

        # --- RUN SHETRAN PREPARE.EXE AND EDIT SHETRAN INPUT FILES ---

        # Set up the simulation by running SHETRAN prepare.exe:
        # subprocess.call([software + "shetran-prepare-snow.exe", new_library_file])
        subprocess.call([software + "SHETRAN-Prepare.exe", new_library_file])

        # Edit the visualisation remove unnecessary outputs:
        # clear_level_outputs = not optimise_level
        clean_visualisation_plan(
            f"{simulation_folder}input_{simulation_name}_visualisation_plan.txt")  # clear_level=clear_level_outputs

        # --- WRITE GROUNDWATER IF ELEMENT NUMBER IS GIVEN ---
        # Set up a groundwater output to calibrate against or check/visualise (if level objective functions are false):
        if len(GW_element) > 0:
            add_groundwater_output_to_rundata(
                element_numbers=GW_element,
                groundwater_points_filepath=os.path.join(simulation_folder, 'input_GW_element_numbers.txt'),
                rundata_filepath=os.path.join(simulation_folder,
                                              SHE_setup.get_rundata_name_from_LibraryFile(new_library_file)))

        # --- ADD BASEFLOW BOUNDARY ---

        # Check whether 'baseflow_soils' (which contains a list of strings) contains all mumerical values:
        if all(is_numerical_list(baseflow_soils)):

            # Get the lower bound baseflow value:
            bfb_lower = baseflow_table[baseflow_table['Upper or Lower Bound'] == 'Lower']['Flow (mm/day)'].values[0]

            # If there is a base flow value provided that is not 0 or one of the 'blank' characters.
            if (len(bfb_lower) > 0) and (bfb_lower not in ['-', '0', '-9999', '-999']):

                # Create a baseflow parameter:
                base_flow_parameter = set_trial_parameters(
                    name="base_flow_boundary",  # mm/day, converted later to cumecs)
                    lower=bfb_lower,
                    upper=baseflow_table[baseflow_table['Upper or Lower Bound'] == 'Upper']['Flow (mm/day)'].values[0],
                    original_value='0',
                    trial=trial)

                # Add the baseflow parameter to the simulation:s
                # Troubleshooting: both dates must be yyyy/mm/dd.
                if base_flow_parameter != 0:  # Changed from string to float as the value returned should be a float.
                    bfb_add_SHETRAN_baseflow_boundary(
                        vsdfilepath=f"{simulation_folder}input_{simulation_name}_vsd.txt",
                        # frdfilepath=f"{simulation_folder}input_{simulation_name}_vsd.txt",
                        bfbfilepath=f"{simulation_folder}input_{simulation_name}_bfb.txt",
                        rundatafilepath=f"{simulation_folder}rundata_{simulation_name}.txt",
                        bfb_times=[Optimisation_simulation_start_date, "2080/12/31"],  # Set flow period if desired.
                        bfb_values=[mmPERday_to_cumecs(float(base_flow_parameter)),
                                    mmPERday_to_cumecs(float(base_flow_parameter))],
                        baseflow_soils=baseflow_soils)

        #  --- RUN SHETRAN SIMULATION ---

        if run_as_test:  # Do not run the simulation, just give everything bad objective function values.
            f_NSE_cal, f_KGE_cal, f_NSE_val, f_KGE_val, RMSE, PSC, l_KGE_cal = Objective_function_limits
            # # Or a more complex method: # obj = random.randint(3, 9) # # Save Statistics: #
            # with open(Optimisation_Tracker_path, 'a') as file: #     file.write(f"{counter},{obj}\n")  # return obj

        else:
            os.chdir(software)  # For some reason SHETRAN often needs to be run from the software path!
            successful_simulation = SHE_setup.run_SHETRAN_skip_pause(
                exe_filepath='Shetran_20250423.exe',  # Shetran_20250423 will output a groundwater time series if asked.
                rundata_filepath=f"{simulation_folder}rundata_{simulation_name}.txt",
                print_timestep=print_timestep, force_continue=True)

            # --- GENERATE OBJECTIVE FUNCTION VALUES ---
            if successful_simulation:

                f_NSE_cal, f_KGE_cal, f_NSE_val, f_KGE_val, RMSE, PSC, l_KGE_cal = ['-'] * 7

                discharge_name = [f for f in os.listdir(simulation_folder) if '_discharge_sim_regulartimestep' in f][0]

                # --- RIVER FLOW
                if optimise_flow:
                    # Load in the simulated river flow and calculate statistics:
                    sim_flow = SHE_visualise.load_shetran_discharge(
                        os.path.join(simulation_folder, discharge_name),
                        simulation_start_date=SHE_setup.SwapDateFormat(
                            Optimisation_simulation_start_date, year_first=False, sep_character='/'),
                        outlet_only=True)

                    pcal = SHE_visualise.obj_functions(recorded_timeseries=target_flow, simulated_timeseries=sim_flow,
                                                       period=[Date_Flow_Cal_Start, Date_Flow_Cal_End],
                                                       return_flows=True)

                    f_NSE_cal = pcal['NSE'][0]
                    f_KGE_cal = pcal["KGE"][0]

                    pval = SHE_visualise.obj_functions(recorded_timeseries=target_flow, simulated_timeseries=sim_flow,
                                                       period=[Date_Flow_Val_Start, Date_Flow_Val_End])
                    f_NSE_val = pval['NSE'][0]
                    f_KGE_val = pval["KGE"][0]

                    # TROUBLESHOOTING: sometimes it is useful to print the flows to check against what you expect:
                    # pcal['Flows'].to_csv(f'C:/BenSmith/AnglianWater/Optimisation_Runs/flows_{counter}.csv')

                # --- GROUNDWATER LEVEL - Calculate if possible, only use is desired.
                # If the components are there to do a GW comparison then do this:
                if (len(level_file_name) > 0) and (len(GW_element) > 0) and (len(Date_Level_Cal_Start) > 0) and (
                        len(Date_Level_Cal_End) > 0):

                    # Load in the SHETRAN generated groundwater level output (from watertable element):
                    gwl = SHE_visualise.load_shetran_regular_groundater_level(
                        f'{simulation_folder}output_WaterTable_Element{GW_element}.txt',
                        st=Optimisation_simulation_start_date)

                    # Calculate the RMSE using the raw timeseries data:

                    # Method 1 - raw datasets
                    return_merged_gw_levels = True
                    Level_obj = SHE_visualise.obj_functions(recorded_timeseries=target_level, simulated_timeseries=gwl,
                                                            period=[Date_Level_Cal_Start, Date_Level_Cal_End],
                                                            return_flows=return_merged_gw_levels)

                    # # Method 2 - normalised against themselves:
                    # Level_obj = obj_functions(recorded_discharge=min_max_normalise_levels(target_level.loc[d1:d2]),
                    #                     simulated_discharge=min_max_normalise_levels(gwl.loc[d1:d2]),
                    #                     period=[d1, d2], return_flows=True)

                    # # Method 3 - normalised against the target flow:
                    # Level_obj = obj_functions(
                    #     recorded_discharge=min_max_normalise_levels(target_level.loc[d1:d2]),
                    #     simulated_discharge=min_max_normalise_levels_on_other(gwl.loc[d1:d2], target_level.loc[d1:d2]),
                    #     period=[d1, d2], return_flows=True)

                    RMSE = Level_obj["RMSE"][0]
                    PSC = Level_obj['PearsonsR']
                    l_KGE_cal = Level_obj['KGE'][0]

                    # If desired, save a csv of the merged (recorded/simulated) groundwater levels:
                    if return_merged_gw_levels:
                        Level_obj['Flows'].to_csv(
                            os.path.join(Optimisation_output_folder,
                                         f'{simulation_name}_Merged_GW_levels_No{str(counter)}.csv'))

            else:
                f_NSE_cal, f_KGE_cal, f_NSE_val, f_KGE_val, RMSE, PSC, l_KGE_cal = -Objective_function_limits

            obj_out = f'{f_NSE_cal},{f_KGE_cal},{f_NSE_val},{f_KGE_val},{RMSE},{PSC},{l_KGE_cal}'

            # --- TIDY UP ---

            # Save Library File, Discharge, and Groundwater Level Files:
            shutil.copy2(new_library_file, os.path.join(Optimisation_output_folder, temporary_LibraryFile_name))
            shutil.copy2(os.path.join(simulation_folder, discharge_name),
                         os.path.join(Optimisation_output_folder,
                                      f'output_{simulation_name}_discharge_sim_regulartimestep_No{counter}.txt'))
            # If it exists, copy the groundwater level output file:
            if os.path.isfile(f'{simulation_folder}output_WaterTable_Element{GW_element}.txt'):
                shutil.copy2(f'{simulation_folder}output_WaterTable_Element{GW_element}.txt',
                             os.path.join(Optimisation_output_folder,
                                          f'output_{simulation_name}_GWlevel_sim_regulartimestep_No{counter}.txt'))

            # Save Statistics:
            with open(Optimisation_Tracker_path, 'a') as file:
                file.write(f"{counter},{simulation_name},{obj_out}\n")

            if not keep_simulation:
                # Remove the simulation folder if running in parallel
                if blade:
                    shutil.rmtree(simulation_folder, ignore_errors=True)  # Errors ignored incase it is not empty.
                # Remove the Library file from the simulation folder (needed if not on the blades):
                elif os.path.isfile(new_library_file):
                    os.remove(new_library_file)

        # Return the required objective functions:
        # THIS LIST MUST MATCH THE ORDER IN THE CSV OPTIMISATION PARAMETERS AS THIS IS USED IN build_optimisation_report.
        obj_function_outputs = []
        for obj in obj_function_results:
            if 'flow_nse' in obj.lower():
                obj_function_outputs.append(f_NSE_cal)
            if 'flow_kge' in obj.lower():
                obj_function_outputs.append(f_KGE_cal)
            if 'rmse' in obj.lower():
                obj_function_outputs.append(RMSE)
            if 'pear' in obj.lower():
                obj_function_outputs.append(PSC)
            if 'level_kge' in obj.lower():
                obj_function_outputs.append(l_KGE_cal)
            if len(obj_function_outputs) == 0:
                obj_function_outputs = 'ERROR, no parameters to optimise, change ">OBJECTIVE FUNCTIONS ---"'

        # Add the objective functions to a list of lists:
        obj_function_result_list.append(obj_function_outputs)

    # Now that the catchments have been run and analysed, take the mean output:
    obj_function_result_mean = [np.array(x) for x in obj_function_result_list]
    obj_function_result_mean = [np.mean(k) for k in zip(*obj_function_result_mean)]

    # print('obj_function_result_mean:', obj_function_result_mean)
    # print('type:', type(obj_function_result_mean))

    return round(obj_function_result_mean[0], 2)


# Create a function that loads in the Optimisation Report.csv file and assesses the correlation between parameters and performance.
def parameter_sensitivity(optimisation_report_path, sensitivity_output_path=None, output_at_input=False,
                          performance_threshold=0):
    """
    This function loads in the optimisation report CSV file and assesses the correlation between parameters and performance.
    It then saves the results to a new CSV file.
    :param optimisation_report_path: The path to the optimisation report CSV file.
    :param sensitivity_output_path: The path to save the sensitivity analysis CSV file.
    :return: A dataframe containing the sensitivity analysis results.
    """

    # Load in the optimisation report:
    report = pd.read_csv(optimisation_report_path, index_col=[0])

    report = report.loc[report['Flow_NSE'] > 0]

    # Get a list of all the column names:
    column_names = report.columns.tolist()

    # Separate the parameter columns and performance columns:
    performance_columns = [c for c in column_names if
                           'nse' in c.lower() or 'KGE' in c.lower() or 'rmse' in c.lower() or 'pearsons' in c.lower()]
    parameter_columns = [c for c in column_names if c not in performance_columns]

    # Build a list of results, then create the DataFrame at the end:
    results_list = []

    # Loop through each parameter and performance metric and calculate the correlation:
    for param in parameter_columns:
        for perf in performance_columns:

            # For NSE and KGE, only use values where the performance is > performance_threshold (this gives a more useful correlation statistic):
            if 'nse' in perf.lower() or 'kge' in perf.lower():
                report_calc = report[report[perf] > performance_threshold]
            else:
                report_calc = report

            # Calculate the correlation and p-value:
            corr, p_value = pearsonr(report_calc[param], report_calc[perf])

            # The relationships are not always linear - they are sometimes logarithmic or a bell curve. Calculate these too:
            # Logarithmic:
            if all(report_calc[param] > 0):  # Log only works for positive values
                log_param = np.log(report_calc[param])
                log_corr, log_p_value = pearsonr(log_param, report_calc[perf])

            # Bell curve - 2nd order polynomial:
            poly_coeffs = np.polyfit(report_calc[param], report_calc[perf], 2)
            poly_fit = np.poly1d(poly_coeffs)
            poly_perf = poly_fit(report_calc[param])
            poly_corr, poly_p_value = pearsonr(poly_perf, report_calc[perf])
            # # If the correlation is NaN (e.g. if the parameter is constant), set to 0:
            # if np.isnan(corr):
            #     corr = 0
            #     poly_p_value = 1
            # # If the p-value is NaN, set to 1:
            # if np.isnan(poly_p_value):
            #     p_value = 1
            # # Round the correlation and p-value to 2 decimal places:
            # corr = round(corr, 2)
            # p_value = round(p_value, 2)

            # Add the result as a dictionary to the list:
            results_list.append({'Parameter': param,
                                 'Performance_Metric': perf,
                                 'Linear_Correlation': corr,
                                 'Linear_P_Value': p_value,
                                 'Log_Correlation': log_corr,
                                 'Log_P_Value': log_p_value,
                                 'Poly_Correlation': poly_corr,
                                 'Poly_P_Value': poly_p_value})

    # Create the DataFrame from the list of dictionaries:
    sensitivity_results = pd.DataFrame(results_list, columns=['Parameter', 'Performance_Metric',
                                                              'Linear_Correlation', 'Linear_P_Value',
                                                              'Log_Correlation', 'Log_P_Value',
                                                              'Poly_Correlation', 'Poly_P_Value'])

    # Round the values to 2 decimal places:
    sensitivity_results['Linear_Correlation'] = sensitivity_results['Linear_Correlation'].round(2)
    sensitivity_results['Linear_P_Value'] = sensitivity_results['Linear_P_Value'].round(2)
    sensitivity_results['Log_Correlation'] = sensitivity_results['Log_Correlation'].round(2)
    sensitivity_results['Log_P_Value'] = sensitivity_results['Log_P_Value'].round(2)
    sensitivity_results['Poly_Correlation'] = sensitivity_results['Poly_Correlation'].round(2)
    sensitivity_results['Poly_P_Value'] = sensitivity_results['Poly_P_Value'].round(2)

    # # Either save to desired output or in the same folder as the optimisation report:
    if sensitivity_output_path is not None:
        sensitivity_results.to_csv(sensitivity_output_path, index=False)
    elif output_at_input:
        sensitivity_output_path = os.path.join(os.path.dirname(optimisation_report_path),
                                               'Parameter_Sensitivity_Analysis.csv')
        sensitivity_results.to_csv(sensitivity_output_path, index=False)

    return sensitivity_results


def Deepen_soil_columns(input_library_file, output_library_file):
    """
    We need to make the groundwater deeper for some models.
    This takes makes any soil depth greater than 20 and converts is to 50.
    This is bad code. Fix it before you use it again (check that the layer is the base layer, rather
        than just checking depths.
    """

    # Open the library file:
    with open(input_library_file, "r") as lib_in, open(output_library_file, "w") as lib_out:
        # Run through each line:
        for line in lib_in:
            # If the line contains soil details...
            if line.strip().startswith("<SoilDetail>") and line.strip().endswith("</SoilDetail>"):
                # extract the numbers between the tags...
                content = line.strip()[12:-13]  # removes <SoilDetail> and </SoilDetail>
                # split it into its parts...
                parts = content.split(",")
                # if it has the right number of parts...
                if len(parts) == 4:
                    try:
                        # change layers deeper than 20m to 50m
                        if float(parts[3]) > 20:
                            parts[3] = "50.0"
                    except ValueError:
                        pass  # If not a number, leave as is
                    new_content = ",".join(parts)
                    line = f"<SoilDetail>{new_content}</SoilDetail>\n"
            lib_out.write(line)


def merge_report_and_tracker(report_path, tracker_path):
    df_report = pd.read_csv(report_path, index_col=[0])  # 'Iteration'
    df_tracker = pd.read_csv(tracker_path, index_col=[0])  # 'Trial Number' 

    df_report.columns = [c.strip() for c in df_report.columns]
    df_tracker.columns = [c.strip() for c in df_tracker.columns]

    return df_report.merge(df_tracker, how='left', left_index=True, right_index=True)


def find_best_trial(trial_results, ranking_columns=['Flow NSE (validation)', 'Flow NSE (calibration)']):
    """
    :param trial_results: DataFrame of a merged optimisation report and tracker
    :param ranking_columns: list of column names in the trial_results that contains which columns the data should be ordered by. 
                            Order should be of increasing importance (probably validation then calibration).
    :return: a string of the best trial number that can be used to find the appropriate output/library files.
             also the sorted dataframe. 
    """

    df = trial_results.sort_values(by=ranking_columns, ascending=False)

    return str(df.index[0]), df
