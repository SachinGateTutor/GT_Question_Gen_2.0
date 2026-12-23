import schemdraw
import schemdraw.elements as elm
import schemdraw.logic as logic
import schemdraw.flow as flow
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import io
import traceback
import re
import os
import inspect
from PIL import Image
from ..openai_service import ai_correct_diagram_code

# Comprehensive element mapping for schemdraw compatibility
ELEMENT_MAPPINGS = {
    # Logic gates - map aliases to real schemdraw.logic elements
    'And': 'logic.And',
    'AND': 'logic.And',
    'And2': 'logic.And',
    'AND2': 'logic.And',
    'AndGate': 'logic.And',
    'ANDGATE': 'logic.And',
    
    'Or': 'logic.Or',
    'OR': 'logic.Or',
    'Or2': 'logic.Or',
    'OR2': 'logic.Or',
    'OrGate': 'logic.Or',
    'ORGATE': 'logic.Or',
    
    'Not': 'logic.Not',
    'NOT': 'logic.Not',
    'NotGate': 'logic.Not',
    'NOTGATE': 'logic.Not',
    'Inverter': 'logic.Not',
    
    'Nand': 'logic.Nand',
    'NAND': 'logic.Nand',
    'Nand2': 'logic.Nand',
    'NAND2': 'logic.Nand',
    'NandGate': 'logic.Nand',
    
    'Nor': 'logic.Nor',
    'NOR': 'logic.Nor',
    'Nor2': 'logic.Nor',
    'NOR2': 'logic.Nor',
    'NorGate': 'logic.Nor',
    
    'Xor': 'logic.Xor',
    'XOR': 'logic.Xor',
    'Xor2': 'logic.Xor',
    'XOR2': 'logic.Xor',
    'XorGate': 'logic.Xor',
    
    'Xnor': 'logic.Xnor',
    'XNOR': 'logic.Xnor',
    'Xnor2': 'logic.Xnor',
    'XNOR2': 'logic.Xnor',
    'XnorGate': 'logic.Xnor',
    
    # Input/Output elements
    'Input': 'logic.Buf',
    'INPUT': 'logic.Buf',
    'In': 'logic.Buf',
    'Output': 'logic.Buf',
    'OUTPUT': 'logic.Buf',
    'Out': 'logic.Buf',
    
    # Basic shapes and elements
    'Box': 'elm.Rect',
    'BOX': 'elm.Rect',
    'Rectangle': 'elm.Rect',
    'RECTANGLE': 'elm.Rect',
    'Rect': 'elm.Rect',
    'RECT': 'elm.Rect',
    
    'Circle': 'elm.Dot',
    'CIRCLE': 'elm.Dot',
    
    'Line': 'elm.Line',
    'LINE': 'elm.Line',
    
    'Dot': 'elm.Dot',
    'DOT': 'elm.Dot',
    'Dot_OPEN': 'elm.Dot',
    
    'Arrow': 'elm.Line',  # Use Line instead of Arrow if Arrow doesn't exist
    'ARROW': 'elm.Line',
    'Arrowhead': 'elm.Line',
    'ARROWHEAD': 'elm.Line',
    
    # Electronic components
    'Resistor': 'elm.Resistor',
    'RESISTOR': 'elm.Resistor',
    'R': 'elm.Resistor',
    
    'Capacitor': 'elm.Capacitor',
    'CAPACITOR': 'elm.Capacitor',
    'C': 'elm.Capacitor',
    
    'Inductor': 'elm.Inductor',
    'INDUCTOR': 'elm.Inductor',
    'L': 'elm.Inductor',
    
    'Ground': 'elm.Ground',
    'GROUND': 'elm.Ground',
    'GND': 'elm.Ground',
    
    'Battery': 'elm.Battery',
    'BATTERY': 'elm.Battery',
    'Voltage': 'elm.Battery',
    
    'Label': 'elm.Label',
    'LABEL': 'elm.Label',
    'Text': 'elm.Label',
    'TEXT': 'elm.Label',
}

# Obsolete v0.x aliases only. Anchors such as .start/.end/.N/.in1 are valid Schemdraw 0.19 APIs.
INVALID_METHODS = [
    'endstyle', 'lftlabel', 'botlabel', 'toplabel', 'rgtlabel'
]


def _matching_paren(text: str, open_idx: int) -> int:
    depth = 0
    for idx in range(open_idx, len(text)):
        char = text[idx]
        if char == '(':
            depth += 1
        elif char == ')':
            depth -= 1
            if depth == 0:
                return idx
    return -1


def rewrite_d_add_calls(code: str) -> str:
    """Rewrite d.add(...) while preserving node variables used by multi-branch circuits."""
    pieces = []
    cursor = 0
    while True:
        found = code.find('d.add(', cursor)
        if found == -1:
            pieces.append(code[cursor:])
            break
        open_idx = found + len('d.add')
        close_idx = _matching_paren(code, open_idx)
        if close_idx == -1:
            pieces.append(code[cursor:])
            break
        expr = code[open_idx + 1:close_idx].strip()
        line_start = code.rfind('\n', 0, found) + 1
        prefix = code[line_start:found]
        assign_match = re.match(r'^(\s*)([A-Za-z_]\w*)\s*=\s*$', prefix)
        pieces.append(code[cursor:line_start])
        if assign_match:
            indent, name = assign_match.group(1), assign_match.group(2)
            pieces.append(f'{indent}{name} = {expr}\n{indent}d += {name}')
        else:
            pieces.append(prefix + f'd += {expr}')
        cursor = close_idx + 1
    return ''.join(pieces)


def force_opaque_white_png(output_path: str, padding: int = 24) -> None:
    """Composite any transparent Schemdraw PNG onto opaque white with padding."""
    with Image.open(output_path) as image:
        rgba = image.convert('RGBA')
        white = Image.new('RGBA', rgba.size, (255, 255, 255, 255))
        composed = Image.alpha_composite(white, rgba).convert('RGB')
        canvas = Image.new(
            'RGB',
            (composed.width + padding * 2, composed.height + padding * 2),
            (255, 255, 255),
        )
        canvas.paste(composed, (padding, padding))
        canvas.save(output_path, format='PNG')


def png_has_white_corners(output_path: str) -> bool:
    with Image.open(output_path) as image:
        rgb = image.convert('RGB')
        width, height = rgb.size
        if width < 2 or height < 2:
            return False
        corners = [
            rgb.getpixel((0, 0)),
            rgb.getpixel((width - 1, 0)),
            rgb.getpixel((0, height - 1)),
            rgb.getpixel((width - 1, height - 1)),
        ]
        return all(pixel == (255, 255, 255) for pixel in corners)


def png_is_blank(output_path: str) -> bool:
    with Image.open(output_path) as image:
        rgb = image.convert('RGB')
        extrema = rgb.getextrema()
        return all(low == 255 and high == 255 for low, high in extrema)


POSITIVE_FEEDBACK_TOPICS = (
    'comparator', 'schmitt', 'schmidt', 'hysteresis', 'oscillator',
    'positive feedback', 'relaxation',
)


def static_schemdraw_quality_issues(code: str, topic: str = "") -> list:
    """Catch textbook-circuit mistakes before exec so AI repair sees them first."""
    issues = []
    text = f"{topic or ''} {code or ''}"
    lowered = text.lower()

    if re.search(r'\b(?:elm|e|elements)\.(?:Rect|Box)\s*\(', code or ''):
        empty_label = re.search(r'\.label\(\s*(?:[\'"]{2}|[\'"]{6})\s*\)', code or '')
        multiline_label = re.search(
            r'(?:Rect|Box)[\s\S]{0,240}\.label\(\s*(?:[ruRU]?[\'"]{3}|[\'"][^\'"]*\\n)',
            code or '',
        )
        if empty_label or multiline_label or re.search(
            r'(?:Rect|Box)[\s\S]{0,240}\.label\(\s*[\'"][^\'"]{40,}',
            code or '',
        ):
            issues.append(
                "Empty or multi-line Rect/Box spec callout notes are not allowed; "
                "use short component labels on the real devices instead."
            )

    skip_feedback = any(key in lowered for key in POSITIVE_FEEDBACK_TOPICS)
    linear_amp = any(
        key in lowered
        for key in ('inverting', 'non-inverting', 'noninverting', 'amplifier')
    )
    if linear_amp and not skip_feedback and re.search(r'\b(?:elm|e)\.Opamp\s*\(', code or ''):
        feedback_on_in2 = re.search(
            r'Resistor\s*\([^)]*\)[^\n]{0,160}(?:Rf|RF|feedback)[^\n]{0,80}\.in2'
            r'|(?:Rf|RF|feedback)[^\n]{0,80}Resistor\s*\([^)]*\)[^\n]{0,120}\.in2'
            r'|Resistor\s*\([^)]*\)[^\n]{0,80}\.to\([^)]*\.in2[^)]*\)[^\n]{0,40}(?:Rf|RF|feedback)',
            code or '',
            flags=re.I,
        )
        rf_missing_in1 = (
            re.search(r'(?:Rf|RF|feedback)', code or '', flags=re.I)
            and re.search(r'\.in2\b', code or '')
            and not re.search(r'\.in1\b', code or '')
        )
        if feedback_on_in2 or rf_missing_in1:
            issues.append(
                "Inverting/non-inverting amplifier feedback resistor is attached to the wrong "
                "op-amp input. Negative feedback Rf must connect op.out to op.in1 (-), not in2 (+)."
            )
    return issues


def _find_drawing(exec_globals):
    for value in exec_globals.values():
        if isinstance(value, schemdraw.Drawing):
            return value
    return None


def _absolute_text_bbox(element, segment):
    from schemdraw.types import Point
    bbox = segment.get_bbox()
    corners = (
        element.transform.transform(Point((bbox.xmin, bbox.ymin))),
        element.transform.transform(Point((bbox.xmax, bbox.ymin))),
        element.transform.transform(Point((bbox.xmin, bbox.ymax))),
        element.transform.transform(Point((bbox.xmax, bbox.ymax))),
    )
    xs = [point.x for point in corners]
    ys = [point.y for point in corners]
    return min(xs), min(ys), max(xs), max(ys)


def find_overlapping_schemdraw_labels(drawing) -> list:
    """Return colliding label pairs after transforming local text bboxes into drawing space."""
    if drawing is None:
        return []
    from schemdraw.segments import SegmentText

    labels = []
    for element in getattr(drawing, 'elements', []):
        for segment in getattr(element, 'segments', []):
            if not isinstance(segment, SegmentText):
                continue
            text = str(getattr(segment, 'text', '') or '').strip()
            if not text:
                continue
            try:
                labels.append((text, _absolute_text_bbox(element, segment)))
            except Exception:
                continue

    collisions = []
    for i, (left_text, left) in enumerate(labels):
        for right_text, right in labels[i + 1:]:
            overlap_w = min(left[2], right[2]) - max(left[0], right[0])
            overlap_h = min(left[3], right[3]) - max(left[1], right[1])
            if overlap_w <= 0.04 or overlap_h <= 0.04:
                continue
            left_area = max((left[2] - left[0]) * (left[3] - left[1]), 1e-6)
            right_area = max((right[2] - right[0]) * (right[3] - right[1]), 1e-6)
            if (overlap_w * overlap_h) / min(left_area, right_area) < 0.25:
                continue
            collisions.append((left_text, right_text))
    return collisions

def get_available_elements():
    """Get all actually available elements in current schemdraw installation"""
    available = set()
    
    # Check elm (elements) module
    try:
        for name in dir(elm):
            if not name.startswith('_') and callable(getattr(elm, name)):
                available.add(f'elm.{name}')
    except:
        pass
    
    # Check logic module  
    try:
        for name in dir(logic):
            if not name.startswith('_') and callable(getattr(logic, name)):
                available.add(f'logic.{name}')
    except:
        pass
        
    return available

def validate_element_exists(element_name):
    """Check if an element actually exists in schemdraw"""
    try:
        if element_name.startswith('elm.'):
            return hasattr(elm, element_name[4:]) and callable(getattr(elm, element_name[4:]))
        elif element_name.startswith('logic.'):
            return hasattr(logic, element_name[6:]) and callable(getattr(logic, element_name[6:]))
        return False
    except:
        return False

def render(code: str, output_path: str):
    """Render schemdraw diagram with enhanced AI-powered self-healing"""
    
    # Apply schemdraw-specific fixes. Keep this source for retries so a
    # failed clean cannot be fed back into the cleaner.
    original_source = apply_schemdraw_fixes(code, output_path)
    code = original_source
        
    # AI-powered self-healing execution with retry mechanism
    max_retries = 3  # Increased retries for better success rate
    last_error = None
    overlap_retry_used = False
    
    for attempt in range(max_retries + 1):
        try:
            # Clean up the code with progressive enhancement
            code = clean_schemdraw_code(code, attempt)
            topic_hint = extract_context_from_code(original_source, "Topic", "")
            quality_issues = static_schemdraw_quality_issues(code, topic_hint)
            if quality_issues:
                raise Exception("; ".join(quality_issues))

            # Create buffer for image
            buffer = io.BytesIO()
            
            # Prepare execution environment with restricted globals
            schemdraw.config(
                bgcolor='white',
                color='#111827',
                lw=2.0,
                font='DejaVu Sans',
                fontsize=12,
            )
            exec_globals = {
                'schemdraw': schemdraw, 
                'elm': elm, 
                'e': elm,  # Common alias
                'elements': elm,  # Another common alias
                'logic': logic,
                'flow': flow,
                'buffer': buffer,
                'io': io,
                'matplotlib': matplotlib
            }
            
            print(f" Executing schemdraw code (attempt {attempt + 1}):\n{code}")
            
            # Validate code before execution
            validation_errors = validate_schemdraw_code(code)
            if validation_errors:
                print(f" Code validation warnings: {', '.join(validation_errors)}")
            
            exec(code, exec_globals)
            
            # Save the buffer to output path
            buffer.seek(0)
            if buffer.getvalue():  # Check if buffer has content
                with open(output_path, 'wb') as f:
                    f.write(buffer.getvalue())
                force_opaque_white_png(output_path)

                if png_is_blank(output_path) or not png_has_white_corners(output_path):
                    raise Exception("Rendered PNG failed the opaque white-background quality check")

                collisions = find_overlapping_schemdraw_labels(_find_drawing(exec_globals))
                if collisions and not overlap_retry_used:
                    overlap_retry_used = True
                    named = ", ".join(f"'{left}'/'{right}'" for left, right in collisions[:6])
                    raise Exception(
                        "Schemdraw text labels overlap: "
                        f"{named}. Move those labels apart with loc=, ofst=, or shorter text."
                    )
                
                print(f" Schemdraw diagram saved as: {os.path.basename(output_path)}")
                return os.path.basename(output_path)
            else:
                raise Exception("No diagram content generated in buffer")
            
        except Exception as e:
            last_error = e
            error_message = str(e)
            print(f" Schemdraw diagram generation error (attempt {attempt + 1}/{max_retries + 1}): {error_message}")
            
            if attempt < max_retries:
                print(f" Attempting enhanced code correction...")
                
                # Try AI-powered error correction first
                if attempt == 0:
                    try:
                        # Extract context from code comments or use defaults
                        subject = extract_context_from_code(original_source, "Subject", "Electronics")
                        topic = extract_context_from_code(original_source, "Topic", "Circuit Diagram")
                        
                        corrected_code, correction_success = ai_correct_diagram_code(
                            original_code=original_source,
                            error_message=error_message,
                            library_name="schemdraw",
                            subject=subject,
                            topic=topic
                        )
                        
                        if correction_success and corrected_code != original_source:
                            print(f" AI provided corrected schemdraw code")
                            code = apply_schemdraw_fixes(corrected_code, output_path)
                            continue
                        else:
                            print(f" AI correction failed or provided same code")
                            
                    except Exception as ai_error:
                        print(f" AI correction failed: {ai_error}")
                
                # Progressive fallback fixes start from the original source,
                # not from text a previous clean already rewrote.
                print(f" Applying progressive schemdraw fixes (level {attempt + 1})...")
                try:
                    code = original_source
                    if attempt == 1:
                        # More aggressive element fixing
                        code = fix_elements_with_fallbacks(code)
                    elif attempt == 2:
                        # Simplify to basic elements only
                        code = simplify_to_basic_elements(code)
                    
                    # Assignment and colon fixes only. Parentheses are left intact.
                    code = fix_common_syntax_errors(code)
                    continue
                    
                except Exception as fix_error:
                    print(f" Fix attempt failed: {fix_error}")
            
    print(f" All retry attempts failed for schemdraw diagram generation")
    print(f" Final error: {last_error}")
    print(f" Diagram generation failed - no misleading fallback will be generated")
    return None 

def extract_context_from_code(code, key, default):
    """Extract context information from code comments"""
    try:
        if f'# {key}:' in code:
            return code.split(f'# {key}:')[1].split('\n')[0].strip()
        return default
    except:
        return default

def validate_schemdraw_code(code):
    """Validate schemdraw code and return list of potential issues"""
    issues = []
    
    # Check for common problematic patterns
    if 'e.And(' in code and not validate_element_exists('logic.And'):
        issues.append("'And' element may not exist, consider using logic.And")
    
    if 'e.Input(' in code and not validate_element_exists('logic.Buf'):
        issues.append("'Input' element may not exist")
        
    # Check for invalid method calls
    for method in INVALID_METHODS:
        if f'.{method}(' in code:
            issues.append(f"Invalid method '.{method}()' found")
    
    # Check for proper Drawing instantiation
    if 'd = schemdraw.Drawing()' not in code and 'Drawing()' in code:
        issues.append("Missing proper Drawing instantiation")
        
    # Check for save/buffer usage
    if 'd.save(' not in code and 'buffer' in code:
        issues.append("Missing save() call to buffer")
    
    return issues

def apply_schemdraw_fixes(code, output_path):
    """Apply schemdraw-specific fixes to the code"""
    # Replace buffer references with actual filename for save operations
    filename = os.path.basename(output_path)
    
    # Handle various buffer reference patterns
    code = re.sub(r"d\.save\(\s*buffer\s*,\s*fmt\s*=\s*['\"]png['\"]\s*\)", "d.save(buffer, transparent=False, dpi=220)", code)
    code = re.sub(r"\.save\(\s*buffer\s*,\s*fmt\s*=\s*['\"]png['\"]\s*\)", ".save(buffer, transparent=False, dpi=220)", code)
    
    # Ensure buffer is used correctly without fmt parameter
    if 'buffer' not in code and 'd.save(' in code:
        code = re.sub(r'd\.save\([^)]*\)', 'd.save(buffer, transparent=False, dpi=220)', code)
    elif 'd.save(buffer)' in code and 'transparent=' not in code:
        code = code.replace('d.save(buffer)', 'd.save(buffer, transparent=False, dpi=220)')
    
    return code

def _schemdraw_compiles(code: str) -> bool:
    try:
        compile(code, "<schemdraw>", "exec")
        return True
    except SyntaxError:
        return False

def clean_schemdraw_code(code: str, attempt: int = 0) -> str:
    """Clean and fix schemdraw code with progressive enhancement based on attempt number"""
    
    # Safe renames only. A script that already compiles is executed as-is.
    code = apply_basic_cleaning(code)
    code = ensure_proper_structure(code)
    if _schemdraw_compiles(code):
        return code
    
    # Progressive enhancement based on attempt
    if attempt >= 1:
        code = apply_aggressive_element_mapping(code)
    
    if attempt >= 2:
        code = apply_extreme_simplification(code)
    
    code = fix_common_syntax_errors(code)
    code = ensure_proper_structure(code)
    
    return code

def _strip_method_call(code: str, method: str) -> str:
    """Remove .method(...) even when the arguments contain nested parentheses."""
    needle = f'.{method}('
    pieces = []
    start = 0
    while True:
        found = code.find(needle, start)
        if found == -1:
            pieces.append(code[start:])
            break
        pieces.append(code[start:found])
        index = found + len(needle)
        depth = 1
        while index < len(code) and depth:
            if code[index] == '(':
                depth += 1
            elif code[index] == ')':
                depth -= 1
            index += 1
        start = index
    return ''.join(pieces)

def apply_basic_cleaning(code: str) -> str:
    """Apply basic code cleaning and fixes"""
    
    # Fix library name variations
    code = code.replace('SchemDraw', 'schemdraw')
    code = code.replace('import schemdraw as schem', 'import schemdraw')
    code = code.replace('import SchemDraw', 'import schemdraw')
    
    # Fix import statements
    code = re.sub(r'import \w*[Ss]chem[Dd]raw\.elements as \w+', 'import schemdraw.elements as elm', code)
    code = re.sub(r'from schemdraw import elements', 'import schemdraw.elements as elm', code)
    code = re.sub(r'from schemdraw\.elements import .*', 'import schemdraw.elements as elm', code)
    
    # Standardize element access
    code = re.sub(r'\belements\.', 'elm.', code)
    code = re.sub(r'\be\.', 'elm.', code)
    for alias, real in (
        ('And', 'logic.And'), ('Or', 'logic.Or'), ('Not', 'logic.Not'),
        ('Nand', 'logic.Nand'), ('Nor', 'logic.Nor'), ('Xor', 'logic.Xor'),
        ('Xnor', 'logic.Xnor'),
    ):
        code = re.sub(rf'\belm\.{alias}\b', real, code)
    code = re.sub(r'\.fillcolor\s*\(', '.fill(', code)
    code = re.sub(r'\belm\.Circle\b', 'elm.Dot', code)
    
    # Fix Drawing instantiation
    code = re.sub(r'schem\.Drawing\(\)', 'schemdraw.Drawing()', code)
    code = re.sub(r'(\w+)\.Drawing\(\)', 'schemdraw.Drawing()', code)
    
    # Convert d.add(...) to d += ... without dropping node variables
    code = rewrite_d_add_calls(code)
    
    # Remove invalid method calls, including ones whose arguments contain parentheses
    for method in INVALID_METHODS:
        code = _strip_method_call(code, method)
        code = re.sub(rf'\.{method}\b', '', code)
    
    # Fix save calls - remove fmt parameter which isn't supported
    code = re.sub(r'd\.save\([^,)]*,\s*fmt=["\'][^"\']*["\']\)', 'd.save(buffer, transparent=False, dpi=220)', code)
    code = re.sub(r'd\.save\([\'"][^\'"]*[\'"]\)', 'd.save(buffer, transparent=False, dpi=220)', code)
    code = re.sub(r'd\.draw\(\)', 'd.save(buffer, transparent=False, dpi=220)', code)
    
    return code

def apply_aggressive_element_mapping(code: str) -> str:
    """Apply aggressive element name mapping"""
    
    # Apply all element mappings
    for old_name, new_name in ELEMENT_MAPPINGS.items():
        # Handle various patterns
        patterns = [
            f'elm.{old_name}',
            f'e.{old_name}', 
            f'elements.{old_name}',
            f'logic.{old_name}'
        ]
        
        for pattern in patterns:
            if validate_element_exists(new_name):
                # Match the whole element name so elm.R does not rewrite elm.Rect.
                code = re.sub(rf'{re.escape(pattern)}\b', new_name, code)
    
    return code

def apply_extreme_simplification(code: str) -> str:
    """Apply extreme simplification - use only basic guaranteed elements"""
    
    # Keep real logic gates. Only normalize aliases and missing shape names.
    basic_mappings = {
        r'elm\.And\w*\(\)': 'logic.And()',
        r'elm\.Or\w*\(\)': 'logic.Or()',
        r'elm\.Not\w*\(\)': 'logic.Not()',
        r'elm\.Nand\w*\(\)': 'logic.Nand()',
        r'elm\.Nor\w*\(\)': 'logic.Nor()',
        r'elm\.Xor\w*\(\)': 'logic.Xor()',
        r'elm\.Xnor\w*\(\)': 'logic.Xnor()',
        
        # Ensure basic elements exist
        r'elm\.Box\(\)': 'elm.Rect()',
        r'elm\.Rectangle\(\)': 'elm.Rect()',
        r'elm\.DOT\(\)': 'elm.Dot()',
        r'elm\.LINE\(\)': 'elm.Line()',
        r'elm\.ARROW\(\)': 'elm.Line()',
    }
    
    for pattern, replacement in basic_mappings.items():
        code = re.sub(pattern, replacement, code)
    
    return code

def fix_elements_with_fallbacks(code: str) -> str:
    """Fix elements with intelligent fallbacks"""
    
    # Check what's actually available and provide smart fallbacks
    available_elements = get_available_elements()
    
    # Logic gate fallbacks
    logic_fallbacks = {
        'logic.And': ['logic.And', 'logic.And2'],
        'logic.Or': ['logic.Or', 'logic.Or2'],
        'logic.Not': ['logic.Not'],
        'logic.Input': ['logic.Buf'],
        'logic.Output': ['logic.Buf']
    }
    
    for target, fallbacks in logic_fallbacks.items():
        if target in code:
            for fallback in fallbacks:
                if fallback in available_elements:
                    code = code.replace(target, fallback)
                    break
            else:
                print(f" No real fallback available for {target}")
    
    return code

def simplify_to_basic_elements(code: str) -> str:
    """Simplify code to use only the most basic elements"""
    
    # Replace all complex elements with basic shapes
    # Keep real circuit and logic components. Only repair names corrupted by earlier regexes.
    simplifications = {
        r'elm\.(?:And)\w*\(\)': 'logic.And()',
        r'elm\.(?:Or)\w*\(\)': 'logic.Or()',
        r'elm\.(?:Not)\w*\(\)': 'logic.Not()',
        r'elm\.(?:Arrow|ARROW)\(\)': 'elm.Line()',
        r'elm\.Resistorect\(\)': 'elm.Resistor()',
        r'elm\.Inductorine\(\)': 'elm.Inductor()',
        r'elm\.Inductorabel\(\)': 'elm.Label()',
        r'elm\.Capacitorircle\(\)': 'elm.Capacitor()',
    }
    
    for pattern, replacement in simplifications.items():
        code = re.sub(pattern, replacement, code)
    
    return code

def fix_common_syntax_errors(code: str) -> str:
    """Fix common syntax errors in schemdraw code"""
    
    # Keep node variables: "op = d += elm.Opamp()" becomes "op = elm.Opamp(); d += op"
    def _keep_node_assignment(match):
        indent, name, expr = match.group(1), match.group(2), match.group(3).strip()
        return f'{indent}{name} = {expr}\n{indent}d += {name}'

    code = re.sub(
        r'^(\s*)([A-Za-z_]\w*)\s*=\s*d\s*\+=\s*(.+)$',
        _keep_node_assignment,
        code,
        flags=re.MULTILINE,
    )
    
    # Fix missing colons (more precise patterns)
    colon_patterns = [
        (r'^(\s*)(for\s+[^:\n#]+)(?<![:\n])\s*\n', r'\1\2:\n'),
        (r'^(\s*)(if\s+[^:\n#]+)(?<![:\n])\s*\n', r'\1\2:\n'),
        (r'^(\s*)(while\s+[^:\n#]+)(?<![:\n])\s*\n', r'\1\2:\n'),
        (r'^(\s*)(def\s+[^:\n#]+)(?<![:\n])\s*\n', r'\1\2:\n'),
        (r'^(\s*)(class\s+[^:\n#]+)(?<![:\n])\s*\n', r'\1\2:\n'),
    ]
    
    for pattern, replacement in colon_patterns:
        code = re.sub(pattern, replacement, code, flags=re.MULTILINE)
    
    return code

def ensure_proper_structure(code: str) -> str:
    """Ensure code has proper structure with necessary imports and setup"""
    
    lines = []
    
    # Ensure imports (avoid duplicates)
    imports_needed = []
    if 'schemdraw' in code and 'import schemdraw' not in code:
        imports_needed.append('import schemdraw')
    if ('elm.' in code or 'elements.' in code) and 'import schemdraw.elements as elm' not in code:
        imports_needed.append('import schemdraw.elements as elm')
    if 'logic.' in code and 'import schemdraw.logic as logic' not in code:
        imports_needed.append('import schemdraw.logic as logic')
    if 'flow.' in code and 'import schemdraw.flow as flow' not in code:
        imports_needed.append('import schemdraw.flow as flow')
    
    # Add missing imports
    for imp in imports_needed:
        if imp not in code:
            lines.append(imp)
    
    # Add the original code
    lines.append(code)
    
    code = '\n'.join(lines)
    
    # Ensure Drawing instantiation
    if 'schemdraw.Drawing(' not in code and ('d +=' in code or 'd.save' in code):
        code = 'd = schemdraw.Drawing(unit=3.6, fontsize=12)\n' + code
    
    # Ensure save call exists and is correct
    if 'd.save(' not in code and 'd +=' in code:
        code += '\nd.save(buffer, transparent=False, dpi=220)'
    
    # Fix any remaining fmt parameters
    code = re.sub(r'd\.save\([^,)]*,\s*fmt\s*=\s*["\'][^"\']*["\']\)', 'd.save(buffer, transparent=False, dpi=220)', code)
    
    return code