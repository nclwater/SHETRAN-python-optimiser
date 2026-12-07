# SHETRAN Python Optimisation

Python tools for optimising SHETRAN hydrological model parameters with Optuna. The workflow supports flow-only, groundwater-level-only, and combined calibration, and can run simulations sequentially or across multiple catchments/processes.

## What is included

| File | Purpose |
| --- | --- |
| `01_Code/Python_Optimise - v3 CSV.py` | Single-catchment optimisation workflow written when developing code. |
| `01_Code/Python_Optimise_Functions.py` | Shared parameter-file, SHETRAN setup, simulation, objective-function, and reporting functions. |
| `01_Code/Run SHETRAN Optimisation.py` | Multi-process optimisation workflow for one or more catchments. |
| `01_Code/Run SHETRAN Group Optimisation.py` | Optimises a group of catchments with shared parameters. |
| `01_Code/Python_Optimise - Create Parameter Optimisation CSV.ipynb` | Builds an editable `<catchment>_Optimise_Parameters.csv` from a SHETRAN library file. |
| `01_Code/Optimisation Visualisation App.py` | Dash/Plotly app for exploring optimisation results. |
| `01_Code/SHETRAN_Optimise_env_export.yml` | Exported Conda environment used during development. |

## Requirements

- A working SHETRAN installation (ideally v4.6.4), including `SHETRAN-Prepare.exe` and `SHETRAN.exe` or the equivalent executables named in the scripts.
- A prepared SHETRAN catchment with a `<simulation name>_LibraryFile.xml` and all linked input files.
- Conda or Mamba.
- Python 3.8 for the most direct compatibility with the supplied Conda export.
- Access to external generic SHETRAN setup/visualisation modules referenced by `Python_Optimise_Functions.py`. *https://github.com/nclwater/SHETRAN-UK-Generic-Catchment-Setup-Scripts*

The repository scripts were developed on a local Windows PC and on a high-performance Windows environment. Paths and executable names are currently configured in the scripts and must be adapted for a different installation.


## Notes
- By using multiple objective functions the path to 'good' simulations is not as smooth and takes a few more simulations.
- Simulations are naturally more sensitive to ertain parameters over others. You will see this in the correlations between the parameter and the objective function. 
- For mediums with no groundwater, it is probably not worth going below 0.0001m/s.
- The Pearson's correlation is done using normalised timeseries. These are normalised over the calibration period. If they are normalised using the whole simulation (including the spinup) then the normalisation does not work well due to the discrepancy with the range of values as the simulaiton initialises.
- If the necessary components for a groundwater calibration are provided (recorded levels, element number, calibration start, and end dates) then the objective functions and levels outputs will be created. These will only be used if the level calibration options are set to True, else these are just for the user's reference.
- Level data should be a level (m) - not a depth - however this can be automatically converted using *GW_Datum_Adjuster*.
- The Optimisation_Tracker should start with Run as the first entry.
- Data paths can be left blank if data is in the same folder as the simulation files. (blank or ./ or will look for data in the simulation folder) . 
- Both data paths are indexed with the row/column names, so make sure these are correct.
- Groundwater level should be depth below ground surface (m).
matter how it is spelt etc.
- Adding in groundwater calibration will also affect the baseflow (if used in Optimisation_P_arameters.csv), which can cause simulations to crash.

## Prepare a simulation

1. Place a prepared SHETRAN catchment in a working folder.
2. Confirm that the library file is named in the form `<simulation name>_LibraryFile.xml`.
3. Confirm that every file referenced by the library file is present beside or relative to that library file.
4. Open `01_Code/Python_Optimise - Create Parameter Optimisation CSV.ipynb` and run `build_parameter_optimisation_file()` with the full library-file path.
5. Edit the generated `<simulation name>_Optimise_Parameters.csv`.


## Optimisation parameter file
The optimisation CSV is divided by `>`-prefixed section headings:

- `CALIBRATION DATA`
- `SOIL OPTIMISATION`
- `VEGETATION OPTIMISATION`
- `BASE FLOW BOUNDARY`
- `OBJECTIVE FUNCTIONS`

The parser assumes each section contains a header row followed by at least one row.


### Values

| Value | Meaning |
| --- | --- |
| `-9999` | Keep the original SHETRAN value; do not optimise this parameter. |
| `NA` | Cell is not applicable. |
| `-` | Cell is in use but intentionally left blank, for example a notes field. |


### Calibration data

The calibration table identifies observed flow and optional groundwater data.

- `Path`: Absolute or relative path to the data file. `./`, a blank path, or a path shorter than three characters normally means “use the simulation folder”.
- `File Name`: Name of the observed data file.
- `Calibration_Start_Date` and `Calibration_End_Date`: Use `dd/mm/yyyy` in the CSV.
- `Validation_Start_Date` and `Validation_End_Date`: Optional flow-validation period.
- `Calibration Element Number`: SHETRAN element number at the groundwater borehole. Use `0` for the outlet where appropriate.
- `GW_Datum_Adjuster`: Set to `0` when groundwater values are already depths below ground surface. Set it to a datum level to convert observed water levels above datum to depth below ground: depth = datum - observed level.

Recorded data filenames and table column names must match the values expected by the loader functions.

### Soil and vegetation parameters

Use the upper and lower bound rows generated by the notebook. Set both bounds to `-9999` or leave an unused parameter at its original value. Keep equal upper/lower bounds only where the parameter must remain fixed at that value.

For numerical parameters:

- Bounds spanning at least 100-fold, with a lower bound greater than 0 and less than 1, are sampled on a logarithmic scale.
- Other bounds are sampled linearly over a configurable number of steps.
- Avoid setting a residual water content higher than or equal to the saturated water content.

Soil and vegetation rows that are not used can be removed, but do not remove every row from a table.

### Base flow boundary

Base flow boundary flows are entered in **mm/day** in the parameter file. The scripts convert the values for use in SHETRAN.

The `Soil Numbers to Optimise` row identifies the soils affected by the boundary. Separate numbers with a semicolon, for example:

```text
2;3;7
```

Use a separator other than a comma in this field. The base-flow boundary format used by SHETRAN is described in the SHETRAN documentation; dates and times must match the expected boundary-file format.

The formatted Base Flow Boundary must have dates in the correct format:

_Bottom flow boundary: 2, m3s_\
_1980	1	1	0	0	0.0_\
_2080	12	30	0	0	0.0_

The baseflow boundary units are given in m/s as specified in VS17.


### Objective functions

Set `Use` to `True` or `False`. The code checks for the letter `t`, so the setting is not case-sensitive, but `True`/`False` is recommended.

Available metrics:

- `Flow_NSE`
- `Flow_KGE`
- `Level_RMSE`
- `Level_Pearsons_Coefficient`
- `Level_KGE`

Set `Direction` to `maximize` or `minimize`. The best way to maximise several metrics is to enable multiple metrics and leave the objective directions consistent with their definitions.

Only flow metrics require flow observations. Groundwater metrics require a level file, calibration element number, and groundwater calibration start/end dates. Validation data are reported rather than used to select calibration trials.


## Run catchment or group optimisation

Before running `Run SHETRAN Optimisation.py`:

- Set `Simulation_parent_folder`, `Run_folder`, `software`, `catchments`, `number_of_trials`, and `number_of_jobs`.
- Ensure the catchment folders contain the library file and `<catchment>_Optimise_Parameters.csv`.
- Keep each catchment parameter file consistent with the library-file and observation-file names.
- Do not have model files open while they are copied or removed.

Before running `Run SHETRAN Group Optimisation.py`:

- Set `storage_folder_group`, `run_folder`, `Group_Optimisation_Parameters_File`, and `catchments`.
- Confirm that each catchment has its own parameter CSV and observations in the catchment folder.
- The group parameter file defines the shared objective functions and optimisation strategy.

Run with:

```powershell
python "Run SHETRAN Optimisation.py"
python "Run SHETRAN Group Optimisation.py"
```

Parallelisation depends on sufficient memory and I/O capacity. Each trial copies, prepares, and runs an independent model.

## Outputs

Each optimisation produces output in an `Optimisation_Outputs` or `Optimisation` folder, including:

- `Optimisation Report.csv`: Trial iteration, sampled parameters, and objective values.
- `Optimisation.db`: Optuna SQLite storage for supported multi-catchment workflows.
- `Optimisation_Tracker.txt` or `.csv`: Trial history and performance summary.
- `<simulation>_Merged_Flows_No*.csv`: Merged observed/simulated flow timeseries where requested.
- `<simulation>_Merged_GW_levels_No*.csv`: Merged observed/simulated groundwater levels.
- Trial flow and groundwater output files.
- Optional retained trial simulation folders.

Failed simulations receive conservative/default penalty values so that Optuna can continue. These penalty values can be edited. The set ones are not necessarily the best. SHETRAN setup or runtime errors should be checked in the model and executable output as well as the optimisation tracker.

## Visualise results

Update the hard-coded paths in `01_Code/Optimisation Visualisation App.py`, then run:

```powershell
python "Optimisation Visualisation App.py"
```

Open `http://127.0.0.1:8050/` in a browser. The app expects an optimisation report and the corresponding parameter file in its configured folder structure.

## Troubleshooting

### SHETRAN access violation

An access violation can occur when saturated water content is equal to or below residual water content.

- Check both values in the soil optimisation table.
- Keep saturated water content strictly greater than residual water content.
- Use `TROUBLESHOOTING_run_as_test = True` to validate parameter generation before rerunning SHETRAN.

### Simulation freezes or fails

- Confirm that `SHETRAN-Prepare.exe` and `SHETRAN.exe` exist in `software`.
- Run one trial manually to verify the input model.
- Check whether files are open in another application.
- Confirm that trial folders and SHETRAN output paths are on a drive and file system that supports rapid writes.
- Groundwater calibration can affect base-flow behaviour and cause unstable trial models.

### Missing flow or groundwater output

- Verify that the objective function names match the supported metric names.
- Verify that the `Calibration Element Number` exists in the SHETRAN model.
- Ensure the level file contains usable values over the calibration period.
- Confirm that the simulation start date is compatible with the calibration and spin-up periods.

### Recorded data is not found

- Check `Path` and `File Name` in the `CALIBRATION DATA` table.
- Use an absolute path if the blank/`./` convention is ambiguous.
- Check date formats and no-entry values.
- River and groundwater data should not use a `9999` no-entry convention; the scripts expect `-9999`.

## Development notes

- Parameter sampling is dimensional: every additional optimised parameter multiplies the possible parameter combinations.
- Linear sampling is a bounded step grid; logarithmic sampling is selected only for values satisfying the bounds rule in `set_parameter_step_and_log()`.
- Pearson correlation for groundwater uses normalised calibration-period series.
- Multi-objective calibration can produce more Pareto-optimal solutions and fewer smooth improvements than a single objective.
- The scripts are research-oriented and contain catchment-specific and Blade-specific paths. Refactor them before deploying to a different environment.

## Contributing

Contributions to this code are welcome.

