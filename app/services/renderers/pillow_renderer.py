from PIL import Image, ImageDraw
import os
import traceback
import re
import io

def render(code: str, output_path: str):
    """Render pillow diagram with improved error handling (no fake placeholders)."""
    
    try:
        # Quote-normalize color kwargs without rewriting short identifiers like loc=
        code = re.sub(r'(?<![\w])fill=[\'"]([^\'"]*)[\'"]', r'fill="\1"', code)
        code = re.sub(r'(?<![\w])outline=[\'"]([^\'"]*)[\'"]', r'outline="\1"', code)
        code = re.sub(r'(?<![\w])color=[\'"]([^\'"]*)[\'"]', r'color="\1"', code)
        
        buffer = io.BytesIO()
        exec_globals = {
            'Image': Image,
            'ImageDraw': ImageDraw,
            'output_path': output_path,
            'buffer': buffer,
            'io': io,
            'os': os,
        }
        
        print(f" Executing pillow code:\n{code}")
        exec(code, exec_globals)
        
        if os.path.exists(output_path):
            print(f" Pillow diagram saved as: {os.path.basename(output_path)}")
            return os.path.basename(output_path)

        # If code wrote into buffer instead of output_path
        if buffer.tell() or buffer.getvalue():
            buffer.seek(0)
            with open(output_path, 'wb') as f:
                f.write(buffer.getvalue())
            print(f" Pillow diagram saved as: {os.path.basename(output_path)}")
            return os.path.basename(output_path)

        # Prefer Image objects left in the namespace
        for value in exec_globals.values():
            if isinstance(value, Image.Image):
                value.save(output_path)
                print(f" Pillow diagram saved as: {os.path.basename(output_path)}")
                return os.path.basename(output_path)

        print(" Pillow diagram generation failed: no image written")
        return None
        
    except Exception as e:
        print(f' Pillow diagram generation error: {e}')
        traceback.print_exc()
        return None
