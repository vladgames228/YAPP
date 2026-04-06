import xml.etree.ElementTree as ET
from config import SVG_SOURCE, CONFIG
import skia # pyright: ignore[reportMissingImports]
from PIL import Image, ImageOps
import os

def can_generate(file_type):
    return file_type in SUPPORTED_MASKS

def svg_to_mask(file_type, data):
    func = SUPPORTED_MASKS.get(file_type)
    if not func: return None, f"Unsupported mask type: {file_type}"
    return func(data)

SUPPORTED_MASKS = {}
def register(format_name):
    def decorator(func):
        SUPPORTED_MASKS[format_name] = func
        return func
    return decorator

@register("pw0Img")
def make_pw0img(data):
    p = CONFIG['printers'][CONFIG['selected_printer']]
    bw_boards = {}
    for file in data:
        file_path = os.path.join(SVG_SOURCE, file)
        w_mm, h_mm = parse_svg_mm_size(file_path)
        px_w = int(w_mm * p['res_x'] / p['print_x_mm'])
        px_h = int(h_mm * p['res_y'] / p['print_y_mm'])
        
        img, err = svg_to_bw_png(file_path, px_w, px_h)
        if err: return None, err
        bw_boards[file[:-4]] = img
        
    prvs = generate_previews(bw_boards)
    canvases = generate_print_canvases(bw_boards)
    for img in bw_boards.values():
        img.close()
    del bw_boards
    
    rle_layers = encode_pw0img(canvases)
    out_dir = os.path.join(CONFIG["mask_generator"]["output_dir"], "debug_png")
    for name, img in canvases.items():
        img.save(os.path.join(out_dir, f"{name}.png"), "PNG")
        img.close()
    del canvases
    
    return (prvs, rle_layers), None

def parse_svg_mm_size(svg_path):
    tree = ET.parse(svg_path)
    root = tree.getroot()
    vb = root.get('viewBox')
    _, _, w_mm, h_mm = map(float, vb.split())
    if w_mm is None or h_mm is None:
        return 1
    return w_mm, h_mm

def svg_to_bw_png(svg_file, px_w, px_h):
    stream = skia.Stream.MakeFromFile(svg_file)
    svg_dom = skia.SVGDOM.MakeFromStream(stream)
    if not svg_dom:
        return None, f"Not a valid SVG or missing file: {svg_file}"
        
    container_size = svg_dom.containerSize()
    scale_x = px_w / container_size.width()
    scale_y = px_h / container_size.height()
    info = skia.ImageInfo.Make(px_w, px_h, skia.kGray_8_ColorType, skia.kOpaque_AlphaType)
    surface = skia.Surface.MakeRaster(info)
    with surface as canvas:
        canvas.clear(skia.ColorWHITE)
        canvas.scale(scale_x, scale_y)
        svg_dom.render(canvas)
        
    image = surface.makeImageSnapshot()
    pixel_data = image.tobytes()
    img = Image.frombytes("L", (px_w, px_h), pixel_data)
    img = img.point(lambda p: 255 if p > 127 else 0, 'L')
    
    if not svg_file.endswith('B_Cu.svg'):
        img = img.rotate(90, expand=True)
        img = img.transpose(Image.FLIP_TOP_BOTTOM)
    return img, None


def generate_previews(images_dict):
    c = CONFIG["mask_generator"]
    max_s = CONFIG["printers"][CONFIG["selected_printer"]]["preview_max_size"]
    bg = tuple(c["preview_background_color"])
    cc = c["clone_count"]
    bp = c["preview_border_percent"] / 100
    if cc > 1:
        cd = c["clone_direction"]
        
    previews = {}
    cores = []
    for name, img in images_dict.items():
        is_f = "F_Cu" in name
        fg = tuple(c["f_cu_color"] if is_f else c["b_cu_color"])
        core = ImageOps.colorize(img.convert("L"), black=bg, white=fg)
        is_row = (cd == 0) == is_f if cc > 1 else is_f
        
        if cc > 1:
            gap = int(max(core.size) * 0.02)
            tw = core.width * cc + gap * (cc - 1) if is_row else core.width
            th = core.height if is_row else core.height * cc + gap * (cc - 1)
            layout = Image.new("RGB", (tw, th), bg)
            for i in range(cc):
                x = i * (core.width + gap) if is_row else 0
                y = 0 if is_row else i * (core.height + gap)
                layout.paste(core, (x, y))
            core = layout
            
        cores.append((core, is_row))
        sq = max(core.size)
        sq_img = Image.new("RGB", (sq, sq), bg)
        xc, yc = (sq - core.width) // 2, (sq - core.height) // 2
        
        if cc == 1:
            sq_img.paste(core, (xc, yc))
        elif is_row:
            sq_img.paste(core, (xc, 0))
        else:
            sq_img.paste(core, (0, yc))
            
        b = int(sq * bp)
        fin = Image.new("RGB", (sq + b * 2, sq + b * 2), bg)
        fin.paste(sq_img, (b, b))
        previews[f"{name}_prewiew"] = fin.resize((max_s, max_s), Image.Resampling.LANCZOS)
        
    if len(cores) == 2:
        c1, r1 = cores[0]
        c2 = cores[1][0]
        c_col = c1 if not r1 else c2
        c_row = c1 if r1 else c2
        gap = int(max(c_col.width, c_row.width) * 0.05)
        cw = c_col.width + gap + c_row.width
        ch = c_row.height + gap + c_col.height
        sq = max(cw, ch)
        combo = Image.new("RGB", (sq, sq), bg)
        combo.paste(c_row, (c_col.width + gap, 0))
        combo.paste(c_col, (0, c_row.height + gap))
        b = int(sq * bp)
        fin = Image.new("RGB", (sq + b * 2, sq + b * 2), bg)
        fin.paste(combo, (b, b))
        previews["both_prewiew"] = fin.resize((max_s, max_s), Image.Resampling.LANCZOS)
    return previews

def generate_print_canvases(images_dict):
    p_cfg = CONFIG["printers"][CONFIG["selected_printer"]]
    rx, ry = p_cfg["res_x"], p_cfg["res_y"]
    c = CONFIG["mask_generator"]
    cc = c["clone_count"]
    
    if cc > 1:
        cd = c["clone_direction"]
        sx = int(c["clone_spacing_mm"] * (rx / p_cfg["print_x_mm"]))
        sy = int(c["clone_spacing_mm"] * (ry / p_cfg["print_y_mm"]))
        
    canvases = {}
    for name, img in images_dict.items():
        is_f = "F_Cu" in name
        top = p_cfg["f_cu_top"] if is_f else p_cfg["b_cu_top"]
        side = p_cfg["f_cu_side"] if is_f else p_cfg["b_cu_side"]
        canvas = Image.new("L", (rx, ry), 0)
        
        if cc == 1:
            canvas.paste(img, (side, top))
        else:
            is_row = (cd == 0) == is_f
            for i in range(cc):
                x = side + (i * (img.width + sx) if is_row else 0)
                y = top + (0 if is_row else i * (img.height + sy))
                canvas.paste(img, (x, y))
        canvases[name] = canvas
    return canvases

def encode_pw0img(canvases_dict):
    rle_layers = {}
    for name, canvas in canvases_dict.items():
        img_bytes = canvas.tobytes()
        raw = bytearray()
        last_color = -1
        reps = 0
        def put_reps():
            nonlocal reps, last_color
            while reps > 0:
                done = reps
                if last_color in (0, 0xF):
                    if done > 4095: done = 4095
                    more = (done | (last_color << 12)) & 0xFFFF
                    raw.append((more >> 8) & 0xFF)
                    raw.append(more & 0xFF)
                else:
                    if done > 15: done = 15
                    raw.append((done & 0x0F) | ((last_color & 0x0F) << 4))
                reps -= done
                
        for b in img_bytes:
            color = b >> 4
            if color == last_color:
                reps += 1
            else:
                put_reps()
                last_color = color
                reps = 1 
        put_reps()
        rle_layers[name] = bytes(raw)
    return rle_layers