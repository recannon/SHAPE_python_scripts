#Last modified by @recannon 20261127

#20261127 - Tidy syntax/function call + type hints
#           Added a2 capabilities for scan.run_grid
#20261124 Created

import argparse
import logging
from .config import logger
import subprocess
from pathlib import Path

SCRIPT_DIR = Path(__file__).parent
SBATCH_FILE = SCRIPT_DIR.parent / 'templates' / 'slurm' / 'launch_fitting.sbatch'

def slurm_pshape(array_info:list[int], name:str, time:int, nodes:int, tasks_per_node:int, mem:int, a2_angles:list[int]=None):
        
    array_info = [str(a) for a in array_info]
        
    sbatch_command = [
        'sbatch',
        f'--array={"-".join(array_info)}',
        f'--job-name={name}',
        f'--time={time}:00:00',
        f'--nodes={nodes}',
        f'--ntasks-per-node={tasks_per_node}',
        f'--mem={mem}G',
        f'{str(SBATCH_FILE)}'
    ]
    if a2_angles is not None:
        sbatch_command += [str(a) for a in a2_angles]
    
    logger.info(f'Running:\n{" ".join(sbatch_command)}')
    
    subprocess.run(sbatch_command, check=True, text=True)
    
    return

def parse_args():
    '''Parse command-line arguments.'''
    parser = argparse.ArgumentParser(description='Runs a slurm array job with given input parameters',
                                     epilog='Saves error and job output files to ./faction')
    parser.add_argument('-v', '--verbose', action='store_true',
                        help='Enable verbose output (sets log level to DEBUG)')
    
    input_group = parser.add_argument_group('Input parameters for the job')  
    input_group.add_argument('name', type=str,
                             help='SBATCH --job-name : Required')
    input_group.add_argument('array', type=int, nargs=2,
                             help='Two inputs, array start and end (e.g. 1 46)')
    input_group.add_argument('--time', type=float, default=2,
                             help='SBATCH --time : Default: 2 [int]')
    input_group.add_argument('--mem', type=int, default=2,
                             help='SBATCH --mem : Default: 2 [int]')
    input_group.add_argument('--nodes', type=int, default=1,
                             help='SBATCH --nodes : Default 1 [int]')
    input_group.add_argument('--n-cores', type=int, default=12,
                             help='SBATCH --ntasks-per-node : Default: 12 [int]')
    input_group.add_argument('--a2-angles', type=int, nargs='?',
                             help='''Extra angle parameters to pass (will run with extra a2 values in ./subscans)
                                     Only really needed for running things through scan.run_grid''')

    return parser.parse_args()

def validate_args(args):
    """Validate arguments"""
    #Check verbose
    if args.verbose:
        logger.setLevel(logging.DEBUG)
        logger.debug('Verbose: Set level to DEBUG')

    if len(args.a2_angles) == 0:
        args.a2_angles = None

    return args

def main():
    args = parse_args()
    args = validate_args(args)    
    
    slurm_pshape(args.array_info, args.name, args.time, args.nodes, args.n_cores, args.mem, args.a2_angles)

if __name__ == "__main__":
    main()
