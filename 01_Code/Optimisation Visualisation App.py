"""
This script will allow you to visualise the Optimisation_Report.csv interactively.
Run the script and paste the default IPN into your browser: http://127.0.0.1:8050/
Change the path to the csv file below.
"""
import os
import dash
from dash import dcc, html
from dash.dependencies import Input, Output
import pandas as pd
import plotly.express as px

# Load in the standard SHETRAN functions
import sys
sys.path.append("I:/SHETRAN_GB_2021/01_Scripts/Other/OFFLINE Generic Catchment Setup Script/")
import SHETRAN_Post_Simulation_Functions as sf

# --- Load your CSV --- CHANGE PATH AS REQUIRED ---
root = "S:/02 - Python Optimiser/02_Simulations/PhD Simulations/SHETRAN_GB_PyCal_GW - 43018 - test/"
df = pd.read_csv(os.path.join(root, "Optimisation_Outputs/Optimisation Report.csv"))
# ---

# --- List the files in the folders ---------------
root_files = os.listdir(root)
root_opt_files = os.listdir(os.path.join(root, 'Optimisation_Outputs'))

# --- Get the model start date from library file --
lib_path = [f for f in root_opt_files if 'LibraryFile' in f]
# If there is a library file in the optimisation folder, this will most probably have the correct start date.
if len(lib_path) > 0:
    simulation_start = sf.get_library_date(os.path.join(root, 'Optimisation_Outputs', lib_path[0]), start=True)
    print(f'Simulation start date taken from optimisation library file: {simulation_start}')
# If there is not then check in the root folder for the default simulation start date:
else:
    lib_path = [f for f in root_files if 'LibraryFile' in f]
    simulation_start = sf.get_library_date(os.path.join(root, lib_path[0]), start=True)
    print(f'Simulation start date taken from root library file: {simulation_start}')


# Get all parameter columns except sim number and performance
performance_cols = ['Flow_NSE', 'Flow_KGE', 'Level_RMSE', 'Level_Pearsons Coefficient', 'Level_KGE']
performance_cols = [c for c in df.columns if c in performance_cols]
param_cols = [col for col in df.columns if col not in ['Iteration'] + performance_cols]

# Crop the broken simulations:
df = df[df[performance_cols[0]] != -100]

app = dash.Dash(__name__)

app.layout = html.Div([
    html.H1("SHETRAN Optimisation Visualisation Tool", style={"textAlign": "center"}),


    # ----------------- FOLDER INPUT ---
    html.P("Use the button below to upload Optimisation_Report.csv:"),
    dcc.Upload(
        id='upload-data',
        children=html.Button('Upload CSV'),
        multiple=False
    ),
    html.Div(id='file-info'),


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

    # ----------------- STACKED TIMESERIES ---
    html.Div([dcc.Graph(id='timeseries-plot-sw-all')], style={'width': '50%', 'display': 'inline-block'}),
    html.Div([dcc.Graph(id='timeseries-plot-gw-all')], style={'width': '50%', 'display': 'inline-block'}),

    # ----------------- SIMULATION SELECTION ---
    html.I("Use the dropdown menu to select which simulation number you would like to plot."),
    html.Br(),
    html.Div([
        dcc.Dropdown(id='sim-no', value='1',
                     options=[{'label': c, 'value': c} for c in [str(a) for a in range(len(df))]])],
        style={'width': '20%', 'display': 'inline-block'}),
    html.Br(),  # New row

    # ----------------- SELECTED TIMESERIES ---
    html.Div([dcc.Graph(id='timeseries-plot-sw')], style={'width': '50%', 'display': 'inline-block'}),
    html.Div([dcc.Graph(id='timeseries-plot-gw')], style={'width': '50%', 'display': 'inline-block'}),

])

# @app.callback(
#     Output('root-path', 'value'),
#     Input('upload-data', 'value')
# )
# def set_root_path(upload_data):
#     root = upload_data
#     return root


# --- FIGURE --- scatter-plot ---
@app.callback(
    Output('scatter-plot', 'figure'),
    Input('x-param', 'value'),
    Input('y-param', 'value'),
    Input('point-colour', 'value')
)
def update_graph(x_param, y_param, point_colour):
    fig = px.scatter(df, x=x_param, y=y_param, color=point_colour, color_continuous_scale='Viridis',
                     hover_name='Iteration', # hover_data=['Iteration'], # title="Model Performance"
                     labels={
                         x_param: x_param.replace('_', ' ').title().replace('M/Day', 'm/day'),
                         y_param: y_param.replace('_', ' ').title().replace('M/Day', 'm/day'),
                         point_colour: point_colour.replace('_', ' ').title().replace('M/Day', 'm/day').replace('Rmse', 'RMSE').replace('Kge', 'KGE').replace('Nse', 'NSE'),
                         # 'Iteration': 'Simulation Number'
                     })
    return fig


# # --- FIGURE --- timeseries-plot-sw-all ---
# @app.callback(
#     Output('timeseries-plot-sw-all', 'figure'),
#     # Input('root', 'value'),  # root-path
#     Input('sim-no', 'value')
# )
# def update_timeseries_sw_all(sim_no):
#     # sim_df = pd.read_csv(f'{root}output_43018_discharge_sim_regulartimestep_No{sim_no}.txt')
#     files = []
#     files.extend([os.path.join(root, f) for f in root_files])
#     files.extend([os.path.join(root, 'Optimisation_Outputs', f) for f in root_opt_files])
#     files = [f for f in files if 'NRFA' in f]
#
#     paths = {
#         'NRFA Flow': files[0],
#         'SHETRAN Flow': os.path.join(root, 'Optimisation_Outputs',
#                                      f'output_43018_discharge_sim_regulartimestep_No{sim_no}.txt')
#     }
#
#     fig = sf.plot_flow_datasets(paths, sim_start_date=simulation_start)
#
#     return fig


# --- FIGURE --- timeseries-plot-sw ---
@app.callback(
    Output('timeseries-plot-sw', 'figure'),
    # Input('root', 'value'),  # root-path
    Input('sim-no', 'value')
)
def update_timeseries_sw(sim_no):
    # sim_df = pd.read_csv(f'{root}output_43018_discharge_sim_regulartimestep_No{sim_no}.txt')
    files = []
    files.extend([os.path.join(root, f) for f in root_files])
    files.extend([os.path.join(root, 'Optimisation_Outputs', f) for f in root_opt_files])
    files = [f for f in files if 'NRFA' in f]

    paths = {
        'NRFA Flow': files[0],
        'SHETRAN Flow': os.path.join(root, 'Optimisation_Outputs',
                                     f'output_43018_discharge_sim_regulartimestep_No{sim_no}.txt')
    }

    fig = sf.plot_flow_datasets(paths, sim_start_date=simulation_start)

    return fig


# --- FIGURE --- timeseries-plot-sw ---
@app.callback(
    Output('timeseries-plot-gw', 'figure'),
    # Input('root', 'value'),  # root-path
    Input('sim-no', 'value')
)
def update_timeseries_gw(sim_no):
    # sim_df = pd.read_csv(f'{root}output_43018_discharge_sim_regulartimestep_No{sim_no}.txt')

    files = [f for f in root_files if 'GW' in f]
    files = [f for f in files if '.csv' in f]
    gw_file = os.path.join(root, files[0])

    paths = {
        'Recorded Depth': gw_file,
        'Modelled Depth': os.path.join(root, 'Optimisation_Outputs',
                                       f'output_43018_GWlevel_sim_regulartimestep_No{sim_no}.txt')
    }

    fig = sf.plot_groundwater_level_datasets(paths, sim_start_date=simulation_start)
    fig.update_layout(title='Groundwater Levels')

    return fig


# --- RUN ---
if __name__ == '__main__':
    app.run_server(debug=True)

