import os
import sys
if os.path.dirname(__file__) not in sys.path: sys.path.append(os.path.dirname(__file__))
from config import CONFIG, SVG_SOURCE
import mask_handler
import slice_handler

def main():
    tasklist = {}
    if not os.path.exists(SVG_SOURCE):
        return f"Source dir missing: {SVG_SOURCE}"

    for file in os.listdir(SVG_SOURCE):
        if file.endswith("_Cu.svg"):
            tasklist.setdefault(file[:-9], []).append(file)

    if not tasklist:
       return "No files to process"

    rle = CONFIG["printers"][CONFIG["selected_printer"]]["rle"]
    if not mask_handler.can_generate(rle):
        return f"Sorry, can't yet create {rle} mask"

    extension = CONFIG["printers"][CONFIG["selected_printer"]]["extension"]
    if not slice_handler.can_generate(extension):
        return f"Sorry, can't yet create .{extension} slice"
    
    os.makedirs(CONFIG["mask_generator"]["output_dir"], exist_ok=True)
    os.makedirs(os.path.join(CONFIG["mask_generator"]["output_dir"], "debug_png"), exist_ok=True)

    for board in tasklist:
        res, err = mask_handler.svg_to_mask(rle, tasklist[board])
        if err: 
            return f"Mask generation failed for {board}: {err}"
        
        previews, rle_masks = res
        if slice_handler.make_slice(extension, board, previews, rle_masks): 
            return f"Slice generation failed for {board}: {err}"

    return "OK"

if __name__ == "__main__":
    print(main())