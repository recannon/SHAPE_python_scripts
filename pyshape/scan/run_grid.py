#Last modified by @recannon 20261127

#20261127 - Use new slurm_pshape function to call sbatch with python
#           Builds grid first and checks number of jobs before copying/creating scan files
#20260827 - More Documentation

#Creates and runs a grid scan of two specified parameters
#Can run subscans with different phi/angle2 values

#python -m pyshape.scan.run_grid -ps -90 90 10 0 360 10 -mod mod.h.template -obs obs.h.template
#python -m pyshape.scan.run_grid -ps -90 90 10 0 360 10 -a2r 0 355 5
#This code is very slow when doing many subscans

import argparse
import logging
import shutil
import subprocess
from pathlib import Path
import numpy as np
from rich.progress import Progress
from ..io.mod_io import modFile
from ..cli.config import logger, error_exit, console
from ..io import scan_io
from ..cli.slurm_pshape import slurm_pshape

def run_grid_scan(mod_template,obs_template,
                  p1,p2,
                  angle2_range,angle2,
                  job_name,job_time,job_mem,job_cores,job_n_cores):
    
    cwd = Path.cwd()
    
    #Create arrays of jobs to be run 
    #(this can be done without the need for checking if it's even possible)
    p1_vals,p2_vals,polescan = build_grid(p1,p2)
    #Check number of jobs to be run
    no_jobs = len(p1_vals)
    scan_io.check_no_files(no_jobs)

    if not angle2_range:

        Path(f'{cwd}/modfiles').mkdir(exist_ok=True)
        Path(f'{cwd}/obsfiles').mkdir(exist_ok=True)
        Path(f'{cwd}/logfiles').mkdir(exist_ok=True)

        make_grid_scan_files(p1,p2,p1_vals,p2_vals,polescan,
                             mod_template,obs_template,cwd,angle2) 
    
        slurm_pshape([1,no_jobs], job_name, job_time, job_cores, job_n_cores, job_mem)

        # script_dir = Path(__file__).resolve().parents[2]
        # subprocess.run(["sbatch", f"--array=1-{no_jobs}", f'{script_dir}/launch_fitting.sbatch'])
        # logger.info(f'Submitted SLURM array jobs 1-{no_jobs}')
    
    elif angle2_range:
        
        #Make subscan folder if doesn't already exist
        Path(f'{cwd}/subscans').mkdir(exist_ok=True)
        #Then empty it from previous scans
        
        #Angle 2 list
        a2_min,a2_max,a2_step = angle2_range.min, angle2_range.max, angle2_range.step
        a2_list = np.arange(a2_min,a2_max+a2_step,a2_step)
        
        #Make directories
        with Progress(console=console,transient=True) as pb:
            t1 = pb.add_task('Creating subscan directories',total=len(a2_list))
            
            for a2 in a2_list:
                #Create a2 directory in subscans
                subdir = f'{cwd}/subscans/{a2:03d}'
                Path(subdir).mkdir(exist_ok=True)
                Path(f'{subdir}/modfiles').mkdir(exist_ok=True)
                Path(f'{subdir}/obsfiles').mkdir(exist_ok=True)
                Path(f'{subdir}/logfiles').mkdir(exist_ok=True)

                logger.info(f'Creating files in {subdir}')

                make_grid_scan_files(p1,p2,p1_vals,p2_vals,polescan,
                                     mod_template,obs_template,subdir,a2) 

                pb.update(task_id=t1,advance=1)         

        shutil.copy(f'{subdir}/namecores.txt', f'{cwd}/namecores.txt')

        #Hard coding this for now, will add arg calls later.
        slurm_pshape([1,no_jobs], job_name, job_time, job_cores, job_n_cores, job_mem, a2_list)
        # a2_strs = [str(angle) for angle in a2_list]
        # script_dir = Path(__file__).resolve().parents[2]
        # subprocess.run(["sbatch", f"--array=1-{no_jobs}", f'{script_dir}/launch_fitting.sbatch', ' '.join(a2_strs)])
        # logger.info(f'Submitted SLURM array jobs 1-{no_jobs}')
        
    return

#===Pole/Gridscan setup===
def make_grid_scan_files(p1,p2,
                         p1_vals,p2_vals,polescan,
                         mod_template,obs_template,outf,angle2=0):
    
    #Read modfile and check parameters can be found
    mod_info = modFile.from_file(mod_template)
    components   = mod_info.components
    scattering_laws = mod_info.phot_functions
    spin_state   = mod_info.spinstate
    owner_map = {
        'spin': spin_state,
        **{f'shape{i}': comp for i, comp in enumerate(components)},
        **{f'rs{i}': law for i, law in enumerate(scattering_laws.radar)},
        **{f'os{i}': law for i, law in enumerate(scattering_laws.optical)},
    }
    p1_owner = owner_map.get(p1.location)
    p2_owner = owner_map.get(p2.location)

    if p1_owner is None:
        error_exit(f'Unknown owner "{p1.location}" for variable "{p1.name}"')
    if p2_owner is None:
        error_exit(f'Unknown owner "{p2.location}" for variable "{p2.name}"')
    
    with open(f'{outf}/namecores.txt', 'w') as namecores:
        for p1_val, p2_val in zip(p1_vals, p2_vals):

            p1_owner.set_param(p1.name, p1_val, freeze='c')
            p2_owner.set_param(p2.name, p2_val, freeze='c')

            if polescan:
                spin_state.set_param('angle2', angle2, freeze='f')

            new_ModFile = modFile(
                components=components,
                spinstate=spin_state,
                phot_functions=scattering_laws
            )

            #Write new file
            if polescan:
                bet = 90 - p1_val
                lam = (p2_val - 90) % 360
                namecore = f'lat{bet:+03d}lon{lam:03d}'
                namecores.write(f'{namecore} {lam:+03d} {bet:03d}\n')  # lam/bet in wrong order as x axis val comes first
            else:
                namecore = f'{p1.location}{p1.name}{p1_val:+.3f}{p2.location}{p2.name}{p2_val:+.3f}'
                namecores.write(f'{namecore} {p1_val:+.3f} {p2_val:+.3f}\n')
            
            new_ModFile.write(f'{outf}/modfiles/{namecore}.mod')
            shutil.copy(obs_template, f'{outf}/obsfiles/{namecore}.obs')

    return 

def build_grid(p1,p2):
    param_names = [p1.name, p2.name]
    
    #Creates grid of values
    polescan_location_check = p1.location == 'spin' and p2.location == 'spin'
    if polescan_location_check and param_names == ['angle1', 'angle0']:
        p1_vals,p2_vals = create_polescan_lists(p1.min,p1.max,p1.step,p2.min,p2.max,p2.step)
        polescan = True
    elif polescan_location_check and param_names == ['angle0','angle1']:
        p2_vals,p1_vals = create_polescan_lists(p2.min,p2.max,p2.step,p1.min,p1.max,p1.step)
        polescan = True
    else:
        p1_vals = np.arange(p1.min,p1.max+p1.step,p1.step)
        p2_vals = np.arange(p2.min,p2.max+p2.step,p2.step)
        P1, P2 = np.meshgrid(p1_vals, p2_vals, indexing='ij')
        p1_vals = P1.flatten()
        p2_vals = P2.flatten()
        polescan = False
    
    return p1_vals,p2_vals,polescan

def create_polescan_lists(bet_min,bet_max,bet_step,lam_min,lam_max,lam_step):
    #Bet values can be linear as all lines of longitude are great circles
    bet_array = np.arange(bet_min,bet_max+bet_step,bet_step)

    #Assuming lam_step is given for the largest small circle, we scale the others accordingly.
    #Do this by calculating the distance around the small circle for the largest small circle
    sc_radii = np.cos(np.deg2rad(bet_array))
    max_radii = np.max(sc_radii)
    lam_step_dist = 2*np.pi*max_radii * lam_step/360

    #Create a list of divisors for lambda range to round steps down to
    lam_range = int(lam_max-lam_min)
    divisors = [d for d in range(1,lam_range+1) if lam_range % d == 0]

    #Then change the step on other small circles to have the distance be the same
    lam_step_b = lam_step_dist*360/(2*np.pi*sc_radii)
    lam_step_b = [max([d for d in divisors if d <= el+1]) for el in lam_step_b]
    
    #Create beta and lambda arrays
    beta_list   = []
    lambda_list = []
    #And adjust to avoid duplicate values
    for bet,lam_s in zip(bet_array,lam_step_b):
        
        #Checks to not have duplicate files be made.
        if bet == 90 or bet == -90: #Poles only need one value
            lam_array = np.array([0])
        elif lam_min == 0 and lam_max == 360: #360 and 0 are the same
            lam_array = np.arange(lam_min,lam_max,lam_s)
        else:
            lam_array = np.arange(lam_min,lam_max+lam_s,lam_s)

        for l in lam_array:
            lambda_list.append(int(l))
            beta_list.append(int(bet))
    
    lambda_array,beta_array = np.array(lambda_list),np.array(beta_list)
    
    angle0_array,angle1_array = (lambda_array+90)%360, 90-beta_array
    return angle1_array,angle0_array #Returns beta first

#===Functions for parsing args===
def parse_args():
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(description="Create mod and obs files in modfiles and obsfiles for a grid scan",
                                    epilog="Either --polescan or both --param1 and --param2 must be specified.")
    parser.add_argument("-v", "--verbose", action="store_true",
                        help="Enable verbose output (sets log level to DEBUG)")

    #Two param names and grid info
    param_group = parser.add_argument_group('''Parameters to scan (not required if using --polescan)
Valid LOCs: rs* os* spin shape*''')
    param_group.add_argument('-p1', '--param1', nargs=5, metavar=('LOC', 'NAME', 'MIN', 'MAX', 'STEP'),
                            help="First parameter and scan range: e.g. shape0 scale2 0.9 1.1 0.02")
    param_group.add_argument('-p2', '--param2', nargs=5, metavar=('LOC', 'NAME', 'MIN', 'MAX', 'STEP'),
                            help="Second parameter and scan range: e.g. rs0 C 0.1 2.0 0.05")

    #Polescan, assume beta first
    polescan_group = parser.add_argument_group("Polescan usage with angle2 control (not used with --param1 and --param2)")
    polescan_group.add_argument('-ps', '--polescan', nargs=6, metavar=('BMIN', 'BMAX', 'BSTEP', 'LMIN', 'LMAX', 'LSTEP'),
                            help="Polescan mode: provide beta/lambda min, max, step as 6 integers")
    polescan_group.add_argument('-a2', '--angle2', type=int, default=None,
                            help='Set angle2 (float, degrees) for all files. Default: 0')
    polescan_group.add_argument('-a2r', '--angle2-range', nargs=3, metavar=('START', 'END', 'STEP'),
                            help="Run for a range of angle2 values (instead of --angle2).")

    #Template files
    file_group = parser.add_argument_group("Optional file inputs. Defaults to [type].template")
    file_group.add_argument("-mod", "--mod-template", type=Path, default=Path('./mod.template'),
                            help="The template mod file. Will keep f/c state and freeze new param value")
    file_group.add_argument("-obs", "--obs-template", type=Path, default=Path('./obs.template'),
                            help="The template obs file. Will not be changed")

    slurm_group = parser.add_argument_group("Optional slurm inputs.")
    slurm_group.add_argument('--job-name', type=str, default='run_grid',
                                 help='SBATCH --job-name : Default: run_grid')
    slurm_group.add_argument('--job-time', type=float, default=2,
                                help='SBATCH --time : Default: 2 [int]')
    slurm_group.add_argument('--job-mem', type=int, default=2,
                                help='SBATCH --mem : Default: 2 [int]')
    slurm_group.add_argument('--job-nodes', type=int, default=1,
                                help='SBATCH --nodes : Default 1 [int]')
    slurm_group.add_argument('--job-n-cores', type=int, default=12,
                                help='SBATCH --ntasks-per-node : Default: 12 [int]')

    return parser.parse_args()

def validate_args(args):
    
    #Check verbose
    if args.verbose:
        logger.setLevel(logging.DEBUG)
        logger.debug('Verbose: Set level to DEBUG')

    #If param1 and param2 are called
    if args.param1 and args.param2:
        #Don't allow polescan to also be called
        if args.polescan:
            error_exit("Cannot use --polescan when using specifying --param1 and --param2")

        #Dont let angles be called
        if args.angle2_range or args.angle2:
            error_exit('Cannot use --angle2 or --angle2-range outside of --polescan mode')
        
        args.param1 = scan_io.check_scan_param_vals(args.param1,float)
        args.param2 = scan_io.check_scan_param_vals(args.param2,float)


    #Else if polescan is used:
    elif args.polescan:
        
        #If angle2_range is called
        if args.angle2_range:
            #Dont let angle2 be called as well
            if args.angle2 is not None:
                error_exit("Use only one of --angle2 or --angle2-range.")
            #Check vals
            a2_info = ['spin','angle2-range',*args.angle2_range]
            args.angle2_range = scan_io.check_scan_param_vals(a2_info,int)
        #Elif angle2 is not called
        elif args.angle2 is None:
            args.angle2 = 0

        #Check polescan vals and set to param1 and param2
        bet_info = ['spin','angle1',*args.polescan[:3]]
        lam_info = ['spin','angle0',*args.polescan[3:]]
        args.param1 = scan_io.check_scan_param_vals(bet_info, int)
        args.param2 = scan_io.check_scan_param_vals(lam_info, int)

        #Ranges of lam and bet
        if args.param1.min < -90 or args.param1.max > 90:
            error_exit('Invalid range for beta ( -90 =< bet =< 90)')
        if args.param2.min < 0 or args.param2.max > 360:
            error_exit('Invalid range for lambda ( 0 =< lam =< 360)')

    elif not args.polescan and not (args.param1 and args.param2):
        error_exit("You must specify either --polescan or both --param1 and --param2.")

    else:
        error_exit("This message should never appear so its time to cry")

    #check files exist
    if not args.mod_template.exists():
        error_exit(f"Mod template not found: {args.mod_template}")
    if not args.obs_template.exists():
        error_exit(f"Obs template not found: {args.obs_template}")
    args.mod_template = args.mod_template.resolve()
    args.obs_template = args.obs_template.resolve()

    return args

#===Main===
def main():

    args = parse_args()
    args = validate_args(args)

    logger.info(f'Using templates: {args.mod_template} and {args.obs_template}')

    run_grid_scan(args.mod_template,args.obs_template,
                  args.param1,args.param2,args.angle2_range,args.angle2,
                  args.job_name,args.job_time,args.job_mem,args.job_cores,args.job_n_cores)

    return True

if __name__ == "__main__":
    main()
