import os
import io
import json
import zipfile
from config import CONFIG, BASE_DIR

TEMPLATE_CACHE = {}

def load_template(tmp_type):
    if TEMPLATE_CACHE:
        return None
    tdir = os.path.join(BASE_DIR, "templates", tmp_type)
    if not os.path.exists(tdir):
        return f"Template dir missing: {tdir}"
    for item in os.listdir(tdir):
        path = os.path.join(tdir, item)
        if os.path.isfile(path):
            with open(path, "rb") as f:
                TEMPLATE_CACHE[item] = f.read()
    return None

def can_generate(file_type):
    return file_type in SUPPORTED_SLICES

def make_slice(file_type, board_name, previews, rle_masks):
    func = SUPPORTED_SLICES.get(file_type)
    if not func: return None, f"Unsupported format: {file_type}"
    return func(board_name, previews, rle_masks)

SUPPORTED_SLICES = {}
def register(*format_names):
    def decorator(func):
        for name in format_names:
            SUPPORTED_SLICES[name] = func
        return func
    return decorator

@register("pm7m", "pm7", "pwsz")
def make_zip(board_name, previews, rle_masks):
    err = load_template("mono_m7")
    if err: return None, err
    
    c = CONFIG["mask_generator"]
    p = CONFIG["printers"][CONFIG["selected_printer"]]
    
    def build_archive(out_name, layer_dict, preview_img):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as zf:
            for name, data in TEMPLATE_CACHE.items():
                if name == 'layers_controller.conf':
                    d = json.loads(data)
                    if 'paras' not in d: 
                        return None, "Corrupted conf: missing 'paras'"
                    d['count'] = len(layer_dict)
                    if len(layer_dict) == 2:
                        d['paras'].append({
                            "exposure_time": 0, "layer_index": 1,
                            "layer_minheight": 0, "layer_thickness": 0,
                            "zup_height": 0, "zup_speed": 0
                        })
                    zf.writestr(name, json.dumps(d, indent=2).encode('utf-8'))
                    
                elif name == 'anycubic_photon_resins.pwsp':
                    d = json.loads(data)
                    if 'machine_type' not in d or 'machine_extern' not in d:
                        return None, "Corrupted pwsp: missing core keys"
                    if 'user_resins' not in d['machine_extern']:
                        return None, "Corrupted pwsp: missing 'user_resins'"
                        
                    mt = d['machine_type']
                    mt['name'] = CONFIG["selected_printer"]
                    mt['res_x'] = p['res_x']
                    mt['res_y'] = p['res_y']
                    mt['print_xsize'] = p['print_x_mm']
                    mt['print_ysize'] = p['print_y_mm']
                    
                    for r in d['machine_extern']['user_resins']:
                        if 'slicepara' not in r:
                            return None, "Corrupted pwsp: missing 'slicepara'"
                        r['slicepara']['exposure_time'] = float(p["exposure_s"])
                    zf.writestr(name, json.dumps(d, indent=2).encode('utf-8'))
                else:
                    zf.writestr(name, data)
                    
            for idx, rle_data in layer_dict.items():
                zf.writestr(f"layer_images/layer_{idx}.{p['rle']}", rle_data)
                
            img_buf = io.BytesIO()
            preview_img.save(img_buf, format='PNG')
            ib = img_buf.getvalue()
            for i in range(3):
                zf.writestr(f"preview_images/preview_{i}.png", ib)

        out_path = os.path.join(c["output_dir"], f"{out_name}.{p['extension']}")
        with open(out_path, "wb") as f:
            f.write(buf.getvalue())
        return out_path, None

    out_paths = []
    
    if len(rle_masks) == 1:
        k = list(rle_masks.keys())[0]
        path, err = build_archive(k, {0: rle_masks[k]}, previews[f"{k}_prewiew"])
        if err: return None, err
        out_paths.append(path)
    else:
        f_k = next((k for k in rle_masks if "F_Cu" in k), None)
        b_k = next((k for k in rle_masks if "B_Cu" in k), None)
        
        if f_k:
            path, err = build_archive(f_k, {0: rle_masks[f_k]}, previews[f"{f_k}_prewiew"])
            if err: return None, err
            out_paths.append(path)
        if b_k:
            path, err = build_archive(b_k, {0: rle_masks[b_k]}, previews[f"{b_k}_prewiew"])
            if err: return None, err
            out_paths.append(path)
        if f_k and b_k:
            path, err = build_archive(f"{board_name}_both", {0: rle_masks[f_k], 1: rle_masks[b_k]}, previews["both_prewiew"])
            if err: return None, err
            out_paths.append(path)

    return None