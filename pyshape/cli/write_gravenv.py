#Last modified by @recannon 20261126

#20261128 - Simplified func call with ColourBar dataclass
#20261110

#Used for pretty much everything
import argparse
from dataclasses import dataclass
import logging
from pathlib import Path
from ..utils import check_dir
from .config import logger
import numpy as np
import matplotlib.pyplot as plt
from matplotlib import colors
from ..simulation.gravitational_environment import gravitational_potential_and_slopes
from ..plotting import model
import trimesh #lc and model (as can take obj as file input type)
from ..io.mod_io import modFile #lc and model (if given as shape mod format)

def colour_facets(values, vmin, vmax, tick_step, label, cmap_name='Spectral_r'):
    norm = colors.Normalize(vmin=vmin, vmax=vmax)
    cmap = plt.get_cmap(cmap_name)
    facet_colours = cmap(norm(values))[:, :3]
    return facet_colours, model.ColourBar(norm, cmap, label, tick_step)

def write_gravenv(modfile,density,period,
                  outdir,ticks,lims,gpot_cbar=None):
    
    #Setting up paths
    current_path = Path.cwd()
    waction_path = current_path / 'waction'
    pub_path     = waction_path / 'pub'
    #Makes sure waction/temp and waction/pub exist (and by extension waction)
    pub_path.mkdir(parents=True, exist_ok=True)
    modfile = Path(modfile).resolve()
    
    identifier = f'{modfile.stem}'

    #Read model information
    if str(modfile).endswith('.mod'):
        mod_info = modFile.from_file(modfile)
        mod_vx = mod_info.components[0]
        V,F,FN,FNa = mod_vx.vertices, mod_vx.facets, mod_vx.FN, mod_vx.FNa
        mesh = trimesh.Trimesh(vertices=V, faces=F)
    if str(modfile).endswith('.obj'):
        mesh = trimesh.load(modfile)
        V  = mesh.vertices
        F  = mesh.faces
        FN = mesh.face_normals
                
    #Calculate values
    logger.info('Calculating gravitational environment')
    mesh.apply_scale(1000)
    U, U_cent, slopes = gravitational_potential_and_slopes(mesh, density, period)
    mesh.apply_scale(0.001)
    
    #==Plot GravPot==
    logger.info('Plotting gravitational potential')
    out_stem = f'{outdir}/PubGravPot_{identifier}'
    U_plot = (-U-U_cent) * 100
    
    #Colour bar
    cbar_label = 'Gravitational Potential [0.01 J/kg]'
    if gpot_cbar is None:
        gpot_cbar = [U_plot.min(), U_plot.max(), (U_plot.max()- U_plot.min()) / 20]
    facet_colours, cbar = colour_facets(U_plot, *gpot_cbar, cbar_label)
    shading_flags = np.zeros(len(F), dtype=int)

    #Plot
    model.pub_model(V,F,FN,facet_colours,shading_flags,out_stem,
                    lims=lims,ticks=ticks, cbar=cbar)
                    # norm=norm, cmap=cmap, cbar_label=,
                    # cbar_params=gpot_cbar)
    
    #==Plot GravSlopes==
    logger.info('Plotting gravitational slopes')
    out_stem = f'{outdir}/PubGravSlopes_{identifier}'
    
    #Colour bar
    cbar_label = 'Gravitational Slope [degrees]'
    facet_colours, cbar = colour_facets(slopes, 0, 90, 15, cbar_label)
    shading_flags = np.zeros(len(F), dtype=int)
    
    #Plot
    model.pub_model(V,F,FN,facet_colours,shading_flags,out_stem,
                    lims=lims,ticks=ticks, cbar=cbar)
                    # norm=norm, cmap=cmap, cbar_label='Gravitational Slope [degrees]',
                    # cbar_params=cbar_info)



#===Functions for parsing below this point===
def parse_args():
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(description='''Creates publication pdfs for gravitational environment and slopes.
                                                    This script is very fussy with units!''',
                                     epilog='Saves pdfs as {outdir}/Pub{pubtype}_{identifier}.pdf')
    parser.add_argument("-v", "--verbose", action="store_true",
                        help="Enable verbose output (sets log level to DEBUG)")

    io_group = parser.add_argument_group('Inputs')    
    io_group.add_argument("modfile", type=str, help="model file (scale of km)")
    io_group.add_argument("density", type=float, help="Density of the object, in SI units")
    io_group.add_argument("period", type=float, help="Rotation Period of the object, in hours")
    io_group.add_argument("-o",'--outdir', type=str, default='./PubPlots',
                          help="Directory of pdfs saved. Default ./PubPlots")

    plot_group = parser.add_argument_group('Plotting customisations')
    plot_group.add_argument("--ticks", type=float, default=0.3,
                          help="Symmetric location of axis ticks and grid lines")
    plot_group.add_argument("--lims", type=float, default=0.45,
                          help="Symmetric location of axis limits")
    plot_group.add_argument("--gpot-cbar", nargs=3, type=float,
                            help="Parameters for colour bar for GravPot [min, max, step]")
    
    return parser.parse_args()

def validate_args(args):
    """Validate arguments"""
    #Check verbose
    if args.verbose:
        logger.setLevel(logging.DEBUG)
        logger.debug('Verbose: Set level to DEBUG')
    
    #Create output directory if doesn't exist.
    args.outdir = check_dir(args.outdir,create=True)
    
    return args

def main():
    args = parse_args()
    args = validate_args(args)    
    
    logger.info(f"Processing: {args.modfile}")
    write_gravenv(args.modfile, args.density, args.period,
                  args.outdir, args.ticks, args.lims, args.gpot_cbar)

if __name__ == "__main__":
    main()



