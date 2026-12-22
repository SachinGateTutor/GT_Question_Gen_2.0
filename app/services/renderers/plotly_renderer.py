import plotly.io as pio
import plotly.graph_objects as go
import os
import traceback
import re
import numpy as np
import pandas as pd
from ..openai_service import ai_correct_diagram_code

def render(code: str, output_path: str):
    """Render plotly diagram with AI-powered self-healing"""
    
    # Apply plotly-specific fixes
    code = apply_plotly_fixes(code, output_path)
    
    # AI-powered self-healing execution with retry mechanism
    max_retries = 2
    for attempt in range(max_retries + 1):
        try:
            namespace = {'go': go, 'pio': pio}
            
            # Lazy sklearn import only when needed (BUG-028)
            try:
                from sklearn.metrics import confusion_matrix, roc_curve, auc, precision_recall_curve
                namespace.update({
                    'np': np,
                    'pd': pd,
                    'confusion_matrix': confusion_matrix,
                    'roc_curve': roc_curve,
                    'auc': auc,
                    'precision_recall_curve': precision_recall_curve
                })
            except ImportError:
                namespace.update({'np': np, 'pd': pd})
                print(" Warning: Some imports not available")
            
            exec(code, namespace)
            fig = namespace.get("fig")
            if fig:
                pio.write_image(fig, output_path)
                print(f" Plotly diagram saved as: {os.path.basename(output_path)}")
                return os.path.basename(output_path)
            else:
                print(" No figure object 'fig' found in plotly code")
                return None
                
        except Exception as e:
            error_message = str(e)
            print(f" Plotly diagram generation error (attempt {attempt + 1}/{max_retries + 1}): {error_message}")
            
            if attempt < max_retries:
                print(f" Attempting AI-powered code correction...")
                
                # Try AI-powered error correction
                try:
                    # Extract context from code comments or use defaults
                    subject = "General"
                    topic = "Data Visualization"
                    
                    if '# Subject:' in code:
                        subject = code.split('# Subject:')[1].split('\n')[0].strip()
                    if '# Topic:' in code:
                        topic = code.split('# Topic:')[1].split('\n')[0].strip()
                    
                    corrected_code, correction_success = ai_correct_diagram_code(
                        original_code=code,
                        error_message=error_message,
                        library_name="plotly",
                        subject=subject,
                        topic=topic
                    )
                    
                    if correction_success and corrected_code != code:
                        print(f" AI provided corrected plotly code, attempting execution...")
                        
                        # Apply plotly-specific fixes to corrected code
                        corrected_code = apply_plotly_fixes(corrected_code, output_path)
                        
                        # Update code for next iteration
                        code = corrected_code
                        continue
                    else:
                        print(f" AI correction failed or provided same code")
                        
                except Exception as ai_error:
                    print(f" AI correction failed: {ai_error}")
                
                # Fallback: basic error pattern fixes
                print(f" Trying basic plotly error fixes...")
                try:
                    fixed_code = fix_common_syntax_errors(code)
                    if fixed_code != code:
                        code = fixed_code
                        continue
                except Exception:
                    pass
            else:
                print(f" All retry attempts failed for plotly diagram generation")
                return None

def apply_plotly_fixes(code, output_path):
    """Apply standard plotly code fixes and transformations"""
    
    # Fix color specifications for plotly — word-boundary safe where possible
    code = re.sub(r'(?<![\w])color=[\'"]([^\'"]*)[\'"]', r'color="\1"', code)
    code = re.sub(r'(?<![\w])colorscale=[\'"]([^\'"]*)[\'"]', r'colorscale="\1"', code)
    code = re.sub(r'(?<![\w])line_color=[\'"]([^\'"]*)[\'"]', r'line_color="\1"', code)
    
    # Remove BytesIO buffer patterns that conflict with file output
    code = re.sub(r'^[ \t]*buffer\s*=\s*(?:io\.)?BytesIO\(\)\s*\n?', '', code, flags=re.M)
    
    # Ensure common imports exist
    if 'import plotly' not in code and 'go.' in code and 'import plotly.graph_objects' not in code:
        code = 'import plotly.graph_objects as go\n' + code
    if 'pio.' in code and 'import plotly.io' not in code:
        code = 'import plotly.io as pio\n' + code

    return code

def fix_common_syntax_errors(code: str) -> str:
    """Fix common syntax errors in plotly code"""
    code = code.replace(',,', ',')
    code = re.sub(r',\s*\)', ')', code)
    code = re.sub(r',\s*\]', ']', code)
    return code
