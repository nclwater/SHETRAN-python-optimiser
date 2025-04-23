# --- Import Packages ---
import os
import numpy as np
from datetime import datetime
from datetime import timedelta
import shutil
import hydroeval as he  # pip install hydroeval from inside a conda prompt
# from scipy.stats import pearsonr
import pandas as pd
import h5py
import subprocess
from subprocess import Popen, PIPE, STDOUT
import re


# import optuna  # https://optuna.readthedocs.io/en/stable/installation.html


# --- Define Functions ---

# --- LOAD FILES ---
def load_recorded_flow(flow_path):
    flow = pd.read_csv(flow_path, parse_dates=[0], skiprows=1, sep='\t|,', dayfirst=True,
                       engine='python')  # header=None,
    # engine=python allows multiple delimiters can be used
    # Set the column names:
    flow.columns = ['Date', 'Flow']
    # Set the 'Date' column as the index
    flow.set_index('Date', inplace=True)
    flow['Flow'][flow['Flow'] < 0] = np.nan
    return flow


def load_recorded_level(level_path):
    levels = pd.read_csv(level_path, parse_dates=[0], dayfirst=True, skiprows=1, header=None)
    levels.columns = ['Date', 'Level']
    levels.set_index('Date', inplace=True)
    return levels


def load_shetran_regular_discharge(flow_path, st=None):
    flow = pd.read_csv(flow_path, skiprows=1, header=None)
    if st is None:
        # TODO - check why you have made this strange 12/1 date (UKCP18?).
        st = "12/1/1980" if len(flow) >= 30000 else "1/1/1980"
    flow.index = pd.date_range(start=st, periods=len(flow), freq='D')
    flow.index.name = "Date"
    flow.columns = ["Flow"]
    return flow


def load_shetran_h5(h5_path, element_number, h5_variable=None, start_date='01/01/1980'):
    # This will only read outputs that are in list form (not grid).
    # It also uses SwapDateFormat so that most (all?) types of date string should work.

    # Open the H5 file:
    with h5py.File(h5_path, 'r', driver='core') as hf:
        # # Print the contents of the H5 file:
        # for key in hf.keys():
        #     print(key)
        #     print(hf[key].keys())

        # Automatically find the overland flow variable (this will not work if there are multiple '...ovr_flow' variables):
        variables = hf["VARIABLES"].keys()
        if h5_variable not in variables:
            h5_variable = [v for v in variables if v.endswith(h5_variable[-8:])][0]

        # if h5_variable is None:
        #     variables = hf["VARIABLES"].keys()
        #     h5_variable = [v for v in variables if v.endswith('ovr_flow')][0]
        #     # print(hf["VARIABLES"]['  4 ovr_flow'].keys())
        #     print(f'Possible variables are "{variables}".\n Selected "{h5_variable}" variable automatically. Check there are none similar.')

        # Extract the overland flow variable:
        h5_time = hf["VARIABLES"][h5_variable]['time'][:]
        h5_values = hf["VARIABLES"][h5_variable]['value'][:]

        # Convert time from hours into actual timestep units (so timestep of 24 will convert 24.0154hrs into 1 day
        # h5_timestep = np.round(h5_time/timestep_hrs,0)

        # Select only the element of interest:
        if "ph_depth" in h5_variable:
            # This grid does not contain the rivers, so the element number is too big. We need to work out the
            # element number relative to the end of the list (rather than the start).
            max_element_number = np.max(hf["CATCHMENT_SPREADSHEETS"]["SV4_numbering"][:])
            inverse_element_number = max_element_number - element_number
            python_element = h5_values.shape[0] - inverse_element_number
            h5_timeseries = h5_values[python_element - 1, :]  # element_number is one higher than the python index

        else:
            h5_timeseries = h5_values[element_number - 1, :, :]  # element_number is one higher than the python index

            # Find the main flow direction (i.e. the largest row of largest flows):
            direction = np.argmax(abs(h5_timeseries.sum(
                axis=1)))  # (The axis=1 sums each row to a single number, producing a 1D array of sums, and then, argmax finds the index of the largest sum)

            # Subset to only the main flow direction: (SHETRAN flows have 4 rows (S,W,N,E - maybe in different order)
            h5_timeseries = abs(h5_timeseries[direction, :])

        # Convert the hours into a date:
        start_date = datetime.strptime(SwapDateFormat(start_date, True, '/'), '%Y/%m/%d').date()
        h5_dates = [start_date + timedelta(hours=int(t)) for t in h5_time]

        # Convert into dataframe:
        df = pd.DataFrame({'date': h5_dates, 'value': h5_timeseries})
        df.set_index('date', inplace=True)

        return df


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


def SwapDateFormat(DateString, year_first=True, sep_character='/'):
    """
    DateString: Date with format "1985-01-01" will be returned as "01/01/1985" ad vise versa
    This could be combined with SwapDateFormat_list if you wanted.
    """

    # --- New method:
    # Swap non-numerics to '-'
    DateString = re.sub("[^0-9.]", '-', DateString)
    # Split on '-' so that we can see whether year or day is first:
    parts = DateString.split('-')
    # Rejoin, potentially reversed, seperated by the desired character:
    if (year_first & (len(parts[0]) < len(parts[2]))) or (not year_first & (len(parts[0]) > len(parts[2]))):
        DateString_flipped = sep_character.join(list(reversed(DateString.split('-'))))
    else:
        DateString_flipped = sep_character.join(list(DateString.split('-')))

    return DateString_flipped


def to_date(date):
    formatted_date = SwapDateFormat(DateString=date, year_first=True, sep_character='/')
    date_date = datetime.strptime(formatted_date, "%Y/%m/%d")
    return date_date


def get_library_date(filepath, start=True):
    """
    start: True or False depending on whether you want to edit the start or the end date
    """
    prefix = "Start" if start else "End"
    # Read file in read mode 'r'
    with open(filepath, 'r') as file:
        lines = file.readlines()
        for line in lines:
            if line.startswith(f"<{prefix}Day>"):
                sd = line.split('>')[1].split('<')[0]
            if line.startswith(f"<{prefix}Month>"):
                sm = line.split('>')[1].split('<')[0]
            if line.startswith(f"<{prefix}Year>"):
                sy = line.split('>')[1].split('<')[0]
        return f'{sd}/{sm}/{sy}'


def get_rundata_name_from_LibraryFile(library_path):
    """
    Use the library file name to get a rundata file name.
    """
    lib_name = os.path.split(library_path)[-1]
    sim_name = lib_name.split('_Library')[0]
    run_name = f'rundata_{sim_name}.txt'
    return run_name


def crop_simulation_start(library_path, start_date, buffer_days=0):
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
    d1 = to_date(get_library_date(library_path))
    d2 = to_date(start_date)
    # Get the difference between the two dates:
    # If the desired start if after the pre-set start then run through the met data, read it, crop it, and write it:
    d_diff = (d2 - d1).days - buffer_days
    # TODO - add another factor above that relates to the size of the catchment as it might not be worth cropping.
    if d_diff > 0:
        # print('FIXING by ', d_diff)

        for met_input in met_inputs:
            # print("met_input: ", met_input)

            # Method 1 (quicker):
            met_path = os.path.join(os.path.split(library_path)[0], met_input)
            temp_path = os.path.join(os.path.split(library_path)[0], 'new.csv')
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

        # print(f'setting library start date: {SwapDateFormat(start_date)}, {library_path}')
        set_library_date(library_path, start_date, start=True)


# --- CALCULATE OBJECTIVE FUNCTIONS ---

def min_max_normalise_levels(series):
    return (series - series.min()) / (series.max() - series.min())


def min_max_normalise_levels_on_other(series, series_to_normalise_against):
    return (series - series_to_normalise_against.min().values) / (
            series_to_normalise_against.max().values - series_to_normalise_against.min().values)


def obj_functions(recorded_discharge, simulated_discharge, return_flows=False, period: list = None):
    #     """
    #     Notes:
    #     - Assumes daily flow data, can be altered within function.
    #     - Assumes that recorded flows have dates and are regularly spaced, with no gaps.
    #     - NAs will be skipped from the analysis. NA count will be returned.
    #     - For some reason it makes a difference whether you join simulated to observed or observed to simulated.
    #
    #     period:   The period to use (i.e. calibration/validation) as a list of dates:
    #               ["YYY-MM-DD", "YYY-MM-DD"].
    #               Leave blank if you want to use the whole thing.
    #               Leave as single item in list if you want to use until the end of the data.
    #     RETURNS:  The NSE value as an array.
    #     """

    # --- Resize them to match
    flows = recorded_discharge.merge(simulated_discharge, left_index=True, right_index=True)
    # ^^ Merge removes the dates that don't coincide. Beware missing record data!

    # Select the period for analysis (if given):
    if period is not None:
        if len(period) == 1:
            flows = flows[flows.index >= period[0]]
        if len(period) == 2:
            flows = flows[(flows.index >= period[0]) & (flows.index <= period[1])]

    # Calculate the objective function:
    # rec, sim = flows.columns
    flows.columns = ['rec', 'sim']
    performance_df = {
        "NSE": np.round(he.evaluator(obj_fn=he.nse, simulations=flows['sim'], evaluation=flows['rec']), 2),
        "RMSE": np.round(he.evaluator(obj_fn=he.rmse, simulations=flows['sim'], evaluation=flows['rec']), 2),
        "KGE": np.round(he.evaluator(obj_fn=he.kge, simulations=flows['sim'], evaluation=flows['rec'])[0], 2),
        "KGE_r": np.round(he.evaluator(obj_fn=he.kge, simulations=flows['sim'], evaluation=flows['rec'])[1], 2),
        "KGE_a": np.round(he.evaluator(obj_fn=he.kge, simulations=flows['sim'], evaluation=flows['rec'])[2], 2),
        "KGE_B": np.round(he.evaluator(obj_fn=he.kge, simulations=flows['sim'], evaluation=flows['rec'])[3], 2),
        "PBias": np.round(he.evaluator(obj_fn=he.pbias, simulations=flows['sim'], evaluation=flows['rec']), 2),
        # 'Pearsonsr': pearsonr(flows['rec'], flows['sim'])  # PSC uses different function so columns may be ok reversed.
        # "Flows": flows
    }

    if return_flows:
        performance_df["Flows"] = round(flows, 2)

    return performance_df


# --- EDIT INPUT AND LIBRARY FILES ---
def copy_library_inputs(library_filepath, new_folder):
    # Set a list of the names of the required files in the library file:
    required_files = ["<DEMMeanFileName>", "<DEMminFileName>", "<MaskFileName>", "<VegMap>", "<SoilMap>", "<LakeMap>",
                      "<PrecipMap>", "<PeMap>", "<PrecipitationTimeSeriesData>", "<EvaporationTimeSeriesData>",
                      "<MaxTempTimeSeriesData>"]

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
    shutil.copyfile(library_filepath, os.path.join(new_folder, library_filepath.split("/")[-1]))

    # Run through the files from the library file and copy them across to the new folder:
    for file in library_lines:
        file_name = file.split(">")[1].split("<")[0]
        shutil.copyfile(os.path.join(old_folder, file_name), os.path.join(new_folder, file_name))


def edit_xml_variable(filepath, variable, value):
    # Read file in read mode 'r'
    with open(filepath, 'r') as file:
        lines = file.readlines()

    # Run through the contents and overwrite the relevant line with the new content, else write the existing line:
    with open(filepath, 'w') as file:
        for line in lines:
            if line.startswith(f"<{variable}>"):
                file.writelines(f"<{variable}>{value}</{variable}>\n")
            else:
                file.writelines(line)


def set_library_date(library_path, date, start):
    # date: str - "dd/mm/yyyy"
    # start: True or False depending on whether you want to edit the start or the end date
    date = SwapDateFormat(date, year_first = False, sep_character='/')
    values = date.split("/")
    prefix = "Start" if start else "End"
    edit_xml_variable(filepath=library_path, variable=prefix + "Day", value=values[0])
    edit_xml_variable(filepath=library_path, variable=prefix + "Month", value=values[1])
    edit_xml_variable(filepath=library_path, variable=prefix + "Year", value=values[2])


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


def edit_VSD(filepath):
    # Append the following lines to the VSD file:
    # Not sure that this is used anywhere...
    with open(filepath, 'a') as file:
        file.writelines(":VS17 - grid of types of head boundary conditions\n")
        file.writelines("      6 00000\n")
        file.writelines("      5 07000\n")
        file.writelines("      4 07770\n")
        file.writelines("      3 00770\n")
        file.writelines("      2 00070\n")
        file.writelines("      1 00000\n")
        file.writelines(":VS18 - grid categories of head boundary conditions\n")
        file.writelines("      6 00000\n")
        file.writelines("      5 01000\n")
        file.writelines("      4 01110\n")
        file.writelines("      3 00110\n")
        file.writelines("      2 00010\n")
        file.writelines("      1 00000\n")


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
    edit_RunData_line(rundata_filepath, 51, 'Reservoir-outlet', ' ')  # You need to add this, but it is empty.
    edit_RunData_line(rundata_filepath, 52, 'Water Table points', os.path.basename(groundwater_points_filepath))
    #
    # edit_RunData_line(rundata_filepath=rundata_filepath, element_number=51,
    #                   entry=' ', element_text='Reservoir-outlet')
    # edit_RunData_line(rundata_filepath=rundata_filepath, element_number=52,
    #                   entry=os.path.basename(groundwater_points_filepath), element_text='Water Table points')


# --- SET UP A BASEFLOW BOUNDARY FOR SHETRAN ---

def SwapDateFormat_list(dates: list):
    """
    dates: a list of dates to be converted into yyyy/mm/dd format
    Essentially the only difference between this and SwapDateFormat is that this is on a list...
    """

    return [SwapDateFormat(date, True, '/') for date in dates]


def bfb_scrape_catchment_grid(vsd_filepath):
    catchment_grid = []
    scrape_line = False
    with open(vsd_filepath, 'r') as vsd:
        lines = vsd.readlines()
    for line in lines:
        if line.startswith(':VS08c'):  # (":FR34"):
            scrape_line = True
            continue
        if line.startswith(':VS10'):  # ":FR35"):
            scrape_line = False
        if scrape_line:
            catchment_grid.append(line)
    return catchment_grid

def bfb_create_baseflow_grid(soil_types:list, vsd_filepath, active_cell_value):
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

    # Get start and end lines of the :VS08a section
    start_idx = next(i for i, line in enumerate(lines) if line.strip().startswith(':VS08a'))
    end_idx = next(i for i, line in enumerate(lines) if line.strip().startswith(':VS08c'))
    data_lines = lines[start_idx-1 + 2:end_idx]
    # print(data_lines)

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
    active cell value should be a 6 or a 1 for :VS17 and :VS18 respectively
    """
    modified_lines = []

    for line in grid_lines:
        # Separate the row number and the grid data
        row_number = line[:7]  # includes spaces to preserve alignment
        grid_data = line[7:].strip()

        # Replace each character in the grid data
        new_grid_data = ""
        for char in grid_data:
            if char.isdigit():
                if int(char) in matching_categories:
                    new_grid_data += active_cell_value
                else:
                    new_grid_data += "0"
            else:
                new_grid_data += char  # keep any non-digit characters unchanged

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
    if len(times) != len(values):
        print("ERROR, times and values must be lists of the same length. Times should be in format 'yyyy/mm/dd'")

    # Ensure the dates are in the right format:
    times = SwapDateFormat_list(times)

    # Write the header:
    with open(bfb_filepath, 'w') as bfb:
        bfb.writelines(f"Bottom flow boundary: {len(times)}, m3s\n")
        # Write the flows:
        for entry in range(len(times)):
            string = times[entry].replace('/', '\t')
            bfb.writelines(f"{string}\t0\t0\t{values[entry]}\n")


def edit_RunData_line(rundata_filepath, element_number, description, filename):
    # Read the file contents
    with open(rundata_filepath, 'r') as file:
        lines = file.readlines()

    # Handle and store the header/title line
    header = lines[0].rstrip('\n')
    lines = lines[1:]

    # Create a list of tuples for easier manipulation (element_number, description, filename)
    entries = []
    i = 0
    while i < len(lines):
        if ":" in lines[i]:
            try:
                num = int(lines[i].split(":")[0])
                desc = lines[i].strip()
                fname = lines[i+1].strip()
                entries.append((num, desc, fname))
                i += 2
            except (ValueError, IndexError):
                i += 1  # Skip malformed block
        else:
            i += 1

    # Replace or insert the new element
    found = False
    for idx, (num, _, _) in enumerate(entries):
        if num == element_number:
            entries[idx] = (element_number, f"{element_number}: {description}", filename)
            found = True
            break

    if not found:
        entries.append((element_number, f"{element_number}: {description}", filename))
        entries.sort(key=lambda x: x[0])  # Keep entries ordered by element number

    # Write back to file
    with open(rundata_filepath, 'w') as file:
        file.write(header + '\n')  # Write the preserved header
        for _, desc, fname in entries:
            file.write(desc + '\n')
            file.write(fname + '\n')


def bfb_add_SHETRAN_baseflow_boundary(vsdfilepath, bfbfilepath, bfb_times, bfb_values, rundatafilepath, baseflow_soils):
    bfb_add_VS11_flowboundary(vsd_filepath=vsdfilepath)
    grid1s = bfb_create_baseflow_grid(baseflow_soils, vsdfilepath, '1'),  # bfb_scrape_catchment_grid(vsd_filepath=vsdfilepath)
    grid6s = bfb_create_baseflow_grid(baseflow_soils, vsdfilepath, '6')
    bfb_append_vs_frames(vsd_filepath=vsdfilepath, grid_1s=grid1s, grid_6s=grid6s)
    bfb_create_input_bfb(bfb_filepath=bfbfilepath, times=bfb_times, values=bfb_values)
    edit_RunData_line(rundata_filepath=rundatafilepath, element_number=35,
                      description='column base flow boundary condition (BFB)',
                      filename=os.path.split(bfbfilepath)[-1])


def mmPERday_to_cumecs(value):
    return value / 100 / 24 / 60 / 60


# --- RUN SHETRAN ---
def run_SHETRAN_skip_pause(exe_filepath, rundata_filepath, print_timestep=True, force_continue=False):
    """
    Add params...
    """
    if not force_continue:
        subprocess.call([exe_filepath, '-f ', rundata_filepath])
        return True
    else:
        successful_simulation = True
        # Run the exe, passing outputs and errors to process so that they can be monitored
        with Popen([exe_filepath, '-f ', rundata_filepath], stdout=PIPE, stderr=STDOUT,
                   text=True) as process:  # stdin=PIPE
            while successful_simulation:
                out = process.stdout.readline().lstrip()  # .decode('utf-8')

                # If user wants the timestep to be printed, print the output:
                if print_timestep:
                    print(out)

                # Catch SHETRAN Pauses and skip to the next simulation:
                if out.startswith("Fortran Pause"):
                    print('\n"FORTRAN PAUSE" detected. Exiting simulation.', flush=True, end="\n")
                    successful_simulation = False
                    process.kill()
                    break  # process.terminate() # process.communicate('\n') # process.****()

                # Catch Fortran Errors and skip to the next simulation:
                if out.startswith("forrtl"):  # or out.startswith('forrtl')
                    print(f'\n Error detected. Exiting simulation. Error: \n {out}', flush=True, end="\n")
                    successful_simulation = False
                    process.kill()
                    break

                # Once finished, move on to the analysis:
                if out.startswith('Normal completion'):
                    break
        return successful_simulation


def simple_run_simulation(software_path, library_path):
    """
    This function will run the SHETRAN prepare and then run the simulation.
    """
    subprocess.call([software_path + "shetran-prepare-snow.exe", library_path])

    run_path = os.path.join(os.path.split(library_path)[0],
                            get_rundata_name_from_LibraryFile(library_path))
    os.chdir(software_path)
    run_SHETRAN_skip_pause(exe_filepath='shetran.exe', rundata_filepath=run_path,
                           print_timestep=False, force_continue=True)


# --- OPTIMISATION SPECIFIC FUNCTIONS ---
def read_multiple_tables_from_csv(file_path, table_start_indicator='>'):
    with open(file_path, 'r') as file:
        lines = file.readlines()

    # When reading in files, it seems to always trip over the first character, so let's skip the first line as a title.
    lines = lines[1:]

    tables = []
    table_names = []
    table_data = []
    headers = None

    for line in lines:
        # Check if the line starts with the table indicator
        if line.startswith(table_start_indicator):
            # If we have collected data for a previous table, save it
            if table_data:
                df = pd.DataFrame(table_data, columns=headers)
                tables.append(df)
                table_data = []

            # Extract headers and remove the indicator
            headers = line.replace(table_start_indicator, '').strip().split(',')
            # Extract the table name (first column name of the headers)
            table_names.append(headers[0].lower())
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

    return tables, table_names, lines


def set_trial_parameters(name, lower, upper, original_value, trial, method_step=None, method_log=False):
    lower = convert_to_float(lower)
    upper = convert_to_float(upper)

    # If the inputs are still strings, then they are text, and not optimised, so return as is:
    if type(upper) == str:
        param = upper
    # Else find a suitable value:
    elif (abs(upper) == 9999) or (abs(lower) == 9999):
        param = original_value
    # Or if they are the same, then just return the upper value:
    elif upper == lower:
        param = upper
    else:
        param = round(trial.suggest_float(name, lower, upper, step=method_step, log=method_log), 4)

    return str(param)


def find_table_from_list(table_list, table_names, table_identifier):
    for x in range(len(table_names)):
        if table_identifier.lower() in table_names[x]:
            table = table_list[x]
    return table


def build_parameter_optimisation_file(library_file_path):
    library_file_text = read_library_file(library_file_path)

    output_path = library_file_path.split('Lib')[0] + 'Optimise_Parameters.csv'

    # Extract the important bits and write to a csv:
    with open(output_path, "w") as file:
        file.write('Optimisation Parameter File\n')
        file.write(
            '>CALIBRATION DATA,Path,File Name,Calibration Element Number,Calibration_Start_Date,Calibration_End_Date,Validation_Start_Date,Validation_End_Date\n')
        file.write('Flow Data,./,,,,,,0\n')
        file.write('Level Data,./,,,,,,\n')

        # Soils
        file.write(
            '>SOIL OPTIMISATION ---,Upper or Lower Bound,Soil Number,Soil Type,Saturated Water Content,Residual Water Content,Saturated Conductivity (m/day),vanGenuchten- alpha (cm-1),vanGenuchten-n,Notes\n')
        soils = [line for line in library_file_text if line.startswith(f'<SoilProperty>')]
        for soil in soils:
            soil_parts = re.sub(r'SoilProperty|[<>/\n ]', '', soil).split(',')
            if 'Soil' in soil_parts[0]:
                continue
            else:
                file.write(
                    f"<SoilProperty>,Upper,{soil_parts[0]},{soil_parts[1]},{soil_parts[2]},{soil_parts[3]},{soil_parts[4]},{soil_parts[5]},{soil_parts[6]},-\n")
                file.write(
                    f"<SoilProperty>,Lower,{soil_parts[0]},{soil_parts[1]},{soil_parts[2]},{soil_parts[3]},{soil_parts[4]},{soil_parts[5]},{soil_parts[6]},-\n")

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
        file.write('Base Flow Boundary,Upper,-9999,-,-\n')
        file.write('Base Flow Boundary,Lower,-9999,-,-\n')
        file.write('Soil Numbers to Optimise,-,-,-,-\n')

        # Objective Functions:
        file.write('>OBJECTIVE FUNCTIONS,Use,Direction (maximize/minimize)\n')
        file.write('Flow_NSE,True,maximize\n')
        file.write('Flow_KGE,False,maximize\n')
        file.write('Level_RMSE,False,minimize\n')
        file.write('Level_Pearsons_Coefficient,False,maximize\n')
        file.write('Level_KGE,False,maximize\n')


def build_optimisation_report(completed_trials, multiobjective=False):
    # Get a list of the parameters used in the trials:
    parameters_optimised = []
    for t in completed_trials:
        parameters_optimised.extend(t.params.keys())
    parameters_optimised = sorted(list(set(parameters_optimised)))

    # Build and fill an empty dataframe to hold the information:
    report = pd.DataFrame(columns=['Iteration'] + parameters_optimised + ['Performance'])
    for iteration in range(len(completed_trials)):
        report.loc[iteration, 'Iteration'] = completed_trials[iteration].number  # ID
        report.loc[iteration, 'Performance'] = completed_trials[iteration].values if multiobjective else \
            completed_trials[iteration].value  # Performance
        for k, v in completed_trials[iteration].params.items():  # Parameter values
            report.loc[iteration, k] = round(v, 4)

    return report


def print_best_parameters(best_trial):
    print('Best trial:')
    print('Value: ', best_trial.value)
    print('Params: ')
    for key, value in best_trial.params.items():
        print(f'    {key}: {value}')


def set_step_and_log(lo_float, up_float):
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
        if lo_float == 0:
            # e.g. 0-1, 0-50
            m_step = round(up_float / 20, 4)
            m_log = False
        elif (up_float / lo_float >= 100) and (lo_float <= 1):
            # e.g 0.01-1 or 0.1-10
            m_step = None
            m_log = True
        else:
            # e.g. 5-25, 0.1-1
            m_step = round((up_float - lo_float) / 20, 4)
            m_log = False

    return m_step, m_log

# def objective_SHETRAN_CSVoptimiser(trial: optuna.Trial,
#                                    Uncalibrated_Simulation_Folder, Uncalibrated_LibraryFile_Name, simulation_name,
#                                    optimisation_parameter_path, Optimisation_Tracker_path,
#                                    Optimisation_output_folder, software,
#                                    run_as_test=False, blade=False, optimise_level=False, optimise_flow=True):
#
#     # ---  LOAD IN THE OPTIMISATION CSV ---
#     tables, table_names, _ = read_multiple_tables_from_csv(optimisation_parameter_path)
#
#     # --- LOAD IN THE RECORDED RIVER FLOW DATA ---
#     data_params = find_table_from_list(tables, table_names, 'Data')
#
#     flow_file_path = data_params.loc[data_params.iloc[:, 0] == 'Flow Data', 'Path'].values[0]
#     flow_file_name = data_params.loc[data_params.iloc[:, 0] == 'Flow Data', 'File Name'].values[0]
#     flow_file_path = flow_file_path if len(flow_file_path) > 2 else Uncalibrated_Simulation_Folder
#     target_flow = load_recorded_flow(os.path.join(flow_file_path, flow_file_name))
#
#     # --- LOAD IN THE RECORDED GROUNDWATER LEVEL DATA ---
#     level_file_name = data_params.loc[data_params.iloc[:, 0] == 'Level Data', 'File Name'].values[0]
#     if len(level_file_name) > 0:
#         level_file_path = data_params.loc[data_params.iloc[:, 0] == 'Level Data', 'Path'].values[0]
#         level_file_path = level_file_path if len(level_file_path) > 2 else Uncalibrated_Simulation_Folder
#         target_level = load_recorded_level(os.path.join(level_file_path, level_file_name))
#
#     # --- LOAD IN THE BASEFLOW DATA TABLE ---
#     baseflow_table = find_table_from_list(tables, table_names, 'Base')
#     baseflow_soils = baseflow_table.loc[baseflow_table.iloc[:, 0] == 'Soil Numbers to Optimise', 'Soil Numbers to Optimise'].values[0]
#
#     # --- LOAD IN THE OBJECTIVE FUNCTION TABLE ---
#     objective_params = find_table_from_list(tables, table_names, 'OBJECTIVE')
#
#     # --- SET UP THE TRIAL SIMULATION ---
#
#     # If running on the Blade, set the optimiser to run in parallel:
#     if blade:
#
#         # We need separate simulation folders for each iteration, so name the folder with a random number:
#         random_ID = trial.number  # str(random.randint(0, 100000))
#
#         # Create a new folder to run the simulation in:
#         simulation_folder = f"{Uncalibrated_Simulation_Folder}sim_{random_ID}/"
#         os.makedirs(simulation_folder)
#
#         # Set the simulation counter to the random ID number so that we can still track the simulation:
#         counter = random_ID
#
#         # Copy the library file and its linked inputs to the new folder:
#         copy_library_inputs(library_filepath=Uncalibrated_Simulation_Folder + Uncalibrated_LibraryFile_Name,
#                             new_folder=simulation_folder)
#
#     # If we are not running in parallel on a Blade then run simulations in the input folder with sequential IDs:
#     else:
#         # Set the simulation folder to be the same as the folder containing the input model files:
#         simulation_folder = Uncalibrated_Simulation_Folder
#
#         # Open the optimisation tracker get the previous counter and +1 to this to get the new counter:
#         # with open(Optimisation_Tracker_path, 'r') as c:
#         #     lines = c.readlines()
#         #     last_line = lines[-1].strip()
#         # counter = last_line.split(",")[0]
#         # counter = 0 if counter == 'Run' else int(counter) + 1
#         counter = trial.number
#
#     # Read in the original library file text:
#     library_file_text = read_library_file(os.path.join(Uncalibrated_Simulation_Folder, Uncalibrated_LibraryFile_Name))
#
#     # Create a library file that will be used in this run of the optimisation:
#     temporary_LibraryFile_name = Uncalibrated_LibraryFile_Name.split(".")[0] + "_opt_" + str(counter) + ".xml"
#     new_library_file = os.path.join(simulation_folder, temporary_LibraryFile_name)
#     shutil.copy2(os.path.join(Uncalibrated_Simulation_Folder, Uncalibrated_LibraryFile_Name), new_library_file)
#
#     # Shorten the simulation to increase the speed of the optimisation:
#     set_library_date(library_path=new_library_file, date="01/01/2000", start=False)
#
#     # --- SAMPLE NEW SOIL& VEGETATION PARAMETERS ---
#     # Create a dictionary with strings that can be used for subsetting the CSV tables and library file:
#     parameter_details = {
#         # parameter string that is common in CSV table names: [XML/csv parameter ID name, XML group name]
#         'Soil': ['Soil Number', 'SoilProperty'],
#         'Veg': ['Veg Type #', 'VegetationDetail']
#     }
#
#     # Loop through the parameter groups (soils/vegetation) and change the parameters accordingly
#     for parameter_key, details in parameter_details.items():
#
#         # If calibrating for groundwater, only edit the relevant parameters:
#         if optimise_level & (parameter_key == 'Veg'):
#             continue
#
#         # Extract the parameter details for the current group:
#         parameter_table = find_table_from_list(tables, table_names, parameter_key)
#         # Get the name of the ID column:
#         param_ID_column = details[0]
#         # Get the name of the XML string that is used to identify the parameter (i.e. SoilProperty/VegetationDetail):
#         param_XMLname = details[1]
#         # Get the CSV column that holds the parameter's ID number (e.g. Veg/Soil Type numbers):
#         param_ID_col = parameter_table[param_ID_column]
#         # Get the CSV column that says whether it is an upper or lower bound:
#         param_bounds = parameter_table['Upper or Lower Bound']
#
#         # Iterate through the parameters in the CSV file that require changing (SoilProperties or VegetationDetails) :
#         for parameter_ID in param_ID_col.unique():
#
#             if optimise_level & (parameter_ID not in baseflow_soils):
#                 continue
#
#             # Get the original library file line:
#             library_text_line = [line for line in library_file_text if line.startswith(f'<{param_XMLname}>{parameter_ID},')][0]
#             # Extract the original parameter values:
#             library_text_values = re.sub(rf'{param_XMLname}|[<>/\n ]', '', library_text_line).split(',')
#             # Sometimes there is a ',' in the library file before <\VegetationDetail> that cause empty values, remove these:
#             library_text_values = [v for v in library_text_values if len(v) > 0]
#             # Set up a new empty line:
#             new_library_text_line = ''
#             # Run through the parameters and swap them for new values if appropriate:
#             for p in range(len(library_text_values)):
#                 # Get the parameter column number:
#                 param_col = p + 2
#
#                 # Get the parameter bounds and determine the best method for choosing value:
#                 p_lo = parameter_table[(param_ID_col == parameter_ID) & (param_bounds == 'Lower')].values[0, param_col]
#                 p_up = parameter_table[(param_ID_col == parameter_ID) & (param_bounds == 'Upper')].values[0, param_col]
#
#                 # Convert to floats
#                 lo_float = convert_to_float(p_lo)
#                 up_float = convert_to_float(p_up)
#                 # Only run the following if we are using numbers and not strings
#                 if type(lo_float) == str:  # (i.e. soil names)
#                     m_step = None
#                     m_log = False
#                 else:
#                     # Set the step to be used in the parameter selection:
#                     if lo_float == 0:
#                         # e.g. 0-10, 0-100
#                         m_step = round(up_float / 20, 4)
#                         m_log = False
#                     elif (up_float / lo_float >= 100) and (lo_float <= 1):
#                         # e.g 0.01-1 or 0.1-10
#                         m_step = None
#                         m_log = True
#                     else:
#                         # e.g. 5-25, 0.1-1
#                         m_step = round((up_float - lo_float) / 20, 4)
#                         m_log = False
#
#                 # Generate a new parameter (or keep the old one)
#                 parameter = set_trial_parameters(
#                     name=f"{parameter_table.columns[param_col].replace(' ', '_')}_{str(parameter_ID)}",
#                     lower=p_lo, upper=p_up, original_value=library_text_values[p],
#                     trial=trial, method_step=m_step, method_log=m_log)
#
#                 # Add the parameter to the new XML line we are building
#                 new_library_text_line = ','.join([new_library_text_line, parameter])
#
#             # Now that we have the parameter values, dd on the xml parameter group names:
#             new_library_text_line = f'<{param_XMLname}>{new_library_text_line}</{param_XMLname}>\n'
#             # Finally, remove unneeded decimals (so that the param_ID's match original):
#             new_library_text_line = new_library_text_line.replace('>,', '>').replace('.0,', ',')
#
#             # Swap the new line for the old line in the updated library file:
#             edit_xml_line(filepath=new_library_file, oldline=library_text_line, newline=new_library_text_line)
#
#     # --- RUN SHETRAN PREPARE.EXE AND EDIT SHETRAN INPUT FILES ---
#
#     # Set up the simulation by running SHETRAN prepare.exe:
#     subprocess.call([software + "shetran-prepare-snow.exe", new_library_file])
#
#     # Edit the visualisation remove unnecessary outputs:
#     vis_plan_filepath = f"{simulation_folder}input_{simulation_name}_visualisation_plan.txt"
#     for n in [6, 5, 4, 3, 1]:
#         visualisation_plan_remove_item(item_number=n, vis_file_in=vis_plan_filepath)
#     visualisation_plan_swap_line(old_line="GRID_OR_LIST_NO^7 : TIMES^8 : ENDITEM",
#                                  new_line="GRID_OR_LIST_NO^7 : TIMES^9 : ENDITEM",
#                                  file_in=vis_plan_filepath)
#     visualisation_plan_swap_line(
#         old_line="NUMBER^1 : NAME^ph_depth : BASIS^grid_as_grid : SCOPE^squares :  EXTRA_DIMENSIONS^none",
#         new_line="NUMBER^1 : NAME^ph_depth : BASIS^grid_as_list : SCOPE^squares :  EXTRA_DIMENSIONS^none",
#         file_in=vis_plan_filepath)
#
#
#     # --- ADD BASEFLOW BOUNDARY ---
#     if optimise_level:
#         # Create a baseflow parameter:
#         base_flow_parameter = set_trial_parameters(
#             name="base_flow_boundary",  # mm/day, converted later to cumecs)
#             lower=baseflow_table[baseflow_table['Upper or Lower Bound'] == 'Lower']['Flow (mm/day)'].values[0],
#             upper=baseflow_table[baseflow_table['Upper or Lower Bound'] == 'Upper']['Flow (mm/day)'].values[0],
#             original_value='0',
#             trial=trial)
#
#         # Add the baseflow parameter to the simulation:
#         if base_flow_parameter != '0':
#             bfb_add_SHETRAN_baseflow_boundary(vsdfilepath=f"{simulation_folder}input_{simulation_name}_vsd.txt",
#                                               frdfilepath=f"{simulation_folder}input_{simulation_name}_frd.txt",
#                                               bfbfilepath=f"{simulation_folder}input_{simulation_name}_bfb.txt",
#                                               rundatafilepath=f"{simulation_folder}rundata_{simulation_name}.txt",
#                                               bfb_times=["1980/01/01", "2080/12/30"],  # Set flow period if desired.
#                                               bfb_values=[mmPERday_to_cumecs(float(base_flow_parameter)),
#                                                           mmPERday_to_cumecs(float(base_flow_parameter))])
#
#     #  --- RUN SHETRAN SIMULATION ---
#
#     if run_as_test:
#         NSE = -100
#         RMSE = 100
#         PSC = -100
#
#         # obj = random.randint(3, 9)
#         # # Save Statistics:
#         # with open(Optimisation_Tracker_path, 'a') as file:
#         #     file.write(f"{counter},{obj}\n")
#         # return obj
#
#     else:
#         os.chdir(software)  # For some reason SHETRAN often needs to be run from the software path!
#         successful_simulation = run_SHETRAN_skip_pause(
#             exe_filepath='shetran.exe',
#             rundata_filepath=f"{simulation_folder}rundata_{simulation_name}.txt",
#             print_timestep=False, force_continue=True)
#
#         # --- GENERATE OBJECTIVE FUNCTION VALUES ---
#         if successful_simulation:
#
#             NSE, RMSE, PSC = '-', '-', '-'
#
#             # --- RIVER FLOW
#             if optimise_flow:
#                 # Load in the simulated river flow and calculate statistics:
#                 sim_flow = load_shetran_regular_discharge(
#                     f"{simulation_folder}output_{simulation_name}_discharge_sim_regulartimestep.txt", st="01/01/1980")
#                 p = obj_functions(recorded_discharge=target_flow, simulated_discharge=sim_flow,
#                                   period=["1990-01-01", "2000-01-01"])
#                 NSE = p['NSE'][0]
#                 # KGE = p["KGE"][0]
#
#             # --- GROUNDWATER LEVEL
#             if optimise_level:
#                 # Load in the simulated groundwater level:
#                 if len(level_file_name) > 0:
#                     gwl = load_shetran_h5(
#                         h5_path=f'{simulation_folder}output_{simulation_name}_shegraph.h5',
#                         element_number=int(data_params.loc[data_params.iloc[:, 0] == 'Level Data', 'Calibration Element Number'].values[0]),
#                         h5_variable='  1 ph_depth', start_date="01/01/1980")
#
#                     # Change the index to date time so that we can subset more easily prior to the obj_functions:
#                     gwl.index = pd.to_datetime(gwl.index)
#                     target_level.index = pd.to_datetime(target_level.index)
#
#                     # Calculate the RMSE using the raw timeseries data:
#                     d1 = "1990-01-01"
#                     d2 = "2000-01-01"
#
#                     # Method 1 - raw datasets
#                     Level_obj = obj_functions(recorded_discharge=target_level, simulated_discharge=gwl,
#                                               period=[d1, d2], return_flows=True)
#
#                     # # Method 2 - normalised against themselves:
#                     # Level_obj = obj_functions(recorded_discharge=min_max_normalise_levels(target_level.loc[d1:d2]),
#                     #                     simulated_discharge=min_max_normalise_levels(gwl.loc[d1:d2]),
#                     #                     period=[d1, d2], return_flows=True)
#
#                     # # Method 3 - normalised against the target flow:
#                     # Level_obj = obj_functions(
#                     #     recorded_discharge=min_max_normalise_levels(target_level.loc[d1:d2]),
#                     #     simulated_discharge=min_max_normalise_levels_on_other(gwl.loc[d1:d2], target_level.loc[d1:d2]),
#                     #     period=[d1, d2], return_flows=True)
#
#                     RMSE = Level_obj["RMSE"][0]
#                     PSC = Level_obj['Pearsonsr'][0]
#
#                     Level_obj['Flows'].to_csv(f'{Optimisation_output_folder}{simulation_name}_GWL_{str(counter)}.csv')
#
#         else:
#             NSE = -100
#             RMSE = 100
#             PSC = -100
#
#         obj_out = f'{NSE},{RMSE},{PSC}'
#
#         # --- TIDY UP ---
#
#         # Save Library File and Discharge Files:
#         shutil.copy2(new_library_file, os.path.join(Optimisation_output_folder, temporary_LibraryFile_name))
#         shutil.copy2(f"{simulation_folder}output_{simulation_name}_discharge_sim_regulartimestep.txt",
#                      os.path.join(Optimisation_output_folder,
#                                   f'output_{simulation_name}_discharge_sim_regulartimestep_No{counter}.txt'))
#
#         # Save Statistics:
#         with open(Optimisation_Tracker_path, 'a') as file:
#             file.write(f"{counter},{obj_out}\n")
#
#         # Print statistics to console:
#         print(f"{counter},{obj_out},{trial.number}")
#
#         # Remove the simulation folder if running in parallel
#         if blade:
#             shutil.rmtree(simulation_folder)
#
#     # Return objective function to optimise:
#     if optimise_level & optimise_flow:
#         return NSE  #, RMSE, PSC
#     elif optimise_level:
#         return RMSE  # , PSC
#     elif optimise_flow:
#         return NSE
#     else:
#         return 'ERROR, no parameters to optimise. Set optimise_level or optimise_flow to True.'
