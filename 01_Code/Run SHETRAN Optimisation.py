"""
--- Run SHETRAN Optimisation ---
--- Ben Smith ------------------
--- 01/11/2025 -----------------

--- Outline ---
This script is a step forward from Python_Optimise - v3 CSV.py following developments in other projects.

--- Notes ---
This script is set up to work on Blades 2, 3, and 4.
Copy your model folder to the root (on blade C drive) and use the following to run the script:
 conda activate C:\ProgramData\Water_Blade_Programs\BenSmith\SHETRAN_Optimise
 S:
 cd "02 - Python Optimiser\01_Code"
 python "Run SHETRAN Optimisation.py"

There is a yml file there and in the 01_Code folder that can be used for recreating the env elsewhere:
    1. Navigate to your Water Blades folder and paste in the yml file.
    2. conda env create --prefix C:\ProgramData\Water_Blade_Programs\BenSmith\env_SHETRAN_UK_Optimise --file SHETRAN_UK_Optimise_env.yml
    (env_SHETRAN_UK_Optimise is the improved environment to also catch packages needed in the Generic SHETRAN scripts).

Bare in mind that this only calibrates the models based on the calibration period, the validation data is only returned
 for the user.
This script copies each SHETRAN-UK simulation to the blades, then runs Ben's PyCal optimiser on each simulation.
Once finished, it will copy the optimisation files back to the source folder and move on to the next simulation.
This runs on Blade 2 with the  environment.
Do not have the files open during the optimisation/run process as this may crash the script it if tries to remove
 an open file.

TODO --- Fixes ---
- Write flow and GW statistics regardless of whether they are used.

TODO --- Planned Development Steps ---
    - Perfect the groundwater calibration
    - Do a multi objective surface water calibration using NSE and LogNSE (or KGE).
        > This is to ensure all flow periods are modelled well and that the 'best' simulation is more easily identified.
    - Build in the option to calibrate against multiple boreholes.
    - Check the KGE level calibration is working or whether you need to use RMSE to get the approximate level correct.
    - See whether it works well on the 3D geology and superficial deposits, then ask for new BGS data.
    - Fix the issue with Pearson's R - add it back in and test - think it is problem with NAs.
    - Check whether using fewer runs still samples the parameter space event;y, or whether it only does the first proportion of the calibration.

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
    - Make multi-objective optimisation:
        https://stackoverflow.com/questions/69071684/how-to-optimize-for-multiple-metrics-in-optuna
    - Improve visualisation after optimisation:
        https://www.kaggle.com/code/bextuychiev/no-bs-guide-to-hyperparameter-tuning-with-optuna
    - Find out whether you can output the study object for further investigation / future improvements.
    - Set it so that calibration and validation periods can be taken from the CSV.
    - Make a column name checker.
    - Consider adapting to enable deeper geology, but maybe this is separate step.
    - Can you do some cluster analysis on the results?
    - Consider changing KGE to its components and a multi objective optimisation.
    - Consider some kind of use of parameter sensitivity and performance to establish which is the dominant parameter
        to calibrate and trust/use.
    - Consider adding default calibration parameters from Younger or similar.
    - Change the delay_simulation_start application so that it is applied once at the start of the optimisation.
    - If the Groundwater Level is stationary then its objective functions will not be returned.
    - Split the Calibration data into flow section and GW section.
    - Should you base the 'best' run on the flow quantiles or something other than just the objective functions?
    - Consider whether you can botch the water contents (i.e. does their absolute value matter or just relative?)
    - Move a lot of the content at the start of this script into the main function so that the tables can be passed to
        the function, rather than used initially and then assumed later on.
    - Move the blade / software bits that are specific to the Ncl setup to outside of the function so that others can
        use this more easily.
    - Make sure it is clear to the user how the parameter space will be sampled.
        E.g. 0.0001-100 should be 0.0001, 0.001, 0.01, 0.1, 1, 10, 100 not, 1, 20, 40, 60, 80, 100.

"""

# Import packages and read in functions from the SHETRAN PyCal setup scripts:
import os
import shutil
import optuna
import pandas as pd
from functools import partial
import sys
# from Python_Optimise_Functions import *
import Python_Optimise_Functions as pcal

# ----------------------------------------------------
# --- SECTION FOR USER EDITS -------------------------
# ----------------------------------------------------

# Set the folder paths for getting/storing the raw simulation and running the simulations:
Simulation_parent_folder = "S:/00 - Catchment Setups/Ben/Testing New SHETRAN/"
Run_folder = 'C:/BenSmith/Optimise 18003/'

# Set to True if you want to troubleshoot or test parameter changes without running SHETRAN:
TROUBLESHOOTING_run_as_test = False  # (This will not run any models)
TROUBLESHOOTING_print_timestep = False
TROUBLESHOOTING_keep_simulation = False

# Set the number of trials (i.e. simulations to run)
number_of_trials = 500  # Set to 1 for local testing, or the number of trials you want to run (e.g. 1000)

# Set a new simulation start date if you would like to crop the simulation, leave enough spinup before the calibration.
Optimisation_simulation_start_date = '01-01-1990'  # '01-01-1980'  # 'dd-mm-yyyy' else 'None' will take start date from Library file.

# Set the number of processes to use (probably 1 local PCs and multiple on multi-cored machines):
number_of_jobs = 25  # The Blades can do up to 32.

# Set a list of catchments to run:
catchments = ['18003'] # '47018', '55008', '60012', '54025' # , '39101', '39037', '42026',  '25003', '23006', '24003', '23007']  # Strings should be a folder in the Simulation_parent_folder. Folder should match simulation name.

# Set a performance threshold: (float/None)
performance_threshold = None  # If this performance is not achieved, the optimisation will repeat once.

# Set a performance threshold and function for which files should be copied back to the Simulation_parent_folder:
copy_threshold = None  # (Set to None if you do not want to use this).
performance_function = 'Flow_NSE'  # This must match the column names in the Optimisation Report.csv

# ----------------------------------------------------
# --- END User Edits ---------------------------------
# ----------------------------------------------------

# # Write a log file to track the progress of the optimiser:
# catchment_logger = os.path.join(Simulation_parent_folder, 'catchment logger.txt')
# with open(catchment_logger, 'w') as f:
#     f.write('Catchment Number \n')

for catchment in catchments:

    print('------ OPTIMISING CATCHMENT:', catchment, '--------')

    # Create the folder path containing the catchment:
    Simulation_folder = os.path.join(Simulation_parent_folder, catchment)

    # Create a folder for running the simulation:
    Run_Simulation_Folder = os.path.join(Run_folder, catchment)
    if not os.path.exists(Run_Simulation_Folder):
        os.makedirs(Run_Simulation_Folder)

    # Copy the simulation files to the run folder:
    pcal.copy_library_inputs(os.path.join(Simulation_folder, f'{catchment}_LibraryFile.xml'),
                             Run_Simulation_Folder)

    # Copy the optimisation parameters file to the run folder:
    Optimisation_Parameters_File = os.path.join(Simulation_folder, f'{catchment}_Optimise_Parameters.csv')
    shutil.copy(Optimisation_Parameters_File, Run_Simulation_Folder)

    # Create a file for holding statistics and tracking runs:
    Optimisation_output_folder = os.path.join(Run_Simulation_Folder, 'Optimisation')
    Optimisation_Tracker_path = os.path.join(Optimisation_output_folder, f"{catchment}_Optimisation_Tracker.csv")

    if os.path.exists(Optimisation_output_folder):
        shutil.rmtree(Optimisation_output_folder)
    os.makedirs(Optimisation_output_folder)
    with open(Optimisation_Tracker_path, "w") as c:
        c.write("Iteration, Flow NSE (calibration), Flow KGE (calibration), "
                "Flow NSE (validation), Flow KGE (validation), "
                "RMSE, Pearsons, Level KGE (calibration)\n")


    # Set a path to the SHETRAN software folder (this may need to be on the same drive as the simulation files):
    # software = 'C:/ProgramData/Water_Blade_Programs/BenSmith/SHETRAN_snow_4.5.2/'
    # software = 'C:/BenSmith/Shetran - Model_EasySetup - Snow/'
    software = 'C:/ProgramData/Water_Blade_Programs/BenSmith/SHETRAN_for_Windows_V4-5-3b/SHETRAN/'

    # --- LOAD IN THE OPTIMISATION PARAMETER TABLES ---

    tables, _ = pcal.read_multiple_tables_from_csv(Optimisation_Parameters_File)

    # Copy the flow and level data file to the run folder:
    file_params = pcal.find_table_from_list(tables, 'Data')
    flow_file_name = file_params.loc[file_params.iloc[:, 0] == 'Flow Data', 'File Name'].values[0]
    shutil.copy(os.path.join(Simulation_folder, flow_file_name), Run_Simulation_Folder)
    level_file_name = file_params.loc[file_params.iloc[:, 0] == 'Level Data', 'File Name'].values[0]
    if len(level_file_name) > 0:
        shutil.copy(os.path.join(Simulation_folder, level_file_name), Run_Simulation_Folder)

    # --- LOAD IN THE OBJECTIVE FUNCTION TABLE ---
    objective_params = pcal.find_table_from_list(tables, 'OBJECTIVE')
    obj_function_names, obj_function_direction = [], []
    for i in range(len(objective_params.iloc[:, 0])):
        if 't' in objective_params.iloc[i, 1].lower():
            obj_function_names.append(objective_params.iloc[i, 0])
            obj_function_direction.append(objective_params.iloc[i, 2])

    print(obj_function_names)
    print(obj_function_direction)

    # Create Study:
    study_storagepath = f"sqlite:///{Optimisation_output_folder}/Optimisation.db"
    study = optuna.create_study(# study_name=f'SHETRAN Multi-Objective Optimisation: {catchment}',
                                directions=obj_function_direction,  # list these for multioptimisation ['maximize', 'minimize'])
                                storage=study_storagepath, study_name="Study")  # Save the study object so that you can visualise it.
    study.set_metric_names(obj_function_names)  # Set the metric names so that they are shown in the visualisation and report.

    # Set the study parameters:
    study_parameters = partial(pcal.objective_SHETRAN_MultiObjecive,
                               Uncalibrated_Simulation_Folder=Run_Simulation_Folder,
                               Uncalibrated_LibraryFile_Name=f'{catchment}_LibraryFile.xml',
                               simulation_name=catchment,
                               Optimisation_Parameter_Tables=tables,
                               Optimisation_Tracker_path=Optimisation_Tracker_path,
                               Optimisation_output_folder=Optimisation_output_folder,
                               obj_function_results=obj_function_names,
                               Optimisation_simulation_start_date=Optimisation_simulation_start_date,
                               software=software,
                               blade=True,
                               print_timestep=TROUBLESHOOTING_print_timestep,
                               run_as_test=TROUBLESHOOTING_run_as_test,
                               keep_simulation=TROUBLESHOOTING_keep_simulation)

    # Run the optimisation within a try/finally statement as this allows us to kill it and still write the outputs:
    try:
        # Run the optimisation:
        study.optimize(study_parameters, n_trials=number_of_trials, n_jobs=number_of_jobs, show_progress_bar=True)

        # Once finished, check the performance and continue the optimisation twice more if necessary:
        best_trial = study.best_trials[0]  # In multi-objective, this is the first non-dominated trial
        performance = best_trial.values[0]  # Index depending on which objective you want to check

        # If there is a performance threshold (and it is a single objective optimisation), check whether to run again: 
        is_multiobjective = len(obj_function_direction) > 1

        if (not is_multiobjective) & (performance_threshold is not None):
            if performance < performance_threshold:
                print('Performance below threshold, continuing optimisation:')
                study.optimize(study_parameters, n_trials=number_of_trials, n_jobs=number_of_jobs, show_progress_bar=True)
        
    finally:  # This chunk will be run even if the optimisation is cancelled by cntr+C 

        # Write a optimisation report:
        pcal.build_optimisation_report(study.trials, obj_function_names, multiobjective=True).to_csv(
            os.path.join(Optimisation_output_folder, f'{catchment}_Optimisation Report.csv'), index=False)

        # If there is an old Optimisation Output folder, rename it with a number at the end (check for which number to use):
        Optimisation_Save_Folder = os.path.join(Simulation_folder, 'Optimisation_Outputs')
        if os.path.exists(Optimisation_Save_Folder):
            os.listdir(Simulation_folder)
            existing_folders = [f for f in os.listdir(Simulation_folder) if f.startswith('Optimisation_Outputs')]
            folder_numbers = []
            for folder in existing_folders:
                try:
                    folder_number = int(folder.split('_')[-1])
                    folder_numbers.append(folder_number)
                except:
                    pass
            if len(folder_numbers) == 0:
                new_folder_number = 1
            else:
                new_folder_number = max(folder_numbers) + 1
            Old_Optimisation_Folder_rename = os.path.join(Simulation_folder, f'Optimisation_Outputs_{new_folder_number}')
            os.rename(Optimisation_Save_Folder, Old_Optimisation_Folder_rename)

        # If there's no copy threshold (or it's a multi-objective calibration), save everything to the original folder:
        if (copy_threshold is None) or is_multiobjective:
            shutil.copytree(Optimisation_output_folder, Optimisation_Save_Folder)
        else:
            # Copy the Optimisation Report and Tracker to the storage folder:
            os.makedirs(Optimisation_Save_Folder)
            for f in [Optimisation_Tracker_path, f'{catchment}_Optimisation Report.csv', 'Optimisation.db']:
                shutil.copy(os.path.join(Optimisation_output_folder, f),
                            os.path.join(Optimisation_Save_Folder, f))

            # Move the library files and discharges for iterations with performances above the set threshold:
            #   (Don't take them all as it takes up too much space)
            optimisation_report = pd.read_csv(os.path.join(Optimisation_output_folder, f'{catchment}_Optimisation Report.csv'))
            iterations_with_high_nse = optimisation_report.loc[optimisation_report[performance_function] >= copy_threshold, 'Iteration'].values
            for iteration in iterations_with_high_nse:
                for f in [f'{catchment}_LibraryFile_No{iteration}.xml',
                          f'output_{catchment}_discharge_sim_regulartimestep_No{iteration}.txt']:
                    shutil.copy(os.path.join(Optimisation_output_folder, f),
                                os.path.join(Optimisation_Save_Folder, f))

        # Finally, remove the run folder:
        # optuna.delete_study(study_name="Study", storage=study_storagepath)
        
        # Close the storage connection by deleting the study object and forcing garbage collection
        study = None
        import gc
        gc.collect()
        
        if os.path.exists(Run_Simulation_Folder):
            shutil.rmtree(Run_Simulation_Folder)

        # # Log the catchment
        # with open(catchment_logger, 'a') as file:
        #     file.write(f"{catchment} \n")


"""
--- Copy Simulation back to Source Folder ---

If the simulations have not been copied across, comment out the main code 
above (leaving the user edits) and run the code below.

Be careful not to delete the original source optimisation files if these 
are already copied and there is not a copy on the optimisation machine!

Make sure that the next section is correctly commented / uncommented as needed.
"""

# continue_copy = True
# catchment = '39101'
# Simulation_folder = os.path.join(Simulation_parent_folder, catchment)
# Run_Simulation_Folder = os.path.join(Run_folder, catchment)
# Optimisation_output_folder = os.path.join(Run_Simulation_Folder, 'Optimisation')

# if not os.path.exists(os.path.join(Optimisation_output_folder, f'{catchment}_Optimisation Report.csv')):
#     answer = input(
#         "The Optimisation Report.csv does not exist in the optimisation computer. " \
#             "This means that it may have been copied over already and that running this code " \
#             "could delete the copy in the store without having the files stored on the optimisation machine. " \
#             "Would you like to continue? \n(y/n) \n " \
#             "It is recomended that you quickly check the folders to make sure that you are doing the right thing.")
#     if answer.lower() in ["y","yes"]:
#         print('Continuing with script...')
#     else:
#         continue_copy = False
#         print("Ending process, check that the folder retry")

# if continue_copy:
#     # If there is an old Optimisation Output folder, delete it:
#     Optimisation_Save_Folder = os.path.join(Simulation_folder, 'Optimisation_Outputs')
#     if os.path.exists(Optimisation_Save_Folder):
#         shutil.rmtree(Optimisation_Save_Folder)

#     # If there's no copy threshold (or it's a multi-objective calibration), save everything to the original folder:
#     if (copy_threshold is None):  # or (len(obj_function_direction) > 1)
#         shutil.copytree(Optimisation_output_folder, Optimisation_Save_Folder)
#     else:
#         # Copy the Optimisation Report and Tracker to the storage folder:
#         os.makedirs(Optimisation_Save_Folder)
#         for f in [f'{catchment}_Optimisation_Tracker.txt', f'{catchment}_Optimisation Report.csv']:
#             shutil.copy(os.path.join(Optimisation_output_folder, f),
#                         os.path.join(Optimisation_Save_Folder, f))

#         # Move the library files and discharges for iterations with performances above the set threshold:
#         #   (Don't take them all as it takes up too much space)
#         optimisation_report = pd.read_csv(os.path.join(Optimisation_output_folder, f'{catchment}_Optimisation Report.csv'))
#         iterations_with_high_nse = optimisation_report.loc[optimisation_report[performance_function] >= copy_threshold, 'Iteration'].values
#         for iteration in iterations_with_high_nse:
#             for f in [f'{catchment}_LibraryFile_No{iteration}.xml',
#                         f'output_{catchment}_discharge_sim_regulartimestep_No{iteration}.txt']:
#                 shutil.copy(os.path.join(Optimisation_output_folder, f),
#                             os.path.join(Optimisation_Save_Folder, f))

#     # Finally, remove the run folder:
#     if os.path.exists(Run_Simulation_Folder):
#         shutil.rmtree(Run_Simulation_Folder)

