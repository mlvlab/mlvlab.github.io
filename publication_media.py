"""Build local publication thumbnails and their click-to-expand media."""
import io
import json
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageSequence

# Publications uses 220 CSS pixels on desktop and up to 280 on mobile.
PREVIEW_SIZE = 560
POSTER_SIZE = 280
PREVIEW_FPS = 24


def webp(image, size, quality=80):
    """A still frame for the list, never enlarged."""
    frame = image.convert('RGBA')
    frame.thumbnail((size, size), Image.Resampling.LANCZOS)
    out = io.BytesIO()
    frame.save(out, 'WEBP', quality=quality)
    return out.getvalue()


def animated_webp(image, size, quality):
    """Keep variable frame timing, including GIFs with partial-frame updates."""
    durations, resized = [], []
    shrink = max(image.size) > size
    for frame in ImageSequence.Iterator(image):
        frame.load()
        durations.append(frame.info.get('duration') or 100)
        if shrink:
            small = frame.convert('RGBA')
            small.thumbnail((size, size), Image.Resampling.LANCZOS)
            resized.append(small)
    image.seek(0)
    out = io.BytesIO()
    # Pillow can read an unscaled animation directly, without a list of copies.
    first = resized[0] if shrink else image
    first.save(out, 'WEBP', save_all=True, append_images=resized[1:],
               duration=durations, loop=0, quality=quality, method=4)
    return out.getvalue()


def is_mp4(data):
    return data[4:8] == b'ftyp' and data[8:12] not in (b'avif', b'avis', b'heic', b'mif1')


def run_media_tool(args, timeout=300):
    try:
        return subprocess.run(args, check=True, capture_output=True, timeout=timeout).stdout
    except FileNotFoundError as error:
        raise RuntimeError(f'{args[0]} is required for publication videos') from error
    except subprocess.CalledProcessError as error:
        detail = error.stderr.decode(errors='replace').strip()[:240]
        raise ValueError(f'{args[0]} failed: {detail}') from error


def video_info(path):
    output = run_media_tool([
        'ffprobe', '-v', 'error', '-protocol_whitelist', 'file', '-f', 'mov',
        '-count_packets', '-show_entries',
        'stream=codec_name,width,height,pix_fmt,avg_frame_rate,duration,nb_frames,nb_read_packets',
        '-of', 'json', str(path)
    ], timeout=30)
    streams = json.loads(output)['streams']
    if (len(streams) != 1 or streams[0].get('codec_name') != 'h264'
            or streams[0].get('pix_fmt') != 'yuv420p' or float(streams[0].get('duration', 0)) <= 0
            or not streams[0].get('nb_read_packets')
            or streams[0].get('nb_read_packets') != streams[0].get('nb_frames')):
        raise ValueError('Expected a silent H.264 MP4 with a playable video stream')
    return streams[0]


def encode_video(data, width, cached=False):
    """Transcode both sizes from the same input. Only the small one autoplays in the list."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        source = root / 'source.mp4'
        source.write_bytes(data)
        full, preview, poster = root / 'full.mp4', root / 'preview.mp4', root / 'poster.png'
        command = ['ffmpeg', '-nostdin', '-v', 'error', '-xerror', '-protocol_whitelist', 'file',
                   '-f', 'mov', '-i', str(source)]

        def output(path, size, crf, fps=None):
            scale = (f"scale='min(iw,{size})':'min(ih,{size})':"
                     "force_original_aspect_ratio=decrease:force_divisible_by=2,setsar=1")
            if fps:
                # Drop frames before scaling, keeping the original duration and slower frame rates.
                scale = f"fps='if(gt(source_fps,0),min(source_fps,{fps}),{fps})':round=up," + scale
            command.extend(['-map', '0:V:0', '-an', '-sn', '-dn', '-map_metadata', '-1',
                            '-map_chapters', '-1', '-vf', scale, '-c:v', 'libx264', '-pix_fmt', 'yuv420p',
                            '-threads', '2', '-preset', 'fast', '-crf', str(crf),
                            '-movflags', '+faststart', str(path)])

        if cached:
            video_info(source)
        else:
            output(full, width, 19)
        output(preview, PREVIEW_SIZE, 25, PREVIEW_FPS)
        command.extend(['-map', '0:V:0', '-frames:v', '1', '-an', '-threads', '1', '-vf',
                        f"scale='min(iw,{POSTER_SIZE})':-1", str(poster)])
        run_media_tool(command)
        with Image.open(poster) as image:
            still = webp(image, POSTER_SIZE, 75)
        return {'thumb': data if cached else full.read_bytes(),
                'preview': preview.read_bytes(), 'poster': still}


def image_previews(path):
    """Return only derivatives that save a download or enable a static fallback."""
    variants = {}
    with Image.open(path) as image:
        animated = getattr(image, 'is_animated', False)
        if animated:
            variants['poster'] = webp(image, POSTER_SIZE, 75)
        if max(image.size) > PREVIEW_SIZE:
            small = animated_webp(image, PREVIEW_SIZE, 76) if animated else webp(image, PREVIEW_SIZE)
            if len(small) < path.stat().st_size:
                variants['preview'] = small
    return variants
