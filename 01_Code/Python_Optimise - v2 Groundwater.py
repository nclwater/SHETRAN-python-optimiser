"""
--- Python Optimise Groundwater ---
--- Ben Smith ---------------------
--- 06/02/2024 --------------------


--- Notes ---
This script is similar to Python optimise, but focused on groundwater and is more developed.
It can also run in parallel on the blade (change the number of jobs at the bottom), though this is quite hard to kill,
you will just have to close the prompt. The file does a lot of printing out, this is to combat the SHETRAN pause, but
can be turned off.

This runs in env SHETRAN_Optimise
If you keep getting identical NSEs, check that the library files are actually changing. If they're
not, check that the 'o_line' is correct.

On Blade 1, map the master directory (containing 01/02/03...) to the O: drive. Then open the Anaconda Prompt and enter:
conda activate \ProgramData\Water_Blade_Programs\BenSmith\SHETRAN_Optimise
O:
python "01_Code\Python Optimise Groundwater.py"
"""

# --- Import Packages ---
from Python_Optimise_Functions import *
import optuna  # https://optuna.readthedocs.io/en/stable/installation.html
import time
import random

# --- Try Catchments 39034 39108 43021?


# --- Define Paths ---

root = "O:/02_Simulations/Input_Simulation_para_GW/"
Original_LibraryFile_Name = "28033_LibraryFile.xml"
simulation_name = "28033"

# Get the location of the SHETRAN executables. This depends on whether you're running on your laptop or Blade 1:
blade = True if 'CEG-B0' in os.environ['COMPUTERNAME'] else False
software = 'C:/ProgramData/Water_Blade_Programs/BenSmith/SHETRAN_snow_4.5.2/' if blade else "O:/03_SHETRAN_snow_4.5.2/"

# Load in the recorded flow data:
# target_level = pd.read_csv(root + "GreatThornsFarm.csv", header=[0], parse_dates=[0], dayfirst=True, index_col=0)
target_flow = load_recorded_flow(f"{root}NRFA_DailyFlows_{simulation_name}_19800101-20101231.txt")

# Create a directory for storing outputs:
if not os.path.exists(root + "Optimisation/"):
    os.makedirs(root + "Optimisation/")

# Create a file for holding statistics and tracking runs:
counter_path = root + "Optimisation/00_Optimisation_Tracker.txt"
with open(counter_path, "w") as c:
    c.write("Run,Baseflow Boundary,Aquifer Conductivity,GW_NSE,GW_RMSE\n")


# --- Define Functions ---
def executeSHETRAN_groundwater(trial):
    # This selects values for certain parameters, setups and edits the SHETRAN configuration, then runs SHETRAN,
    # calculates and returns an objective function.

    # Set the bounds for the experiments and choose a value for the run
    baseflowboundary = trial.suggest_float('baseflowboundary', -1.5, 1.5)  # mm/day, converted later to cumecs)
    Aquifer_Conductivity = trial.suggest_float('Aquifer_Conductivity', 0.0001, 50, log=False)

    # If running on the blade, we can parallelise the optimisation:
    if blade:
        # We need separate simulation folders for each iteration:
        r = str(random.randint(0, 100000))
        sim_dir = f"{root}sim_{r}/"
        os.makedirs(sim_dir)
        counter = r

        # Copy the library file and its linked inputs to the new folder:
        copy_library_inputs(library_filepath=root + Original_LibraryFile_Name, new_folder=sim_dir)

    else:
        sim_dir = root

        with open(counter_path, 'r') as c:
            lines = c.readlines()
            last_line = lines[-1].strip()
            counter = last_line.split(",")[0]
            counter = 0 if counter == 'Run' else int(counter) + 1

    print(f"{counter}: Baseflow Boundary {baseflowboundary} (cumecs), Aquifer Conductivity {Aquifer_Conductivity}")

    # Make a new library file for the optimiser:
    new_library_file = os.path.join(sim_dir, Original_LibraryFile_Name.split(".")[0] + "_opt_" + str(counter) + ".xml")
    shutil.copy2(root + Original_LibraryFile_Name, new_library_file)

    # Set the simulation length:
    set_library_date(library_path=new_library_file, date="01/01/1986", start=False)

    # --- Edit the parameters ---

    # Aquifer_Conductivity
    o_line = "<SoilProperty>2,Sub_APM3&4_Moderately_productive_aquifer_through_pores_or_cracks,0.3,0.2,35.45,0.01,5.0</SoilProperty>"
    n_line = o_line.split(",")
    n_line[4] = str(Aquifer_Conductivity)
    edit_xml_line(filepath=new_library_file, oldline=o_line, newline=",".join(n_line))

    # Run SHETRAN prepare:
    subprocess.call([software + "shetran-prepare-snow.exe", new_library_file])

    # ADD BASEFLOW BOUNDARY:
    bhb_add_SHETRAN_baseflow_boundary(vsdfilepath=f"{sim_dir}input_{simulation_name}_vsd.txt",
                                      frdfilepath=f"{sim_dir}input_{simulation_name}_frd.txt",
                                      bhbfilepath=f"{sim_dir}input_{simulation_name}_bhb.txt",
                                      rundatafilepath=f"{sim_dir}rundata_{simulation_name}.txt",
                                      bhb_times=["1980/01/01", "1990/10/30"],
                                      bhb_values=[mmPERday_to_cumecs(baseflowboundary),
                                                  mmPERday_to_cumecs(baseflowboundary)])
                                                  mmPERday_to_cumecs(baseflowboundary)])

    # Edit the visualisation plan to give daily groundwater levels and remove unnecessary outputs:
    vis_plan_filepath = f"{sim_dir}input_{simulation_name}_visualisation_plan.txt"
    for n in [6, 5, 4, 3, 1]:
        visualisation_plan_remove_item(item_number=n, vis_file_in=vis_plan_filepath)
    visualisation_plan_swap_line(old_line="GRID_OR_LIST_NO^7 : TIMES^8 : ENDITEM",
                                 new_line="GRID_OR_LIST_NO^7 : TIMES^9 : ENDITEM",
                                 file_in=vis_plan_filepath)
    visualisation_plan_swap_line(
        old_line="NUMBER^1 : NAME^ph_depth : BASIS^grid_as_grid : SCOPE^squares :  EXTRA_DIMENSIONS^none",
        new_line="NUMBER^1 : NAME^ph_depth : BASIS^grid_as_list : SCOPE^squares :  EXTRA_DIMENSIONS^none",
        file_in=vis_plan_filepath)

    #  --- Run SHETRAN simulation ---

    successful_simulation = run_SHETRAN_skip_pause(exe_filepath=software + 'shetran.exe',
                                                   rundata_filepath=f"{sim_dir}rundata_{simulation_name}.txt",
                                                   print_timestep=True, force_continue=True)

    # --- Generate Objective Function Values ---

    if successful_simulation:
        # Load groundwater level:
        #gwl = load_shetran_h5(h5_path=f'{sim_dir}output_{simulation_name}_shegraph.h5', element_number=130,
        #                      h5_variable='  1 ph_depth', start_date="01/01/1980")

        # Match dates between real and modelled:
        # levels = target_level.merge(gwl, left_index=True, right_index=True)
        sim_flow = load_shetran_regular_discharge(f"{sim_dir}output_{simulation_name}_discharge_sim_regulartimestep.txt", st="01/01/1980")

        # Get RMSE:
        p = obj_functions(recorded_discharge=target_flow, simulated_discharge=sim_flow, period=["1983-01-01", "1986-01-01"])
        RMSE = p["RMSE"][0]

        # Get NSE:  # This is the Groundwater Level NSE!
        Obj1 = p["KGE"][0]

        # Write groundwater level:
        #gwl.to_csv(
        #    f"{root}Optimisation/output_{simulation_name}_GroundwaterLevel_DailyTimestep_No{counter}_{RMSE}.csv")

    # Sometimes this fails, in which case return -100 values:
    else:
        RMSE = -100
        Obj1 = -100

    # --- Tidy Up ---
    # Save discharge:
    shutil.copy2(f"{sim_dir}output_{simulation_name}_discharge_sim_regulartimestep.txt",
                 f"{root}Optimisation/output_{simulation_name}_discharge_sim_regulartimestep_No{counter}_{Obj1}.txt")

    # Save Statistics:
    with open(counter_path, 'a') as file:
        file.write(f"{counter},{round(baseflowboundary, 4)}, {round(Aquifer_Conductivity, 4)},{Obj1},{RMSE}\n")

    # Print statistics to console:
    print(f"{counter}: Baseflow Boundary {baseflowboundary}, Aquifer Conductivity {Aquifer_Conductivity}, "
          f"GW_NSE {Obj1}, GW_RMSE {RMSE}")

    # Remove the simulation folder if running in parallel
    if blade:
        shutil.rmtree(sim_dir)

    # Return objective function to optimise:
    # return abs(RMSE)  # abs value returned so that we are minimizing to 0, not to -100.
    return Obj1


# --- Run Optimization ---

# --- 2. Optuna ---
# Create a study object and optimize
study = optuna.create_study(direction='maximize')  # minimize
number_of_jobs = 28 if blade else 1
study.optimize(executeSHETRAN_groundwater, n_trials=200, n_jobs=number_of_jobs, show_progress_bar=True)

# Print the best parameters
print('Best trial:')
trial = study.best_trial
print('Value: ', trial.value)
print('Params: ')
for key, value in trial.params.items():
    print(f'    {key}: {value}')
