"""Generate the complete double-column figure set from the repository root."""
import sys
sys.dont_write_bytecode = True

import generate_fig1_framework
import representation
import density
import directed
import reliability


if __name__ == "__main__":
    for figure in (generate_fig1_framework, representation, density, directed, reliability):
        figure.generate()
