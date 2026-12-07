"""
This script will allow you to visualise the Optimisation_Report.csv interactively.
Run the script and paste the default IPN into your browser: http://127.0.0.1:8050/
Change the path to the csv file below.

The groundwater level file needs to be identified properly, this currently looks for a file with GW in the title, which is bad.

This does assume that all files and folders follow the default (completed) optimisation structure.

As a user, you should edit the 'root', and the crop the simulation performances to the desired values.

TODO:
- Change the plots so that they only show the calibration/validation period.
"""

# -------------------------------------------------
# ----------------- Preamble & Load ---------------
# -------------------------------------------------
import dash
from dash import dcc, html, Input, Output, State
import plotly.express as px
import plotly.graph_objs as go
import warnings
import os
# import tkinter as tk
# import dash_daq as daq
# import base64
# from dash.dependencies import
# import pandas as pd
# from tkinter import filedialog

# Load in the standard SHETRAN functions
import sys

sys.path.append("I:/SHETRAN_GB_2021/01_Scripts/SHETRAN_UK_Generic_Catchment_Setup_Scripts/")
import Functions_Model_Visualisation as sf
from Python_Optimise_Functions import *

# --- Set the path to the Optimise_Parameters.csv --- CHANGE AS REQUIRED ---
# op_params = r'S:/02 - Python Optimiser/02_Simulations/39101/39101_Optimise_Parameters.csv'
# op_params = r'S:/02 - Python Optimiser/02_Simulations/39065/39065_Optimise_Parameters.csv'
# op_params = r"S:\02 - Python Optimiser\02_Simulations\PhD Simulations\SHETRAN_GB_PyCal_SWGW - 43018\43018_Optimise_Parameters.csv"
# op_params = r"S:\10 - LEEP\02 - 42027 APM pycal - SW\42027_Optimise_Parameters.csv"
# op_params = r"I:\SHETRAN_GB_2021\04_Historical_Simulations\SHETRAN_UK_APM_Historical_HADUK_PyCal\1001\1001_Optimise_Parameters.csv"
# op_params = "S:/11 - Anglian Water Catchments (HEIF Grant 2025)/PyCal/New setup with superficials/34011/34011_Optimise_Parameters.csv"
op_params = '"S:/02 - Python Optimiser/02_Simulations/Case Study Catchments/Chalks/Chalk_Group_Optimise_Parameters.csv"'
root = os.path.dirname(op_params)
# ---

# Load in the Optimisation report:
# root_opt = os.path.join(root, 'Optimisation_Outputs')
# df = pd.read_csv(os.path.join(root_opt, "Optimisation Report.csv"))
root_opt = os.path.join(root, 'Optimisation_Outputs_5000')
df = pd.read_csv(os.path.join(root_opt, "Chalks_Optimisation Report.csv"))

# Get all parameter columns except sim number and performance:
performance_cols = ['Flow_NSE', 'Flow_KGE', 'Level_RMSE', 'Level_Pearsons Coefficient', 'Level_KGE']
performance_cols = [c for c in df.columns if c in performance_cols]
param_cols = [col for col in df.columns if col not in ['Iteration'] + performance_cols]

# Crop the broken simulations:
df = df[df[performance_cols[0]] != -100]

# Crop the simulations that do not perform well enough to justify visualising:
if 'Flow_NSE' in performance_cols:
    df = df[df['Flow_NSE'] >= 0.5]
if 'Flow_KGE' in performance_cols:
    df = df[df['Flow_KGE'] >= 0.5]
if 'Level_RMSE' in performance_cols:
    df = df[abs(df['Level_RMSE']) <= 10]
if 'Level_KGE' in performance_cols:
    df = df[df['Level_KGE'] >= 0.0]

if len(df) == 0:
    warnings.warn(
        'The Optimisation Report shows that there are no simulations that meet the performance standards '
        'for visualisation. Check the Optimisation Report and consider making the performance crop less severe.')

# --- List the files in the folders ---------------
root_files = os.listdir(root)
root_opt_files = os.listdir(root_opt)

# --- Find the recorded flow and level paths ------
tables, _ = read_multiple_tables_from_csv(op_params)
data_params = find_table_from_list(tables, 'Data')

# Load in the Optimise_Parameters.csv to get the filepaths of the recorded inputs:
try:
    flow_file_path = data_params.loc[data_params.iloc[:, 0] == 'Flow Data', 'Path'].values[0]
    flow_file_name = data_params.loc[data_params.iloc[:, 0] == 'Flow Data', 'File Name'].values[0]
    flow_file_path = flow_file_path if len(flow_file_path) > 2 else root
    recorded_sw_path = os.path.join(flow_file_path, flow_file_name)
except:
    print('Recorded flow path not found in Optimise_Parameters.csv - instead looking in root folder.')
    recorded_sw_path = []
    recorded_sw_path.extend([os.path.join(root, f) for f in root_files])
    recorded_sw_path.extend([os.path.join(root_opt, f) for f in root_opt_files])
    recorded_sw_path = [f for f in recorded_sw_path if 'NRFA' in f][0]

try:
    level_file_name = data_params.loc[data_params.iloc[:, 0] == 'Level Data', 'File Name'].values[0]
    if len(level_file_name) > 0:
        recorded_gw_path = data_params.loc[data_params.iloc[:, 0] == 'Level Data', 'Path'].values[0]
        recorded_gw_path = recorded_gw_path if len(recorded_gw_path) > 2 else root
        recorded_gw_path = os.path.join(recorded_gw_path, level_file_name)
except:
    print('Groundwater path not found in Optimise_Parameters.csv - instead looking in root folder.')
    recorded_gw_path = [f for f in root_files if ('QC_' in f) or ('GW' in f)]
    recorded_gw_path = [f for f in recorded_gw_path if '.csv' in f]
    recorded_gw_path = os.path.join(root, recorded_gw_path[0])
recorded_gwlevel_present = True if len(level_file_name) > 0 else False

# --- Get the model start date from library file --
lib_path = [f for f in root_opt_files if 'LibraryFile' in f]
# If there is a library file in the optimisation folder, this will most probably have the correct start date.
if len(lib_path) > 0:
    simulation_start = sf.get_library_date(os.path.join(root_opt, lib_path[0]), start=True)
    print(f'Simulation start date taken from optimisation library file: {simulation_start}')
# If there is not then check in the root folder for the default simulation start date:
else:
    lib_path = [f for f in root_files if 'LibraryFile' in f]
    simulation_start = sf.get_library_date(os.path.join(root, lib_path[0]), start=True)
    print(f'Simulation start date taken from root library file: {simulation_start}')


# Get the file name structure of discharge and GW levels:
discharge_struc = [f for f in root_opt_files if '_discharge_sim_regulartimestep_No' in f][0]
discharge_struc = discharge_struc.split('_No')[0]
gwlevel_struc = [f for f in root_opt_files if '_GWlevel_sim_regulartimestep_No' in f]
gw_results_present = True if len(gwlevel_struc) > 0 else False
if gw_results_present:
    gwlevel_struc = gwlevel_struc[0].split('_No')[0]
    # Load in the adjustment needed to swap level to depth:
    GW_datum_adjuster = data_params.loc[data_params.iloc[:, 0] == 'Level Data', 'GW_Datum_Adjuster'].values[0]

Simulation_Name = discharge_struc.split('_')[1]

# -------------------------------------------------
# ----------------- START THE APP -----------------
# -------------------------------------------------
app = dash.Dash(__name__)

app.layout = html.Div([
    html.H1("SHETRAN Optimisation Visualisation Tool", style={"textAlign": "center"}),

    # ----------------- FOLDER INPUT ---
    # This doesn't work currently as I cannot work out how to get the folder, rather than the file, small gains.
    # html.I("Use the button below to upload Optimisation Report.csv:"),
    # dcc.Upload(
    #     id='upload-data',
    #     children=html.Button('Upload Optimisation Report.csv'),
    #     multiple=False, style={'padding': 10}
    # ),
    # html.Div(id='file-info'),

    # ----------------- OPTIMISATION TABLE ---
    html.H2("Optimisation Report"),
    dash.dash_table.DataTable(df.to_dict("records"), [{"name": i, "id": i} for i in df.columns],
                              id='table', page_size=10, sort_action="native"),

    # ----------------- PARAMETER SCATTER PLOT ---
    html.H2("Parameter Visualisation", style={'padding': 5}),
    html.P("Use the buttons below to choose which parameters to display. You can choose which objective function you "
           "would like to use to colour the data points. Each point represents an optimisation simulation"),

    html.Div([
        html.Label("X-Axis Parameter"),
        dcc.Dropdown(id='x-param', options=[{'label': c, 'value': c} for c in param_cols], value=param_cols[0]),
    ], style={'width': '30%', 'display': 'inline-block', 'padding': 5}),
    html.Div([
        html.Label("Y-Axis Parameter"),
        dcc.Dropdown(id='y-param', options=[{'label': c, 'value': c} for c in param_cols], value=param_cols[1]),
    ], style={'width': '30%', 'display': 'inline-block', 'padding': 5}),
    html.Div([
        html.Label("Performance Metric"),
        dcc.Dropdown(id='point-colour', options=[{'label': c, 'value': c} for c in performance_cols],
                     value=performance_cols[0]),
    ], style={'width': '30%', 'display': 'inline-block', 'padding': 5}),

    dcc.Graph(id='scatter-plot'),

    # html.Div([
    #     html.Label("Test"),
    #     dcc.Dropdown(id="dropdown", options=[{"label": x, "value": x} for x in folders],
    #                  value=folders[0]),
    # ], style={'width': '50%', 'display': 'inline-block'}),

    # html.Hr(),  # style={'borderWidth': "5vh", "width": "100%", "backgroundColor": "#AB87FF","opacity": "unset", "opacity":"1"}

    # ----------------- CATCHMENT TIMESERIES SECTION ---
    html.H2("Catchment Timeseries", style={'marginTop': 25}),
    html.P("Use the following two graphs to plot the discharges and groundwater levels from the optimisation "
           "simulations. Note that there may be a lot of these and so they may take some time to display."),

    html.Div([
        html.Label("Plot Simulated Flows:"),
        dcc.RadioItems(
            id='true-false-toggle-sw',
            options=[
                {'label': 'True', 'value': True},
                {'label': 'False', 'value': False}
            ],
            value=False,  # default value
            labelStyle={'display': 'inline-block', 'margin-right': '10px'}
        ),
        html.Label("Plot Simulated Groundwater Levels:"),
        dcc.RadioItems(
            id='true-false-toggle-gw',
            options=[
                {'label': 'True', 'value': True},
                {'label': 'False', 'value': False}
            ],
            value=False,  # default value
            labelStyle={'display': 'inline-block', 'margin-right': '10px'}
        )
    ]),


    # html.Div([
    #     daq.BooleanSwitch(id='my-boolean-switch', on=False),
    #     html.Div(id='boolean-switch-output-1')]),

    # ----------------- STACKED TIMESERIES ---
    # dcc.Graph(figure=fig_all_sw, style={'width': '50%', 'display': 'inline-block'}),
    # dcc.Graph(figure=fig_all_gw, style={'width': '50%', 'display': 'inline-block'}),
    # html.Br(),
    html.Div([dcc.Graph(id='timeseries-plot-sw-all')], style={'width': '50%', 'display': 'inline-block'}),
    html.Div([dcc.Graph(id='timeseries-plot-gw-all')], style={'width': '50%', 'display': 'inline-block'}),

    # ----------------- SIMULATION SELECTION ---
    html.I("Use the dropdown menu to select which simulation number you would like to plot."),
    html.Br(),
    html.Div([
        dcc.Dropdown(id='sim-no', value=df.Iteration.iloc[0],
                     options=[{'label': c, 'value': c} for c in [str(a) for a in df.Iteration]])],
        style={'width': '20%', 'display': 'inline-block'}),
    html.Br(),  # New row

    # ----------------- SELECTED TIMESERIES ---
    html.Div([dcc.Graph(id='timeseries-plot-sw')], style={'width': '50%', 'display': 'inline-block'}),
    html.Div([dcc.Graph(id='timeseries-plot-gw')], style={'width': '50%', 'display': 'inline-block'}),

])


# -------------------------------------------------
# ----------------- SET FUNCTIONS -----------------
# -------------------------------------------------

# --- FUNCTION ---- PARAMETER SCATTER PLOT ---
@app.callback(
    Output('scatter-plot', 'figure'),
    Input('x-param', 'value'),
    Input('y-param', 'value'),
    Input('point-colour', 'value')
)
def update_graph(x_param, y_param, point_colour):
    # fig = px.strip(df, x='day', y='total_bill', color="day").update_traces(jitter=1)
    df_sorted = df.sort_values(by=[point_colour])
    fig = px.scatter(df_sorted, x=x_param, y=y_param, color=point_colour, color_continuous_scale='Viridis',
                     hover_name='Iteration',  # hover_data=['Iteration'], # title="Model Performance"
                     labels={
                         x_param: x_param.replace('_', ' ').title().replace('M/Day', 'm/day'),
                         y_param: y_param.replace('_', ' ').title().replace('M/Day', 'm/day'),
                         point_colour: point_colour.replace('_', ' ').title().replace('M/Day', 'm/day').replace(
                             'Rmse','RMSE').replace('Kge', 'KGE').replace('Nse', 'NSE'),
                         # 'Iteration': 'Simulation Number'
                     })  # .update_traces(jitter=1)
    return fig


# --- FUNCTION ---- STACKED TIMESERIES ---
@app.callback(
    Output('timeseries-plot-sw-all', 'figure'),
    Input('true-false-toggle-sw', 'value')
)
def update_stacked_graph_sw(plot_or_not):

    fig_all_sw = go.Figure()
    # Update layout properties:
    fig_all_sw.layout['xaxis'] = dict(title=dict(text='Date'))
    fig_all_sw.layout['yaxis'] = dict(title=dict(text='Flow (cumecs)'))
    fig_all_sw.update_layout(title_text=f"Catchment Discharge<br><i>({os.path.basename(recorded_sw_path)})</i>")
    if plot_or_not:
        flow_csv_files = [f for f in root_opt_files if '_discharge_sim_regulartimestep_' in f]
        for file in flow_csv_files:
            print('Loading discharge files...')
            # Only load if the files are not cropped from the df:
            file_no = int(file.split('_No')[1].split('.')[0])
            if file_no in df.Iteration:
                try:
                    sw = sf.load_shetran_discharge(os.path.join(root_opt, file), simulation_start)
                    fig_all_sw.add_trace(
                        go.Scatter(x=sw.index, y=sw.Flow, mode='lines', name=file.split('_')[-1].split('.')[0],
                                   line=dict(color="#D3D3D3"), opacity=.4))
                except Exception as e:
                    print(f"Error processing {file}: {e}")
                    continue
            print('Finished loading discharge files.')
        # Add the Recorded data:
        sw = sf.load_discharge(recorded_sw_path)
        fig_all_sw.add_trace(
            go.Scatter(x=sw.index, y=sw.Flow, mode='lines', name=file.split('_')[-1].split('.')[0],
                       # line=dict(color="darkblue")
                       ))
        fig_all_sw.update_layout(showlegend=False)
    return fig_all_sw

@app.callback(
    Output('timeseries-plot-gw-all', 'figure'),
    Input('true-false-toggle-gw', 'value')
)
def update_stacked_graph_gw(plot_or_not):
    fig_all_gw = go.Figure()
    fig_all_gw.layout['xaxis'] = dict(title=dict(text='Date'))
    fig_all_gw.layout['yaxis'] = dict(title=dict(text='Groundwater Level (mbgl)'))
    fig_all_gw.update_layout(title_text=f"Depth to Groundwater<br>"
                                        f"<i>({os.path.basename(recorded_gw_path)})</i>")
    fig_all_gw.add_hline(y=0, line=dict(color='darkgreen'))
    fig_all_gw.update_yaxes(autorange="reversed")
    if plot_or_not:
        level_csv_files = [f for f in root_opt_files if '_GWlevel_sim_regulartimestep_' in f]
        for file in level_csv_files:
            # Only load if the files are not cropped from the df:
            file_no = int(file.split('_No')[1].split('.')[0])
            print('Loading groundwater files...')
            if file_no in df.Iteration:
                try:
                    gw = sf.load_shetran_regular_groundater_level(os.path.join(root_opt, file), simulation_start)
                    fig_all_gw.add_trace(
                        go.Scatter(x=gw.index, y=gw.Level, mode='lines', name=file.split('_')[-1].split('.')[0],
                                   line=dict(color="#D3D3D3"), opacity=.4))
                except Exception as e:
                    print(f"Error processing {file}: {e}")
                    continue
            print('Finished loading groundwater files.')
        # Add the Recorded data:
        gw = sf.load_recorded_groundwater_level(recorded_gw_path)
        gw = float(GW_datum_adjuster) - gw
        fig_all_gw.add_trace(
            go.Scatter(x=gw.index, y=gw.Level, mode='lines', name=file.split('_')[-1].split('.')[0],
                       # line=dict(color="black")
                       ))
        # Update layout properties:
        fig_all_gw.update_layout(showlegend=False)

    return fig_all_gw

# --- FUNCTION ---- SIMULATION SELECTION (flows) ---
@app.callback(
    Output('timeseries-plot-sw', 'figure'),
    # Input('root', 'value'),  # root-path
    Input('sim-no', 'value')
)
def update_timeseries_sw(sim_no):
    # sim_df = pd.read_csv(f'{root}output_43018_discharge_sim_regulartimestep_No{sim_no}.txt')

    if sim_no is not None:  # If the input number is deleted then this will temporarily be None and return an error

        # Add the paths to the optimisation flows:
        paths = {'NRFA Flow': recorded_sw_path,
                 'SHETRAN Flow': os.path.join(root_opt, f'{discharge_struc}_No{sim_no}.txt')}

        # Add paths to previously run SHETRAN simulations if these exist:
        extra_paths = {}
        SHE_APM = f'I:/SHETRAN_GB_2021/04_Historical_Simulations/SHETRAN_UK_AMP_Historical/{Simulation_Name}/{discharge_struc}.txt'
        SHE_autocal = f'I:/SHETRAN_GB_2021/06_Autocalibration/complete-set-of-simulations/{Simulation_Name}/{discharge_struc}.txt'
        if os.path.exists(SHE_APM):
            extra_paths['SHETRAN APM'] = SHE_APM
        if os.path.exists(SHE_autocal):
            extra_paths['SHETRAN Autocal'] = SHE_autocal

        # Plot the figure:
        fig = sf.plot_flow_datasets(paths, sim_start_date=simulation_start)
        # Add the additional flows to the figure:
        fig = sf.plot_flow_datasets(extra_paths, sim_start_date=None, Figure_input=fig)

    else:
        fig = go.Figure()
        fig.update_layout(title='Choose a simulation to display.')

    return fig


# --- FUNCTION ---- SIMULATION SELECTION (groundwater) ---
@app.callback(
    Output('timeseries-plot-gw', 'figure'),
    # Input('root', 'value'),  # root-path
    Input('sim-no', 'value')
)
def update_timeseries_gw(sim_no):
    # sim_df = pd.read_csv(f'{root}output_43018_discharge_sim_regulartimestep_No{sim_no}.txt')

    if sim_no is not None:  # If the input number is deleted then this will temporarily be None and return an error

        # If there is recorded and modelled groundwater, create a figure:
        if recorded_gwlevel_present and gw_results_present:
            paths = {'Recorded Depth': recorded_gw_path,
                     'Modelled Depth': os.path.join(root_opt, f'{gwlevel_struc}_No{sim_no}.txt')}

            fig = sf.plot_groundwater_level_datasets(paths, sim_start_date=simulation_start, datum_adjustment=GW_datum_adjuster)
            fig.update_layout(title='Groundwater Levels')

        else:
            fig = go.Figure()
            fig.update_layout(title='Recorded and/or modelled groundwater timeseries are not present in folder.')

    else:
        fig = go.Figure()
        fig.update_layout(title='Choose a simulation to display.')

    return fig


# --- RUN ---
if __name__ == '__main__':
    app.run_server(debug=True)
