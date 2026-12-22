import turtle
import os
import traceback
from PIL import Image

def render(code: str, output_path: str):
    """
    Render turtle diagram.

    On headless / worker threads turtle often cannot capture the canvas reliably.
    Fail fast with None instead of writing a misleading placeholder (BUG-024).
    """
    try:
        exec_globals = {
            'turtle': turtle,
            'output_path': output_path,
            'os': os,
        }
        
        print(f" Executing turtle code:\n{code}")
        exec(code, exec_globals)

        if os.path.exists(output_path):
            print(f" Turtle diagram saved as: {os.path.basename(output_path)}")
            return os.path.basename(output_path)

        # Attempt PostScript capture when available
        try:
            canvas = turtle.getcanvas()
            ps_path = output_path + '.ps'
            canvas.postscript(file=ps_path)
            # Convert PS via Pillow if possible; otherwise leave failure
            try:
                img = Image.open(ps_path)
                img.save(output_path)
                os.remove(ps_path)
                turtle.bye()
                print(f" Turtle diagram saved as: {os.path.basename(output_path)}")
                return os.path.basename(output_path)
            except Exception:
                if os.path.exists(ps_path):
                    os.remove(ps_path)
        except Exception as capture_error:
            print(f" Turtle canvas capture unavailable: {capture_error}")

        print(" Turtle diagram generation failed: no image captured (no placeholder written)")
        try:
            turtle.bye()
        except Exception:
            pass
        return None
        
    except Exception as e:
        print(f' Turtle diagram generation error: {e}')
        traceback.print_exc()
        try:
            turtle.bye()
        except Exception:
            pass
        return None
