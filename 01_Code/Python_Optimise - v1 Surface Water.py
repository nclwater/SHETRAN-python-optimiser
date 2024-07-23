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
If you keep getting identical objective function values, check that the library files are actually changing. If they're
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

# --- Define Paths ---
root = "O:/02_Simulations/Input_Simulation_para/"
Original_LibraryFile_Name = "28033_LibraryFile.xml"
simulation_name = "28033"

# Get the location of the SHETRAN executables. This depends on whether you're running on your laptop or Blade 1:
blade = True if 'CEG-B0' in os.environ['COMPUTERNAME'] else False
software = 'C:/ProgramData/Water_Blade_Programs/BenSmith/SHETRAN_snow_4.5.2/' if blade else "O:/03_SHETRAN_snow_4.5.2/"

# Load in the recorded flow data:
target_flow = load_recorded_flow(f"{root}NRFA_DailyFlows_{simulation_name}_19800101-20101231.txt")

# Create a directory for storing outputs:
if not os.path.exists(root + "Optimisation/"):
    os.makedirs(root + "Optimisation/")

# Create a file for holding statistics and tracking runs:
counter_path = root + "Optimisation/00_Optimisation_Tracker.txt"
with open(counter_path, "w") as c:
    c.write("Run,Soil Conductivity,Aquifer Conductivity,AoverP,Objective Function\n")


# --- Define Functions ---
def executeSHETRAN_multiparameter(trial):
    # This selects values for certain parameters, setups and edits the SHETRAN configuration, then runs SHETRAN,
    # calculates and returns an objective function.

    # Set the bounds for the experiments and choose a value for the run
    Soil_Conductivity = trial.suggest_float('Soil_Conductivity', 0, 50)
    Aquifer_Conductivity = trial.suggest_float('Aquifer_Conductivity', 0, 50)
    AoverP = trial.suggest_float('AoverP', 0, 1.5)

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

    print(f"{counter}: Soil Conductivity {Soil_Conductivity}, Aquifer Conductivity {Aquifer_Conductivity}, AoverP {AoverP}")

    # Make a new library file for the optimiser:
    new_library_file = os.path.join(sim_dir, Original_LibraryFile_Name.split(".")[0] + "_opt_" + str(counter) + ".xml")
    shutil.copy2(root + Original_LibraryFile_Name, new_library_file)

    # Set the simulation length:
    set_library_date(library_path=new_library_file, date="01/01/1986", start=False)

    # --- Edit the parameters ---

    # A Over P Ratio:
    o_line = "<VegetationDetail>3,Grass,1.5,1.0,1.0,0.6,0.5</VegetationDetail>"
    n_line = o_line.split(",")
    n_line[5] = str(AoverP)
    edit_xml_line(filepath=new_library_file, oldline=o_line, newline=",".join(n_line))

    # Soil_Conductivity
    o_line = "<SoilProperty>2,Sub_APM3&4_Moderately_productive_aquifer_through_pores_or_cracks,0.3,0.2,0.01,0.01,5.0</SoilProperty>"
    n_line = o_line.split(",")
    n_line[4] = str(Soil_Conductivity)
    edit_xml_line(filepath=new_library_file, oldline=o_line, newline=",".join(n_line))

    # Aquifer_Conductivity
    o_line = "<SoilProperty>1,Top_Medium(18%:clay:35%And:15%sandOr18%:clayAnd15%:sand:65%),0.439,0.01,12.061,0.0314,1.1804</SoilProperty>"
    n_line = o_line.split(",")
    n_line[4] = str(Aquifer_Conductivity)
    edit_xml_line(filepath=new_library_file, oldline=o_line, newline=",".join(n_line))

    # Run SHETRAN prepare:
    subprocess.call([software + "shetran-prepare-snow.exe", new_library_file])

    #  --- Run SHETRAN simulation ---

    successful_simulation = run_SHETRAN_skip_pause(exe_filepath=software + 'shetran.exe',
                                                   rundata_filepath=f"{sim_dir}rundata_{simulation_name}.txt",
                                                   print_timestep=True, force_continue=True)

    # --- Generate Objective Function Values ---

    if successful_simulation:
        # Load River Flow:
        sim_flow = load_shetran_regular_discharge(f"{sim_dir}output_{simulation_name}_discharge_sim_regulartimestep.txt", st="01/01/1980")
        p = obj_functions(recorded_discharge=target_flow, simulated_discharge=sim_flow, period=["1983-02-01", "1985-12-01"])
        Obj = p["KGE"][0]

    # Sometimes this fails, in which case return -100 values:
    else:
        Obj = -100

    # --- Tidy Up ---
    # Save discharge:
    shutil.copy2(f"{sim_dir}output_{simulation_name}_discharge_sim_regulartimestep.txt",
                 f"{root}Optimisation/output_{simulation_name}_discharge_sim_regulartimestep_No{counter}_{Obj}.txt")

    # Save Statistics:
    with open(counter_path, 'a') as file:
        file.write(f"{counter},{Soil_Conductivity},{Aquifer_Conductivity},{AoverP},{Obj}\n")

    # Print statistics to console:
    print(f"{counter}: Soil Conductivity {Soil_Conductivity}, Aquifer Conductivity {Aquifer_Conductivity}, AoverP {AoverP}, Objective Function {Obj}")

    # Remove the simulation folder if running in parallel
    if blade:
        shutil.rmtree(sim_dir)

    # Return objective function to optimise:
    return Obj


# --- Run Optimization ---

# --- 2. Optuna ---
# Create a study object and optimize
study = optuna.create_study(direction='maximize')
number_of_jobs = 28 if blade else 1
study.optimize(executeSHETRAN_multiparameter, n_trials=500, n_jobs=number_of_jobs, show_progress_bar=True)

# Print the best parameters
print('Best trial:')
trial = study.best_trial
print('Value: ', trial.value)
print('Params: ')
for key, value in trial.params.items():
    print(f'    {key}: {value}')
