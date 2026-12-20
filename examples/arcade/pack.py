from pathlib import Path
import json,base64
bundle={p.stem:base64.b64encode(p.read_bytes()).decode() for p in map(Path,['move.emp','snake.emp','raster.emp'])}
Path('EmperorSnake.html').write_text(Path('screen.html').read_text().replace('/*VM*/',Path('vm.js').read_text().replace('IMAGES',json.dumps(bundle))))
