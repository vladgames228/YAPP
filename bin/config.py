import json
import os
import sys

if not os.path.exists(os.path.join(os.path.dirname(__file__), "config.json")):
    with open(os.path.join(os.path.dirname(__file__), "config.json.origin"), "rb") as src:
        with open(os.path.join(os.path.dirname(__file__), "config.json"), "wb") as dst:
            dst.write(src.read())

with open(os.path.join(os.path.dirname(__file__), "config.json")) as conf_file:
    CONFIG = json.load(conf_file)
BASE_DIR = os.path.dirname(__file__)
SVG_SOURCE = os.path.join(BASE_DIR, "svg_source")
LIB_DIR = os.path.join(os.path.dirname(BASE_DIR), "lib")
if LIB_DIR not in sys.path:
    sys.path.insert(0, LIB_DIR)