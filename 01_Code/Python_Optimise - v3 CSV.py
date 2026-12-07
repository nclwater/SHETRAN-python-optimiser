"""
--- Python Optimise Groundwater ---
--- Ben Smith ---------------------
--- 24/07/2024 --------------------

--- Notes ---
This is set up to work on Blades 2, 3, and 4. Copy your model folder to the root (on blade C drive).
conda activate C:\ProgramData\Water_Blade_Programs\BenSmith\SHETRAN_Optimise
S:
cd "02 - Python Optimiser\01_Code"
python "Python_Optimise - v3 CSV.py"

There is a yml file there and in the 01_Code folder that can be used for recreating the env elsewhere:
    1. Navigate to your Water Blades folder and paste in the yml file.
    2. conda env create --prefix C:\ProgramData\Water_Blade_Programs\BenSmith\SHETRAN_Optimise --file SHETRAN_Optimise_env_export.yml

Bare in mind that this only calibrates the models based on the calibration period, the validation data is only returned
 for the user.



TODO --- Fixes ---

TODO --- Planned Development Steps ---
    - Perfect the groundwater calibration
    - Do a multi objective surface water calibration using NSE and LogNSE (or KGE).
        > This is to ensure all flow periods are modelled well and that the 'best' simulation is more easily identified.
    - Build in the option to calibrate against multiple boreholes.
    - Check the KGE level calibration is working or whether you need to use RMSE to get the approximate level correct.
    - See whether it works well on the 3D geology and superficial deposits, then ask for new BGS data.
    - Fix the issue with Pearson's R - add it back in and test - think it is problem with NAs.

TODO --- Simulations ---
    - Analyse the results from 1001 to improve optimisation.
    - Simple Soils - Chalky Bastads:
        Optimise everything - big runs.
        > (1) 39101 small, at top of groundwater catchment.
        > (2) 39037 larger, nearby, at top of groundwater catchment. Test parameters from 39101
        > (?) 42026 small, low down groundwater catchment - other side of London.
        > (?) 39065 small, at top of further to the east.
    - Simple Soils Moderate Permeability:
        > (4) 25003 (Small, Northern, Moderate Permeability)
        > (5) 23006 (Nearby, bigger)
        > (?) 24003 (Nearby, bigger)
        > (?) 23007 (Nearby, bigger)
    - Consider
        > Can you autocalibrate using different GW gauges in the same catchment and see whether some gauges are more
          effective than others (i.e. near a river works well because its more sensitive (perhaps).


TODO --- Improvements ---
    - Consider using river baseflow as calibration data to get the GW correct.
    - Make the first simulation be the original.
    - Build in a check that there is recorded data in the calibration period.
    - Consider changing initial starting water depth.
    - Consider making a targeted optimiser where the mass balance affects the A/P or the baseflow boundary.
    - Make multi-objective optimisation: https://stackoverflow.com/questions/69071684/how-to-optimize-for-multiple-metrics-in-optuna
    - Improve visualisation after optimisation: https://www.kaggle.com/code/bextuychiev/no-bs-guide-to-hyperparameter-tuning-with-optuna
    - Find out whether you can output the study object for further investigation / future improvements.
    - Set it so that calibration and validation periods can be taken from the CSV.
    - Make a column name checker.
    - Consider adapting to enable deeper geology, but maybe this is separate step.
    - Can you do some cluster analysis on the results?
    - Consider changing KGE to its components and a multi objective optimisation.
    - Consider some kind of use of parameter sensitivity and performance to establish which is the dominant parameter to calibrate and trust/use.
    - Consider adding default calibration parameters from Younger or similar.
    - Change the delay_simulation_start application so that it is applied once at the start of the optimisation.
    - If the Groundwater Level is stationary then its objective functions will not be returned.
    - Split the Calibration data into flow section and GW section.
    - Should you base the 'best' run on the flow quantiles or something other than just the objective functions?
    - Consider whether you can botch the water contents (i.e. does their absolute value matter or just relative?)
    - Move a lot of the content at the start of this script into the main function so that the tables can be passed to the function, rather than used initially and then assumed later on.
    - Move the blade / software bits that are specific to the Ncl setup to outside of the function so that others can use this more easily.
    - Make sure it is clear to the user how the parameter space will be sampled.
        E.g. 0.0001-100 should be 0.0001, 0.001, 0.01, 0.1, 1, 10, 100 not, 1, 20, 40, 60, 80, 100.

"""

# --- IMPORT PACKAGES ---
# Import optimisation specific functions:
from Python_Optimise_Functions import *

import os
import re
import optuna  # https://optuna.readthedocs.io/en/stable/installation.html
from functools import partial

# ----------------------------------------------------
# --- SECTION FOR USER EDITS -------------------------
# ----------------------------------------------------

# root = 'S:/02 - Python Optimiser/02_Simulations/PhD Simulations/'
root = 'C:/Ben Smith/'

# Set to True if you want to troubleshoot or test parameter changes without running SHETRAN:
TROUBLESHOOTING_run_as_test = False
TROUBLESHOOTING_keep_simulation = False
TROUBLESHOOTING_print_timestep = False

# Set the number of processes to use (only applies if running on the blades (it will be 1 local PCs):
Blade_Cores = 27

# Set the number of trials (i.e. simulations to run):
number_of_trials = 1000

# Set a path to the folder containing the simulation to be optimised (also where the optimised simulation will be saved)
Uncalibrated_Simulation_Folder = os.path.join(root, '02 - 42027 APM pycal - SW (with GW output)')
# Uncalibrated_Simulation_Folder = root + 'SHETRAN_GB_PyCal_GW - 43018/'

# Path to build optimised simulation:
simulation_name = '42027'  # "33029"

# If you would like to crop the simulation, set the simulation start date as different to the existing one (include spinup):
Optimisation_simulation_start_date = '1998-01-01'  # 'yyyy-mm-dd' or None  '1980-01-01'


# ----------------------------------------------------
# --- END User Edits ---------------------------------
# ----------------------------------------------------

# Set Library File Name:
Uncalibrated_LibraryFile_Name = f'{simulation_name}_LibraryFile.xml'

# Set the file path to the CSV containing the optimisation parameters:
optimisation_parameter_path = os.path.join(Uncalibrated_Simulation_Folder, f'{simulation_name}_Optimise_Parameters.csv')

# Get the location of the SHETRAN executables. This depends on whether you're running on your laptop or Blade:
blade = True if 'CEG-B0' in os.environ['COMPUTERNAME'] else False
# software = 'C:/ProgramData/Water_Blade_Programs/BenSmith/SHETRAN_snow_4.5.2/' if blade else "O:/03_SHETRAN_snow_4.5.2/"
software = 'C:/ProgramData/Water_Blade_Programs/BenSmith/SHETRAN_snow_4.5.2/' if blade else "C:/BenSmith/Shetran-Model_EasySetup-Snow/"

# Set a path for a folder to hold the optimisation outputs:
Optimisation_output_folder = os.path.join(Uncalibrated_Simulation_Folder, 'Optimisation_Outputs')

# Set the path for a file for tracking optimisation outputs:
Optimisation_Tracker_path = os.path.join(Optimisation_output_folder, "Optimisation_Tracker.txt")

# ---  LOAD IN THE OPTIMISATION CSV ---
tables, _ = read_multiple_tables_from_csv(optimisation_parameter_path)

# --- LOAD IN THE RECORDED RIVER FLOW DATA ---
data_params = find_table_from_list(tables, 'Data')

flow_file_path = data_params.loc[data_params.iloc[:, 0] == 'Flow Data', 'Path'].values[0]
flow_file_name = data_params.loc[data_params.iloc[:, 0] == 'Flow Data', 'File Name'].values[0]
flow_file_path = flow_file_path if len(flow_file_path) > 2 else Uncalibrated_Simulation_Folder
target_flow = sf.load_discharge(os.path.join(flow_file_path, flow_file_name))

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
    target_level = sf.load_recorded_groundwater_level(os.path.join(level_file_path, level_file_name))

    # If the recorded groundwater data is a level (above datnum), convert it to a depth using the value from csv:
    if float(GW_datum_adjuster) != 0:
        target_level.Level = float(GW_datum_adjuster) - target_level.Level

    # Load in the calibration/validation dates:
    Date_Level_Cal_Start = data_params.loc[data_params.iloc[:, 0] == 'Level Data', 'Calibration_Start_Date'].values[0]
    Date_Level_Cal_End = data_params.loc[data_params.iloc[:, 0] == 'Level Data', 'Calibration_End_Date'].values[0]
else:
    Date_Level_Cal_Start = ''
    Date_Level_Cal_End = ''

# --- LOAD IN THE BASEFLOW DATA TABLE ---
baseflow_table = find_table_from_list(tables, 'Base')
baseflow_soils = baseflow_table.loc[baseflow_table.iloc[:, 0] == 'Soil Numbers to Optimise', 'Soil_Numbers'].values[0]
baseflow_soils = baseflow_soils.split(';')

# --- LOAD IN THE OBJECTIVE FUNCTION TABLE ---
objective_params = find_table_from_list(tables, 'OBJECTIVE')
obj_function_names, obj_function_direction = [], []
for i in range(len(objective_params.iloc[:, 0])):
    if 't' in objective_params.iloc[i, 1].lower():
        obj_function_names.append(objective_params.iloc[i, 0])
        obj_function_direction.append(objective_params.iloc[i, 2])


# --- CHECK DATES MAKE SENSE --- These will be used to crop the simulation (and specify calibration/validation periods)
# Get the earliest and latest dates - these will be used to crop the simulation around the optimisation period:
date_list = [d for d in [Date_Flow_Cal_Start, Date_Flow_Cal_End, Date_Flow_Val_Start,
             Date_Flow_Val_End, Date_Level_Cal_Start, Date_Level_Cal_End] if len(d) == 10]  # Only incl. if provided
min_date = min(date_list)
max_date = max(date_list)

if Optimisation_simulation_start_date is None:
    Optimisation_simulation_start_date = SwapDateFormat(
        sf.get_library_date(os.path.join(Uncalibrated_Simulation_Folder, Uncalibrated_LibraryFile_Name)),
        year_first=True, sep_character='-')
    if min_date < Optimisation_simulation_start_date:
        print('--- WARNING --- CALIBRATION PERIOD EARLIER THAN MODEL START DATE (Optimisation_simulation_start_date)')


def objective_SHETRAN_MultiObjecive(trial: optuna.Trial,
                                    Uncalibrated_Simulation_Folder, Uncalibrated_LibraryFile_Name, simulation_name,
                                    Optimisation_output_folder, Optimisation_Tracker_path,
                                    obj_function_results, software,
                                    print_timestep=False, run_as_test=False, blade=False,):  #, optimise_level=False, optimise_flow=True):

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
        copy_library_inputs(library_filepath=os.path.join(Uncalibrated_Simulation_Folder, Uncalibrated_LibraryFile_Name),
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
    edit_xml_variable(new_library_file, 'InitialConditions', '10')

    # Determine whether you are going to optimise level (obj functions or element no present) and/or flow:
    # edit_level = True if len(GW_element) > 0 else False
    optimise_level = True if len([True for y in [x.lower() for x in obj_function_names] if 'level' in y]) > 0 else False
    optimise_flow = True if len([True for y in [x.lower() for x in obj_function_names] if 'flow' in y]) > 0 else False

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
        parameter_table = find_table_from_list(tables, parameter_key)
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
            library_text_line = [line for line in library_file_text if line.startswith(f'<{param_XMLname}>{parameter_ID},')][0]
            # Extract the original parameter values:
            library_text_values = re.sub(rf'{param_XMLname}|[<>/\n ]', '', library_text_line).split(',')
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
                m_step, m_log = set_step_and_log(low_float, high_float)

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
    original_model_end = SwapDateFormat(sf.get_library_date(new_library_file, start=False), True, '-')
    # If running on the Blade, you can overwrite the duplicated met inputs and edit the model start time:
    if blade:
        # if Optimisation_simulation_start_date > format_bfb_dates([sf.get_library_date(new_library_file)])[0]:
        if to_date(Optimisation_simulation_start_date) > to_date(sf.get_library_date(new_library_file)):
            # print(f'Cropping model start to {Optimisation_simulation_start_date}')
            delay_simulation_start(new_library_file, Optimisation_simulation_start_date, buffer_days=0)
    # Change the simulation end date if this is beyond the final calibration/validation date:
    if to_date(original_model_end) > to_date(max_date):
        # print(f'Cropping model end to {max_date}')
        set_library_date(new_library_file, max_date, start=False)



    # --- RUN SHETRAN PREPARE.EXE AND EDIT SHETRAN INPUT FILES ---

    # Set up the simulation by running SHETRAN prepare.exe:
    subprocess.call([software + "shetran-prepare-snow.exe", new_library_file])

    # Edit the visualisation remove unnecessary outputs:
    # clear_level_outputs = not optimise_level
    clean_visualisation_plan(f"{simulation_folder}input_{simulation_name}_visualisation_plan.txt")  # clear_level=clear_level_outputs

    # --- WRITE GROUNDWATER IF ELEMENT NUMBER IS GIVEN ---
    # Set up a groundwater output to calibrate against or check/visualise (if level objective functions are false):
    if len(GW_element) > 0:
        add_groundwater_output_to_rundata(
            element_numbers=GW_element,
            groundwater_points_filepath=os.path.join(simulation_folder, 'input_GW_element_numbers.txt'),
            rundata_filepath=os.path.join(simulation_folder, get_rundata_name_from_LibraryFile(new_library_file)))

    # --- ADD BASEFLOW BOUNDARY ---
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

        # Add the baseflow parameter to the simulation:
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

    if TROUBLESHOOTING_run_as_test:  # Do not run the simulation, just give everything bad objective function values.
        f_NSE_cal, f_KGE_cal, f_NSE_val, f_KGE_val, RMSE, PSC, l_KGE_cal = -100, -100, -100, -100, -100, -100, -100
        # # Or a more complex method: # obj = random.randint(3, 9) # # Save Statistics: #
        # with open(Optimisation_Tracker_path, 'a') as file: #     file.write(f"{counter},{obj}\n")  # return obj

    else:
        os.chdir(software)  # For some reason SHETRAN often needs to be run from the software path!
        successful_simulation = sf.run_SHETRAN_skip_pause(
            exe_filepath='Shetran_20250423.exe',  # Shetran_20250423 will output a groundwater time series if asked.
            rundata_filepath=f"{simulation_folder}rundata_{simulation_name}.txt",
            print_timestep=print_timestep, force_continue=True)

        # --- GENERATE OBJECTIVE FUNCTION VALUES ---
        if successful_simulation:

            f_NSE_cal, f_KGE_cal, f_NSE_val, f_KGE_val, RMSE, PSC, l_KGE_cal = '-', '-', '-', '-', '-', '-', '-'

            # --- RIVER FLOW
            if optimise_flow:
                # Load in the simulated river flow and calculate statistics:
                sim_flow = sf.load_shetran_discharge(
                    f"{simulation_folder}output_{simulation_name}_discharge_sim_regulartimestep.txt",
                    simulation_start_date=SwapDateFormat(Optimisation_simulation_start_date,
                                                         year_first=False, sep_character='/'))

                pcal = sf.obj_functions(recorded_timeseries=target_flow, simulated_timeseries=sim_flow,
                                        period=[Date_Flow_Cal_Start, Date_Flow_Cal_End], return_flows=True)
                f_NSE_cal = pcal['NSE'][0]
                f_KGE_cal = pcal["KGE"][0]

                pval = sf.obj_functions(recorded_timeseries=target_flow, simulated_timeseries=sim_flow,
                                        period=[Date_Flow_Val_Start, Date_Flow_Val_End])
                f_NSE_val = pval['NSE'][0]
                f_KGE_val = pval["KGE"][0]

            # --- GROUNDWATER LEVEL - Calculate if possible, only use is desired.
            # If all of the components are there to do a GW comparison then do this:
            if (len(level_file_name) > 0) and (len(GW_element) > 0) and (len(Date_Level_Cal_Start) > 0) and (len(Date_Level_Cal_End) > 0):

                # Load in the SHETRAN generated groundwater level output (from watertable element):
                gwl = sf.load_shetran_regular_groundater_level(
                    f'{simulation_folder}output_WaterTable_Element{GW_element}.txt',
                    st=Optimisation_simulation_start_date)

                # Calculate the RMSE using the raw timeseries data:

                # Method 1 - raw datasets
                return_merged_gw_levels = True
                Level_obj = sf.obj_functions(recorded_timeseries=target_level, simulated_timeseries=gwl,
                                             period=[Date_Level_Cal_Start, Date_Level_Cal_End], return_flows=return_merged_gw_levels)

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
                PSC = -999  # Level_obj['Pearsonsr'][0]
                l_KGE_cal = Level_obj['KGE'][0]

                # If desired, save a csv of the merged (recorded/simulated) groundwater levels:
                if return_merged_gw_levels:
                    Level_obj['Flows'].to_csv(
                        os.path.join(Optimisation_output_folder,
                                     f'{simulation_name}_Merged_GW_levels_No{str(counter)}.csv'))

        else:
            f_NSE_cal, f_KGE_cal, f_NSE_val, f_KGE_val, RMSE, PSC, l_KGE_cal = -100, -100, -100, -100, -100, -100, -100

        obj_out = f'{f_NSE_cal},{f_KGE_cal},{f_NSE_val},{f_KGE_val},{RMSE},{PSC}, {l_KGE_cal}'

        # --- TIDY UP ---

        # Save Library File, Discharge, and Groundwater Level Files:
        shutil.copy2(new_library_file, os.path.join(Optimisation_output_folder, temporary_LibraryFile_name))
        shutil.copy2(f"{simulation_folder}output_{simulation_name}_discharge_sim_regulartimestep.txt",
                     os.path.join(Optimisation_output_folder,
                                  f'output_{simulation_name}_discharge_sim_regulartimestep_No{counter}.txt'))
        shutil.copy2(f'{simulation_folder}output_WaterTable_Element{GW_element}.txt',
                     os.path.join(Optimisation_output_folder,
                                  f'output_{simulation_name}_GWlevel_sim_regulartimestep_No{counter}.txt'))


        # Save Statistics:
        with open(Optimisation_Tracker_path, 'a') as file:
            file.write(f"{counter},{obj_out}\n")

        if not TROUBLESHOOTING_keep_simulation:
            # Remove the simulation folder if running in parallel
            if blade:
                shutil.rmtree(simulation_folder)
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

    return obj_function_outputs


# --- RUN OPTIMISATION ---

# Create a file for holding statistics and tracking runs:
if not os.path.exists(Optimisation_output_folder):
    os.makedirs(Optimisation_output_folder)
with open(Optimisation_Tracker_path, "w") as c:
    c.write("Trial Number, Flow NSE (calibration), Flow KGE (calibration), "
            "Flow NSE (valibration), Flow KGE (valibration), "
            "RMSE, Pearsons, Level KGE (calibration)\n")

# Create a study object and optimize:
number_of_jobs = Blade_Cores if blade else 1

# --- DEFAULT OPTIMISER :

# Create Study:
study = optuna.create_study(study_name=f'SHETRAN Multi-Objective Optimisation: {simulation_name}',
                            directions=obj_function_direction)  # list these for multioptimisation ['maximize', 'minimize'])

# 1. Get the groundwater in the right region by optimising subsurface (baseflow boundary / saturated conductivity):
study_parameters = partial(objective_SHETRAN_MultiObjecive,
                           Uncalibrated_Simulation_Folder=Uncalibrated_Simulation_Folder,
                           Uncalibrated_LibraryFile_Name=Uncalibrated_LibraryFile_Name,
                           simulation_name=simulation_name,
                           Optimisation_Tracker_path=Optimisation_Tracker_path,
                           Optimisation_output_folder=Optimisation_output_folder,
                           obj_function_results=obj_function_names,
                           software=software,
                           print_timestep=TROUBLESHOOTING_print_timestep,
                           blade=blade,
                           run_as_test=TROUBLESHOOTING_run_as_test)

study.optimize(study_parameters, n_trials=number_of_trials, n_jobs=number_of_jobs, show_progress_bar=True)

# Write a optimisation report:
build_optimisation_report(study.trials, obj_function_names, multiobjective=True).to_csv(
    os.path.join(Optimisation_output_folder, 'Optimisation Report.csv'), index=False)

# Print the best parameters:
# print(study.best_trials)
# print(study.best_trials[0].params)
# print_best_parameters(study.best_trials)  # Only works with single parameter

# Try to make a plot...
optuna.visualization.plot_pareto_front(study)  # This wont work... but consider making it into something that does.

# # Run the original simulation:
# simple_run_simulation(software, os.path.join(Uncalibrated_Simulation_Folder, Uncalibrated_LibraryFile_Name))
#
# # Run the optimised simulation:
# os.makedirs(os.path.join(Uncalibrated_Simulation_Folder, 'Optimised_simulation'))
# # Copy the library file and its linked inputs to the new folder:
# copy_library_inputs(library_filepath=os.path.join(Uncalibrated_Simulation_Folder, Uncalibrated_LibraryFile_Name),
#                     new_folder=os.path.join(Uncalibrated_Simulation_Folder, 'Optimised_simulation'))
# simple_run_simulation(software, os.path.join(Uncalibrated_Simulation_Folder, 'Optimised_simulation', Uncalibrated_LibraryFile_Name))

