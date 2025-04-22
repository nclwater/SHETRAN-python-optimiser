"""
--- Python Optimise Groundwater ---
--- Ben Smith ---------------------
--- 24/07/2024 --------------------

--- Notes ---
This is set up to work on Blade 4 and 2. Copy your model folder to the root (on blade C drive).
conda activate C:\ProgramData\Water_Blade_Programs\BenSmith\SHETRAN_Optimise
S:
cd "02 - Python Optimiser\01_Code"
python "Python_Optimise - v3 CSV.py"

There is a yml file there and in the 01_Code folder that can be used for recreating the env elsewhere:
    1. Navigate to your Water Blades folder and paste in the yml file.
    2. conda env create --prefix C:\ProgramData\Water_Blade_Programs\BenSmith\SHETRAN_Optimise --file SHETRAN_Optimise_env_export.yml

TODO --- Fixes ---
    - The groundwater output isn't writing - this is an error: TypeError: Invalid comparison between dtype=int64 and str

    [W 2025-04-19 10:05:21,821] Trial 18 failed with parameters: because of the following error: TypeError('Invalid comparison between dtype=int64 and str').
  File "Python_Optimise - v3 CSV.py", line 381, in objective_SHETRAN_MultiObjecive
    # d1 = "1985-01-01"
  File "S:\02 - Python Optimiser\01_Code\Python_Optimise_Functions.py", line 280, in obj_functions
    if len(period) == 2:
  File "C:\ProgramData\Water_Blade_Programs\BenSmith\SHETRAN_Optimise\lib\site-packages\pandas\core\ops\common.py", line 81, in new_method
    return method(self, other)
  File "C:\ProgramData\Water_Blade_Programs\BenSmith\SHETRAN_Optimise\lib\site-packages\pandas\core\arraylike.py", line 60, in __ge__
    return self._cmp_method(other, operator.ge)
  File "C:\ProgramData\Water_Blade_Programs\BenSmith\SHETRAN_Optimise\lib\site-packages\pandas\core\indexes\range.py", line 964, in _cmp_method
    return super()._cmp_method(other, op)
  File "C:\ProgramData\Water_Blade_Programs\BenSmith\SHETRAN_Optimise\lib\site-packages\pandas\core\indexes\base.py", line 6783, in _cmp_method
    result = ops.comparison_op(self._values, other, op)
  File "C:\ProgramData\Water_Blade_Programs\BenSmith\SHETRAN_Optimise\lib\site-packages\pandas\core\ops\array_ops.py", line 290, in comparison_op
    return invalid_comparison(lvalues, rvalues, op)
  File "C:\ProgramData\Water_Blade_Programs\BenSmith\SHETRAN_Optimise\lib\site-packages\pandas\core\ops\invalid.py", line 36, in invalid_comparison
    raise TypeError(f"Invalid comparison between dtype={left.dtype} and {typ}")
TypeError: Invalid comparison between dtype=int64 and str

TODO Planned Development Steps:
    - Perfect the groundwater calibration
        > Change BFB so that it only affects cells with groundwater flow and so that it reflects K.
    - Do a multi objective surface water calibration using NSE and LogNSE (or KGE).
        > This is to ensure all flow periods are modelled well and that the 'best' simulation is more easily identified.
    - Build in the option to calibrate against multiple boreholes.
    - Check the KGE level calibration is working or whether you need to use RMSE to get the approximate level correct.
    - See whether it works well on the 3D geology and superficial deposits, then ask for new BGS data.
    - Fix the issue with Pearson's R - add it back in and test - think it is problem with NAs.

TODO Simulations:
    -

TODO Improvements:
    - Analyse the results from 1001 to make it better.
    - Consider using river baseflow as calibration data to get the GW correct.
    - Write code to do groundwater calibration and then test against Steve's.
    - Make the first simulation be the original.
    - Build in a check that there is recorded data in the calibration period.
    - Consider changing initial starting water depth.
    - Consider making a targeted optimiser where the mass balance affects the A/P or the baseflow boundary.
    - Make multi-objective optimisation: https://stackoverflow.com/questions/69071684/how-to-optimize-for-multiple-metrics-in-optuna
        - You can use 'directions', to change multi objective directions.
    - Improve visualisation after optimisation: https://www.kaggle.com/code/bextuychiev/no-bs-guide-to-hyperparameter-tuning-with-optuna
    - Find out whether you can output the study object for further investigation / future improvements.
    - Set it so that calibration and validation periods can be taken from the CSV.
    - Make a column name checker.
    - Take simulated groundwater start date from library file.
    - Consider adapting to enable deeper geology, but maybe this is separate step.
    - Can you do some cluster analysis on the results?
    - Consider changing KGE to its components and a multi objective optimisation.
    - Consider some kind of use of parameter sensitivity and performance to establish which is the dominant parameter to calibrate and trust/use.
    - Build a kill switch for simulations that overrun so that even if they break optimised parameters are returned.
    - Consider adding default calibration parameters from Younger or similar.
    - Change the crop_simulation_start application so that it is applied once at the start of the optimisation.

"""

# --- IMPORT PACKAGES ---
from Python_Optimise_Functions import *
import os
import re
import optuna  # https://optuna.readthedocs.io/en/stable/installation.html
from functools import partial
import pandas as pd

# --- SET PATHS ---
# root = 'O:/02_Simulations/Fortran Comparison/'
root = 'C:/BenSmith/'

# Set to True if you want to test parameter changes without running SHETRAN:
TROUBLESHOOTING_run_as_test = False
TROUBLESHOOTING_keep_simulation = False

# Set the number of processes to use (only applies if running on the blades (it will be 1 local PCs):
Blade_Cores = 25

# Set the number of trials (i.e. simulations to run):
number_of_trials = 25

# Set a path to the folder containing the simulation to be optimised (also where the optimised simulation will be saved)
Uncalibrated_Simulation_Folder = root + 'SHETRAN_GB_PyCal_SWGW - 43018/'

# Path to build optimised simulation:
simulation_name = '43018'  # "33029"

# Set Library File Name:
Uncalibrated_LibraryFile_Name = f'{simulation_name}_LibraryFile.xml'

# Set the file path to the CSV containing the optimisation parameters:
optimisation_parameter_path = f'{Uncalibrated_Simulation_Folder}{simulation_name}_Optimise_Parameters.csv'

# ---  SET DATES --- Move this to the Optimise CSV file

# todo - GET THIS FROM THE LIBRARY FILE LATER AS YOU HAVE DUPLICATED
# # Date_Model_Start = "2004-06-01"
# Date_Model_Start = SwapDateFormat(
#     get_library_date(
#         os.path.join(Uncalibrated_Simulation_Folder, Uncalibrated_LibraryFile_Name),
#         start=True))

Date_Flow_Cal_Start = "1992-01-01"  # "1991-10-26"
Date_Flow_Cal_End   = "1993-12-31"  # "1991-12-31"

Date_Flow_Val_Start = "1994-01-01"  # "1991-12-31"`
Date_Flow_Val_End   = "1995-12-31"  # "1992-04-01"

Date_Level_Cal_Start = "1992-01-01"
Date_Level_Cal_End   = "1995-12-31"

# If you would like to crop the simulation, set the simulation start date as different to the existing one (include spinup):
Optimisation_simulation_start_date = '1990-01-01'  # 'yyyy-mm-dd'

# Get the earliest and latest dates - these will be used to crop the simulation around the optimisation period:
min_date = min([Date_Flow_Cal_Start, Date_Flow_Cal_End,
                Date_Flow_Val_Start, Date_Flow_Val_End,
                Date_Level_Cal_Start, Date_Level_Cal_End])
max_date = max([Date_Flow_Cal_Start, Date_Flow_Cal_End,
                Date_Flow_Val_Start, Date_Flow_Val_End,
                Date_Level_Cal_Start, Date_Level_Cal_End])

if min_date < Optimisation_simulation_start_date:
    print('--- WARNING --- CALIBRATION PERIOD EARLIER THAN MODEL START DATE (Optimisation_simulation_start_date) ---')



# Get the location of the SHETRAN executables. This depends on whether you're running on your laptop or Blade 1:
blade = True if 'CEG-B0' in os.environ['COMPUTERNAME'] else False
# software = 'C:/ProgramData/Water_Blade_Programs/BenSmith/SHETRAN_snow_4.5.2/' if blade else "O:/03_SHETRAN_snow_4.5.2/"
software = 'C:/ProgramData/Water_Blade_Programs/BenSmith/SHETRAN_snow_4.5.2/' if blade else "C:/BenSmith/Shetran-Model_EasySetup-Snow/"

# Set a path for a folder to hold the optimisation outputs:
Optimisation_output_folder = Uncalibrated_Simulation_Folder + 'Optimisation_Outputs/'

# Set the path for a file for tracking optimisation outputs:
Optimisation_Tracker_path = Optimisation_output_folder + "Optimisation_Tracker.txt"  # Uncalibrated_Simulation_Folder

# ---  LOAD IN THE OPTIMISATION CSV ---
tables, table_names, _ = read_multiple_tables_from_csv(optimisation_parameter_path)

# --- LOAD IN THE RECORDED RIVER FLOW DATA ---
data_params = find_table_from_list(tables, table_names, 'Data')

flow_file_path = data_params.loc[data_params.iloc[:, 0] == 'Flow Data', 'Path'].values[0]
flow_file_name = data_params.loc[data_params.iloc[:, 0] == 'Flow Data', 'File Name'].values[0]
flow_file_path = flow_file_path if len(flow_file_path) > 2 else Uncalibrated_Simulation_Folder
target_flow = load_recorded_flow(os.path.join(flow_file_path, flow_file_name))

# --- LOAD IN THE RECORDED GROUNDWATER LEVEL DATA ---
level_file_name = data_params.loc[data_params.iloc[:, 0] == 'Level Data', 'File Name'].values[0]
# TODO: add another check below that also assesses whether Level is used in the optimisation, so that file names can be
#  included without actually being used.
#  assess_gw = data_params.loc[data_params.iloc[:, 0] == 'Level_RMSE', 'Percentage Weighting'].values[0]
#  assess_gw = data_params.loc[data_params.iloc[:, 0] == 'Level_Pearsons_Coefficient', 'Percentage Weighting'].values[0]
#  assess_gw = data_params.loc[data_params.iloc[:, 0] == 'Level_KGE', 'Percentage Weighting'].values[0]

if len(level_file_name) > 0:
    level_file_path = data_params.loc[data_params.iloc[:, 0] == 'Level Data', 'Path'].values[0]
    level_file_path = level_file_path if len(level_file_path) > 2 else Uncalibrated_Simulation_Folder
    target_level = load_recorded_level(os.path.join(level_file_path, level_file_name))

# --- LOAD IN THE BASEFLOW DATA TABLE ---
baseflow_table = find_table_from_list(tables, table_names, 'Base')
baseflow_soils = baseflow_table.loc[baseflow_table.iloc[:, 0] == 'Soil Numbers to Optimise', 'Soil Numbers to Optimise'].values[0]

# --- LOAD IN THE OBJECTIVE FUNCTION TABLE ---
objective_params = find_table_from_list(tables, table_names, 'OBJECTIVE')
obj_function_names, obj_function_direction = [], []
for i in range(len(objective_params.iloc[:, 0])):
    if 't' in objective_params.iloc[i, 1].lower():
        obj_function_names.append(objective_params.iloc[i, 0])
        obj_function_direction.append(objective_params.iloc[i, 2])

def objective_SHETRAN_MultiObjecive(trial: optuna.Trial,
                                    Uncalibrated_Simulation_Folder, Uncalibrated_LibraryFile_Name, simulation_name,
                                    Optimisation_output_folder, Optimisation_Tracker_path,
                                    obj_function_results, software,
                                    run_as_test=False, blade=False):  #, optimise_level=False, optimise_flow=True):

    # --- SET UP THE TRIAL SIMULATION ---

    # Set the trial number to 'counter' which we will use to track the simulation:
    counter = trial.number

    # If running on the Blade, set the optimiser to run in parallel:
    if blade:

        # Create a new folder to run the simulation in:
        simulation_folder = f"{Uncalibrated_Simulation_Folder}sim_{counter}/"
        if os.path.exists(simulation_folder):
            shutil.rmtree(simulation_folder)
        os.makedirs(simulation_folder)

        # Copy the library file and its linked inputs to the new folder:
        copy_library_inputs(library_filepath=Uncalibrated_Simulation_Folder + Uncalibrated_LibraryFile_Name,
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

    # Determine whether you are going to optimise level and/or flow:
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

        # If only calibrating for groundwater, do not edit the vegetation parameters:
        if (not optimise_flow) & optimise_level & (parameter_key == 'Veg'):
            continue

        # Extract the parameter details for the current group:
        parameter_table = find_table_from_list(tables, table_names, parameter_key)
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

            # Skip parameter if: optimising levels not flows &  soil is listed in .csv under 'Soil Numbers to Optimise'.
            if (not optimise_flow) & optimise_level & (parameter_ID not in baseflow_soils):
                continue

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
    original_model_end = SwapDateFormat(get_library_date(new_library_file, start=False), True, '-')
    # If running on the Blade, you can overwrite the duplicated met inputs and edit the model start time:
    if blade:
        # if Optimisation_simulation_start_date > format_bhb_dates([get_library_date(new_library_file)])[0]:
        if to_date(Optimisation_simulation_start_date) > to_date(get_library_date(new_library_file)):
            print(f'Cropping model start to {Optimisation_simulation_start_date}')
            crop_simulation_start(new_library_file, Optimisation_simulation_start_date, buffer_days=0)
    # Change the simulation end date if this is beyond the final calibration/validation date:
    if to_date(original_model_end) > to_date(max_date):
        print(f'Cropping model end to {max_date}')
        set_library_date(new_library_file, SwapDateFormat(max_date, year_first=False), start=False)



    # --- RUN SHETRAN PREPARE.EXE AND EDIT SHETRAN INPUT FILES ---

    # Set up the simulation by running SHETRAN prepare.exe:
    subprocess.call([software + "shetran-prepare-snow.exe", new_library_file])

    # Edit the visualisation remove unnecessary outputs:
    # clear_level_outputs = not optimise_level
    clean_visualisation_plan(f"{simulation_folder}input_{simulation_name}_visualisation_plan.txt")  # clear_level=clear_level_outputs

    # --- ADD BASEFLOW BOUNDARY ---
    if optimise_level:
        # Create a baseflow parameter:
        base_flow_parameter = set_trial_parameters(
            name="base_flow_boundary",  # mm/day, converted later to cumecs)
            lower=baseflow_table[baseflow_table['Upper or Lower Bound'] == 'Lower']['Flow (mm/day)'].values[0],
            upper=baseflow_table[baseflow_table['Upper or Lower Bound'] == 'Upper']['Flow (mm/day)'].values[0],
            original_value='0',
            trial=trial)

        # Add the baseflow parameter to the simulation:
        # Troubleshooting: both dates must be yyyy/mm/dd.
        if base_flow_parameter != '0':
            bhb_add_SHETRAN_baseflow_boundary(vsdfilepath=f"{simulation_folder}input_{simulation_name}_vsd.txt",
                                              frdfilepath=f"{simulation_folder}input_{simulation_name}_frd.txt",
                                              bhbfilepath=f"{simulation_folder}input_{simulation_name}_bhb.txt",
                                              rundatafilepath=f"{simulation_folder}rundata_{simulation_name}.txt",
                                              bhb_times=[Optimisation_simulation_start_date, "2080/12/31"],  # Set flow period if desired.
                                              bhb_values=[mmPERday_to_cumecs(float(base_flow_parameter)),
                                                          mmPERday_to_cumecs(float(base_flow_parameter))])

    #  --- RUN SHETRAN SIMULATION ---

    if TROUBLESHOOTING_run_as_test:  # Do not run the simulation, just give everything bad objective function values.
        f_NSE_cal, f_KGE_cal, f_NSE_val, f_KGE_val, RMSE, PSC, l_KGE_cal = -100, -100, -100, -100, -100, -100, -100
        # # Or a more complex method: # obj = random.randint(3, 9) # # Save Statistics: #
        # with open(Optimisation_Tracker_path, 'a') as file: #     file.write(f"{counter},{obj}\n")  # return obj

    else:
        os.chdir(software)  # For some reason SHETRAN often needs to be run from the software path!
        successful_simulation = run_SHETRAN_skip_pause(
            exe_filepath='shetran.exe',
            rundata_filepath=f"{simulation_folder}rundata_{simulation_name}.txt",
            print_timestep=False, force_continue=True)

        # --- GENERATE OBJECTIVE FUNCTION VALUES ---
        if successful_simulation:

            f_NSE_cal, f_KGE_cal, f_NSE_val, f_KGE_val, RMSE, PSC, l_KGE_cal = '-', '-', '-', '-', '-', '-', '-'

            # --- RIVER FLOW
            if optimise_flow:
                # Load in the simulated river flow and calculate statistics:
                sim_flow = load_shetran_regular_discharge(
                    f"{simulation_folder}output_{simulation_name}_discharge_sim_regulartimestep.txt",
                    st=Optimisation_simulation_start_date)

                pcal = obj_functions(recorded_discharge=target_flow, simulated_discharge=sim_flow,
                                     period=[Date_Flow_Cal_Start, Date_Flow_Cal_End],
                                     return_flows=True)
                f_NSE_cal = pcal['NSE'][0]
                f_KGE_cal = pcal["KGE"][0]

                pval = obj_functions(recorded_discharge=target_flow, simulated_discharge=sim_flow,
                                  period=[Date_Flow_Val_Start, Date_Flow_Val_End])
                f_NSE_val = pval['NSE'][0]
                f_KGE_val = pval["KGE"][0]

            # --- GROUNDWATER LEVEL
            if optimise_level:
                # Load in the simulated groundwater level:
                if len(level_file_name) > 0:
                    gwl = load_shetran_h5(
                        h5_path=f'{simulation_folder}output_{simulation_name}_shegraph.h5',
                        element_number=int(data_params.loc[data_params.iloc[:, 0] == 'Level Data', 'Calibration Element Number'].values[0]),
                        h5_variable='  1 ph_depth', start_date=SwapDateFormat(Optimisation_simulation_start_date))

                    # Change the index to date time so that we can subset more easily prior to the obj_functions:
                    gwl.index = pd.to_datetime(gwl.index)
                    target_level.index = pd.to_datetime(target_level.index)

                    # Calculate the RMSE using the raw timeseries data:
                    # d1 = "1985-01-01"
                    # d2 = "1990-01-01"

                    # Method 1 - raw datasets
                    Level_obj = obj_functions(recorded_discharge=target_level, simulated_discharge=gwl,
                                              period=[Date_Level_Cal_Start, Date_Level_Cal_End], return_flows=True)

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

                    Level_obj['Flows'].to_csv(f'{Optimisation_output_folder}{simulation_name}_GWL_{str(counter)}.csv')

        else:
            f_NSE_cal, f_KGE_cal, f_NSE_val, f_KGE_val, RMSE, PSC, l_KGE_cal = -100, -100, -100, -100, -100, -100, -100

        obj_out = f'{f_NSE_cal},{f_KGE_cal},{f_NSE_val},{f_KGE_val},{RMSE},{PSC}, {l_KGE_cal}'

        # --- TIDY UP ---

        # Save Library File and Discharge Files:
        shutil.copy2(new_library_file, os.path.join(Optimisation_output_folder, temporary_LibraryFile_name))
        shutil.copy2(f"{simulation_folder}output_{simulation_name}_discharge_sim_regulartimestep.txt",
                     os.path.join(Optimisation_output_folder,
                                  f'output_{simulation_name}_discharge_sim_regulartimestep_No{counter}.txt'))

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
            "RMSE, Pearsons, Level KGE (calibration) R\n")

# Create a study object and optimize:
number_of_jobs = Blade_Cores if blade else 1

# --- DEFAULT OPTIMISER :

# Create Study:
study = optuna.create_study(directions=obj_function_direction)  # list these for multioptimisation ['maximize', 'minimize'])

# 1. Get the groundwater in the right region by optimising subsurface (baseflow boundary / saturated conductivity):
study_parameters = partial(objective_SHETRAN_MultiObjecive,
                           Uncalibrated_Simulation_Folder=Uncalibrated_Simulation_Folder,
                           Uncalibrated_LibraryFile_Name=Uncalibrated_LibraryFile_Name,
                           simulation_name=simulation_name,
                           Optimisation_Tracker_path=Optimisation_Tracker_path,
                           Optimisation_output_folder=Optimisation_output_folder,
                           obj_function_results=obj_function_names,
                           software=software,
                           blade=blade,
                           run_as_test=TROUBLESHOOTING_run_as_test)

study.optimize(study_parameters, n_trials=number_of_trials, n_jobs=number_of_jobs, show_progress_bar=True)

# Print the best parameters:
# print_best_parameters(study.best_trials)

# Write a optimisation report:
build_optimisation_report(study.trials, multiobjective=True).to_csv(Optimisation_output_folder + 'Optimisation Report.csv', index=False)

# # Run the original simulation:
# simple_run_simulation(software, os.path.join(Uncalibrated_Simulation_Folder, Uncalibrated_LibraryFile_Name))
#
# # Run the optimised simulation:
# os.makedirs(os.path.join(Uncalibrated_Simulation_Folder, 'Optimised_simulation'))
# # Copy the library file and its linked inputs to the new folder:
# copy_library_inputs(library_filepath=os.path.join(Uncalibrated_Simulation_Folder, Uncalibrated_LibraryFile_Name),
#                     new_folder=os.path.join(Uncalibrated_Simulation_Folder, 'Optimised_simulation'))
# simple_run_simulation(software, os.path.join(Uncalibrated_Simulation_Folder, 'Optimised_simulation', Uncalibrated_LibraryFile_Name))

