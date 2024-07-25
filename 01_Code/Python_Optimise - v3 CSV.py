"""
--- Python Optimise Groundwater ---
--- Ben Smith ---------------------
--- 24/07/2024 --------------------

--- Notes ---


"""

# --- Import Packages ---
from Python_Optimise_Functions import *
import re
import optuna  # https://optuna.readthedocs.io/en/stable/installation.html

root = 'O:/02_Simulations/Fortran Comparison/'

Original_LibraryFile_Path = root + '1001_APM_original/'
Original_LibraryFile_Name = '1001_LibraryFile.xml'

new_simulation_folder = 'O:/02_Simulations/Fortran Comparison/1001_APM - PyCal/'
simulation_name = "1001"

counter_path = new_simulation_folder + "00_Optimisation_Tracker.txt"
with open(counter_path, "w") as c:
    c.write("Run,Baseflow Boundary,Aquifer Conductivity,GW_NSE,GW_RMSE\n")

# Get the location of the SHETRAN executables. This depends on whether you're running on your laptop or Blade 1:
blade = True if 'CEG-B0' in os.environ['COMPUTERNAME'] else False
software = 'C:/ProgramData/Water_Blade_Programs/BenSmith/SHETRAN_snow_4.5.2/' if blade else "O:/03_SHETRAN_snow_4.5.2/"

# ---  Load in the csv file containing the optimisation parameter values ---
file_path = "O:/02_Simulations/Fortran Comparison/Python Optimise Parameters.csv"
tables, table_names, _ = read_multiple_tables_from_csv(file_path)

# Load in the recorded flow data:
# target_level = pd.read_csv(root + "GreatThornsFarm.csv", header=[0], parse_dates=[0], dayfirst=True, index_col=0)
data_params = find_table_from_list(tables, table_names, 'Data')
# flow_path = '/'.join(data_params.loc[data_params.iloc[:,0]=='flow data',['Path','File Name']].values[0]).replace('//','/')
target_flow = load_recorded_flow(new_simulation_folder + data_params.loc[data_params.iloc[:, 0] == 'Flow Data', 'File Name'].values[0])

# # 0. Copy simulation files from existing folder to new (based on Original LibraryFile):
# copy_library_inputs(library_filepath=Original_LibraryFile_Path + Original_LibraryFile_Name,
#                     new_folder=root + '1001_APM - PyCal')

# Get the library file lines:
with open(os.path.join(Original_LibraryFile_Path, Original_LibraryFile_Name), 'r') as file:
    librarylines = file.readlines()

# 1. Check each group to see how many entries there are, and to get the numbers of each soil type:
soil_params = find_table_from_list(tables, table_names, 'Soil')

# Get a list of the soils that need changing:
soil_numbers = soil_params['Soil Number'].unique()

# Set up the function for optimising:
def executeSHETRAN_csvootimiser(trial):

    with open(counter_path, 'r') as c:
        lines = c.readlines()
        last_line = lines[-1].strip()
        counter = last_line.split(",")[0]
        counter = 0 if counter == 'Run' else int(counter) + 1

    # 0.1 Create an optimised library file:
    new_library_file = os.path.join(new_simulation_folder,
                                    Original_LibraryFile_Name.split(".")[0] + "_opt_" + str(counter) + ".xml")
    shutil.copy2(os.path.join(Original_LibraryFile_Path, Original_LibraryFile_Name), new_library_file)

    # Shorten the simulation:
    set_library_date(library_path=new_library_file, date="01/01/1986", start=False)

    for sn in soil_numbers:
        libline = [l for l in librarylines if l.startswith(f'<SoilProperty>{sn},')][0]
        libline_values = re.sub(r'SoilProperty|[<>/\n]', '', libline).split(',')
        # new_libline = f'<SoilProperty>{sn},Top_Coarse(18%:clayAnd:65%sand),0.403,0.025,60.0,0.0383,1.3774</SoilProperty>\n'
        new_libline = ''
        for p in range(len(libline_values)):
            parameter = set_trial_parameters(
                soil_params.columns[p+2].replace(' ', '_'),
                soil_params[(soil_params['Soil Number'] == sn) & (soil_params['Upper or Lower Bound'] == 'Lower')][soil_params.columns[p+2]].values[0],
                soil_params[(soil_params['Soil Number'] == sn) & (soil_params['Upper or Lower Bound'] == 'Upper')][soil_params.columns[p+2]].values[0],
                libline_values[p], trial)

            new_libline = ','.join([new_libline, parameter])
        # Add on the xml closer and remove unneeded decimals (so that the soil numbers match):
        new_libline = f'<SoilProperty>{new_libline}</SoilProperty>\n'.replace('>,', '>').replace('.0,', ',')

        # Change these parameters in the library file:
        edit_xml_line(filepath=new_library_file, oldline=libline, newline=new_libline)


    # Run SHETRAN prepare:
    subprocess.call([software + "shetran-prepare-snow.exe", new_library_file])

    # # Edit the visualisation plan to give daily groundwater levels and remove unnecessary outputs:
    # vis_plan_filepath = f"{new_simulation_folder}input_{simulation_name}_visualisation_plan.txt"
    # for n in [6, 5, 4, 3, 1]:
    #     visualisation_plan_remove_item(item_number=n, vis_file_in=vis_plan_filepath)

    #  --- Run SHETRAN simulation ---
    print('RUN SHETRAN')
    os.chdir(software)  # For some reason SHETRAN often needs to be run from the software path!
    successful_simulation = run_SHETRAN_skip_pause(
        exe_filepath='shetran.exe',
        rundata_filepath=f"{new_simulation_folder}rundata_{simulation_name}.txt",
        print_timestep=True, force_continue=True)

    # --- Generate Objective Function Values ---
    if successful_simulation:
        sim_flow = load_shetran_regular_discharge(
            f"{new_simulation_folder}output_{simulation_name}_discharge_sim_regulartimestep.txt", st="01/01/1980")
        p = obj_functions(recorded_discharge=target_flow, simulated_discharge=sim_flow,
                          period=["1983-01-01", "1986-01-01"])
        obj_out = p['KGE'][0]
    else:
        obj_out = -100

    # --- Tidy Up ---

    # Save discharge:
    shutil.copy2(f"{new_simulation_folder}output_{simulation_name}_discharge_sim_regulartimestep.txt",
                 f"{root}Optimisation/output_{simulation_name}_discharge_sim_regulartimestep_No{counter}_{obj_out}.txt")

    # Save Statistics:
    with open(counter_path, 'a') as file:
        file.write(f"{counter}\n")

    # Print statistics to console:
    print(f"{counter}, obj_out")

    # Return objective function to optimise:
    return obj_out



# --- Run Optimization ---

# Create a study object and optimize
study = optuna.create_study(direction='maximize')  # minimize
number_of_jobs = 28 if blade else 1
study.optimize(executeSHETRAN_csvootimiser, n_trials=3, n_jobs=number_of_jobs, show_progress_bar=True)

# Print the best parameters
print('Best trial:')
trial = study.best_trial
print('Value: ', trial.value)
print('Params: ')
for key, value in trial.params.items():
    print(f'    {key}: {value}')
