"""Create platform branding assets from the user's supplied copper logo.
The embedded source is a verified 320px WebP derivative of the original.
"""
import base64
import hashlib
from io import BytesIO
from pathlib import Path
from PIL import Image, ImageDraw, ImageOps

ROOT=Path(__file__).resolve().parents[1]
ASSETS=ROOT/'assets'
SOURCE_SHA256='927911ee76e7d34ac30b7a0eee2f0c099e71266f76de62c3a07382293edc0dff'

def mac_icon(emblem,bg):
    """Create one transparent, rounded macOS icon master for PNG and ICNS."""
    size=1024
    inset=96
    tile_size=size-2*inset
    tile=Image.new('RGB',(tile_size,tile_size),bg)
    fitted=ImageOps.contain(emblem,(tile_size-112,tile_size-112),Image.Resampling.LANCZOS)
    tile.paste(fitted,((tile_size-fitted.width)//2,(tile_size-fitted.height)//2))
    # Supersampling keeps the rounded silhouette smooth at small Dock sizes.
    scale=4
    mask=Image.new('L',(tile_size*scale,tile_size*scale),0)
    ImageDraw.Draw(mask).rounded_rectangle((0,0,tile_size*scale-1,tile_size*scale-1),
                                          radius=184*scale,fill=255)
    tile=tile.convert('RGBA')
    tile.putalpha(mask.resize(tile.size,Image.Resampling.LANCZOS))
    result=Image.new('RGBA',(size,size),(0,0,0,0))
    result.paste(tile,(inset,inset))
    return result

def generate():
    data=base64.b64decode((ASSETS/'logo.webp.b64').read_text(encoding='ascii').strip(),validate=True)
    if hashlib.sha256(data).hexdigest()!=SOURCE_SHA256:
        raise ValueError('Logo-Prüfsumme stimmt nicht')
    with Image.open(BytesIO(data)) as original:
        logo=original.convert('RGB')
    if logo.size!=(320,320):raise ValueError('Unexpected logo dimensions')
    logo.save(ASSETS/'logo.png')
    # Preserve the supplied emblem (screen, musical note, play button).
    # At tiny icon sizes the full wordmark would be illegible.
    emblem=logo.crop((65,55,255,207))
    bg=logo.getpixel((0,0))
    def fit(im,size,margin):
        result=Image.new('RGB',size,bg)
        fitted=ImageOps.contain(im,(size[0]-2*margin,size[1]-2*margin),Image.Resampling.LANCZOS)
        result.paste(fitted,((size[0]-fitted.width)//2,(size[1]-fitted.height)//2))
        return result
    icon=fit(emblem,(1024,1024),55)
    icon.resize((256,256),Image.Resampling.LANCZOS).save(ASSETS/'app-icon.png')
    icon.save(ASSETS/'WorshipStudio.ico',sizes=[(16,16),(24,24),(32,32),(48,48),(64,64),(128,128),(256,256)])
    mac=mac_icon(emblem,bg)
    mac.save(ASSETS/'mac-app-icon.png')
    mac.save(ASSETS/'WorshipStudio.icns')
    fit(emblem,(55,58),3).save(ASSETS/'wizard-small.bmp')
    fit(logo,(164,314),8).save(ASSETS/'wizard-large.bmp')
    for filename in ('logo.png','app-icon.png','mac-app-icon.png','WorshipStudio.ico','WorshipStudio.icns','wizard-small.bmp','wizard-large.bmp'):
        with Image.open(ASSETS/filename) as check:check.load()
    print('Branding assets verified and generated.')

if __name__=='__main__':generate()
