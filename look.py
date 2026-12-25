import base64, io, subprocess, sys
sys.path[:0] = ['src']
from pathlib import Path
from PIL import Image
from ugc.motion import MotionScene, render_motion, availability
print(availability())
T = 'अगले भाग के लिए ट्रेन'
for r, k, kw in (('manim', 'counter', dict(values=[333], labels=['3:33 की लोकल ट्रेन'])), ('manim', 'steps', dict(labels=['लिए', 'Edit', 'क्षमा'])),
                 ('manim', 'bars', dict(values=[1, 3], labels=['ट्रेन', 'बस'])), ('three', 'stage', dict(subtitle='क्षमा 4 tools'))):
    try:
        out = render_motion(MotionScene(renderer=r, kind=k, title=T, duration_sec=2.6, width=540, height=960, fps=10, **kw), Path(f'{r}-{k}.mp4'))
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-sseof', '-0.2', '-i', str(out), '-frames:v', '1', '-update', '1', f'{r}-{k}.png'], check=True)
        b = io.BytesIO(); Image.open(f'{r}-{k}.png').convert('RGB').resize((360, 640)).save(b, 'JPEG', quality=70); print('@@IMG', f'{r}-{k}.jpg', base64.b64encode(b.getvalue()).decode())
    except Exception as e:
        import traceback; traceback.print_exc()
