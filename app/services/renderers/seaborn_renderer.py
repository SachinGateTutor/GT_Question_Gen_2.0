import seaborn as sns
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import pandas as pd
import numpy as np
import os
import traceback
import re
import io
from PIL import Image
from ..openai_service import ai_correct_diagram_code

def render(code: str, output_path: str):
    """Render seaborn diagram with improved error handling"""
    
    try:
        # Post-process code for common AI mistakes
        # Fix color specifications for seaborn
        code = re.sub(r'color=[\'"]([^\'"]*)[\'"]', r'color="\1"', code)
        code = re.sub(r'palette=[\'"]([^\'"]*)[\'"]', r'palette="\1"', code)
        code = re.sub(r'hue=[\'"]([^\'"]*)[\'"]', r'hue="\1"', code)
        
        # Fix common seaborn color issues (word-boundary safe — avoid loc=/cmap= corruption)
        code = re.sub(r'(?<![\w])c=[\'"][^\'\"]*[\'"]', r'color="blue"', code)
        code = re.sub(r'(?<![\w])palette=[\'"][^\'\"]*[\'"]', r'palette="viridis"', code)
        
        # Fix buffer references - use proper filename only, not full path
        filename = os.path.basename(output_path)
        code = re.sub(r'^[ \t]*buffer\s*=\s*(?:io\.)?BytesIO\(\)\s*\n?', '', code, flags=re.M)
        code = re.sub(r'\bbuffer\b', f'"{filename}"', code)
        
        # Fix hardcoded PNG filenames in plt.savefig() calls
        # Replace any hardcoded .png filename in plt.savefig() with our proper filename
        code = re.sub(r'plt\.savefig\([\'"][^\'"]*.png[\'"]', f'plt.savefig("{filename}"', code)
        
        # Fix lineplot syntax issues
        code = re.sub(r'sns\.lineplot\(([^,]+),\s*([^,]+)', r'sns.lineplot(x=\1, y=\2', code)
        
        # Fix double x= and y= parameters that might be created by the regex
        code = re.sub(r'x=x=', 'x=', code)
        code = re.sub(r'y=y=', 'y=', code)
        
        # Fix deprecated sklearn imports
        code = code.replace('from sklearn.metrics import plot_confusion_matrix', '# from sklearn.metrics import plot_confusion_matrix  # Deprecated')
        
        # Fix deprecated matplotlib styles
        code = re.sub(r"plt\.style\.use\('seaborn-darkgrid'\)", "plt.style.use('seaborn-v0_8-darkgrid')", code)
        code = re.sub(r"plt\.style\.use\('seaborn-whitegrid'\)", "plt.style.use('seaborn-v0_8-whitegrid')", code)
        code = re.sub(r"plt\.style\.use\('seaborn-dark'\)", "plt.style.use('seaborn-v0_8-dark')", code)
        code = re.sub(r"plt\.style\.use\('seaborn-white'\)", "plt.style.use('seaborn-v0_8-white')", code)
        code = re.sub(r"plt\.style\.use\('seaborn-ticks'\)", "plt.style.use('seaborn-v0_8-ticks')", code)
        code = re.sub(r"plt\.style\.use\('seaborn-paper'\)", "plt.style.use('seaborn-v0_8-paper')", code)
        code = re.sub(r"plt\.style\.use\('seaborn-talk'\)", "plt.style.use('seaborn-v0_8-talk')", code)
        code = re.sub(r"plt\.style\.use\('seaborn-poster'\)", "plt.style.use('seaborn-v0_8-poster')", code)
        code = re.sub(r"plt\.style\.use\('seaborn-notebook'\)", "plt.style.use('seaborn-v0_8-notebook')", code)
        
        # Fix invalid legend parameters
        code = re.sub(r'legend\(locolor=[^)]*\)', 'legend()', code)
        code = re.sub(r'legend\(color=[^)]*\)', 'legend()', code)
        code = re.sub(r'legend\(facecolor=[^)]*\)', 'legend()', code)
        code = re.sub(r'legend\(edgecolor=[^)]*\)', 'legend()', code)
        
        # Remove any problematic style.use calls that might cause errors
        code = re.sub(r"plt\.style\.use\([^)]*\)", "# Style use removed to prevent errors", code)
        
        # Fix cmapalette typo
        code = code.replace('cmapalette', 'cmap')
        
        # Fix RocCurveDisplay issues
        code = code.replace('RocCurveDisplay(fpr=fpr, tpr=tpr).plot()', 'plt.plot(fpr, tpr)')
        
        # Post-process code for common AI mistakes
        code = code.replace('sns.venn2', '# sns.venn2  # Invalid function, using alternative')
        code = code.replace('sns.venn3', '# sns.venn3  # Invalid function, using alternative')
        
        # Add pandas import if missing
        if 'pd.DataFrame' in code and 'import pandas' not in code:
            code = 'import pandas as pd\n' + code
        
        # Add numpy import if missing
        if 'np.' in code and 'import numpy' not in code:
            code = 'import numpy as np\n' + code
        
        # Add sklearn imports if missing
        if 'sklearn.' in code and 'from sklearn' not in code:
            code = 'from sklearn.metrics import confusion_matrix, roc_curve, auc, precision_recall_curve\n' + code
        
        # Add dummy data for common undefined variables
        if 'y_true' in code and 'y_true =' not in code:
            code = 'y_true = [0, 1, 1, 0, 1, 1, 0]\n' + code
        if 'y_scores' in code and 'y_scores =' not in code:
            code = 'y_scores = [0.2, 0.6, 0.8, 0.3, 0.7, 0.9, 0.1]\n' + code
        if 'y_pred' in code and 'y_pred =' not in code:
            code = 'y_pred = [0, 1, 1, 0, 1, 1, 0]\n' + code
        
        # Fix common seaborn issues
        if 'sns.venn2(' in code:
            # Replace venn2 with a simple bar plot
            code = code.replace('sns.venn2(', '# sns.venn2(')
            code += '\n# Creating alternative visualization since venn2 is not available'
            code += '\nsns.barplot(data=df, x="Category", y="Value")'
        
        # Prepare execution environment
        exec_globals = {
            'sns': sns,
            'plt': plt,
            'pd': pd,
            'np': np
        }
        
        # Add sklearn imports to globals - handle each import separately
        try:
            from sklearn.metrics import confusion_matrix
            exec_globals['confusion_matrix'] = confusion_matrix
        except ImportError:
            def dummy_confusion_matrix(*args, **kwargs):
                return [[1, 0], [0, 1]]
            exec_globals['confusion_matrix'] = dummy_confusion_matrix
        
        try:
            from sklearn.metrics import roc_curve
            exec_globals['roc_curve'] = roc_curve
        except ImportError:
            def dummy_roc_curve(*args, **kwargs):
                return [0, 1], [0, 1], [0, 1]
            exec_globals['roc_curve'] = dummy_roc_curve
        
        try:
            from sklearn.metrics import auc
            exec_globals['auc'] = auc
        except ImportError:
            def dummy_auc(*args, **kwargs):
                return 0.5
            exec_globals['auc'] = dummy_auc
        
        try:
            from sklearn.metrics import precision_recall_curve
            exec_globals['precision_recall_curve'] = precision_recall_curve
        except ImportError:
            def dummy_precision_recall_curve(*args, **kwargs):
                return [1, 0], [1, 0], [0, 1]
            exec_globals['precision_recall_curve'] = dummy_precision_recall_curve
        
        print(f" Executing seaborn code:\n{code}")
        
        # AI-powered self-healing execution with retry mechanism
        max_retries = 2
        for attempt in range(max_retries + 1):
            try:
                # Capture current figure count so we can save before any plt.close() in LLM code
                exec(code, exec_globals)

                # Prefer an existing open figure; avoid blank save after LLM called plt.close()
                fig_nums = plt.get_fignums()
                if fig_nums:
                    plt.figure(fig_nums[-1])
                    plt.savefig(output_path, bbox_inches='tight', dpi=300)
                    plt.close('all')
                    print(f" Seaborn diagram saved as: {os.path.basename(output_path)}")
                    return os.path.basename(output_path)

                if os.path.exists(output_path):
                    print(f" Seaborn diagram saved as: {os.path.basename(output_path)}")
                    return os.path.basename(output_path)

                raise Exception("No seaborn figure was produced")
                
            except Exception as e:
                error_message = str(e)
                print(f" Seaborn diagram generation error (attempt {attempt + 1}/{max_retries + 1}): {error_message}")
                plt.close('all')
                
                if attempt < max_retries:
                    print(f" Attempting AI-powered code correction...")
                    
                    # Try AI-powered error correction
                    try:
                        subject = "General"
                        topic = "Data Visualization"
                        
                        if '# Subject:' in code:
                            subject = code.split('# Subject:')[1].split('\n')[0].strip()
                        if '# Topic:' in code:
                            topic = code.split('# Topic:')[1].split('\n')[0].strip()
                        
                        corrected_code, correction_success = ai_correct_diagram_code(
                            original_code=code,
                            error_message=error_message,
                            library_name="seaborn",
                            subject=subject,
                            topic=topic
                        )
                        
                        if correction_success and corrected_code != code:
                            print(f" AI provided corrected seaborn code, attempting execution...")
                            code = apply_seaborn_fixes(corrected_code, output_path)
                            continue
                        else:
                            print(f" AI correction failed or provided same code")
                            
                    except Exception as ai_error:
                        print(f" AI correction failed: {ai_error}")
                    
                    # Fallback: apply seaborn fixes and retry (BUG-024)
                    print(f" Trying basic seaborn error fixes...")
                    fixed_code = apply_seaborn_fixes(code, output_path)
                    if fixed_code != code:
                        code = fixed_code
                        continue
                    
                else:
                    print(f" All retry attempts failed for seaborn diagram generation")
                    plt.close('all')
                    return None
        
    except Exception as e:
        print(f' Seaborn diagram generation error: {e}')
        traceback.print_exc()
        plt.close('all')
        return None 

def apply_seaborn_fixes(code, output_path):
    """Apply standard seaborn code fixes and transformations"""
    
    # Fix common seaborn color issues (avoid corrupting loc=/cmap=)
    code = re.sub(r'(?<![\w])c=[\'"][^\'\"]*[\'"]', r'color="blue"', code)
    code = re.sub(r'(?<![\w])palette=[\'"][^\'\"]*[\'"]', r'palette="viridis"', code)
    # Prefer saving to the real output path; strip premature plt.close()
    code = re.sub(r'plt\.close\s*\([^)]*\)', '# plt.close deferred', code)
    filename = os.path.basename(output_path)
    code = re.sub(r'plt\.savefig\([\'"][^\'"]*.png[\'"]', f'plt.savefig("{filename}"', code)
    
    # Fix buffer references - use proper filename only, not full path
    filename = os.path.basename(output_path)
    code = re.sub(r'^[ \t]*buffer\s*=\s*(?:io\.)?BytesIO\(\)\s*\n?', '', code, flags=re.M)
    code = re.sub(r'\bbuffer\b', f'"{filename}"', code)
    
    # Fix hardcoded PNG filenames in plt.savefig() calls
    # Replace any hardcoded .png filename in plt.savefig() with our proper filename
    code = re.sub(r'plt\.savefig\([\'"][^\'"]*.png[\'"]', f'plt.savefig("{filename}"', code)
    
    # Add missing imports if needed
    if 'import seaborn as sns' not in code and 'sns.' in code:
        code = 'import seaborn as sns\n' + code
    if 'import matplotlib.pyplot as plt' not in code and 'plt.' in code:
        code = 'import matplotlib.pyplot as plt\n' + code
    if 'import pandas as pd' not in code and 'pd.' in code:
        code = 'import pandas as pd\n' + code
    if 'import numpy as np' not in code and 'np.' in code:
        code = 'import numpy as np\n' + code
    
    # Fix deprecated functions
    code = code.replace('sns.venn2', '# sns.venn2  # Invalid function')
    code = code.replace('sns.venn3', '# sns.venn3  # Invalid function')
    
    return code 