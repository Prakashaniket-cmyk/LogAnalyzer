"""Export utilities for production analyzer: produce Excel report compatible with previous outputs.
This module keeps formatting and totals logic the same as the original for compatibility.
"""
from typing import List
import pandas as pd
import numpy as np
import os
import sys

# Handle imports for both package and standalone execution
try:
    from ..utils import pairwise_sum
except (ImportError, ValueError):
    sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
    from utils import pairwise_sum

try:
    from .formatting import create_formats, apply_formatting, set_sheet_colors
except (ImportError, ValueError):
    from formatting import create_formats, apply_formatting, set_sheet_colors



def format_timedelta_for_display(x):
    try:
        if pd.isnull(x):
            return '00:00:00'
        if isinstance(x, pd.Timedelta) or hasattr(x, 'to_timedelta64') or hasattr(x, 'components'):
            td = pd.to_timedelta(x)
            if td == pd.Timedelta(0):
                return '00:00:00'
            total_seconds = int(td.total_seconds())
            hours = total_seconds // 3600
            minutes = (total_seconds % 3600) // 60
            seconds = total_seconds % 60
            return f"{hours:02d}:{minutes:02d}:{seconds:02d}"
        if isinstance(x, (int, float)) and float(x) == 0.0:
            return '00:00:00'
        s = str(x)
        return s if s else '00:00:00'
    except Exception:
        return '00:00:00'


def clean_dataframe_for_excel(df: pd.DataFrame) -> pd.DataFrame:
    """Clean DataFrame to remove NaN/Inf values that xlsxwriter cannot handle.
    
    Replaces NaN and Inf in numeric columns with 0 or empty string for text columns.
    """
    df_cleaned = df.copy()
    for col in df_cleaned.columns:
        try:
            # For numeric columns, replace NaN and Inf with 0
            if df_cleaned[col].dtype in ['float64', 'int64', 'float32']:
                df_cleaned[col] = df_cleaned[col].replace([np.nan, np.inf, -np.inf], 0)
            # For object columns (strings), replace NaN with empty string
            elif df_cleaned[col].dtype == 'object':
                df_cleaned[col] = df_cleaned[col].fillna('')
        except Exception:
            pass
    return df_cleaned





def export_to_excel(procedures_df: pd.DataFrame, plugins_df: pd.DataFrame, ibpl_queries_df: pd.DataFrame = None, output_filename: str = "Log_Analysis_Report_Prod.xlsx"):
    """Write Procedure, Plugin, and IBPL Query breakdowns to Excel in the same layout as before.
    This function mirrors the original `export_to_excel` behavior to preserve user-facing outputs.
    """
    if ibpl_queries_df is None:
        ibpl_queries_df = pd.DataFrame()
    
    if procedures_df.empty and plugins_df.empty and ibpl_queries_df.empty:
        print("All DataFrames are empty. No Excel file will be generated.")
        return

    # Build DataFrames similar to original code
    procedure_cols = ['Procedure Name','Procedure Start Time','Procedure End Time','Procedure Time','IBPL Time','Total Plugin Time','Incremental Plan Time','Write to disk time']
    procedure_breakdown_data = []
    for _, proc_row in procedures_df.iterrows():
        procedure_breakdown_data.append({
            'Procedure Name': proc_row['Procedure Name'],
            'Procedure Start Time': proc_row['Procedure Start Time'],
            'Procedure End Time': proc_row['Procedure End Time'],
            'Procedure Time': proc_row['Total Procedure Duration'],
            'IBPL Time': proc_row['IBPL Duration'],
            'Total Plugin Time': proc_row['Plugin Duration'],
            'Incremental Plan Time': proc_row['Incremental Plan Duration'],
            'Write to disk time': proc_row['Write to Disk Duration']
        })
    procedure_breakdown_df = pd.DataFrame(procedure_breakdown_data, columns=procedure_cols)

    # Plugin breakdown (preserve column ordering and names)
    plugin_cols = [
        'Procedure Name','Plugin Name','Plugin Start Time','Plugin End Time','Plugin Mode','Procedure Time','Plugin Time','Read from LS','Copy to Spark','Pre-slicing overhead','Slicing','Pre-execution overhead','Execution','Post-execution overhead','Copy from Spark','Write to LS','Output Rows Processed'
    ]
    plugin_breakdown_data = []
    for _, plugin_row in plugins_df.iterrows():
        plugin_breakdown_data.append({
            'Procedure Name': plugin_row['Procedure Name'],
            'Plugin Name': plugin_row['Plugin Name'],
            'Plugin Start Time': plugin_row.get('Plugin Start Time', None),
            'Plugin End Time': plugin_row.get('Plugin End Time', None),
            'Plugin Mode': plugin_row.get('Slice Mode','Unknown'),
            'Procedure Time': plugin_row['Parent Procedure Duration'],
            'Plugin Time': plugin_row['Plugin Duration'],
            'Read from LS': plugin_row['Read from LS'],
            'Copy to Spark': plugin_row['Copy to Spark'],
            'Pre-slicing overhead': plugin_row['Pre-slicing overhead'],
            'Slicing': plugin_row['Slicing'],
            'Pre-execution overhead': plugin_row['Pre-execution overhead'],
            'Execution': plugin_row['Execution'],
            'Post-execution overhead': plugin_row['Post-execution overhead'],
            'Copy from Spark': plugin_row['Copy from Spark'],
            'Write to LS': plugin_row['Write to LS'],
            'Output Rows Processed': plugin_row['Output Rows Processed']
        })
    plugin_breakdown_df = pd.DataFrame(plugin_breakdown_data, columns=plugin_cols)

    # Totals: keep same logic as the original but keep it isolated here for maintainability
    # Procedure totals
    procedure_totals = {'Procedure Name':'Total'}
    for col in procedure_cols[1:]:
        try:
            if col == 'Procedure Start Time':
                # Get the first (earliest) procedure start time
                procedure_totals[col] = procedure_breakdown_df[col].iloc[0] if not procedure_breakdown_df.empty else ''
            elif col == 'Procedure End Time':
                # Get the last (latest) procedure end time
                procedure_totals[col] = procedure_breakdown_df[col].iloc[-1] if not procedure_breakdown_df.empty else ''
            elif col == 'Procedure Time' and 'Procedure Name' in procedure_breakdown_df.columns:
                unique_proc_times = procedure_breakdown_df.drop_duplicates(subset=['Procedure Name'])['Procedure Time']
                total_td = pd.to_timedelta(unique_proc_times, errors='coerce').sum()
                procedure_totals[col] = total_td if not pd.isnull(total_td) else procedure_breakdown_df[col].sum()
            else:
                total_td = pd.to_timedelta(procedure_breakdown_df[col], errors='coerce').sum()
                procedure_totals[col] = total_td if not pd.isnull(total_td) else procedure_breakdown_df[col].sum()
        except Exception:
            procedure_totals[col] = procedure_breakdown_df[col].sum()
    procedure_breakdown_df = pd.concat([procedure_breakdown_df, pd.DataFrame([procedure_totals])], ignore_index=True)

    # Plugin totals
    plugin_totals = {'Procedure Name':'Total','Plugin Name':'','Plugin Mode':''}
    try:
        plugin_proc_rows = plugin_breakdown_df[plugin_breakdown_df['Plugin Name'].astype(str).str.strip() != '']
        unique_proc_times = plugin_proc_rows.drop_duplicates(subset=['Procedure Name'])['Procedure Time']
        plugin_totals['Procedure Time'] = pd.to_timedelta(unique_proc_times, errors='coerce').sum()
    except Exception:
        unique_proc_times = plugin_breakdown_df.drop_duplicates(subset=['Procedure Name'])['Procedure Time']
        plugin_totals['Procedure Time'] = pd.to_timedelta(unique_proc_times, errors='coerce').sum()

    for col in plugin_cols[3:-1]:
        if col == 'Procedure Time':
            continue
        try:
            total_td = pd.to_timedelta(plugin_breakdown_df[col], errors='coerce').sum()
            plugin_totals[col] = total_td if not pd.isnull(total_td) else plugin_breakdown_df[col].sum()
        except Exception:
            plugin_totals[col] = plugin_breakdown_df[col].sum()
    plugin_totals['Output Rows Processed'] = ''
    plugin_breakdown_df = pd.concat([plugin_breakdown_df, pd.DataFrame([plugin_totals])], ignore_index=True)

    # IBPL Queries breakdown
    ibpl_cols = ['Procedure Name', 'IBPL Start Time', 'IBPL End Time', 'IBPL Query', 'Phase', 'Duration', 'No. of Invocations', 'No. of Executions']
    ibpl_breakdown_data = []
    if not ibpl_queries_df.empty:
        for _, query_row in ibpl_queries_df.iterrows():
            ibpl_breakdown_data.append({
                'Procedure Name': query_row['Procedure Name'],
                'IBPL Start Time': query_row.get('IBPL Start Time', None),
                'IBPL End Time': query_row.get('IBPL End Time', None),
                'IBPL Query': query_row['Query Text'],
                'Phase': query_row['Phase'],
                'Duration': query_row['Duration'],
                'No. of Invocations': query_row.get('No. of Invocations', 0),
                'No. of Executions': query_row.get('No. of Executions', 0)
            })
    ibpl_breakdown_df = pd.DataFrame(ibpl_breakdown_data, columns=ibpl_cols) if ibpl_breakdown_data else pd.DataFrame(columns=ibpl_cols)

    # Apply formatting
    for c in ['Procedure Time','IBPL Time','Total Plugin Time','Incremental Plan Time','Write to disk time']:
        if c in procedure_breakdown_df.columns:
            procedure_breakdown_df[c] = procedure_breakdown_df[c].apply(format_timedelta_for_display)
    for c in ['Procedure Time','Plugin Time','Read from LS','Copy to Spark','Pre-slicing overhead','Slicing','Pre-execution overhead','Execution','Post-execution overhead','Copy from Spark','Write to LS']:
        if c in plugin_breakdown_df.columns:
            plugin_breakdown_df[c] = plugin_breakdown_df[c].apply(format_timedelta_for_display)
    if 'Duration' in ibpl_breakdown_df.columns:
        ibpl_breakdown_df['Duration'] = ibpl_breakdown_df['Duration'].apply(format_timedelta_for_display)

    # Write Excel (preserve filename behavior)
    base, ext = os.path.splitext(output_filename)
    attempt = 0
    while True:
        try:
            # Clean DataFrames to remove NaN/Inf that xlsxwriter cannot handle
            procedure_breakdown_df = clean_dataframe_for_excel(procedure_breakdown_df)
            plugin_breakdown_df = clean_dataframe_for_excel(plugin_breakdown_df)
            ibpl_breakdown_df = clean_dataframe_for_excel(ibpl_breakdown_df)
            
            with pd.ExcelWriter(output_filename, engine='xlsxwriter') as writer:
                workbook = writer.book
                
                # Create all format objects once
                formats = create_formats(workbook)
                
                # Write and format Procedure Runtime Breakdown
                procedure_breakdown_df.to_excel(writer, sheet_name='Procedure Runtime Breakdown', index=False)
                proc_worksheet = writer.sheets['Procedure Runtime Breakdown']
                apply_formatting(proc_worksheet, procedure_breakdown_df, formats, sheet_type='data')
                set_sheet_colors(proc_worksheet, 'Procedure Runtime Breakdown')
                
                # Write and format Plugin Runtime Breakdown
                plugin_breakdown_df.to_excel(writer, sheet_name='Plugin Runtime Breakdown', index=False)
                plugin_worksheet = writer.sheets['Plugin Runtime Breakdown']
                apply_formatting(plugin_worksheet, plugin_breakdown_df, formats, sheet_type='data')
                set_sheet_colors(plugin_worksheet, 'Plugin Runtime Breakdown')
                
                # Write and format IBPL Queries
                if not ibpl_breakdown_df.empty:
                    ibpl_breakdown_df.to_excel(writer, sheet_name='IBPL Queries', index=False)
                    ibpl_worksheet = writer.sheets['IBPL Queries']
                    apply_formatting(ibpl_worksheet, ibpl_breakdown_df, formats, sheet_type='ibpl')
                    set_sheet_colors(ibpl_worksheet, 'IBPL Queries')
                
            break
        except PermissionError:
            attempt += 1
            if attempt > 5:
                print(f"Failed to write Excel file after {attempt} attempts due to permission error. Please close the file if it's open and retry.")
                return
            output_filename = f"{base}_{attempt}{ext}"
            print(f"Permission denied writing Excel file. Trying with {output_filename}...")
