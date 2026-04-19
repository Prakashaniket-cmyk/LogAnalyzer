"""Production CSV processor entrypoint inside the `prod` package.
This is a cleaned-up, production-ready entry that uses `prod` modules and clear imports.
It exposes a `main()` function so the root-level shim can call it for compatibility.
"""
import os
import argparse
import re
import pandas as pd

from .analyzer import analyze_procedure_logs, analyze_plugin_logs, extract_ibpl_queries_from_segment
from ..export.exporter import export_to_excel
from ..config import PROCEDURE_START_REGEX, PROCEDURE_END_REGEX, PLUGIN_START_REGEX, PLUGIN_END_REGEX, IBPL_STARTED_COMPUTATION_REGEX, IBPL_FINISHED_COMPUTATION_REGEX
from ..utils import search_regex

REQUIRED_COLUMNS_FOR_LOG_CLEANER = ['RId', 'Timestamp', 'Level', 'Server', 'Message']


def log_cleaner(file_path: str):
    """Read a CSV file and return (procedures_df, plugins_df, ibpl_queries_list) using the extractor below."""
    try:
        df = pd.read_csv(file_path, sep=',', low_memory=False)
    except Exception as e:
        print(f"Error reading {file_path}: {e}")
        return pd.DataFrame(), pd.DataFrame(), []

    missing_columns = [col for col in REQUIRED_COLUMNS_FOR_LOG_CLEANER if col not in df.columns]
    if missing_columns:
        print(f"Skipping {file_path}: Missing required columns: {', '.join(missing_columns)}")
        return pd.DataFrame(), pd.DataFrame(), []

    df_cleaned = df[REQUIRED_COLUMNS_FOR_LOG_CLEANER]
    procedures_df, plugins_df, ibpl_queries = extract_procedures(df_cleaned)
    return procedures_df, plugins_df, ibpl_queries


def extract_procedures(df_cleaned: pd.DataFrame):
    """Scan cleaned DataFrame to find procedure start/end windows and analyze each procedure.
    
    Also extracts directly executed plugins (plugins not within any procedure).
    Uses `search_regex` helper for pattern matching (keeps behavior consistent with other modules).
    Returns: (procedures_df, plugins_df, ibpl_queries_list)
    """
    df_cleaned = df_cleaned.dropna(subset=['RId'])
    procedures_data = []
    all_plugins_data = []
    all_ibpl_queries_data = []

    for rid in df_cleaned['RId'].unique():
        rid_df = df_cleaned[df_cleaned['RId'] == rid].copy()
        rid_df['Timestamp'] = pd.to_datetime(rid_df['Timestamp'], format='mixed', utc=False)
        rid_df = rid_df.sort_values(by='Timestamp')
        procedure_starts = {}
        procedure_ranges = []  # Track (start_time, end_time) for each procedure to identify direct plugins

        for _, row in rid_df.iterrows():
            message = row['Message']
            timestamp = row['Timestamp']

            # Prefer the shared search_regex helper (safer and centralised)
            start_match = search_regex(message, PROCEDURE_START_REGEX)
            if start_match:
                event_identifier, procedure_name = start_match[0], start_match[1]
                procedure_starts[event_identifier] = {
                    'RId': rid,
                    'Procedure Name': procedure_name,
                    'Procedure Start Time': timestamp
                }

            end_match = search_regex(message, PROCEDURE_END_REGEX)
            if end_match:
                event_identifier_end, duration_ms_str = end_match[0], end_match[1]
                if event_identifier_end in procedure_starts:
                    start_info = procedure_starts.pop(event_identifier_end)
                    start_time = start_info['Procedure Start Time']
                    end_time = timestamp
                    duration = end_time - start_time
                    
                    # Track this procedure's time range for direct plugin detection
                    procedure_ranges.append((start_time, end_time))

                    procedure_df_segment = rid_df[(rid_df['Timestamp'] >= start_time) & (rid_df['Timestamp'] <= end_time)]
                    analysis = analyze_procedure_logs(procedure_df_segment, start_time, end_time, procedure_name=start_info['Procedure Name'], debug=True)

                    procedures_data.append({
                        'RId': rid,
                        'Procedure Name': start_info['Procedure Name'],
                        'Procedure Start Time': analysis['Procedure Start Time'],
                        'Procedure End Time': analysis['Procedure End Time'],
                        'Total Procedure Duration': analysis['Total Procedure Duration'],
                        'Procedure Code Execution Duration': analysis['Procedure Code Execution Duration'],
                        'Plugin Duration': analysis['Plugin Duration'],
                        'IBPL Duration': analysis['IBPL Duration'],
                        'Incremental Plan Duration': analysis['Incremental Plan Duration'],
                        'Write to Disk Duration': analysis['Write to Disk Duration']
                    })

                    if 'Plugin Details' in analysis and analysis['Plugin Details']:
                        for plugin_detail in analysis['Plugin Details']:
                            plugin_detail['RId'] = rid
                            plugin_detail['Procedure Name'] = start_info['Procedure Name']
                            plugin_detail['Parent Procedure Duration'] = duration

                        all_plugins_data.extend(analysis['Plugin Details'])
                    
                    # Collect IBPL queries
                    if 'IBPL Queries' in analysis and analysis['IBPL Queries']:
                        for query_detail in analysis['IBPL Queries']:
                            # Format start/end times with +5:30 offset
                            start_ts = query_detail.get('start_ts')
                            end_ts = query_detail.get('end_ts')
                            start_time_formatted = (start_ts + pd.Timedelta(hours=5, minutes=30)).strftime('%b %d, %Y @ %H:%M:%S') if start_ts else None
                            end_time_formatted = (end_ts + pd.Timedelta(hours=5, minutes=30)).strftime('%b %d, %Y @ %H:%M:%S') if end_ts else None
                            
                            all_ibpl_queries_data.append({
                                'RId': rid,
                                'Procedure Name': start_info['Procedure Name'],
                                'IBPL Start Time': start_time_formatted,
                                'IBPL End Time': end_time_formatted,
                                'Query Text': query_detail.get('query_text', ''),
                                'Phase': query_detail.get('phase', 'Unknown'),
                                'Duration': query_detail.get('duration', pd.Timedelta(0)),
                                'No. of Invocations': query_detail.get('invocations', 0),
                                'No. of Executions': query_detail.get('executions', 0)
                            })
        
        # Extract and analyze directly executed plugins (outside all procedures)
        direct_plugins = extract_direct_plugins(rid_df, procedure_ranges)
        if direct_plugins:
            for plugin_detail in direct_plugins:
                plugin_detail['RId'] = rid
                plugin_detail['Procedure Name'] = None  # No parent procedure
                plugin_detail['Parent Procedure Duration'] = None
            all_plugins_data.extend(direct_plugins)
        
        # Extract and analyze directly executed IBPLs (outside all procedures)
        direct_ibpls = extract_direct_ibpls(rid_df, procedure_ranges)
        if direct_ibpls:
            for ibpl_detail in direct_ibpls:
                # Format start/end times with +5:30 offset
                start_ts = ibpl_detail.get('start_ts')
                end_ts = ibpl_detail.get('end_ts')
                start_time_formatted = (start_ts + pd.Timedelta(hours=5, minutes=30)).strftime('%b %d, %Y @ %H:%M:%S') if start_ts else None
                end_time_formatted = (end_ts + pd.Timedelta(hours=5, minutes=30)).strftime('%b %d, %Y @ %H:%M:%S') if end_ts else None
                
                all_ibpl_queries_data.append({
                    'RId': rid,
                    'Procedure Name': None,  # No parent procedure
                    'IBPL Start Time': start_time_formatted,
                    'IBPL End Time': end_time_formatted,
                    'Query Text': ibpl_detail.get('query_text', ''),
                    'Phase': ibpl_detail.get('phase', 'Direct'),
                    'Duration': ibpl_detail.get('duration', pd.Timedelta(0)),
                    'No. of Invocations': ibpl_detail.get('invocations', 0),
                    'No. of Executions': ibpl_detail.get('executions', 0)
                })

    return pd.DataFrame(procedures_data), pd.DataFrame(all_plugins_data), all_ibpl_queries_data


def extract_direct_plugins(rid_df: pd.DataFrame, procedure_ranges: list):
    """Extract and analyze plugins executed directly (not within any procedure).
    
    This function scans for plugin start/end pairs that exist outside all procedure time ranges.
    Uses the same lifecycle analysis as procedure-based plugins but marks them with no parent procedure.
    
    Args:
        rid_df: DataFrame for a single RId, sorted by Timestamp
        procedure_ranges: List of tuples [(start_time, end_time), ...] for all procedures in this RId
    
    Returns:
        List of plugin analysis dictionaries for direct plugins
    """
    direct_plugins = []
    plugin_starts_by_instance = {}
    
    for _, row in rid_df.iterrows():
        message = row['Message']
        ts = row['Timestamp']
        
        # Find plugin starts
        start_match = search_regex(message, PLUGIN_START_REGEX)
        if start_match:
            instance_id = start_match[0]
            plugin_name = start_match[-1]
            plugin_starts_by_instance[instance_id] = {'name': plugin_name, 'start_time': ts}
        
        # Find plugin ends and match with starts
        end_match = search_regex(message, PLUGIN_END_REGEX)
        if end_match:
            # Extract instance ID and plugin name from end match
            if len(end_match) >= 3:
                instance_id = end_match[0]
                plugin_name_from_end = end_match[1]
            elif len(end_match) == 2:
                instance_id = None
                plugin_name_from_end = end_match[0]
            else:
                instance_id = None
                plugin_name_from_end = end_match[0]
            
            start_time = None
            plugin_name = None
            
            # Match start with end using instance ID
            if instance_id and instance_id in plugin_starts_by_instance:
                s = plugin_starts_by_instance.pop(instance_id)
                plugin_name = s['name']
                start_time = s['start_time']
            
            if start_time is None:
                continue
            
            # Check if this plugin is OUTSIDE all procedure ranges (direct execution)
            is_direct = True
            for proc_start, proc_end in procedure_ranges:
                # Plugin is within procedure if its start is between proc_start and proc_end
                if proc_start <= start_time <= proc_end:
                    is_direct = False
                    break
            
            # If plugin is direct (not within any procedure), analyze it
            if is_direct:
                plugin_df_segment = rid_df[(rid_df['Timestamp'] >= start_time) & (rid_df['Timestamp'] <= ts)]
                plugin_analysis = analyze_plugin_logs(
                    plugin_df_segment, 
                    start_time, 
                    ts, 
                    parent_procedure_duration=ts - start_time,  # Use plugin duration as reference
                    debug=False
                )
                plugin_analysis['Plugin Name'] = plugin_name
                direct_plugins.append(plugin_analysis)
    
    return direct_plugins


def extract_direct_ibpls(rid_df: pd.DataFrame, procedure_ranges: list):
    """Extract and analyze IBPL queries executed directly (not within any procedure).
    
    This function scans for IBPL computation start/end pairs that exist outside all procedure time ranges.
    Uses the same lifecycle analysis as procedure-based IBPLs.
    
    Args:
        rid_df: DataFrame for a single RId, sorted by Timestamp
        procedure_ranges: List of tuples [(start_time, end_time), ...] for all procedures in this RId
    
    Returns:
        List of IBPL query dictionaries for direct IBPLs with structure:
        {
            'query_text': str,
            'phase': str ('Direct' for direct IBPLs),
            'duration': pd.Timedelta,
            'invocations': int,
            'executions': int
        }
    """
    direct_ibpls = []
    ibpl_starts = {}  # Maps computation_id to start_time
    
    for idx, (_, row) in enumerate(rid_df.iterrows()):
        message = row['Message']
        ts = row['Timestamp']
        
        # Find IBPL computation starts
        start_match = search_regex(message, IBPL_STARTED_COMPUTATION_REGEX)
        if start_match:
            computation_id = start_match[0]
            ibpl_starts[computation_id] = ts
        
        # Find IBPL computation ends and check if outside procedures
        end_match = search_regex(message, IBPL_FINISHED_COMPUTATION_REGEX)
        if end_match:
            computation_id = end_match[0]
            
            if computation_id in ibpl_starts:
                start_time = ibpl_starts.pop(computation_id)
                
                # Check if this IBPL is OUTSIDE all procedure ranges
                is_direct = True
                for proc_start, proc_end in procedure_ranges:
                    # IBPL is within procedure if its start is between proc_start and proc_end
                    if proc_start <= start_time <= proc_end:
                        is_direct = False
                        break
                
                # If IBPL is direct (not within any procedure), extract it
                if is_direct:
                    ibpl_df_segment = rid_df[(rid_df['Timestamp'] >= start_time) & (rid_df['Timestamp'] <= ts)]
                    # Use end_time (ts) as the boundary for phase determination
                    ibpl_queries = extract_ibpl_queries_from_segment(
                        ibpl_df_segment,
                        start_time=start_time,
                        end_time=ts  # Use IBPL end as boundary; mark outside procedures as 'Direct'
                    )
                    
                    # Mark these as direct IBPLs
                    for query in ibpl_queries:
                        query['phase'] = 'Direct'
                    
                    direct_ibpls.extend(ibpl_queries)
    
    return direct_ibpls


def main(argv=None, progress_callback=None, stop_event=None):
    """Run analyzer.

    Optional:
      - progress_callback(status_dict) is called periodically with keys: 'current', 'total', 'message'
      - stop_event is a threading.Event; if set, the run will stop between files
    """
    parser = argparse.ArgumentParser(description='PSR Log Analyzer (production)')
    parser.add_argument('--input-folder', type=str, required=True, help='Input folder containing CSV logs')
    parser.add_argument('--output', type=str, default=None, help='Output Excel filename (default: Log_Analysis_Report_<FolderName>.xlsx)')
    args = parser.parse_args(argv)
    
    # If output not specified, generate from input folder name
    if args.output is None:
        folder_name = os.path.basename(args.input_folder.rstrip(os.sep))
        args.output = f'Log_Analysis_Report_{folder_name}.xlsx'
    
    # Save output file to the input folder
    output_path = os.path.join(args.input_folder, args.output)

    if not os.path.exists(args.input_folder):
        msg = f"Input folder {args.input_folder} does not exist. Please create it."
        print(msg)
        if progress_callback:
            progress_callback({'current': 0, 'total': 0, 'message': msg})
        raise SystemExit(1)

    # Discover CSV files for progress reporting
    csv_files = [f for f in os.listdir(args.input_folder) if f.lower().endswith('.csv')]
    total = len(csv_files)
    processed = 0

    all_procedures = []
    all_plugins = []
    all_ibpl_queries = []
    for filename in csv_files:
        # Respect stop_event between files
        if stop_event and getattr(stop_event, 'is_set', lambda: False)():
            msg = 'Run cancelled by user.'
            print(msg)
            if progress_callback:
                progress_callback({'current': processed, 'total': total, 'message': msg})
            break

        filepath = os.path.join(args.input_folder, filename)
        msg = f"Processing {filename} ({processed+1}/{total})"
        print(msg)
        if progress_callback:
            progress_callback({'current': processed, 'total': total, 'message': msg})

        p, q, r = log_cleaner(filepath)
        if p is not None and not p.empty:
            all_procedures.append(p)
        if q is not None and not q.empty:
            all_plugins.append(q)
        if r:
            all_ibpl_queries.extend(r)

        processed += 1

    final_procedures_df = pd.concat(all_procedures, ignore_index=True) if all_procedures else pd.DataFrame()
    final_plugins_df = pd.concat(all_plugins, ignore_index=True) if all_plugins else pd.DataFrame()
    final_ibpl_queries_df = pd.DataFrame(all_ibpl_queries) if all_ibpl_queries else pd.DataFrame()
    
    print(f"[DEBUG] Collected {len(all_ibpl_queries)} IBPL queries")
    if all_ibpl_queries:
        print(f"[DEBUG] Sample IBPL query: {all_ibpl_queries[0]}")

    msg = 'Writing Excel report...'
    print(msg)
    if progress_callback:
        progress_callback({'current': processed, 'total': total, 'message': msg})

    export_to_excel(final_procedures_df, final_plugins_df, final_ibpl_queries_df, output_filename=output_path)

    msg = 'Completed'
    if progress_callback:
        progress_callback({'current': processed, 'total': total, 'message': msg})
    print(msg)

    # Calculate total times
    total_procedure_time = 0
    if not final_procedures_df.empty and 'Total Procedure Duration' in final_procedures_df.columns:
        total_procedure_time = final_procedures_df['Total Procedure Duration'].apply(lambda x: x.total_seconds() if hasattr(x, 'total_seconds') else float(x)).sum()

    total_plugin_time = 0
    if not final_plugins_df.empty and 'Plugin Duration' in final_plugins_df.columns:
        total_plugin_time = final_plugins_df['Plugin Duration'].apply(lambda x: x.total_seconds() if hasattr(x, 'total_seconds') else float(x)).sum()

    total_ibpl_time = 0
    if not final_ibpl_queries_df.empty and 'Duration' in final_ibpl_queries_df.columns:
        total_ibpl_time = final_ibpl_queries_df['Duration'].apply(lambda x: x.total_seconds() if hasattr(x, 'total_seconds') else float(x)).sum()

    summary = {
        'total_procedure_time': total_procedure_time,
        'procedure_count': int(final_procedures_df.shape[0]) if not final_procedures_df.empty else 0,
        'total_plugin_time': total_plugin_time,
        'plugin_count': int(final_plugins_df.shape[0]) if not final_plugins_df.empty else 0,
        'total_ibpl_time': total_ibpl_time,
        'ibpl_count': int(final_ibpl_queries_df.shape[0]) if not final_ibpl_queries_df.empty else 0
    }
    return summary

if __name__ == '__main__':
    main()
