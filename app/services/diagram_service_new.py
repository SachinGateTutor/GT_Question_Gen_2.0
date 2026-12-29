import os
import uuid
from PIL import Image
import io
import sys
import traceback
import subprocess
import tempfile
import shutil
import re

# Import the new modular renderers (turtle is lazy: it pulls tkinter, missing on headless Linux)
from .renderers import (
    graphviz_renderer,
    schemdraw_renderer,
    matplotlib_renderer,
    networkx_renderer,
    plotly_renderer,
    seaborn_renderer,
    pillow_renderer,
)

_turtle_renderer_mod = None
_turtle_renderer_attempted = False


def _get_turtle_renderer():
    """Load turtle renderer only when needed; skip if tkinter/turtle unavailable (e.g. EC2)."""
    global _turtle_renderer_mod, _turtle_renderer_attempted
    if _turtle_renderer_attempted:
        return _turtle_renderer_mod
    _turtle_renderer_attempted = True
    try:
        from .renderers import turtle_renderer as tr

        _turtle_renderer_mod = tr
    except ImportError:
        _turtle_renderer_mod = None
    return _turtle_renderer_mod

def detect_diagram_type(code):
    """Detect diagram type using pattern matching (simplified version of diagram_renderer's ML approach)"""
    code_lower = code.lower()
    
    # PlantUML is detected but not supported by renderers (handled in render_diagram)
    if any(pattern in code_lower for pattern in ['@startuml', 'plantuml']):
        return 'plantuml'
    
    # Existing library patterns
    if 'schemdraw' in code_lower or 'drawing()' in code_lower:
        return 'schemdraw'
    elif 'matplotlib' in code_lower or 'plt.' in code_lower:
        return 'matplotlib'
    elif 'networkx' in code_lower or 'nx.' in code_lower:
        return 'networkx'
    elif 'graphviz' in code_lower or 'dot.' in code_lower or 'digraph' in code_lower:
        return 'graphviz'
    elif 'plotly' in code_lower or 'go.' in code_lower:
        return 'plotly'
    elif 'seaborn' in code_lower or 'sns.' in code_lower:
        return 'seaborn'
    elif 'pil' in code_lower or 'imagedraw' in code_lower:
        return 'pillow'
    elif 'turtle' in code_lower:
        return 'turtle'
    
    # Default fallback
    return 'schemdraw'

MAX_DIAGRAM_WIDTH = 960
MAX_DIAGRAM_HEIGHT = 720


def _cap_diagram_png(filepath):
    """Scale an oversized PNG down to the question-card box, keeping aspect ratio."""
    if not filepath or not os.path.exists(filepath):
        return
    with Image.open(filepath) as img:
        width, height = img.size
        if width <= MAX_DIAGRAM_WIDTH and height <= MAX_DIAGRAM_HEIGHT:
            return
        scale = min(MAX_DIAGRAM_WIDTH / float(width), MAX_DIAGRAM_HEIGHT / float(height))
        new_size = (max(1, int(width * scale)), max(1, int(height * scale)))
        resized = img.resize(new_size, Image.Resampling.LANCZOS).copy()
    resized.save(filepath, format='PNG')
    print(f" Diagram scaled from {width}x{height} to {new_size[0]}x{new_size[1]}")


def render_diagram(code, library_name=None, output_folder=None):
    """Render diagram using the specified library with automatic detection"""
    
    if not output_folder:
        print(" Diagram generation error: output_folder is required")
        return None

    # Ensure the output directory exists
    os.makedirs(output_folder, exist_ok=True)
    
    # Auto-detect library if not specified
    if library_name is None:
        library_name = detect_diagram_type(code)
        print(f" Auto-detected diagram type: {library_name}")

    if library_name == 'plantuml':
        print(" PlantUML is not supported by the Python renderer pipeline; failing fast")
        return None
    
    filename = f"{library_name}_{uuid.uuid4().hex[:8]}.png"
    filepath = os.path.join(output_folder, filename)
    
    try:
        # Use the modular renderer approach
        if library_name == 'schemdraw':
            rendered = schemdraw_renderer.render(code, filepath)
        elif library_name == 'matplotlib':
            rendered = matplotlib_renderer.render(code, filepath)
        elif library_name == 'networkx':
            rendered = networkx_renderer.render(code, filepath)
        elif library_name == 'graphviz':
            rendered = graphviz_renderer.render(code, filepath)
        elif library_name == 'plotly':
            rendered = plotly_renderer.render(code, filepath)
        elif library_name == 'seaborn':
            rendered = seaborn_renderer.render(code, filepath)
        elif library_name == 'pillow':
            rendered = pillow_renderer.render(code, filepath)
        elif library_name == 'turtle':
            tr = _get_turtle_renderer()
            if tr is None:
                print(
                    " Turtle renderer unavailable (tkinter/turtle missing); not falling back to schemdraw for turtle code"
                )
                return None
            rendered = tr.render(code, filepath)
        else:
            print(f" Unknown library: {library_name}, falling back to schemdraw")
            rendered = schemdraw_renderer.render(code, filepath)

        if rendered:
            _cap_diagram_png(filepath)
        return rendered
            
    except Exception as e:
        print(f' Diagram generation error for {library_name}: {e}')
        traceback.print_exc()
        return None

# Backward compatibility - keep the old function name
def render_diagram_old(code, library_name, output_folder):
    """Legacy function for backward compatibility"""
    return render_diagram(code, library_name, output_folder) 