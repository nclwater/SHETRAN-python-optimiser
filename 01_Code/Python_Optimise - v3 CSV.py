"""
--- Python Optimise Groundwater ---
--- Ben Smith ---------------------
--- 24/07/2024 --------------------

--- Notes ---
This is set up to work on Blade 4
conda activate C:\ProgramData\Water_Blade_Programs\BenSmith\SHETRAN_Optimise
S:
cd "02 - Python Optimiser\01_Code"
python "Python_Optimise - v3 CSV.py"

There is a yml file there and in the 01_Code folder that can be used for recreating the env elsewhere:
    1. Navigate to your Water Blades folder and paste in the yml file.
    2. conda env create --prefix C:\ProgramData\Water_Blade_Programs\BenSmith\SHETRAN_Optimise --file SHETRAN_Optimise_env_export.yml

TODO:
    - Analyse the results from 1001 to make it better.
    - Write code to do groundwater calibration and then test against Steve's.
    - Make the first simulation be the original.
    - Build in a check that there is recorded data in the calibration period.
    - Consider changing initial starting water depth
    - Consider making a targeted optimiser where the mass balance affects the A/P or the baseflow boundary.
    - Consider passing more arguments to the SHETRAN optimiser instead of hard coding them in the script.
    - Make multi-objective optimisation: https://stackoverflow.com/questions/69071684/how-to-optimize-for-multiple-metrics-in-optuna
        - You can use 'directions', to change multi objective directions.
    - Improve visualisation after optimisation: https://www.kaggle.com/code/bextuychiev/no-bs-guide-to-hyperparameter-tuning-with-optuna
    - Find out whether you can output the study object for further investigation / future improvements.
    - Set it so that calibration and validation periods can be taken from the CSV.
    - You could make a column name checker.
    - Take simulated groundwater start date from library file.
    - Consider adapting to enable deeper geology, but maybe this is separate step.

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
run_as_test = False

# Set a path to the folder containing the simulation to be optimised (also where the optimised simulation will be saved)
# Uncalibrated_Simulation_Folder = root + '1001_ACal - PyCal/'
# Uncalibrated_Simulation_Folder = root + '1001_APM - PyCal/'
Uncalibrated_Simulation_Folder = root + '33029_AMP - PyCal - SW Calibration/'

# Path to build optimised simulation:
simulation_name = "33029"

# Set Library File Name
Uncalibrated_LibraryFile_Name = f'{simulation_name}_LibraryFile.xml'

# Set the file path to the CSV containing the optimisation parameters:
optimisation_parameter_path = f'{Uncalibrated_Simulation_Folder}{simulation_name}_Optimise_Parameters.csv'

# Get the location of the SHETRAN executables. This depends on whether you're running on your laptop or Blade 1:
blade = True if 'CEG-B0' in os.environ['COMPUTERNAME'] else False
software = 'C:/ProgramData/Water_Blade_Programs/BenSmith/SHETRAN_snow_4.5.2/' if blade else "O:/03_SHETRAN_snow_4.5.2/"

# Set a path for a folder to hold the optimisation outputs:
Optimisation_output_folder = Uncalibrated_Simulation_Folder + 'Optimisation_Outputs/SplitCalibrationTEST/'

# Set the path for a file for tracking optimisation outputs:
Optimisation_Tracker_path = Optimisation_output_folder + "Optimisation_Tracker.txt"  # Uncalibrated_Simulation_Folder

# # ---  LOAD IN THE OPTIMISATION CSV ---
# tables, table_names, _ = read_multiple_tables_from_csv(optimisation_parameter_path)
#
# # --- LOAD IN THE RECORDED RIVER FLOW DATA ---
# data_params = find_table_from_list(tables, table_names, 'Data')
#
# flow_file_path = data_params.loc[data_params.iloc[:, 0] == 'Flow Data', 'Path'].values[0]
# flow_file_name = data_params.loc[data_params.iloc[:, 0] == 'Flow Data', 'File Name'].values[0]
# flow_file_path = flow_file_path if len(flow_file_path) > 2 else Uncalibrated_Simulation_Folder
# target_flow = load_recorded_flow(os.path.join(flow_file_path, flow_file_name))
#
# # --- LOAD IN THE RECORDED GROUNDWATER LEVEL DATA ---
# level_file_name = data_params.loc[data_params.iloc[:, 0] == 'Level Data', 'File Name'].values[0]
# if len(level_file_name) > 0:
#     level_file_path = data_params.loc[data_params.iloc[:, 0] == 'Level Data', 'Path'].values[0]
#     level_file_path = level_file_path if len(level_file_path) > 2 else Uncalibrated_Simulation_Folder
#     target_level = load_recorded_level(os.path.join(level_file_path, level_file_name))
#
# # --- LOAD IN THE BASEFLOW DATA TABLE ---
# baseflow_table = find_table_from_list(tables, table_names, 'Base')
# baseflow_soils = baseflow_table.loc[baseflow_table.iloc[:, 0] == 'Soil Numbers to Optimise', 'Soil Numbers to Optimise'].values[0]
#
# # --- LOAD IN THE OBJECTIVE FUNCTION TABLE ---
# objective_params = find_table_from_list(tables, table_names, 'OBJECTIVE')
#
# # --- SET UP THE OBJECTIVE FUNCTION FOR OPTIMISING --- I.E. THE SHETRAN SIMULATIONS ---
# def objective_SHETRAN_CSVoptimiser(trial: optuna.Trial, optimise_level=False, optimise_flow=True):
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
#             bhb_add_SHETRAN_baseflow_boundary(vsdfilepath=f"{simulation_folder}input_{simulation_name}_vsd.txt",
#                                               frdfilepath=f"{simulation_folder}input_{simulation_name}_frd.txt",
#                                               bhbfilepath=f"{simulation_folder}input_{simulation_name}_bhb.txt",
#                                               rundatafilepath=f"{simulation_folder}rundata_{simulation_name}.txt",
#                                               bhb_times=["1980/01/01", "2080/12/30"],  # Set flow period if desired.
#                                               bhb_values=[mmPERday_to_cumecs(float(base_flow_parameter)),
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


# --- RUN OPTIMISATION ---

# Create a file for holding statistics and tracking runs:
if not os.path.exists(Optimisation_output_folder):
    os.makedirs(Optimisation_output_folder)
with open(Optimisation_Tracker_path, "w") as c:
    c.write("TrialNumber,NSE,RMSE,Pearsonsr\n")

# Create a study object and optimize:
number_of_jobs = 20 if blade else 1

# # GridSpace Optimiser
# searchspace = {  # Be aware that this will run all combinations, so can quickly become massive!
#     'Saturated_Conductivity_(m/day)_1': [8],  # [np.arange(1, 101, 10)]
#     'Saturated_Conductivity_(m/day)_4': [1, 10, 30, 60, 90],  # [np.arange(1, 101, 10)],
#     'Saturated_Conductivity_(m/day)_5': [50],  # [np.arange(1, 101, 10)],
#     'Saturated_Conductivity_(m/day)_6': [1, 10, 30, 60, 90],  # [np.arange(1, 101, 10)],
#     'AE/PE_at_field_capacity_1': [0.5, 0.75, 1.0, 1.5],  # [np.arange(0.4, 2, 0.2)],
#     'Strickler_overland_flow_coefficient_1': [1, 3, 6, 9]  # [np.arange(1, 10, 1)]
# }
# study = optuna.create_study(direction='maximize', sampler=optuna.samplers.GridSampler(search_space=searchspace))
# study.optimize(objective_SHETRAN_CSVoptimiser, n_jobs=1, show_progress_bar=True)  # n_trials=300,

# --- DEFAULT OPTIMISER :

# Create Study:
study = optuna.create_study(direction='minimize')
# 1. Get the groundwater in the right region by optimising subsurface (baseflow boundary / saturated conductivity):
# study_parameters = partial(objective_SHETRAN_CSVoptimiser, optimise_level=True, optimise_flow=False)

study_parameters = partial(objective_SHETRAN_CSVoptimiser,
                           Uncalibrated_Simulation_Folder=Uncalibrated_Simulation_Folder,
                           Uncalibrated_LibraryFile_Name=Uncalibrated_LibraryFile_Name,
                           simulation_name=simulation_name,
                           optimisation_parameter_path=optimisation_parameter_path,
                           Optimisation_Tracker_path=Optimisation_Tracker_path,
                           Optimisation_output_folder=Optimisation_output_folder,
                           software=software,
                           blade=blade,
                           run_as_test=False,
                           optimise_level=True, optimise_flow=False)


study.optimize(study_parameters, n_trials=5, n_jobs=number_of_jobs, show_progress_bar=True)
# # 2. Now optimise the surface water:
# study_parameters = partial(objective_SHETRAN_CSVoptimiser, optimise_level=False, optimise_flow=True)
# study.optimize(study_parameters, n_trials=30, n_jobs=number_of_jobs, show_progress_bar=True)

# Print the best parameters:
print('Best trial:')
optimisation_results = study.best_trial
print('Value: ', optimisation_results.value)
print('Params: ')
for key, value in optimisation_results.params.items():
    print(f'    {key}: {value}')

# Write a optimisation report:
build_optimisation_report(study.trials).to_csv(Optimisation_output_folder + 'Optimisation Report.csv', index=False)

