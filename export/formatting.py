"""Excel formatting utilities for production analyzer.
Handles all xlsxwriter formatting to keep exporter.py clean.
"""
import pandas as pd


def create_formats(workbook):
    """Create and return all required Excel format objects."""
    formats = {
        'header': workbook.add_format({
            'bold': True,
            'font_size': 12,
            'font_color': 'white',
            'bg_color': '#366092',
            'align': 'center',
            'valign': 'vcenter',
            'border': 1,
            'border_color': '#000000'
        }),
        'header_left': workbook.add_format({
            'bold': True,
            'font_size': 12,
            'font_color': 'white',
            'bg_color': '#366092',
            'align': 'left',
            'valign': 'vcenter',
            'border': 1,
            'border_color': '#000000'
        }),
        'cell': workbook.add_format({
            'border': 1,
            'border_color': '#CCCCCC',
            'align': 'left',
            'valign': 'vcenter'
        }),
        'cell_center': workbook.add_format({
            'border': 1,
            'border_color': '#CCCCCC',
            'align': 'center',
            'valign': 'vcenter',
            'num_format': '#,##0'
        }),
        'alt_row': workbook.add_format({
            'border': 1,
            'border_color': '#CCCCCC',
            'bg_color': '#F2F2F2',
            'align': 'left',
            'valign': 'vcenter'
        }),
        'alt_row_center': workbook.add_format({
            'border': 1,
            'border_color': '#CCCCCC',
            'bg_color': '#F2F2F2',
            'align': 'center',
            'valign': 'vcenter',
            'num_format': '#,##0'
        }),
        'totals': workbook.add_format({
            'bold': True,
            'font_size': 11,
            'bg_color': '#FFC000',
            'border': 1,
            'border_color': '#000000',
            'align': 'left',
            'valign': 'vcenter'
        }),
        'totals_center': workbook.add_format({
            'bold': True,
            'font_size': 11,
            'bg_color': '#FFC000',
            'border': 1,
            'border_color': '#000000',
            'align': 'center',
            'valign': 'vcenter',
            'num_format': '#,##0'
        })
    }
    return formats


def apply_formatting(worksheet, df, formats, sheet_type='data'):
    """Apply formatting to worksheet.
    
    Args:
        worksheet: xlsxwriter worksheet object
        df: pandas DataFrame
        formats: dict of format objects from create_formats()
        sheet_type: 'data' for sheets with totals row, 'ibpl' for IBPL Queries
    """
    # Determine which columns are text vs numeric based on common patterns
    text_cols = {'Procedure Name', 'Plugin Name', 'Plugin Mode', 'RId', 'IBPL Query', 'Phase'}
    numeric_cols = {'Procedure Time', 'Plugin Time', 'Output Rows Processed', 
                   'Read from LS', 'Copy to Spark', 'Pre-slicing overhead', 'Slicing',
                   'Pre-execution overhead', 'Execution', 'Post-execution overhead',
                   'Copy from Spark', 'Write to LS', 'IBPL Time', 'Total Plugin Time',
                   'Incremental Plan Time', 'Write to disk time', 'Duration', 
                   'No. of Invocations', 'No. of Executions'}
    
    # Auto-fit columns and apply header formatting
    for col_idx, col_name in enumerate(df.columns):
        col_letter = _get_column_letter(col_idx)
        max_len = max(df[col_name].astype(str).map(len).max(), len(col_name))
        max_width = 80 if col_name == 'IBPL Query' else 50
        worksheet.set_column(f'{col_letter}:{col_letter}', min(max_len + 2, max_width))
        
        # Apply header format
        header_fmt = formats['header_left'] if col_name in text_cols else formats['header']
        worksheet.write(0, col_idx, col_name, header_fmt)
    
    # Freeze header row
    worksheet.freeze_panes(1, 0)
    
    # Apply autofilter using numeric row/col indices
    if len(df.columns) > 0 and len(df) > 0:
        worksheet.autofilter(0, 0, len(df), len(df.columns) - 1)
    
    # Apply data formatting
    for row_idx in range(len(df)):
        is_totals_row = sheet_type == 'data' and row_idx == len(df) - 1 and df.iloc[row_idx, 0] == 'Total'
        
        for col_idx, col_name in enumerate(df.columns):
            cell_value = df.iloc[row_idx, col_idx]
            
            # Determine format
            if is_totals_row:
                cell_fmt = formats['totals_center'] if col_name in numeric_cols else formats['totals']
            else:
                is_alt_row = (row_idx % 2 == 1)
                if col_name in text_cols:
                    cell_fmt = formats['alt_row'] if is_alt_row else formats['cell']
                else:
                    cell_fmt = formats['alt_row_center'] if is_alt_row else formats['cell_center']
            
            worksheet.write(row_idx + 1, col_idx, cell_value, cell_fmt)


def set_sheet_colors(worksheet, sheet_name):
    """Set tab color based on sheet name."""
    colors = {
        'Procedure Runtime Breakdown': '#366092',
        'Plugin Runtime Breakdown': '#4472C4',
        'IBPL Queries': '#70AD47'
    }
    color = colors.get(sheet_name, '#CCCCCC')
    worksheet.set_tab_color(color)


def _get_column_letter(col_idx):
    """Convert column index to Excel letter (A, B, ..., Z, AA, AB, ...)."""
    if col_idx < 26:
        return chr(65 + col_idx)
    else:
        return chr(65 + col_idx // 26) + chr(65 + col_idx % 26)


__all__ = ['create_formats', 'apply_formatting', 'set_sheet_colors']
